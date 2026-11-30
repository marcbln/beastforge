"""Compose rendered front frames into a labelled roster contact sheet.

The sheet is a human-facing artifact, not a compared reference: it answers "what
does this cast look like side by side" in one image. Rendering stays in
``raster.py``; this module only tiles finished PNG bytes.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

TILE = 384
LABEL_HEIGHT = 44
HEADER_HEIGHT = 64
COLUMNS = 4
PADDING = 16
BACKGROUND = (14, 18, 26, 255)
PANEL = (22, 27, 37, 255)
TEXT = (226, 214, 198, 255)
MUTED = (138, 128, 116, 255)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # pragma: no cover - Pillow without sized default fonts
        return ImageFont.load_default()


def frame_count_to_grid(count: int) -> tuple[int, int]:
    """Return ``(columns, rows)`` for a sheet holding ``count`` frames."""
    columns = min(max(count, 1), COLUMNS)
    rows = max(1, (count + columns - 1) // columns)
    return columns, rows


def compose_sheet(
    frames: list[tuple[str, bytes]],
    destination: Path,
    *,
    title: str = "beastforge roster",
    caption: str = "",
) -> Path:
    """Write a labelled contact sheet of ``(name, png bytes)`` frames."""
    columns, rows = frame_count_to_grid(len(frames))
    width = PADDING + columns * (TILE + PADDING)
    height = HEADER_HEIGHT + PADDING + rows * (TILE + LABEL_HEIGHT + PADDING)
    sheet = Image.new("RGBA", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    title_font = _font(26)
    label_font = _font(20)
    caption_font = _font(16)
    draw.text((PADDING + 4, 16), title, font=title_font, fill=TEXT)
    if caption:
        draw.text((PADDING + 4, 44), caption, font=caption_font, fill=MUTED)

    for index, (name, payload) in enumerate(frames):
        column = index % columns
        row = index // columns
        x = PADDING + column * (TILE + PADDING)
        y = HEADER_HEIGHT + PADDING + row * (TILE + LABEL_HEIGHT + PADDING)
        draw.rectangle(
            [x - 1, y - 1, x + TILE, y + TILE + LABEL_HEIGHT],
            fill=PANEL,
        )
        with Image.open(BytesIO(payload)) as image:
            tile = image.convert("RGBA").resize((TILE, TILE), Image.Resampling.NEAREST)
        sheet.alpha_composite(tile, (x, y))
        label_width = draw.textlength(name, font=label_font)
        draw.text(
            (x + (TILE - label_width) / 2, y + TILE + 12),
            name,
            font=label_font,
            fill=TEXT,
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, format="PNG", optimize=False)
    return destination


__all__ = ["compose_sheet", "frame_count_to_grid"]
