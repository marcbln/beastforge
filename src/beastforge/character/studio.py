"""Loopback-only character studio: editor frontend plus a JSON API.

The studio is the one place that turns a *document* into a rendered preview on
demand. It is a separate server from the read-only library viewer because it
mutates the character library and regenerates geometry; keeping the viewer's
"never re-derive" promise intact matters.

Routes
------
``GET  /``                                editor page
``GET  /assets/**``                       buildless frontend + vendored three.js
``GET  /api/schema``                      closed slider catalog
``GET  /api/bases``                       authored fighters usable as a base
``GET  /api/characters``                  saved characters
``GET  /api/characters/<name>``           one document + effective values
``POST /api/characters``                  create a character
``PUT  /api/characters/<name>``           replace a character
``DELETE /api/characters/<name>``         delete a character
``POST /api/compile``                     recipe text, no render
``POST /api/preview``                     compile + render, cached by digest
``GET  /api/preview/<key>/model.glb``     preview GLB
``GET  /api/preview/<key>/manifest.json`` preview manifest
``GET  /api/preview/<key>/recipe.yaml``   compiled recipe
``GET  /healthz``                         liveness

The server binds ``127.0.0.1`` only, caps request bodies at 1 MiB, and sends the
same restrictive CSP and error document shape as the CLI.
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote, urlsplit

from beastforge import __version__
from beastforge.character.catalog import catalog_document
from beastforge.character.model import CharacterDocument
from beastforge.character.preview import PreviewCache
from beastforge.character.store import CharacterStore, validate_name
from beastforge.config import Settings
from beastforge.model.errors import BeastforgeError, NotFoundError, UsageError
from beastforge.utils.canonical import canonical_json
from beastforge.viewer.assets import read_static
from beastforge.viewer.server import CONTENT_TYPES, CSP, HOST, SECURITY_HEADERS

MAX_BODY = 1024 * 1024
STATIC_PACKAGE = "beastforge.character"
STATIC_DIR = "static"


# ---------------------------------------------------------------------------
# packaged frontend
# ---------------------------------------------------------------------------
def _static_root():
    return resources.files(STATIC_PACKAGE).joinpath(STATIC_DIR)


def read_studio_asset(relative: str) -> bytes:
    """Read one file from the studio's packaged frontend."""
    node = _static_root()
    for segment in relative.split("/"):
        if segment in {"", ".", ".."}:
            raise FileNotFoundError(relative)
        node = node.joinpath(segment)
    if not node.is_file():
        raise FileNotFoundError(relative)
    return node.read_bytes()


# ---------------------------------------------------------------------------
# server
# ---------------------------------------------------------------------------
class StudioHTTPServer(ThreadingHTTPServer):
    """Threaded server carrying the character store and preview cache."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        *,
        store: CharacterStore,
        settings: Settings,
        cache: PreviewCache,
        verbose: bool = False,
    ) -> None:
        self.store = store
        self.settings = settings
        self.cache = cache
        self.verbose = verbose
        super().__init__(address, StudioRequestHandler)

    @property
    def url(self) -> str:
        host, port = self.server_address[:2]
        if isinstance(host, bytes):
            host = host.decode("ascii")
        return f"http://{host}:{port}/"


class StudioRequestHandler(BaseHTTPRequestHandler):
    """Route the studio surface; everything else is a documented error."""

    server_version = "beastforge-studio"
    protocol_version = "HTTP/1.1"

    @property
    def studio(self) -> StudioHTTPServer:
        return cast(StudioHTTPServer, self.server)

    # -- methods ---------------------------------------------------------
    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_HEAD(self) -> None:
        self._dispatch("HEAD")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def do_OPTIONS(self) -> None:
        self._method_not_allowed()

    def do_PATCH(self) -> None:
        self._method_not_allowed()

    # -- routing ---------------------------------------------------------
    def _dispatch(self, method: str) -> None:
        path = unquote(urlsplit(self.path).path)
        try:
            if method in {"POST", "PUT", "DELETE"} and not self._origin_allowed():
                self._json(
                    403,
                    {
                        "schema_version": "1",
                        "tool_version": __version__,
                        "status": "error",
                        "error": {
                            "code": "forbidden-origin",
                            "message": (
                                f"Origin {self.headers.get('Origin')!r} may not "
                                "mutate the studio."
                            ),
                            "remedy": "Use the studio page or a same-origin client.",
                        },
                    },
                )
                return
            if method in {"GET", "HEAD"}:
                self._get(path, head=method == "HEAD")
            elif method == "POST":
                self._post(path)
            elif method == "PUT":
                self._put(path)
            elif method == "DELETE":
                self._delete(path)
            else:  # pragma: no cover - guarded by do_* above
                self._method_not_allowed()
        except BeastforgeError as exc:
            self._error_from(exc)
        except (BrokenPipeError, ConnectionResetError):
            return
        except OSError as exc:
            self._json(
                500,
                {
                    "schema_version": "1",
                    "tool_version": __version__,
                    "status": "error",
                    "error": {
                        "code": "io-failure",
                        "message": f"Filesystem failure: {exc}",
                        "remedy": "Check permissions and retry.",
                    },
                },
            )
        except Exception as exc:  # noqa: BLE001 - report, never crash the server
            if self.studio.verbose:
                import traceback

                traceback.print_exc()
            self._json(
                500,
                {
                    "schema_version": "1",
                    "tool_version": __version__,
                    "status": "error",
                    "error": {
                        "code": "internal-error",
                        "message": f"Unexpected failure: {exc}",
                        "remedy": "Re-run the studio with -v to see the traceback.",
                    },
                },
            )

    # -- GET -------------------------------------------------------------
    def _get(self, path: str, *, head: bool) -> None:
        if path in ("/", "/index.html"):
            self._static("index.html", "text/html; charset=utf-8", head=head)
            return
        if path == "/healthz":
            self._raw(200, b'{"status":"ok"}', "application/json; charset=utf-8", head=head)
            return
        if path.startswith("/assets/"):
            self._asset(path[len("/assets/") :], head=head)
            return
        if path == "/api/schema":
            base = self._query().get("base")
            bases = self.studio.store.bases()
            if base:
                bases = [entry for entry in bases if entry["name"] == base]
                if not bases:
                    raise NotFoundError(
                        "recipe-not-found",
                        f"Base recipe {base!r} is not a fighter in the library.",
                        location={"path": "base"},
                        remedy="Call /api/bases for the usable base names.",
                    )
            self._json(200, catalog_document(bases=bases))
            return
        if path == "/api/bases":
            self._json(200, {"bases": self.studio.store.bases()})
            return
        if path == "/api/characters":
            self._json(200, {"characters": self._character_list()})
            return
        if path.startswith("/api/characters/"):
            name = validate_name(path[len("/api/characters/") :].rstrip("/"))
            self._json(200, self._character_detail(name))
            return
        if path.startswith("/api/preview/"):
            self._preview_asset(path[len("/api/preview/") :], head=head)
            return
        self._not_found(path)

    def _asset(self, relative: str, *, head: bool) -> None:
        if not relative or any(part in {"", ".", ".."} for part in relative.split("/")):
            self._not_found(relative)
            return
        try:
            body = read_studio_asset(relative)
        except (FileNotFoundError, OSError):
            try:
                body = read_static("assets/" + relative)
            except (FileNotFoundError, OSError):
                self._not_found(relative)
                return
        content_type = CONTENT_TYPES.get(Path(relative).suffix, "application/octet-stream")
        self._raw(200, body, content_type, cache="no-cache", head=head)

    def _static(self, relative: str, content_type: str, *, head: bool) -> None:
        try:
            body = read_studio_asset(relative)
        except (FileNotFoundError, OSError):
            self._not_found(relative)
            return
        self._raw(200, body, content_type, cache="no-cache", head=head)

    # -- POST ------------------------------------------------------------
    def _post(self, path: str) -> None:
        if path == "/api/preview":
            character = self._character_from_body()
            artifacts = self.studio.cache.ensure(character)
            self._json(200, {"status": "ok", "preview": artifacts.to_json()})
            return
        if path == "/api/compile":
            character = self._character_from_body()
            outcome = self.studio.store.compile(character)
            self._json(
                200,
                {
                    "status": "ok",
                    "character": character.to_document(),
                    "recipe_sha256": outcome.recipe_sha256,
                    "overridden": outcome.overridden,
                    "warnings": [item.to_json() for item in outcome.warnings],
                    "recipe": outcome.document,
                },
            )
            return
        if path == "/api/characters":
            character = self._character_from_body()
            if self.studio.store.source_path(character.name).is_file():
                raise UsageError(
                    "usage-error",
                    f"Character {character.name!r} already exists.",
                    location={"path": character.name},
                    remedy="Use PUT /api/characters/<name> to replace it.",
                    exit_code=2,
                )
            self._json(200, {"status": "ok", "character": self._save(character)})
            return
        self._not_found(path)

    # -- PUT/DELETE ------------------------------------------------------
    def _put(self, path: str) -> None:
        if not path.startswith("/api/characters/"):
            self._not_found(path)
            return
        name = validate_name(path[len("/api/characters/") :].rstrip("/"))
        character = self._character_from_body()
        if character.name != name:
            raise UsageError(
                "usage-error",
                f"Body name {character.name!r} does not match the URL name {name!r}.",
                location={"path": name},
                remedy="Send the same name in the body and the URL.",
                exit_code=2,
            )
        self._json(200, {"status": "ok", "character": self._save(character)})

    def _delete(self, path: str) -> None:
        if not path.startswith("/api/characters/"):
            self._not_found(path)
            return
        name = validate_name(path[len("/api/characters/") :].rstrip("/"))
        removed = self.studio.store.delete(name)
        self._json(200, {"status": "ok", "deleted": [str(item) for item in removed]})

    # -- payloads --------------------------------------------------------
    def _save(self, character: CharacterDocument) -> dict[str, Any]:
        saved = self.studio.store.save(character)
        return {
            "name": saved.document.name,
            "base": saved.document.base,
            "version": saved.document.version,
            "description": saved.document.description,
            "document": saved.document.to_document(),
            "source": str(saved.source_path),
            "recipe": str(saved.recipe_path),
            "recipe_sha256": saved.outcome.recipe_sha256,
            "overridden": saved.outcome.overridden,
            "warnings": [item.to_json() for item in saved.outcome.warnings],
        }

    def _character_list(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for document in self.studio.store.documents():
            entries.append(
                {
                    "name": document.name,
                    "base": document.base,
                    "version": document.version,
                    "description": document.description,
                    "source": str(self.studio.store.source_path(document.name)),
                    "recipe": str(self.studio.store.recipe_path(document.name)),
                }
            )
        return entries

    def _character_detail(self, name: str) -> dict[str, Any]:
        document = self.studio.store.load(name)
        outcome = self.studio.store.compile(document)
        return {
            "status": "ok",
            "character": document.to_document(),
            "effective": {
                "sliders": outcome.applied,
                "options": outcome.options,
                "palette": outcome.palette,
            },
            "recipe_sha256": outcome.recipe_sha256,
            "warnings": [item.to_json() for item in outcome.warnings],
        }

    def _character_from_body(self) -> CharacterDocument:
        payload = self._read_json()
        candidate = payload.get("character") if isinstance(payload, dict) else None
        if not isinstance(candidate, dict):
            candidate = payload
        if not isinstance(candidate, dict):
            raise UsageError(
                "usage-error",
                "Request body must be a character document or {\"character\": {...}}.",
                location={"path": "body"},
                remedy="Send the JSON object described by `beastforge character schema`.",
                exit_code=2,
            )
        candidate.setdefault("schema_version", "1")
        candidate.setdefault("version", "1.0.0")
        candidate.setdefault("sliders", {})
        candidate.setdefault("options", {})
        candidate.setdefault("palette", {})
        try:
            return CharacterDocument.model_validate(candidate)
        except Exception as exc:  # noqa: BLE001 - mapped to a 422 with the reason
            raise UsageError(
                "usage-error",
                f"Character document is invalid: {exc}",
                location={"path": "body"},
                remedy="Check the required fields: name and base.",
                exit_code=2,
            ) from exc

    def _read_json(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise UsageError(
                "usage-error",
                "Content-Length is not an integer.",
                location={"path": "body"},
                remedy="Send a valid Content-Length header.",
                exit_code=2,
            ) from exc
        if length <= 0:
            raise UsageError(
                "usage-error",
                "Request body is empty.",
                location={"path": "body"},
                remedy="Send a JSON character document.",
                exit_code=2,
            )
        if length > MAX_BODY:
            raise UsageError(
                "usage-error",
                f"Request body exceeds {MAX_BODY} bytes.",
                location={"path": "body"},
                remedy="Send a smaller character document; it should be a few hundred bytes.",
                exit_code=2,
            )
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise UsageError(
                "usage-error",
                f"Request body is not valid JSON: {exc}",
                location={"path": "body"},
                remedy="Send UTF-8 JSON.",
                exit_code=2,
            ) from exc

    # -- preview assets --------------------------------------------------
    def _preview_asset(self, encoded: str, *, head: bool) -> None:
        segments = [segment for segment in encoded.split("/") if segment]
        if len(segments) != 2:
            self._not_found(encoded)
            return
        key, filename = segments
        if not key.isalnum() or len(key) != 32:
            self._not_found(encoded)
            return
        directory = self.studio.cache.directory(key)
        if filename == "recipe.yaml":
            path: Path | None = directory / "recipe.yaml"
            content_type = "text/yaml; charset=utf-8"
        elif filename == "manifest.json":
            path = next(directory.glob("*.manifest.json"), None)
            content_type = "application/json; charset=utf-8"
        elif filename == "model.glb":
            path = next(directory.glob("*.glb"), None)
            content_type = "model/gltf-binary"
        else:
            self._not_found(encoded)
            return
        if path is None or not path.is_file():
            raise NotFoundError(
                "character-not-found",
                f"Preview {key} is not cached.",
                location={"path": f"/api/preview/{key}/{filename}"},
                remedy="Request /api/preview again; the cache may have been cleared.",
            )
        self._raw(
            200,
            path.read_bytes(),
            content_type,
            cache="public, max-age=31536000, immutable",
            head=head,
        )

    # -- responses -------------------------------------------------------
    def _json(self, status: int, payload: Any) -> None:
        body = canonical_json(payload).encode("utf-8")
        self._raw(status, body, "application/json; charset=utf-8")

    def _raw(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        cache: str = "no-store",
        head: bool = False,
    ) -> None:
        self.send_response(status)
        for key, value in SECURITY_HEADERS.items():
            self.send_header(key, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _error_from(self, exc: BeastforgeError) -> None:
        status = {2: 400, 3: 422, 4: 404}.get(exc.exit_code, 500)
        error: dict[str, Any] = {
            "code": exc.code,
            "message": exc.message,
            "location": dict(exc.location),
            "expected": exc.expected,
            "actual": exc.actual,
            "remedy": exc.remedy,
        }
        if exc.suggestion is not None:
            error["suggestion"] = exc.suggestion
        payload: dict[str, Any] = {
            "schema_version": "1",
            "tool_version": __version__,
            "status": "error",
            "error": error,
        }
        findings = list(getattr(exc, "findings", None) or [])
        if findings:
            payload["findings"] = [item.to_json() for item in findings]
        self._json(status, payload)

    def _not_found(self, path: str) -> None:
        self._json(
            404,
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "error",
                "error": {
                    "code": "not-found",
                    "message": f"No studio route matches {path!r}.",
                    "location": {"path": path},
                    "remedy": "Open / or read the route list in docs/character-studio.md.",
                },
            },
        )

    def _method_not_allowed(self) -> None:
        self._json(
            405,
            {
                "schema_version": "1",
                "tool_version": __version__,
                "status": "error",
                "error": {
                    "code": "usage-error",
                    "message": f"Method {self.command} is not allowed here.",
                    "remedy": "Use GET, POST, PUT, or DELETE on a documented route.",
                },
            },
        )

    # -- helpers ---------------------------------------------------------
    def _origin_allowed(self) -> bool:
        """Reject a cross-site mutation while allowing curl and the studio page.

        A browser sends ``Origin`` on fetch POST/PUT/DELETE. Same-origin calls
        carry the studio's own ``Host``; anything else is a cross-site request
        and never reaches the character store.
        """
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self.headers.get("Host")
        if not host:
            return False
        return origin in {f"http://{host}", f"https://{host}"}

    def _query(self) -> dict[str, str]:
        query = urlsplit(self.path).query
        values: dict[str, str] = {}
        for pair in query.split("&"):
            if not pair:
                continue
            key, _, value = pair.partition("=")
            values[unquote(key)] = unquote(value)
        return values

    def log_message(self, format: str, *args: Any) -> None:
        if not self.studio.verbose:
            return
        sys.stderr.write(f"{self.command} {self.path} -> {args[1] if len(args) > 1 else ''}\n")
        sys.stderr.flush()


def create_studio_server(
    store: CharacterStore,
    settings: Settings,
    *,
    port: int = 0,
    cache_root: Path,
    verbose: bool = False,
    host: str = HOST,
    cache: PreviewCache | None = None,
) -> StudioHTTPServer:
    """Create (but do not start) the loopback studio server."""
    if host != HOST:
        raise ValueError("the studio only binds to 127.0.0.1")
    active_cache = cache or PreviewCache(cache_root, store, settings)
    return StudioHTTPServer(
        (host, port),
        store=store,
        settings=settings,
        cache=active_cache,
        verbose=verbose,
    )


__all__ = ["CSP", "MAX_BODY", "StudioHTTPServer", "create_studio_server", "read_studio_asset"]
