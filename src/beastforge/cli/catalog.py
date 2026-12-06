"""``beastforge catalog`` — build and verify the committed object catalog."""

from __future__ import annotations

import typer

from beastforge import __version__
from beastforge.cli.common import emit_diagnostic, emit_json, merge_state, settings_for
from beastforge.config import find_library_root
from beastforge.objects.catalog import (
    CatalogVersionError,
    build_catalog,
    catalog_json,
    load_catalog,
    verify_catalog,
)


def _state(ctx: typer.Context, **values):
    return merge_state(
        ctx,
        json_output=values.get("json_output", False),
        quiet=values.get("quiet", False),
        verbose=values.get("verbose", False),
        no_color=values.get("no_color", False),
        no_interaction=values.get("no_interaction", False),
        dry_run=values.get("dry_run", False),
        debug=values.get("debug", False),
        trace=values.get("trace", False),
        library=values.get("library"),
        texforge_library=values.get("texforge_library"),
        config=values.get("config"),
    )


def catalog_build_command(
    ctx: typer.Context,
    check: bool = typer.Option(False, "--check", help="Compare without writing."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Accepted no-op with --check."),
    debug: bool = typer.Option(False, "--debug"),
    trace: bool = typer.Option(False, "--trace"),
    library: str | None = typer.Option(None, "--library"),
    texforge_library: str | None = typer.Option(None, "--texforge-library"),
    config: str | None = typer.Option(None, "--config"),
) -> None:
    """Rebuild every catalogued object and write ``library/catalog.json``."""
    state = _state(
        ctx,
        json_output=json_output,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
        dry_run=dry_run,
        debug=debug,
        trace=trace,
        library=library,
        texforge_library=texforge_library,
        config=config,
    )
    settings = settings_for(state)
    root = find_library_root(settings)
    catalog_path = root / "catalog.json"
    package_root = root.parent / "dist/packages"
    fresh = build_catalog(
        settings,
        package_root=package_root,
        write_packages=not check,
    )
    text = catalog_json(fresh)
    findings = []
    changed = []
    if check:
        try:
            committed = load_catalog(catalog_path)
        except CatalogVersionError as exc:
            findings.append(
                {
                    "code": "catalog-schema-invalid",
                    "severity": "error",
                    "message": str(exc),
                    "remedy": "Run `beastforge catalog build` and commit the catalog.",
                }
            )
            committed = None
        if committed is not None:
            recorded = {
                (entry["name"], entry["version"]): entry for entry in committed["objects"]
            }
            current = {(entry.name, entry.version): entry for entry in fresh.objects}
            for key in sorted(set(recorded) | set(current)):
                if key not in recorded:
                    changed.append(f"{key[0]}@{key[1]}")
                    findings.append(
                        {
                            "code": "catalog-entry-missing",
                            "severity": "error",
                            "message": f"{key[0]}@{key[1]} is missing from the catalog.",
                            "remedy": "Run `beastforge catalog build`.",
                        }
                    )
                elif key not in current:
                    changed.append(f"{key[0]}@{key[1]}")
                    findings.append(
                        {
                            "code": "catalog-entry-extra",
                            "severity": "error",
                            "message": f"{key[0]}@{key[1]} is catalogued but no longer builds.",
                            "remedy": "Restore the object or withdraw it.",
                        }
                    )
                elif recorded[key] != current[key].to_json():
                    changed.append(f"{key[0]}@{key[1]}")
                    findings.append(
                        {
                            "code": "catalog-fingerprint-mismatch",
                            "severity": "error",
                            "message": f"{key[0]}@{key[1]} differs from the committed catalog.",
                            "remedy": "Review the change, then rebuild and commit the catalog.",
                        }
                    )
    else:
        catalog_path.write_text(text, encoding="utf-8")
        changed = [f"{entry.name}@{entry.version}" for entry in fresh.objects]
    if state.json_output:
        emit_json(
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "ok" if not findings else "drift",
                "catalog": str(catalog_path),
                "objects": len(fresh.objects),
                "warnings": len(fresh.warnings),
                "changed": changed,
                "findings": findings,
            }
        )
    else:
        typer.echo(
            f"{'checked' if check else 'wrote'} {catalog_path}: "
            f"{len(fresh.objects)} objects, {len(fresh.warnings)} warnings"
        )
        for finding in findings:
            emit_diagnostic(f"error: {finding['code']}: {finding['message']}", quiet=state.quiet)
    if findings:
        raise typer.Exit(3)


def catalog_verify_command(
    ctx: typer.Context,
    names: list[str] = typer.Argument(None, help="Optional NAME[@VERSION] filters."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Accepted no-op."),
    debug: bool = typer.Option(False, "--debug"),
    trace: bool = typer.Option(False, "--trace"),
    library: str | None = typer.Option(None, "--library"),
    texforge_library: str | None = typer.Option(None, "--texforge-library"),
    config: str | None = typer.Option(None, "--config"),
) -> None:
    """Rebuild catalogued objects and fail on fingerprint drift."""
    state = _state(
        ctx,
        json_output=json_output,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
        dry_run=dry_run,
        debug=debug,
        trace=trace,
        library=library,
        texforge_library=texforge_library,
        config=config,
    )
    settings = settings_for(state)
    try:
        findings, checked = verify_catalog(settings, names=list(names or []))
    except CatalogVersionError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(4) from exc
    payload = {
        "schema_version": "1",
        "tool_version": __version__,
        "status": "ok" if not findings else "drift",
        "checked": checked,
        "findings": [finding.to_json() for finding in findings],
    }
    if state.json_output:
        emit_json(payload)
    else:
        for finding in findings:
            typer.echo(f"error: {finding.code} at {finding.location.path}")
            typer.echo(f"  {finding.message}")
            typer.echo(f"  try: {finding.remedy}")
        typer.echo(f"{'ok' if not findings else 'drift'}: {checked} objects checked")
    if findings:
        raise typer.Exit(3)


def register(app: typer.Typer) -> None:
    """Register the ``catalog`` noun group."""
    catalog_app = typer.Typer(
        name="catalog",
        help="Build and verify the committed object catalog.",
        no_args_is_help=True,
    )
    catalog_app.command("build")(catalog_build_command)
    catalog_app.command("verify")(catalog_verify_command)
    app.add_typer(catalog_app, name="catalog")


__all__ = ["catalog_build_command", "catalog_verify_command", "register"]
