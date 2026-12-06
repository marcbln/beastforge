"""Dependency-free MCP stdio server for the beastforge character studio.

The server speaks newline-delimited JSON-RPC 2.0 (the MCP stdio transport) and
exposes nine tools over the same library functions the CLI uses. It is
deliberately small and dependency-free: the protocol subset an agent needs is
initialize, notifications/initialized, tools/list, tools/call, and ping.

Run it as ``beastforge-mcp`` and point an MCP client at that command. Set
``BEASTFORGE_LIBRARY`` (or pass ``--library``) when the working directory is not
the repository root.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from beastforge import __version__
from beastforge.character.catalog import CATALOG, catalog_document
from beastforge.character.model import CharacterDocument
from beastforge.character.preview import PreviewCache
from beastforge.character.store import CharacterStore
from beastforge.config import (
    find_library_root,
    resolve_cache_dir,
    resolve_settings,
)
from beastforge.model.errors import BeastforgeError
from beastforge.objects.catalog import load_catalog
from beastforge.objects.registry import ObjectRegistry
from beastforge.render import render

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "beastforge-character"

_library_flag: str | None = None


def _library_root() -> Path:
    settings = resolve_settings(None)
    if _library_flag:
        settings.library = _library_flag
    return find_library_root(settings)


def _store() -> CharacterStore:
    return CharacterStore(_library_root())


def _settings():
    settings = resolve_settings(None)
    if _library_flag:
        settings.library = _library_flag
    return settings


# ---------------------------------------------------------------------------
# tool schemas
# ---------------------------------------------------------------------------
SLIDER_SCHEMA = {
    "type": "object",
    "description": "Slider id -> value. See character_schema for ids and ranges.",
    "additionalProperties": {"type": "number"},
}
PALETTE_SCHEMA = {
    "type": "object",
    "description": "Palette role -> #rrggbb. See character_schema for roles per base.",
    "additionalProperties": {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"},
}
OPTIONS_SCHEMA = {
    "type": "object",
    "description": "Option id -> value. See character_schema for the closed values.",
    "additionalProperties": {"type": "string"},
}

TOOLS: dict[str, dict[str, Any]] = {
    "character_schema": {
        "description": (
            "Return the closed slider catalog, enum options, palette roles, and the "
            "fighter bases with the palette each base can actually recolour."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "string", "description": "Restrict to one base name."}
            },
            "additionalProperties": False,
        },
    },
    "character_bases": {
        "description": "List the authored fighter recipes usable as a character base.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    "character_list": {
        "description": "List saved characters in the library.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    "character_get": {
        "description": "Return one character document plus its effective values.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    "character_create": {
        "description": (
            "Create a character from a base fighter. Writes characters/<name>.character.yaml "
            "and the compiled recipe library/characters/<name>.yaml."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Lowercase slug."},
                "base": {"type": "string"},
                "description": {"type": "string"},
                "version": {"type": "string"},
                "seed": {"type": "integer"},
                "sliders": SLIDER_SCHEMA,
                "options": OPTIONS_SCHEMA,
                "palette": PALETTE_SCHEMA,
                "force": {"type": "boolean", "default": False},
            },
            "required": ["name", "base"],
            "additionalProperties": False,
        },
    },
    "character_update": {
        "description": "Patch an existing character and recompile it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
                "version": {"type": "string"},
                "seed": {"type": "integer"},
                "sliders": SLIDER_SCHEMA,
                "options": OPTIONS_SCHEMA,
                "palette": PALETTE_SCHEMA,
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    "character_preview": {
        "description": (
            "Compile and render a character preview (GLB + manifest), cached by digest. "
            "Pass `name` for a saved character or `character` for an unsaved draft."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "character": {"type": "object"},
            },
            "additionalProperties": False,
        },
    },
    "character_export": {
        "description": "Render the compiled character into a distribution directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "output": {"type": "string"},
                "force": {"type": "boolean", "default": False},
            },
            "required": ["name", "output"],
            "additionalProperties": False,
        },
    },
    "character_delete": {
        "description": "Delete a character document and its compiled recipe.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    "objects_list": {
        "description": "List every versioned and legacy object in the library (read-only).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    "objects_show": {
        "description": (
            "Return one object's declared interface, sockets, instances and versions "
            "without building or writing anything."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "version": {"type": "string"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    "catalog_list": {
        "description": "Return the committed object catalog (read-only, no rebuild).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}


# ---------------------------------------------------------------------------
# tool implementations
# ---------------------------------------------------------------------------
def _schema(arguments: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    bases = store.bases()
    base = arguments.get("base")
    if base:
        bases = [entry for entry in bases if entry["name"] == base]
    return catalog_document(bases=bases)


def _bases(arguments: dict[str, Any]) -> dict[str, Any]:
    return {"bases": _store().bases()}


def _list(arguments: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    return {
        "characters": [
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
    }


def _get(arguments: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    document = store.load(str(arguments["name"]))
    outcome = store.compile(document)
    return {
        "character": document.to_document(),
        "effective": {
            "sliders": outcome.applied,
            "options": outcome.options,
            "palette": outcome.palette,
        },
        "recipe_sha256": outcome.recipe_sha256,
        "warnings": [item.to_json() for item in outcome.warnings],
    }


def _create(arguments: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    name = str(arguments["name"])
    if store.source_path(name).is_file() and not arguments.get("force"):
        raise BeastforgeError(
            "output-exists",
            f"Character {name!r} already exists.",
            location={"path": str(store.source_path(name))},
            remedy="Call character_update, or pass force=true to replace it.",
        )
    document = CharacterDocument(
        name=name,
        base=str(arguments["base"]),
        description=str(arguments.get("description") or ""),
        version=str(arguments.get("version") or "1.0.0"),
        seed=arguments.get("seed"),
        sliders={key: float(value) for key, value in (arguments.get("sliders") or {}).items()},
        options={key: str(value) for key, value in (arguments.get("options") or {}).items()},
        palette={key: str(value) for key, value in (arguments.get("palette") or {}).items()},
    )
    saved = store.save(document)
    payload = saved.to_json()
    payload["document"] = saved.document.to_document()
    return payload


def _update(arguments: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    name = str(arguments["name"])
    document = store.load(name)
    payload = document.to_document()
    if arguments.get("description") is not None:
        payload["description"] = str(arguments["description"])
    if arguments.get("version") is not None:
        payload["version"] = str(arguments["version"])
    if arguments.get("seed") is not None:
        payload["seed"] = int(arguments["seed"])
    payload["sliders"] = {
        **document.sliders,
        **{key: float(value) for key, value in (arguments.get("sliders") or {}).items()},
    }
    for key in list(payload["sliders"]):
        slider = CATALOG.slider(key)
        if slider is not None and abs(payload["sliders"][key] - slider.default) < 1e-12:
            payload["sliders"].pop(key)
    payload["options"] = {**document.options, **(arguments.get("options") or {})}
    payload["palette"] = {**document.palette, **(arguments.get("palette") or {})}
    patched = CharacterDocument.model_validate(payload)
    saved = store.save(patched)
    result = saved.to_json()
    result["document"] = saved.document.to_document()
    return result


def _preview_document(arguments: dict[str, Any]) -> CharacterDocument:
    if arguments.get("character"):
        candidate = dict(arguments["character"])
        candidate.setdefault("schema_version", "1")
        candidate.setdefault("version", "1.0.0")
        candidate.setdefault("sliders", {})
        candidate.setdefault("options", {})
        candidate.setdefault("palette", {})
        return CharacterDocument.model_validate(candidate)
    if arguments.get("name"):
        return _store().load(str(arguments["name"]))
    raise BeastforgeError(
        "usage-error",
        "character_preview needs `name` or `character`.",
        location={"path": "arguments"},
        remedy="Pass a saved name, or a full character document.",
        exit_code=2,
    )


def _preview(arguments: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    settings = _settings()
    document = _preview_document(arguments)
    cache = PreviewCache(resolve_cache_dir(settings), store, settings)
    artifacts = cache.ensure(document)
    payload = artifacts.to_json()
    payload["glb_path"] = str(artifacts.glb_path)
    payload["manifest_path"] = str(artifacts.manifest_path)
    payload["recipe_path"] = str(artifacts.recipe_path)
    payload["recipe_sha256"] = artifacts.recipe_sha256
    return payload


def _export(arguments: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    settings = _settings()
    name = str(arguments["name"])
    document = store.load(name)
    store.write_recipe(document)
    outcome = render(
        str(store.recipe_path(name)),
        settings=settings,
        out_dir=str(arguments["output"]),
        force=bool(arguments.get("force")),
        cwd=store.library_root.parent,
    )
    return {
        "character": name,
        "glb": outcome.report.outputs.glb.path,
        "manifest": outcome.report.outputs.manifest.path,
        "glb_sha256": outcome.report.outputs.glb.sha256,
        "recipe_sha256": outcome.report.provenance.recipe_sha256,
    }


def _delete(arguments: dict[str, Any]) -> dict[str, Any]:
    removed = _store().delete(str(arguments["name"]))
    return {"deleted": [str(path) for path in removed]}


def _objects_list(arguments: dict[str, Any]) -> dict[str, Any]:
    registry = ObjectRegistry.from_library_root(_library_root())
    return {
        "objects": [document.to_json() for document in registry.all_objects()],
        "warnings": [warning.to_json() for warning in registry.warnings],
    }


def _objects_show(arguments: dict[str, Any]) -> dict[str, Any]:
    registry = ObjectRegistry.from_library_root(_library_root())
    name = str(arguments["name"])
    version = arguments.get("version")
    if version is None:
        versions = registry.versions(name)
        if not versions:
            raise BeastforgeError(
                "object-not-found",
                f"No object named {name!r} exists in the library.",
                location={"path": f"objects/{name}"},
                remedy="Run objects_list to see available objects.",
                exit_code=4,
            )
        version = versions[-1]
    document = registry.get(name, str(version))
    if document is None:
        raise BeastforgeError(
            "object-version-not-found",
            f"Object {name!r} has no version {version!r}.",
            location={"path": f"objects/{name}/{version}.yaml"},
            expected=registry.versions(name),
            actual=version,
            remedy="Pin an available version.",
            exit_code=4,
        )
    interface = document.recipe.object
    return {
        "name": document.name,
        "version": document.version,
        "declared": document.declared,
        "path": document.path,
        "interface": interface.model_dump(mode="json") if interface is not None else None,
        "sockets": [
            {"name": socket.name, "target": socket.bone, "offset": list(socket.offset)}
            for socket in document.recipe.sockets
        ],
        "instances": [
            {
                "name": instance.name,
                "object": instance.object,
                "mode": instance.attach.mode,
                "motion": [motion.name for motion in instance.motion],
            }
            for instance in document.recipe.instances
        ],
        "versions": registry.versions(document.name),
    }


def _catalog_list(arguments: dict[str, Any]) -> dict[str, Any]:
    path = _library_root() / "catalog.json"
    if not path.is_file():
        return {"schemaVersion": "1.0", "objects": [], "warnings": []}
    return load_catalog(path)


HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "character_schema": _schema,
    "character_bases": _bases,
    "character_list": _list,
    "character_get": _get,
    "character_create": _create,
    "character_update": _update,
    "character_preview": _preview,
    "character_export": _export,
    "character_delete": _delete,
    "objects_list": _objects_list,
    "objects_show": _objects_show,
    "catalog_list": _catalog_list,
}


# ---------------------------------------------------------------------------
# JSON-RPC plumbing
# ---------------------------------------------------------------------------
def _write(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, separators=(",", ":"), ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _result(request_id: Any, result: dict[str, Any]) -> None:
    _write({"jsonrpc": "2.0", "id": request_id, "result": result})


def _error(request_id: Any, code: int, message: str, data: Any = None) -> None:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    _write({"jsonrpc": "2.0", "id": request_id, "error": error})


def _tool_error(
    request_id: Any, message: str, findings: list[dict[str, Any]] | None = None
) -> None:
    text = message
    if findings:
        text += "\n\n" + json.dumps({"findings": findings}, indent=2)
    _result(
        request_id,
        {
            "content": [{"type": "text", "text": text}],
            "isError": True,
        },
    )


def handle(message: dict[str, Any]) -> None:
    """Dispatch one JSON-RPC message."""
    if not isinstance(message, dict):
        _error(None, -32600, "Invalid Request")
        return
    method = message.get("method")
    request_id = message.get("id")
    is_notification = "id" not in message
    try:
        if method == "initialize":
            if is_notification:
                return
            _result(
                request_id,
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "version": __version__},
                    "instructions": (
                        "Use character_schema first, then character_create or "
                        "character_preview. Units are metres; colours are #rrggbb."
                    ),
                },
            )
            return
        if method == "notifications/initialized":
            return
        if method == "ping":
            if not is_notification:
                _result(request_id, {})
            return
        if method == "tools/list":
            if is_notification:
                return
            _result(
                request_id,
                {
                    "tools": [
                        {"name": name, **spec} for name, spec in sorted(TOOLS.items())
                    ]
                },
            )
            return
        if method == "tools/call":
            if is_notification:
                return
            params = message.get("params") or {}
            name = params.get("name")
            arguments = params.get("arguments") or {}
            handler = HANDLERS.get(str(name))
            if handler is None:
                _error(request_id, -32602, f"Unknown tool {name!r}")
                return
            try:
                payload = handler(dict(arguments))
            except BeastforgeError as exc:
                findings_list: list[Any] = list(getattr(exc, "findings", None) or [])
                findings = [item.to_json() for item in findings_list]
                _tool_error(request_id, f"{exc.code}: {exc.message}\n{exc.remedy}", findings)
                return
            except Exception as exc:  # noqa: BLE001 - tool errors must stay in-band
                _tool_error(request_id, f"internal-error: {exc}")
                return
            _result(
                request_id,
                {
                    "content": [
                        {"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}
                    ],
                    "isError": False,
                },
            )
            return
        if is_notification:
            return
        _error(request_id, -32601, f"Method not found: {method}")
    except (BrokenPipeError, ConnectionResetError):  # pragma: no cover - client hung up
        raise
    except Exception as exc:  # noqa: BLE001 - a protocol error beats a crash
        if not is_notification:
            _error(request_id, -32603, f"Internal error: {exc}")


def serve() -> None:
    """Read newline-delimited JSON-RPC from stdin until EOF."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            _error(None, -32700, "Parse error")
            continue
        if isinstance(message, list):
            for item in message:
                handle(item)
        else:
            handle(message)


def main(argv: list[str] | None = None) -> None:
    """Entry point: handle ``--help``/``--version``, then serve stdio."""
    global _library_flag
    args = list(sys.argv[1:] if argv is None else argv)
    if any(arg in {"-h", "--help"} for arg in args):
        print(
            "beastforge-mcp — MCP stdio server for the beastforge character studio.\n\n"
            "Usage:\n"
            "  beastforge-mcp [--library DIR]\n"
            "  beastforge-mcp --version\n\n"
            "Tools: character_schema, character_bases, character_list, character_get,\n"
            "       character_create, character_update, character_preview,\n"
            "       character_export, character_delete\n"
        )
        return
    if any(arg in {"-V", "--version"} for arg in args) or args[:1] == ["version"]:
        print(f"beastforge-mcp {__version__}")
        return
    if "--library" in args:
        index = args.index("--library")
        try:
            _library_flag = args[index + 1]
        except IndexError:
            sys.stderr.write("error: --library needs a value\n")
            raise SystemExit(2) from None
    serve()


if __name__ == "__main__":  # pragma: no cover
    main()


__all__ = ["HANDLERS", "PROTOCOL_VERSION", "TOOLS", "handle", "main", "serve"]
