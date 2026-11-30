"""Contact-sheet grid arithmetic."""

from __future__ import annotations

from beastforge.showroom.sheet import frame_count_to_grid


def test_grid_is_capped_at_four_columns() -> None:
    assert frame_count_to_grid(0) == (1, 1)
    assert frame_count_to_grid(1) == (1, 1)
    assert frame_count_to_grid(3) == (3, 1)
    assert frame_count_to_grid(4) == (4, 1)
    assert frame_count_to_grid(5) == (4, 2)
    assert frame_count_to_grid(10) == (4, 3)
