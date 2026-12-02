"""``beastforge character`` — the human/AI character studio command group.

The commands are a thin boundary: the catalog, compilation, storage, preview, and
studio live in :mod:`beastforge.character`. Every command has the same ``--json``
contract style as the rest of beastforge, and every mutation is deterministic and
idempotent.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

import typer

from beastforge import __version__
from beastforge.character.catalog import CATALOG, catalog_document
from beastforge.character.model import CharacterDocument
from beastforge.character.preview import PreviewCache
from beastforge.character.store import CharacterStore, validate_name
from beastforge.cli.common import (
    GlobalState,
    emit_diagnostic,
    emit_json,
    emit_text,
    merge_state,
    serve_until_stopped,
    settings_for,
)
from beastforge.config import find_library_root, resolve_cache_dir
from beastforge.model.errors import IOFailure, UsageError
from beastforge.render import render

USAGE_REMEDY = "Run `beastforge character --help` to see the command grammar."
HELP_CONTEXT = {"help_option_names": ["-h", "--help"]}

character_app = typer.Typer(
    name="character",
    help="Design humanoid fighters with semantic sliders and a stable JSON API.",
    add_completion=False,
    no_args_is_help=True,
    context_settings=HELP_CONTEXT,
)


@character_app.callback()
def character_root(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Compile and report; write nothing."),
    debug: bool = typer.Option(False, "--debug"),
    trace: bool = typer.Option(False, "--trace"),
    library: str | None = typer.Option(None, "--library"),
    texforge_library: str | None = typer.Option(None, "--texforge-library"),
    config: str | None = typer.Option(None, "--config"),
) -> None:
    """Global flags work before or after the ``character`` verb."""
    ctx.obj = merge_state(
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


# ---------------------------------------------------------------------------
# shared helpers
# ---------------------------------------------------------------------------
def _state(
    ctx: typer.Context,
    *,
    json_output: bool = False,
    dry_run: bool = False,
    quiet: bool = False,
    verbose: bool = False,
    no_color: bool = False,
    no_interaction: bool = False,
) -> GlobalState:
    return merge_state(
        ctx,
        json_output=json_output,
        dry_run=dry_run,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )


def _store(state: GlobalState) -> CharacterStore:
    settings = settings_for(state)
    library_root = find_library_root(settings)
    return CharacterStore(library_root)


def _report(
    *,
    json_output: bool,
    payload: dict[str, Any] | None = None,
    text: list[str] | None = None,
) -> None:
    if json_output:
        emit_json(
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "ok",
                **(payload or {}),
            }
        )
        return
    for line in text or []:
        emit_text(line)


def _parse_set(tokens: list[str] | None) -> dict[str, float]:
    values: dict[str, float] = {}
    for token in tokens or []:
        if "=" not in token:
            raise UsageError(
                "usage-error",
                f"Malformed --set value {token!r}; expected KEY=VALUE.",
                location={"path": "sliders"},
                remedy="Pass --set height=1.05, for example.",
            )
        key, raw = token.split("=", 1)
        key = key.strip()
        try:
            values[key] = float(raw)
        except ValueError as exc:
            raise UsageError(
                "usage-error",
                f"--set {key} needs a number, got {raw!r}.",
                location={"path": f"sliders.{key}"},
                expected="a finite number",
                actual=raw,
                remedy="Pass --set height=1.05, for example.",
            ) from exc
    return values


def _parse_pairs(tokens: list[str] | None, flag: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for token in tokens or []:
        if "=" not in token:
            raise UsageError(
                "usage-error",
                f"Malformed {flag} value {token!r}; expected KEY=VALUE.",
                location={"path": flag},
                remedy=f"Pass {flag} key=value.",
            )
        key, raw = token.split("=", 1)
        values[key.strip()] = raw.strip()
    return values


def _load_document(name: str, store: CharacterStore) -> CharacterDocument:
    document = store.load(name)
    if document.name != name:
        raise IOFailure(
            "io-failure",
            f"Character file for {name!r} declares name {document.name!r}.",
            location={"path": str(store.source_path(name))},
            expected=name,
            actual=document.name,
            remedy="Fix the document's name or rename the file.",
        )
    return document


def _merge(
    document: CharacterDocument,
    *,
    sliders: dict[str, float],
    palette: dict[str, str],
    options: dict[str, str],
    description: str | None,
    version: str | None,
    seed: int | None,
) -> CharacterDocument:
    payload = document.to_document()
    merged_sliders = {**document.sliders, **sliders}
    # A slider set back to its neutral value is dropped, keeping documents small.
    for key, value in list(merged_sliders.items()):
        slider = CATALOG.slider(key)
        if slider is not None and abs(value - slider.default) < 1e-12:
            merged_sliders.pop(key)
    payload["sliders"] = merged_sliders
    payload["palette"] = {**document.palette, **palette}
    payload["options"] = {**document.options, **options}
    if description is not None:
        payload["description"] = description
    if version is not None:
        payload["version"] = version
    if seed is not None:
        payload["seed"] = seed
    return CharacterDocument.model_validate(payload)


def _saved_json(saved) -> dict[str, Any]:
    return {
        "name": saved.document.name,
        "base": saved.document.base,
        "version": saved.document.version,
        "description": saved.document.description,
        "tags": list(saved.document.tags),
        "sliders": saved.outcome.applied,
        "overridden": saved.outcome.overridden,
        "options": saved.outcome.options,
        "palette": saved.outcome.palette,
        "source": str(saved.source_path),
        "recipe": str(saved.recipe_path),
        "recipe_sha256": saved.outcome.recipe_sha256,
        "warnings": [item.to_json() for item in saved.outcome.warnings],
    }


# ---------------------------------------------------------------------------
# discovery
# ---------------------------------------------------------------------------
@character_app.command("bases", context_settings=HELP_CONTEXT)
def bases_command(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """List the authored fighter recipes a character can be based on."""
    state = _state(
        ctx,
        json_output=json_output,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    payload = _store(state).bases()
    _report(
        json_output=state.json_output,
        payload={"bases": payload},
        text=[f"{entry['name']:<28} {entry['description']}" for entry in payload],
    )


@character_app.command("schema", context_settings=HELP_CONTEXT)
def schema_command(
    ctx: typer.Context,
    base: str | None = typer.Option(None, "--base", help="Include this base's palette."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Print the closed slider catalog, options, and palette roles."""
    state = _state(
        ctx,
        json_output=json_output,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    bases = _store(state).bases()
    if base is not None:
        bases = [entry for entry in bases if entry["name"] == base]
        if not bases:
            raise UsageError(
                "usage-error",
                f"Base recipe {base!r} is not a fighter in the library.",
                location={"path": "--base"},
                remedy="Run `beastforge character bases` to list usable bases.",
            )
    document = catalog_document(bases=bases)
    if state.json_output:
        emit_json(
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "ok",
                **document,
            }
        )
        return
    lines = ["groups:"]
    for group in document["groups"]:
        lines.append(f"  {group['label']}")
        for slider in group["sliders"]:
            lines.append(
                f"    {slider['id']:<14} {slider['default']:>5} "
                f"[{slider['min']}, {slider['max']}]  {slider['description']}"
            )
    lines.append("options:")
    for option in document["options"]:
        lines.append(f"    {option['id']:<14} {', '.join(option['values'])}")
    lines.append("bases: " + ", ".join(entry["name"] for entry in document["bases"]))
    _report(json_output=False, text=lines)


@character_app.command("list", context_settings=HELP_CONTEXT)
def list_command(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """List saved character documents."""
    state = _state(
        ctx,
        json_output=json_output,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    store = _store(state)
    payload = [
        {
            "name": document.name,
            "base": document.base,
            "version": document.version,
            "description": document.description,
            "source": str(store.source_path(document.name)),
            "recipe": str(store.recipe_path(document.name)),
        }
        for document in store.documents()
    ]
    _report(
        json_output=state.json_output,
        payload={"characters": payload},
        text=[
            f"{entry['name']:<28} {entry['base']:<24} {entry['description']}"
            for entry in payload
        ]
        or ["(no characters yet)"],
    )


@character_app.command("get", context_settings=HELP_CONTEXT)
def get_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Character name."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Print one character document and its effective values."""
    state = _state(
        ctx,
        json_output=json_output,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    store = _store(state)
    document = store.load(name)
    outcome = store.compile(document)
    payload = {
        "character": document.to_document(),
        "effective": {
            "sliders": outcome.applied,
            "options": outcome.options,
            "palette": outcome.palette,
        },
        "recipe_sha256": outcome.recipe_sha256,
        "warnings": [item.to_json() for item in outcome.warnings],
    }
    _report(
        json_output=state.json_output,
        payload=payload,
        text=[
            f"{document.name} (base {document.base})",
            f"sliders: {document.sliders or '{}'}",
            f"options: {document.options or '{}'}",
            f"palette: {document.palette or '{}'}",
        ],
    )


# ---------------------------------------------------------------------------
# mutations
# ---------------------------------------------------------------------------
@character_app.command("create", context_settings=HELP_CONTEXT)
def create_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="New character name (lowercase slug)."),
    base: str = typer.Option(..., "--base", help="Base fighter recipe name."),
    set_values: list[str] | None = typer.Option(
        None, "--set", help="Slider override, repeatable: --set height=1.05."
    ),
    palette: list[str] | None = typer.Option(
        None, "--palette", help="Palette role, repeatable: --palette skin=#8d5a3b."
    ),
    options: list[str] | None = typer.Option(
        None, "--option", help="Enum option, repeatable: --option hair_style=long."
    ),
    description: str | None = typer.Option(None, "--description", help="One-line description."),
    version: str | None = typer.Option(None, "--version", help="Character version."),
    seed: int | None = typer.Option(None, "--seed", help="Override the base recipe seed."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing character."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Compile and report; write nothing."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Create a character from a base fighter and slider overrides."""
    state = _state(
        ctx,
        json_output=json_output,
        dry_run=dry_run,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    validate_name(name)
    store = _store(state)
    if store.source_path(name).is_file() and not force:
        raise IOFailure(
            "output-exists",
            f"Character {name!r} already exists.",
            location={"path": str(store.source_path(name))},
            remedy="Pass --force to replace it, or choose another name.",
        )
    document = CharacterDocument(
        name=name,
        base=base,
        description=description or "",
        version=version or "1.0.0",
        tags=[],
        seed=seed,
        sliders={},
        options={},
        palette={},
    )
    document = _merge(
        document,
        sliders=_parse_set(set_values),
        palette=_parse_pairs(palette, "--palette"),
        options=_parse_pairs(options, "--option"),
        description=description,
        version=version,
        seed=seed,
    )
    outcome = store.compile(document)
    if state.dry_run:
        _report(
            json_output=state.json_output,
            payload={
                "character": document.to_document(),
                "recipe_sha256": outcome.recipe_sha256,
                "warnings": [item.to_json() for item in outcome.warnings],
                "dry_run": True,
            },
            text=[
                f"dry run: would create {name} from {base}",
                f"recipe sha256: {outcome.recipe_sha256}",
            ],
        )
        return
    saved = store.save(document)
    _report(
        json_output=state.json_output,
        payload={"character": _saved_json(saved), "dry_run": False},
        text=[
            f"created {name} from {base}",
            f"source: {saved.source_path}",
            f"recipe: {saved.recipe_path}",
            *[f"warning: {item.message}" for item in saved.outcome.warnings],
        ],
    )


@character_app.command("update", context_settings=HELP_CONTEXT)
def update_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Character name."),
    set_values: list[str] | None = typer.Option(None, "--set", help="Slider override."),
    palette: list[str] | None = typer.Option(None, "--palette", help="Palette role override."),
    options: list[str] | None = typer.Option(None, "--option", help="Enum option override."),
    description: str | None = typer.Option(None, "--description"),
    version: str | None = typer.Option(None, "--version"),
    seed: int | None = typer.Option(None, "--seed"),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Compile and report; write nothing."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Patch an existing character document and recompile it."""
    state = _state(
        ctx,
        json_output=json_output,
        dry_run=dry_run,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    store = _store(state)
    document = _load_document(name, store)
    patched = _merge(
        document,
        sliders=_parse_set(set_values),
        palette=_parse_pairs(palette, "--palette"),
        options=_parse_pairs(options, "--option"),
        description=description,
        version=version,
        seed=seed,
    )
    outcome = store.compile(patched)
    if state.dry_run:
        _report(
            json_output=state.json_output,
            payload={
                "character": patched.to_document(),
                "recipe_sha256": outcome.recipe_sha256,
                "dry_run": True,
            },
            text=[f"dry run: would update {name}", f"recipe sha256: {outcome.recipe_sha256}"],
        )
        return
    saved = store.save(patched)
    _report(
        json_output=state.json_output,
        payload={"character": _saved_json(saved), "dry_run": False},
        text=[
            f"updated {name}",
            f"recipe: {saved.recipe_path}",
            *[f"warning: {item.message}" for item in saved.outcome.warnings],
        ],
    )


@character_app.command("compile", context_settings=HELP_CONTEXT)
def compile_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Character name."),
    output: str | None = typer.Option(None, "-o", "--output", help="Write the recipe here."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Compile and report; write nothing."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Compile a character to its full beastforge recipe."""
    state = _state(
        ctx,
        json_output=json_output,
        dry_run=dry_run,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    store = _store(state)
    document = store.load(name)
    outcome = store.compile(document)
    target = Path(output) if output else store.recipe_path(name)
    if not state.dry_run:
        store.write_recipe(document, target, outcome=outcome)
    _report(
        json_output=state.json_output,
        payload={
            "character": name,
            "recipe": str(target),
            "recipe_sha256": outcome.recipe_sha256,
            "overridden": outcome.overridden,
            "warnings": [item.to_json() for item in outcome.warnings],
            "dry_run": state.dry_run,
        },
        text=[
            f"{'would write' if state.dry_run else 'wrote'} {target}",
            f"recipe sha256: {outcome.recipe_sha256}",
        ],
    )


@character_app.command("preview", context_settings=HELP_CONTEXT)
def preview_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Character name."),
    output: str | None = typer.Option(None, "-o", "--output", help="Copy the package here."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Render a character to GLB + manifest, reusing the studio cache."""
    state = _state(
        ctx,
        json_output=json_output,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    store = _store(state)
    settings = settings_for(state)
    document = store.load(name)
    cache = PreviewCache(resolve_cache_dir(settings), store, settings)
    artifacts = cache.ensure(document)
    if output is not None:
        target = Path(output)
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(artifacts.glb_path, target / f"{name}.glb")
        shutil.copy2(artifacts.manifest_path, target / f"{name}.manifest.json")
        glb = target / f"{name}.glb"
        manifest = target / f"{name}.manifest.json"
    else:
        glb = artifacts.glb_path
        manifest = artifacts.manifest_path
    _report(
        json_output=state.json_output,
        payload={
            "character": name,
            "glb": str(glb),
            "manifest": str(manifest),
            "recipe_sha256": artifacts.recipe_sha256,
            "stats": artifacts.stats,
            "warnings": artifacts.warnings,
        },
        text=[
            f"glb:      {glb}",
            f"manifest: {manifest}",
            f"stats:    {artifacts.stats}",
        ],
    )


@character_app.command("export", context_settings=HELP_CONTEXT)
def export_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Character name."),
    output: str = typer.Option(..., "-o", "--output", help="Output directory."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing package."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Render the compiled recipe into a distribution directory."""
    state = _state(
        ctx,
        json_output=json_output,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    store = _store(state)
    settings = settings_for(state)
    document = store.load(name)
    store.write_recipe(document)
    outcome = render(
        str(store.recipe_path(name)),
        settings=settings,
        out_dir=output,
        force=force,
        cwd=store.library_root.parent,
    )
    _report(
        json_output=state.json_output,
        payload={
            "character": name,
            "glb": outcome.report.outputs.glb.path,
            "manifest": outcome.report.outputs.manifest.path,
            "glb_sha256": outcome.report.outputs.glb.sha256,
            "recipe_sha256": outcome.report.provenance.recipe_sha256,
        },
        text=[
            f"glb:      {outcome.report.outputs.glb.path}",
            f"manifest: {outcome.report.outputs.manifest.path}",
        ],
    )


@character_app.command("delete", context_settings=HELP_CONTEXT)
def delete_command(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Character name."),
    force: bool = typer.Option(False, "--force", help="Delete without confirming."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Compile and report; write nothing."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Delete a character document and its compiled recipe."""
    state = _state(
        ctx,
        json_output=json_output,
        dry_run=dry_run,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    store = _store(state)
    if not store.source_path(name).is_file():
        raise IOFailure(
            "character-not-found",
            f"No character named {name!r} exists.",
            location={"path": str(store.source_path(name))},
            remedy="Run `beastforge character list` to see saved characters.",
        )
    if not force and not state.no_interaction:
        if not sys.stdin.isatty():
            raise UsageError(
                "usage-error",
                "Refusing to delete without a confirmation prompt in a non-interactive shell.",
                location={"path": name},
                remedy="Pass --force (or -n) to delete non-interactively.",
            )
        if not typer.confirm(f"Delete character {name!r} and its compiled recipe?"):
            emit_diagnostic("cancelled", quiet=state.quiet)
            return
    if state.dry_run:
        _report(
            json_output=state.json_output,
            payload={"deleted": [str(store.source_path(name)), str(store.recipe_path(name))]},
            text=[f"dry run: would delete {name}"],
        )
        return
    removed = store.delete(name)
    _report(
        json_output=state.json_output,
        payload={"deleted": [str(path) for path in removed]},
        text=[f"deleted {path}" for path in removed],
    )


# ---------------------------------------------------------------------------
# studio server
# ---------------------------------------------------------------------------
@character_app.command("studio", context_settings=HELP_CONTEXT)
def studio_command(
    ctx: typer.Context,
    port: int = typer.Option(0, "--port", help="Bind 127.0.0.1:N (0 chooses a free port)."),
    no_browser: bool = typer.Option(False, "--no-browser", help="Do not open a browser."),
    cache_dir: str | None = typer.Option(None, "--cache-dir", help="Preview cache directory."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Compile and report; write nothing."),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    no_color: bool = typer.Option(False, "--no-color"),
    no_interaction: bool = typer.Option(False, "-n", "--no-interaction"),
) -> None:
    """Open the loopback character studio and its JSON API."""
    import webbrowser

    from beastforge.character.studio import create_studio_server

    state = _state(
        ctx,
        json_output=json_output,
        dry_run=dry_run,
        quiet=quiet,
        verbose=verbose,
        no_color=no_color,
        no_interaction=no_interaction,
    )
    settings = settings_for(state)
    store = _store(state)
    cache_root = resolve_cache_dir(settings, cache_dir)
    if state.dry_run:
        _report(
            json_output=state.json_output,
            payload={"mode": "studio", "url": None, "cache_dir": str(cache_root), "dry_run": True},
            text=["studio: (not bound; dry run)"],
        )
        return
    try:
        server = create_studio_server(
            store,
            settings,
            port=port,
            cache_root=cache_root,
            verbose=state.verbose,
        )
    except OSError as exc:
        raise IOFailure(
            "io-failure",
            f"Cannot bind 127.0.0.1:{port}: {exc}",
            location={"path": f"127.0.0.1:{port}"},
            remedy="Pass --port 0 for an ephemeral port or choose another port.",
        ) from exc

    url = server.url
    _report(
        json_output=state.json_output,
        payload={"mode": "studio", "url": url, "cache_dir": str(cache_root), "dry_run": False},
        text=[f"studio: {url}", f"cache:  {cache_root}", "press Ctrl-C to stop"],
    )
    if not state.json_output and not no_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001 - a missing browser must not stop the server
            emit_diagnostic("warning: could not open a browser; use the printed URL.")
    serve_until_stopped(server, lambda: None)


__all__ = ["character_app"]
