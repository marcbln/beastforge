"""Composed objects are byte-identical across rebuilds (SC-006)."""

from __future__ import annotations

import hashlib

import pytest

from beastforge.render import render


def test_two_renders_are_identical(settings, tmp_path) -> None:
    first = render("cart", settings=settings, out_dir=str(tmp_path / "a"), force=True)
    second = render("cart", settings=settings, out_dir=str(tmp_path / "b"), force=True)
    assert first.glb == second.glb
    assert first.manifest_text == second.manifest_text


@pytest.mark.slow
def test_ten_renders_have_one_fingerprint(settings, tmp_path) -> None:
    digests = set()
    for index in range(10):
        outcome = render("cart", settings=settings, out_dir=str(tmp_path / str(index)), force=True)
        assert outcome.glb is not None
        digests.add(hashlib.sha256(outcome.glb).hexdigest())
    assert len(digests) == 1
