"""The studio's HTTP surface: routing, payloads, guards, and a real preview."""

from __future__ import annotations

import json
import shutil
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from beastforge.character.model import CharacterDocument
from beastforge.character.store import CharacterStore
from beastforge.character.studio import create_studio_server
from beastforge.config import Settings
from tests.conftest import ROOT, TEXFORGE_LIBRARY

KEY = "a" * 32


class _FakeArtifacts:
    def __init__(self, name: str, directory: Path) -> None:
        self.name = name
        self.key = KEY
        self.directory = directory
        self.recipe_sha256 = "b" * 64

    def to_json(self) -> dict:
        return {
            "name": self.name,
            "key": self.key,
            "recipe_sha256": self.recipe_sha256,
            "stats": {"vertices": 1, "triangles": 2, "bones": 3, "clips": 4},
            "warnings": [],
            "urls": {
                "glb": f"/api/preview/{self.key}/model.glb",
                "manifest": f"/api/preview/{self.key}/manifest.json",
                "recipe": f"/api/preview/{self.key}/recipe.yaml",
            },
        }


class _FakeCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def directory(self, key: str) -> Path:
        return self.root / key

    def ensure(self, character: CharacterDocument) -> _FakeArtifacts:
        directory = self.directory(KEY)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{character.name}.glb").write_bytes(b"glTF-stub")
        (directory / f"{character.name}.manifest.json").write_text("{}", encoding="utf-8")
        (directory / "recipe.yaml").write_text("meta: {}\n", encoding="utf-8")
        return _FakeArtifacts(character.name, directory)


def _workspace(tmp_path: Path) -> tuple[CharacterStore, Settings]:
    library = tmp_path / "library"
    shutil.copytree(ROOT / "library", library)
    settings = Settings(
        library=str(library),
        texforge_library=str(TEXFORGE_LIBRARY),
        cache_dir=str(tmp_path / "cache"),
    )
    return CharacterStore(library), settings


def _request(
    server,
    method: str,
    path: str,
    payload: object | None = None,
    *,
    raw: bytes | None = None,
    headers: dict[str, str] | None = None,
):
    url = server.url.rstrip("/") + path
    data = raw
    request_headers: dict[str, str] = dict(headers or {})
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    if raw is not None:
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


@pytest.fixture()
def studio(tmp_path: Path):
    store, settings = _workspace(tmp_path)
    server = create_studio_server(
        store,
        settings,
        port=0,
        cache_root=tmp_path / "cache",
        cache=_FakeCache(tmp_path / "cache" / KEY),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, store
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _document(name: str = "studio-test") -> dict:
    return {
        "name": name,
        "base": "bare-knuckle-pilgrim",
        "description": "studio test",
        "sliders": {"height": 1.06},
        "options": {"hair_style": "long"},
        "palette": {"skin": "#123456"},
    }


def test_health_schema_and_static_assets(studio) -> None:
    server, _store = studio
    status, body, headers = _request(server, "GET", "/healthz")
    assert status == 200 and json.loads(body) == {"status": "ok"}
    assert "Content-Security-Policy" in headers

    status, body, _ = _request(server, "GET", "/api/schema?base=mountain-grappler")
    schema = json.loads(body)
    assert status == 200
    assert [base["name"] for base in schema["bases"]] == ["mountain-grappler"]

    status, body, headers = _request(server, "GET", "/")
    assert status == 200
    assert b"character studio" in body
    assert headers["Content-Type"].startswith("text/html")

    for asset in ("/assets/styles.css", "/assets/app.js", "/assets/three/three.module.js"):
        status, body, _ = _request(server, "GET", asset)
        assert status == 200 and body


def test_preview_and_asset_routes(studio) -> None:
    server, _store = studio
    status, body, _ = _request(server, "POST", "/api/preview", {"character": _document()})
    assert status == 200, body
    preview = json.loads(body)["preview"]
    assert preview["name"] == "studio-test"

    status, body, headers = _request(server, "GET", preview["urls"]["glb"])
    assert status == 200 and body == b"glTF-stub"
    assert headers["Content-Type"] == "model/gltf-binary"

    status, body, _ = _request(server, "GET", preview["urls"]["manifest"])
    assert status == 200 and json.loads(body) == {}

    status, _body, _ = _request(server, "GET", f"/api/preview/{KEY}/nope.bin")
    assert status == 404


def test_character_crud(studio, tmp_path: Path) -> None:
    server, store = studio
    status, body, _ = _request(server, "POST", "/api/characters", {"character": _document()})
    assert status == 200, body
    saved = json.loads(body)["character"]
    assert saved["recipe_sha256"]
    assert (tmp_path / "characters" / "studio-test.character.yaml").is_file()

    status, body, _ = _request(server, "GET", "/api/characters/studio-test")
    detail = json.loads(body)
    assert status == 200
    assert detail["character"]["sliders"]["height"] == pytest.approx(1.06)
    assert detail["effective"]["options"]["hair_style"] == "long"

    status, body, _ = _request(server, "GET", "/api/characters")
    assert [entry["name"] for entry in json.loads(body)["characters"]] == ["studio-test"]

    patched = _document()
    patched["sliders"] = {"build": 1.1}
    status, body, _ = _request(server, "PUT", "/api/characters/studio-test", {"character": patched})
    assert status == 200
    assert json.loads(body)["character"]["overridden"]["build"] == pytest.approx(1.1)

    wrong = _document("other-name")
    status, _body, _ = _request(server, "PUT", "/api/characters/studio-test", {"character": wrong})
    assert status == 400

    status, body, _ = _request(server, "DELETE", "/api/characters/studio-test")
    assert status == 200 and len(json.loads(body)["deleted"]) == 2
    assert store.names() == []


def test_guards(studio) -> None:
    server, _store = studio
    status, body, _ = _request(server, "POST", "/api/characters", raw=b"not json")
    assert status == 400
    assert json.loads(body)["error"]["code"] == "usage-error"

    status, _body, _ = _request(server, "PATCH", "/api/characters/x")
    assert status == 405

    status, body, _ = _request(server, "GET", "/api/does-not-exist")
    assert status == 404
    assert json.loads(body)["error"]["code"] == "not-found"

    status, _body, _ = _request(server, "POST", "/api/characters", {"character": {"name": "x"}})
    assert status == 400


def test_cross_site_mutation_is_forbidden(studio) -> None:
    server, store = studio
    cross = _document("cross-site")
    status, body, _ = _request(
        server,
        "POST",
        "/api/characters",
        {"character": cross},
        headers={"Origin": "https://evil.example"},
    )
    assert status == 403
    assert json.loads(body)["error"]["code"] == "forbidden-origin"
    assert store.names() == []

    origin = server.url.rstrip("/")
    status, _body, _ = _request(
        server,
        "POST",
        "/api/characters",
        {"character": cross},
        headers={"Origin": origin},
    )
    assert status == 200
    assert store.names() == ["cross-site"]


@pytest.mark.slow
def test_real_preview_renders_a_glb(tmp_path: Path) -> None:
    store, settings = _workspace(tmp_path)
    server = create_studio_server(store, settings, port=0, cache_root=tmp_path / "real-cache")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body, _ = _request(server, "POST", "/api/preview", {"character": _document()})
        assert status == 200, body
        preview = json.loads(body)["preview"]
        assert preview["stats"]["triangles"] > 0
        status, glb, _ = _request(server, "GET", preview["urls"]["glb"])
        assert status == 200 and glb[:4] == b"glTF"
        status, manifest, _ = _request(server, "GET", preview["urls"]["manifest"])
        assert status == 200 and json.loads(manifest)["schemaVersion"].startswith("1.")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
