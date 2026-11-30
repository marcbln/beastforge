"""Showroom accept/compare and its JSON surface."""

from __future__ import annotations

import json

import jsonschema

from beastforge.showroom.runner import run_showroom
from tests.conftest import ROOT


def _schema() -> dict:
    return json.loads(
        (
            ROOT
            / "specs/001-procedural-creature-generator/contracts/schema/showroom.result.schema.json"
        ).read_text()
    )


def test_accept_then_compare_passes(settings, monkeypatch, tmp_path) -> None:
    import beastforge.showroom.runner as runner

    base = tmp_path / "reference"
    monkeypatch.setattr(runner, "reference_base", lambda settings, cwd=None: base)
    accepted = run_showroom(["chitter-mite"], settings=settings, accept=True)
    assert accepted.ok is True
    assert accepted.report.mode == "accept"
    assert (base / "chitter-mite" / "frames").is_dir()
    assert (base / "chitter-mite" / "structural.json").is_file()

    compared = run_showroom(["chitter-mite"], settings=settings, accept=False)
    assert compared.ok is True
    assert compared.report.creatures[0].comparison.status == "pass"
    assert compared.report.creatures[0].comparison.differing_frames == []
    from beastforge.model.manifest import showroom_json

    jsonschema.validate(showroom_json(compared.report), _schema())


def test_missing_baseline_reports_no_baseline(settings, monkeypatch, tmp_path) -> None:
    import beastforge.showroom.runner as runner

    monkeypatch.setattr(runner, "reference_base", lambda settings, cwd=None: tmp_path / "empty")
    outcome = run_showroom(["chitter-mite"], settings=settings, accept=False)
    assert outcome.ok is False
    assert outcome.report.creatures[0].comparison.status == "no-baseline"


def test_sheet_is_composed_from_front_frames(settings, monkeypatch, tmp_path) -> None:
    from PIL import Image

    import beastforge.showroom.runner as runner

    monkeypatch.setattr(runner, "reference_base", lambda settings, cwd=None: tmp_path / "ref")
    sheet = tmp_path / "sheet.png"
    run_showroom(["chitter-mite"], settings=settings, accept=False, sheet=sheet)
    assert sheet.is_file()
    with Image.open(sheet) as image:
        # one 384px tile, plus padding, label, and header
        assert image.size == (16 + 384 + 16, 64 + 16 + 384 + 44 + 16)
        assert image.mode == "RGBA"
