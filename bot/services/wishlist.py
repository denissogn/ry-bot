"""Saving albums, shared by .ry save and every Save button."""

from typing import Optional

import config
from bot.database.db import Database
from bot.errors import InvalidInput
from bot.utils.text import album_key, safe


class Wishlist:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def add(
        self, user_id: int, artist: str, album: str, *, artists: Optional[str] = None,
        cover: Optional[str] = None, spotify: Optional[str] = None,
    ) -> bool:
        """Returns False if it was already there. All editions of an album count as one."""
        if await self._db.wishlist_size(user_id) >= config.MAX_WISHLIST:
            raise InvalidInput(f"Your wishlist is full at {config.MAX_WISHLIST} albums. Remove one with `.ry unsave`.")
        return await self._db.save_album(user_id, album_key(artist, album), album, artists or artist, cover, spotify)

    async def add_and_say(self, user_id: int, artist: str, album: str, **details: Optional[str]) -> str:
        added = await self.add(user_id, artist, album, **details)
        return f"**{safe(album)}** is {'now' if added else 'already'} on your wishlist."
