"""Draws a square collage of album covers."""

import asyncio
import io
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional, Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps

from bot.errors import ServiceError
from bot.services.covers import Covers
from bot.utils.text import count

log = logging.getLogger("ry.collage")

TILE = {3: 400, 5: 260, 7: 200}  # pixels per cover, for each size
BACKGROUND = (16, 18, 24)
EMPTY = (30, 34, 44)

# Fonts with wide language support, on macOS, Linux and Windows.
_FONTS = (
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/arialuni.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
)


@dataclass(frozen=True)
class Tile:
    album: str
    artist: str
    plays: int
    cover_url: Optional[str]


@lru_cache(maxsize=16)
def _font(size: int) -> ImageFont.FreeTypeFont:
    for path in _FONTS:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default(size)  # built into Pillow


def _fit(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, width: int) -> str:
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _square(picture: Optional[bytes], tile: Tile, size: int) -> tuple[Image.Image, bool]:
    """The tile, and whether it shows a real cover."""
    if picture:
        try:
            with Image.open(io.BytesIO(picture)) as image:
                return ImageOps.fit(image.convert("RGB"), (size, size), Image.Resampling.LANCZOS), True
        except (OSError, ValueError, Image.DecompressionBombError):
            log.info("Couldn't read the cover of %s", tile.album)
    # No usable cover: a plain tile with the name, so the grid stays even.
    blank = Image.new("RGB", (size, size), EMPTY)
    draw = ImageDraw.Draw(blank)
    for line, (text, shade) in enumerate(((tile.album, 235), (tile.artist, 165))):
        font = _font(max(12, size // (13 + 2 * line)))
        draw.text(
            (size // 2, size // 2 + (line * 2 - 1) * size // 14), _fit(draw, text, font, size - 24),
            font=font, fill=(shade,) * 3, anchor="mm",
        )
    return blank, False


def _caption(square: Image.Image, tile: Tile) -> None:
    """The name along the bottom, on a fade so it's readable over any cover."""
    size = square.width
    height = size // 3
    shade = Image.linear_gradient("L").resize((size, height)).point(lambda value: value * 215 // 255)
    square.paste(Image.new("RGB", (size, height), (0, 0, 0)), (0, size - height), shade)
    draw = ImageDraw.Draw(square)
    big, small, edge = _font(max(12, size // 17)), _font(max(11, size // 20)), size // 24
    draw.text(
        (edge, size - edge - size // 14), _fit(draw, tile.album, big, size - 2 * edge),
        font=big, fill=(255, 255, 255), anchor="ls",
    )
    line = f"{tile.artist} · {count(tile.plays, 'play')}"
    draw.text((edge, size - edge), _fit(draw, line, small, size - 2 * edge), font=small, fill=(205, 208, 215), anchor="ls")


def draw_collage(tiles: Sequence[Tile], pictures: Sequence[Optional[bytes]], grid: int, captions: bool) -> bytes:
    size = TILE[grid]
    gap = max(4, size // 50)
    rows = max(1, -(-len(tiles) // grid))  # leave out rows that would be empty
    width = grid * size + (grid + 1) * gap
    canvas = Image.new("RGB", (width, rows * size + (rows + 1) * gap), BACKGROUND)
    for index in range(rows * grid):
        x = gap + index % grid * (size + gap)
        y = gap + index // grid * (size + gap)
        if index < len(tiles):
            square, has_cover = _square(pictures[index], tiles[index], size)
            if captions and has_cover:  # a plain tile already shows its name
                _caption(square, tiles[index])
        else:
            square = Image.new("RGB", (size, size), (22, 25, 33))
        canvas.paste(square, (x, y))
    output = io.BytesIO()
    canvas.save(output, "JPEG", quality=90)
    return output.getvalue()


async def make_collage(covers: Covers, tiles: Sequence[Tile], grid: int, captions: bool) -> bytes:
    slots = asyncio.Semaphore(6)

    async def fetch(tile: Tile) -> Optional[bytes]:
        if not tile.cover_url:
            return None
        async with slots:
            try:
                return await covers.download(tile.cover_url)
            except ServiceError:
                return None  # drawn as a plain tile

    pictures = await asyncio.gather(*(fetch(tile) for tile in tiles))
    # Drawing is slow work, so it runs outside the bot's main loop.
    return await asyncio.to_thread(draw_collage, tiles, pictures, grid, captions)
