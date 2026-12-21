"""Understands filters typed after a command: genres, years, decades, periods."""

import re
import time
from dataclasses import dataclass
from datetime import date
from typing import Optional

import config
from bot.errors import InvalidInput


@dataclass(frozen=True)
class Filters:
    genre: Optional[str] = None
    start: Optional[int] = None
    end: Optional[int] = None

    @property
    def period(self) -> Optional[str]:
        """'1994', '1990s' or None."""
        if self.start is None:
            return None
        return str(self.start) if self.start == self.end else f"{self.start}s"

    def includes(self, year: Optional[int]) -> bool:
        if self.start is None or self.end is None:
            return True
        return year is not None and self.start <= year <= self.end

    def __bool__(self) -> bool:
        return self.genre is not None or self.start is not None

    def __str__(self) -> str:
        return " ".join(part for part in (self.period, self.genre) if part)


_DECADE = re.compile(r"'?(\d{2}|\d{4})'?s", re.I)


def _period(word: str) -> Optional[tuple[int, int]]:
    """A word as (first year, last year), or None if it isn't a date."""
    word = word.strip("’'").replace("’", "'")
    if re.fullmatch(r"\d{4}", word):
        return int(word), int(word)
    match = _DECADE.fullmatch(word)
    if not match:
        return None
    digits = match[1]
    if len(digits) == 2:  # "90s" is the 1990s, "10s" is the 2010s
        digits = ("20" if int(digits) <= date.today().year % 100 else "19") + digits
    first = int(digits)
    if first % 10:
        raise InvalidInput(f"`{word}` isn't a decade. Try something like `1990s`.")
    return first, first + 9


def parse(text: Optional[str]) -> Filters:
    """'shoegaze 90s' -> genre shoegaze, 1990 to 1999. Any order works."""
    genre: list[str] = []
    found: Optional[tuple[int, int]] = None
    for word in (text or "").split():
        period = _period(word)
        if period is None:
            genre.append(word)
        elif found is not None:
            raise InvalidInput("Use one year or decade at a time.")
        else:
            found = period
    if found and not config.FIRST_YEAR <= found[0] <= date.today().year:
        raise InvalidInput(f"Choose a year from {config.FIRST_YEAR} to {date.today().year}.")
    name = " ".join(genre)
    if len(name) > 60:
        raise InvalidInput("That genre name is too long.")
    start, end = found or (None, None)
    return Filters(name or None, start, end)


# ---- Time filters for listening history ------------------------------------
PERIODS = {"7d": 7, "30d": 30, "90d": 90, "all": None}
_PERIOD_WORDS = {
    "week": "7d", "7": "7d", "month": "30d", "30": "30d", "90": "90d", "quarter": "90d", "alltime": "all",
}


@dataclass(frozen=True)
class Span:
    name: str

    @property
    def since(self) -> int:
        days = PERIODS[self.name]
        return 0 if days is None else int(time.time()) - days * 86400

    @property
    def label(self) -> str:
        days = PERIODS[self.name]
        return "all time" if days is None else f"last {days} days"


def span(word: str) -> Optional[Span]:
    """'30d' as a time filter, or None if it isn't one."""
    word = word.lower()
    word = _PERIOD_WORDS.get(word, word)
    return Span(word) if word in PERIODS else None
