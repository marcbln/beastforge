"""``beastforge objects`` — discovery, packaging, adoption and withdrawal."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer
import yaml

from beastforge import __version__
from beastforge.cli.common import emit_diagnostic, emit_json, merge_state, settings_for
from beastforge.config import find_library_root, find_texforge_library
from beastforge.model.errors import BeastforgeError, NotFoundError, UsageError
from beastforge.model.object import ObjectRef
from beastforge.objects.catalog import (
    catalog_json,
    load_catalog,
    withdrawable,
)
from beastforge.objects.package import (
    build_object,
    licence_text,
    write_package,
)
from beastforge.objects.registry import ObjectDocument, ObjectRegistry
from beastforge.parts.registry import PresetRegistry
from beastforge.validation.objects import draft_interface

COMMON_OPTIONS = {
    "json_output": typer.Option(False, "--json", help="Machine-readable output."),
    "quiet": typer.Option(False, "-q", "--quiet", help="Suppress diagnostics."),
    "verbose": typer.Option(False, "-v", "--verbose", help="Extra diagnostics."),
    "no_color": typer.Option(False, "--no-color", help="Disable ANSI color."),
    "no_interaction": typer.Option(False, "-n", "--no-interaction", help="Never prompt."),
    "dry_run": typer.Option(False, "--dry-run", help="Apply nothing."),
    "debug": typer.Option(False, "--debug", help="Show stack traces."),
    "trace": typer.Option(False, "--trace", help="Show stack traces."),
    "library": typer.Option(None, "--library", help="Library root."),
    "texforge_library": typer.Option(None, "--texforge-library", help="texforge library root."),
    "config": typer.Option(None, "--config", help="Explicit config file."),
}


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


def _registry(settings) -> ObjectRegistry:
    return ObjectRegistry.from_library_root(find_library_root(settings))


def _parse_pin(value: str) -> tuple[str, str | None]:
    if "@" in value:
        try:
            ref = ObjectRef.parse(value)
        except ValueError as exc:
            raise UsageError(
                "usage-error", f"Invalid object reference {value!r}.", remedy=str(exc)
            ) from exc
        return ref.name, ref.version
    return value, None


def _resolve_document(registry: ObjectRegistry, value: str) -> ObjectDocument:
    name, version = _parse_pin(value)
    if version is None:
        versions = registry.versions(name)
        if not versions:
            raise NotFoundError(
                "object-not-found",
                f"No object named {name!r} exists in the library.",
                location={"path": f"objects/{name}"},
                remedy="Run `beastforge objects list` to see available objects.",
            )
        version = versions[-1]
    document = registry.get(name, version)
    if document is None:
        raise NotFoundError(
            "object-version-not-found",
            f"Object {name!r} has no version {version!r}.",
            location={"path": f"objects/{name}/{version}.yaml"},
            expected=registry.versions(name),
            actual=version,
            remedy="Pin an available version.",
        )
    return document


def _built(document: ObjectDocument, settings):
    root = find_library_root(settings)
    registry = ObjectRegistry.from_library_root(root)
    presets = PresetRegistry.from_library_root(root)
    texforge_root = find_texforge_library(settings, library_root=root)
    return build_object(
        document,
        object_registry=registry,
        preset_registry=presets,
        texforge_root=texforge_root,
    )


def objects_list_command(
    ctx: typer.Context,
    category: str | None = typer.Option(None, "--category", help="Filter by category."),
    tag: list[str] = typer.Option([], "--tag", help="Filter by tag (repeatable, AND)."),
    status: str = typer.Option("all", "--status", help="active|superseded|all."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet", help="Suppress diagnostics."),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Extra diagnostics."),
    no_color: bool = typer.Option(False, "--no-color", help="Disable ANSI color."),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction", help="Never prompt."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Accepted no-op."),
    debug: bool = typer.Option(False, "--debug", help="Show stack traces."),
    trace: bool = typer.Option(False, "--trace", help="Show stack traces."),
    library: str | None = typer.Option(None, "--library", help="Library root."),
    texforge_library: str | None = typer.Option(None, "--texforge-library"),
    config: str | None = typer.Option(None, "--config", help="Explicit config file."),
) -> None:
    """List every object version in the registry."""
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
    if status not in {"active", "superseded", "all"}:
        raise UsageError(
            "usage-error",
            f"Unknown status {status!r}.",
            remedy="Use --status active, superseded, or all.",
        )
    settings = settings_for(state)
    registry = _registry(settings)
    status_by_key = _catalog_status(settings)
    rows = []
    for document in registry.all_objects():
        key = (document.name, document.version)
        entry_status = status_by_key.get(key, _derived_status(registry, document))
        if category is not None and document.recipe.meta.category != category:
            continue
        if tag and not all(item in document.recipe.meta.tags for item in tag):
            continue
        if status != "all" and entry_status != status:
            continue
        rows.append(
            {
                "name": document.name,
                "version": document.version,
                "category": document.recipe.meta.category,
                "status": entry_status,
                "declared": document.declared,
                "versioned": document.versioned,
                "path": document.path,
                "description": document.recipe.meta.description,
                "tags": list(document.recipe.meta.tags),
            }
        )
    warnings = [warning.message for warning in registry.warnings]
    if state.json_output:
        emit_json(
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "ok",
                "objects": rows,
                "warnings": warnings,
            }
        )
        return
    if not rows:
        typer.echo("No objects found.")
    for row in rows:
        typer.echo(
            f"{row['name']}@{row['version']}  {row['category']:<10}  "
            f"{row['status']:<10}  {row['description']}"
        )
    for warning in warnings:
        emit_diagnostic(f"warning: {warning}", quiet=state.quiet)


def _catalog_status(settings) -> dict[tuple[str, str], str]:
    path = find_library_root(settings) / "catalog.json"
    if not path.is_file():
        return {}
    try:
        payload = load_catalog(path)
    except ValueError:
        return {}
    return {
        (entry["name"], entry["version"]): entry.get("status", "active")
        for entry in payload["objects"]
    }


def _derived_status(registry: ObjectRegistry, document: ObjectDocument) -> str:
    versions = registry.versions(document.name)
    return "active" if versions and versions[-1] == document.version else "superseded"


def objects_show_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="NAME or NAME@VERSION."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    debug: bool = typer.Option(False, "--debug"),
    trace: bool = typer.Option(False, "--trace"),
    library: str | None = typer.Option(None, "--library"),
    texforge_library: str | None = typer.Option(None, "--texforge-library"),
    config: str | None = typer.Option(None, "--config"),
) -> None:
    """Show one object's interface, sockets, sub-objects, instances and motion."""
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
    registry = _registry(settings)
    document = _resolve_document(registry, name)
    built = _built(document, settings)
    manifest = built.manifest
    interface = manifest.object
    assert interface is not None
    versions = registry.versions(document.name)
    status_by_key = _catalog_status(settings)
    payload = {
        "schema_version": "1",
        "tool_version": __version__,
        "status": "ok",
        "object": {
            "name": document.name,
            "version": document.version,
            "declared": document.declared,
            "origin": [float(value) for value in interface.origin],
            "bounds": {
                "min": [float(value) for value in interface.bounds.min],
                "max": [float(value) for value in interface.bounds.max],
            },
            "up": interface.up,
            "forward": interface.forward,
            "unit": interface.unit,
            "sockets": [
                {
                    "name": socket.name,
                    "target": socket.target,
                    "offset": [float(value) for value in socket.offset],
                }
                for socket in manifest.sockets
            ],
            "subobjects": [
                {"id": item.id, "primitive": item.primitive}
                for item in interface.subobjects
            ],
            "instances": [
                {
                    "name": node.name,
                    "object": f"{node.object.name}@{node.object.version}",
                    "mode": node.attach.mode,
                }
                for node in built.instances
            ],
            "motion": [
                {
                    "address": channel.address,
                    "kind": channel.kind,
                    "axis": [float(value) for value in channel.axis],
                    "defaultRate": channel.defaultRate,
                }
                for channel in manifest.motionChannels
            ],
            "versions": versions,
            "status": status_by_key.get(
                (document.name, document.version),
                _derived_status(registry, document),
            ),
        },
    }
    if state.json_output:
        emit_json(payload)
        return
    obj: Any = payload["object"]
    typer.echo(
        f"{obj['name']}@{obj['version']}  {document.recipe.meta.category}  {obj['status']}"
    )
    typer.echo(f"  origin    {obj['origin']} m")
    typer.echo(f"  bounds    min {obj['bounds']['min']}  max {obj['bounds']['max']} m")
    typer.echo(f"  axes      up {obj['up']}  forward {obj['forward']}  unit {obj['unit']}")
    typer.echo("  sockets   " + (", ".join(item["name"] for item in obj["sockets"]) or "(none)"))
    typer.echo(
        "  subobjects " + (", ".join(item["id"] for item in obj["subobjects"]) or "(none)")
    )
    for instance in obj["instances"]:
        typer.echo(f"  instances  {instance['name']} -> {instance['object']} ({instance['mode']})")
    for channel in obj["motion"]:
        typer.echo(
            f"  motion     {channel['address']}  {channel['kind']}  "
            f"axis {channel['axis']}  {channel['defaultRate']}"
        )
    typer.echo("  versions   " + ", ".join(versions))


def objects_package_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="NAME@VERSION."),
    output: str = typer.Option("dist/packages", "-o", "--output", help="Package root."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing package."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the plan, write nothing."),
    debug: bool = typer.Option(False, "--debug"),
    trace: bool = typer.Option(False, "--trace"),
    library: str | None = typer.Option(None, "--library"),
    texforge_library: str | None = typer.Option(None, "--texforge-library"),
    config: str | None = typer.Option(None, "--config"),
) -> None:
    """Build a deterministic package and archive for one object version."""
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
    registry = _registry(settings)
    document = _resolve_document(registry, name)
    if "@" not in name:
        raise UsageError(
            "usage-error",
            "objects package needs an exact NAME@VERSION pin.",
            remedy="Pass name@MAJOR.MINOR.PATCH.",
        )
    built = _built(document, settings)
    root = find_library_root(settings)
    result = write_package(
        built,
        output_root=Path(output),
        licence=licence_text(root),
        force=force,
        dry_run=state.dry_run,
    )
    if state.json_output:
        emit_json(
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "ok",
                "package": result,
            }
        )
        return
    typer.echo(f"{result['object']}  {result['fingerprint']}")
    typer.echo(f"  directory {result['directory']}")
    typer.echo(f"  archive   {result['archive']}")
    for item in result["files"]:
        typer.echo(f"  {item['path']:<16} {item['sha256']}  {item['bytes']} bytes")


def objects_adopt_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Object name."),
    version: str | None = typer.Option(None, "--version", help="Exact version."),
    force: bool = typer.Option(False, "--force", help="Rewrite an existing block."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the block, write nothing."),
    debug: bool = typer.Option(False, "--debug"),
    trace: bool = typer.Option(False, "--trace"),
    library: str | None = typer.Option(None, "--library"),
    texforge_library: str | None = typer.Option(None, "--texforge-library"),
    config: str | None = typer.Option(None, "--config"),
) -> None:
    """Draft an ``object:`` block from the current build for review."""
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
    registry = _registry(settings)
    document = _resolve_document(registry, f"{name}@{version}" if version else name)
    if document.declared and not force:
        raise BeastforgeError(
            "object-interface-declared",
            f"Object {document.name!r} already declares an object interface.",
            location={"path": document.path},
            expected="a recipe without an object block",
            actual="existing object block",
            remedy="Pass --force to rewrite it, or edit the block by hand.",
            exit_code=3,
        )
    built = _built(document, settings)
    root_bone = built.built.skeleton.node_order[0]
    origin = [float(value) for value in built.built.skeleton.world_positions[root_bone]]
    draft = draft_interface(
        built_names=[surface_range.name for surface_range in built.built.mesh.surfaces],
        origin=origin,
    )
    block = "# drafted by beastforge objects adopt; review before committing\n"
    block += yaml.safe_dump({"object": draft}, sort_keys=False, default_flow_style=False)
    if state.dry_run:
        typer.echo(block)
        return
    source = document.source_path
    text = source.read_text(encoding="utf-8")
    lines = text.splitlines()
    if document.declared:
        start = next(
            (index for index, line in enumerate(lines) if line.startswith("object:")), None
        )
        if start is not None:
            if start > 0 and lines[start - 1].startswith("# drafted by beastforge objects adopt"):
                start -= 1
            end = start + 1
            while end < len(lines):
                line = lines[end]
                if line.startswith((" ", "-", "#")) or not line or line.startswith("object:"):
                    end += 1
                    continue
                break
            lines = lines[:start] + lines[end:]
            text = "\n".join(lines) + "\n"
    insertion = next(
        (index for index, line in enumerate(text.splitlines()) if line.startswith("skeleton:")),
        None,
    )
    lines = text.splitlines()
    if insertion is None:
        updated = text.rstrip("\n") + "\n" + block
    else:
        updated = (
            "\n".join(lines[:insertion])
            + "\n"
            + block
            + "\n"
            + "\n".join(lines[insertion:])
            + "\n"
        )
    source.write_text(updated, encoding="utf-8")
    if state.json_output:
        emit_json(
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "ok",
                "adopted": {
                    "name": document.name,
                    "version": document.version,
                    "path": document.path,
                },
            }
        )
    else:
        typer.echo(f"adopted {document.name}@{document.version} -> {document.path}")


def objects_withdraw_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="NAME@VERSION."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Report the plan, delete nothing."),
    debug: bool = typer.Option(False, "--debug"),
    trace: bool = typer.Option(False, "--trace"),
    library: str | None = typer.Option(None, "--library"),
    texforge_library: str | None = typer.Option(None, "--texforge-library"),
    config: str | None = typer.Option(None, "--config"),
) -> None:
    """Withdraw an object version only when nothing references it."""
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
    if "@" not in name:
        raise UsageError(
            "usage-error",
            "objects withdraw needs an exact NAME@VERSION pin.",
            remedy="Pass name@MAJOR.MINOR.PATCH.",
        )
    settings = settings_for(state)
    registry = _registry(settings)
    document = _resolve_document(registry, name)
    allowed, pinned = withdrawable(registry, document.name, document.version)
    if not allowed:
        if pinned:
            raise BeastforgeError(
                "object-referenced",
                f"{document.name}@{document.version} is referenced by other objects.",
                location={"path": document.path},
                expected="no referrers",
                actual=pinned,
                remedy="Keep the version or update the referrers first.",
                exit_code=3,
            )
        raise BeastforgeError(
            "object-referenced",
            f"{document.name}@{document.version} is the highest active version.",
            location={"path": document.path},
            expected="a replacement version published first",
            actual=document.version,
            remedy="Publish a replacement before withdrawing the active version.",
            exit_code=3,
        )
    if state.dry_run:
        payload = {
            "schema_version": "1",
            "tool_version": __version__,
            "status": "ok",
            "withdraw": {"name": document.name, "version": document.version, "path": document.path},
            "dry_run": True,
        }
        if state.json_output:
            emit_json(payload)
        else:
            typer.echo(f"would withdraw {document.name}@{document.version} -> {document.path}")
        return
    document.source_path.unlink()
    from beastforge.objects.catalog import build_catalog

    root = find_library_root(settings)
    catalog = build_catalog(settings)
    (root / "catalog.json").write_text(catalog_json(catalog), encoding="utf-8")
    if state.json_output:
        emit_json(
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "ok",
                "withdrawn": {"name": document.name, "version": document.version},
            }
        )
    else:
        typer.echo(f"withdrawn {document.name}@{document.version}")


def register(app: typer.Typer) -> None:
    """Register the ``objects`` noun group."""
    objects_app = typer.Typer(
        name="objects",
        help="Discover, package, adopt and withdraw composable objects.",
        no_args_is_help=True,
    )
    objects_app.command("list")(objects_list_command)
    objects_app.command("show")(objects_show_command)
    objects_app.command("package")(objects_package_command)
    objects_app.command("adopt")(objects_adopt_command)
    objects_app.command("withdraw")(objects_withdraw_command)
    app.add_typer(objects_app, name="objects")


__all__ = [
    "objects_adopt_command",
    "objects_list_command",
    "objects_package_command",
    "objects_show_command",
    "objects_withdraw_command",
    "register",
]
