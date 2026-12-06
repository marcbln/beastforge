"""MCP stdio protocol: initialize, discovery, tool calls, and in-band errors."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from tests.conftest import ROOT, TEXFORGE_LIBRARY


def _workspace(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    library = tmp_path / "library"
    shutil.copytree(ROOT / "library", library)
    env = {
        **os.environ,
        "BEASTFORGE_LIBRARY": str(library),
        "BEASTFORGE_TEXFORGE_LIBRARY": str(TEXFORGE_LIBRARY),
        "BEASTFORGE_CACHE_DIR": str(tmp_path / "cache"),
        "NO_COLOR": "1",
    }
    return library, env


def _run(requests: list[dict], env: dict[str, str], cwd: Path) -> list[dict]:
    payload = "".join(json.dumps(item) + "\n" for item in requests)
    result = subprocess.run(
        [sys.executable, "-m", "beastforge.mcp.server"],
        input=payload,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def _call(request_id: int, name: str, arguments: dict) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }


def test_handshake_and_tool_discovery(tmp_path: Path) -> None:
    _library, env = _workspace(tmp_path)
    messages = _run(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        ],
        env,
        tmp_path,
    )
    by_id = {message.get("id"): message for message in messages}
    assert by_id[1]["result"]["serverInfo"]["name"] == "beastforge-character"
    assert by_id[2]["result"] == {}
    names = {tool["name"] for tool in by_id[3]["result"]["tools"]}
    assert names == {
        "character_schema",
        "character_bases",
        "character_list",
        "character_get",
        "character_create",
        "character_update",
        "character_preview",
        "character_export",
        "character_delete",
        "objects_list",
        "objects_show",
        "catalog_list",
    }
    # The initialized notification must not produce a response.
    assert 2 not in {message.get("id") for message in messages if "error" in message}


def test_tool_round_trip(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    messages = _run(
        [
            _call(1, "character_schema", {"base": "mountain-grappler"}),
            _call(
                2,
                "character_create",
                {
                    "name": "mcp-test",
                    "base": "mountain-grappler",
                    "sliders": {"height": 1.04},
                    "palette": {"skin": "#123456"},
                },
            ),
            _call(3, "character_get", {"name": "mcp-test"}),
            _call(4, "character_list", {}),
            _call(5, "character_update", {"name": "mcp-test", "sliders": {"build": 1.1}}),
            _call(6, "character_delete", {"name": "mcp-test"}),
        ],
        env,
        tmp_path,
    )
    by_id = {message["id"]: message for message in messages}

    schema = json.loads(by_id[1]["result"]["content"][0]["text"])
    assert [base["name"] for base in schema["bases"]] == ["mountain-grappler"]

    created = json.loads(by_id[2]["result"]["content"][0]["text"])
    assert created["name"] == "mcp-test"
    assert created["recipe"].endswith("library/characters/mcp-test.yaml")
    assert created["source"].endswith("characters/mcp-test.character.yaml")

    detail = json.loads(by_id[3]["result"]["content"][0]["text"])
    assert detail["effective"]["palette"]["skin"] == "#123456"

    listing = json.loads(by_id[4]["result"]["content"][0]["text"])
    assert [entry["name"] for entry in listing["characters"]] == ["mcp-test"]

    updated = json.loads(by_id[5]["result"]["content"][0]["text"])
    assert updated["overridden"]["build"] == 1.1

    deleted = json.loads(by_id[6]["result"]["content"][0]["text"])
    assert len(deleted["deleted"]) == 2
    assert not (library / "characters" / "mcp-test.yaml").exists()


def test_tool_errors_are_in_band(tmp_path: Path) -> None:
    _library, env = _workspace(tmp_path)
    messages = _run(
        [
            _call(1, "character_get", {"name": "missing"}),
            _call(2, "character_create", {"name": "bad", "base": "nope"}),
            _call(3, "character_preview", {}),
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "no-such-tool", "arguments": {}},
            },
        ],
        env,
        tmp_path,
    )
    by_id = {message["id"]: message for message in messages}
    assert by_id[1]["result"]["isError"] is True
    assert "character-not-found" in by_id[1]["result"]["content"][0]["text"]
    assert by_id[2]["result"]["isError"] is True
    assert "recipe-not-found" in by_id[2]["result"]["content"][0]["text"]
    assert by_id[3]["result"]["isError"] is True
    assert by_id[4]["error"]["code"] == -32602
