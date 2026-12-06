"""The ES motion evaluator agrees with the shared Python/JS vectors."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VECTORS = ROOT / "tests/fixtures/motion_vectors.json"
MOTION = ROOT / "src/beastforge/viewer/static/lib/motion.js"

SCRIPT = """
import fs from "node:fs";
import { angle } from "./src/beastforge/viewer/static/lib/motion.js";
const vectors = JSON.parse(fs.readFileSync("tests/fixtures/motion_vectors.json", "utf8")).vectors;
const values = vectors.map((vector) => angle(vector.channel, vector.t));
process.stdout.write(JSON.stringify(values));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="no JavaScript runtime available")
def test_es_matches_shared_vectors() -> None:
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    expected = [vector["expected"] for vector in json.loads(VECTORS.read_text())["vectors"]]
    assert len(values) == len(expected)
    for actual, wanted in zip(values, expected, strict=True):
        assert abs(actual - wanted) < 1e-9
