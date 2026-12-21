"""Picks an accent colour from album artwork."""

import asyncio
import colorsys
import io
from typing import Optional

from PIL import Image

import config
from bot.errors import ServiceError
from bot.services.http import DAY, HttpClient
from bot.utils.background import Background


def accent_from(picture: bytes) -> Optional[int]:
    """The colour that stands out most, or None for black and white covers."""
    with Image.open(io.BytesIO(picture)) as image:
        if image.width * image.height > 25_000_000:
            return None
        small = image.convert("RGB").resize((64, 64))
    reduced = small.quantize(16).convert("RGB")

    best, best_score = None, 0.0
    for amount, rgb in reduced.getcolors(64 * 64) or []:
        red, green, blue = (value / 255 for value in rgb)
        hue, light, saturation = colorsys.rgb_to_hls(red, green, blue)
        vividness = max(red, green, blue) - min(red, green, blue)
        if vividness < 0.12 or not 0.08 < light < 0.94:
            continue  # grey, nearly black or nearly white
        score = (amount / 4096) ** 0.5 * (0.15 + vividness) * (1.1 - abs(light - 0.5))
        if score > best_score:
            best, best_score = (hue, light, saturation), score
    if best is None:
        return None

    # Keep it readable as a thin line on both dark and light backgrounds.
    hue, light, saturation = best
    rgb = colorsys.hls_to_rgb(hue, min(max(light, 0.38), 0.68), min(max(saturation, 0.35), 0.9))
    red, green, blue = (round(value * 255) for value in rgb)
    return red << 16 | green << 8 | blue


class Colours:
    def __init__(self, http: HttpClient, background: Background, default: int) -> None:
        self._http = http
        self._background = background
        self.default = default

    async def of(self, cover: Optional[str]) -> int:
        """A cover's colour, or the default if it has none or takes too long."""
        if not cover or not config.COLOURS_FROM_COVERS:
            return self.default
        colour = await self._background.within(config.COLOUR_WAIT, self._look_up(cover))
        return colour or self.default

    async def _look_up(self, cover: str) -> int:
        key = f"colour:{cover}"
        saved = await self._http.saved(key)
        if saved is None:
            picture = await self._http.get_image("Artwork", cover)
            try:
                saved = await asyncio.to_thread(accent_from, picture) or 0
            except (OSError, ValueError):
                raise ServiceError("Artwork") from None  # not a picture we can read
            await self._http.save(key, saved, 180 * DAY)
        return saved
