"""Cleaning and comparing album and artist names."""

import difflib
import re
import unicodedata
from typing import Optional

import discord

import config
from bot.errors import InvalidInput

# Words that mark a re-release of the same album.
_EDITION = (
    r"(?:re-?master(?:ed)?|deluxe|expanded|anniversary|bonus|special edition|"
    r"collector'?s|re-?issue|extended edition|limited edition|explicit|mono|stereo)"
)
_EDITION_PATTERNS = (
    # "Album (2011 Remaster)", "Album [Deluxe Edition]"
    re.compile(rf"\s*[(\[](?![^()\[\]]*\blive\b)[^()\[\]]*\b{_EDITION}\b[^()\[\]]*[)\]]\s*$", re.I),
    # "Album - Remastered 2009"
    re.compile(rf"\s+[-–—]\s+(?!.*\blive\b)[^-–—]*\b{_EDITION}\b[^-–—]*$", re.I),
    # "Album Deluxe Edition"
    re.compile(r"\s+(?:super\s+)?(?:deluxe|expanded|remastered)\s+(?:edition|version)\s*$", re.I),
)
_FEATURING = re.compile(r"\s*[(\[](?:feat\.?|ft\.?|featuring|with)\s[^()\[\]]*[)\]]", re.I)


def strip_edition(title: str) -> str:
    """'Nevermind (Remastered 2021)' -> 'Nevermind'.

    Distinct recordings such as "(Live)" or "(Taylor's Version)" are kept.
    """
    title = title.strip()
    changed = True
    while changed:
        changed = False
        for pattern in _EDITION_PATTERNS:
            shorter = pattern.sub("", title).strip()
            if shorter and shorter != title:
                title, changed = shorter, True
    return title


def strip_featuring(title: str) -> str:
    return _FEATURING.sub("", title).strip() or title


def normalise(text: str) -> str:
    """A form for comparing names: ignores case, accents and punctuation.

    Names made only of symbols, like "( )" or "!!!", keep their symbols.
    """
    kept: list[str] = []
    base_is_latin = False
    for char in unicodedata.normalize("NFKD", text):
        if unicodedata.combining(char):
            if not base_is_latin:  # é -> e, but leave other scripts intact
                kept.append(char)
            continue
        base_is_latin = "LATIN" in unicodedata.name(char, "")
        kept.append(char)
    plain = unicodedata.normalize("NFC", "".join(kept)).casefold()

    words = re.sub(r"['’‘`´]", "", plain.replace("&", " and "))
    words = "".join(c if c.isalnum() or unicodedata.category(c)[0] == "M" else " " for c in words)
    return " ".join(words.split()) or "".join(plain.split())


def same_name(first: str, second: str) -> bool:
    a, b = normalise(first), normalise(second)
    return a == b or a.removeprefix("the ") == b.removeprefix("the ")


def same_title(first: str, second: str) -> bool:
    return normalise(strip_edition(first)) == normalise(strip_edition(second))


def album_key(artist: str, album: str) -> str:
    """One stable key per album, shared by all its editions."""
    return f"{normalise(artist)}|{normalise(strip_edition(album))}"


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def safe(text: str, limit: int = 200) -> str:
    """Make outside text safe to show, so * and _ don't turn into formatting."""
    return discord.utils.escape_markdown(shorten(text, limit))


def clean_query(text: str, what: str = "search") -> str:
    """Tidy something a user typed, or explain what's wrong with it."""
    text = " ".join(text.split())
    if not any(unicodedata.category(c)[0] in "LNPS" for c in text):
        raise InvalidInput(f"That {what} is empty. Type a name after the command.")
    if len(text) > config.MAX_QUERY_LENGTH:
        raise InvalidInput(f"That {what} is too long. Keep it under {config.MAX_QUERY_LENGTH} characters.")
    return text


def similarity(first: str, second: str) -> float:
    """How alike two names are, from 0 to 1, ignoring case and punctuation."""
    a, b = normalise(first), normalise(second)
    if a.removeprefix("the ") == b.removeprefix("the "):
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def split_album(text: str) -> Optional[tuple[str, str]]:
    """'Slowdive - Souvlaki' -> ('Slowdive', 'Souvlaki'), or None without a dash."""
    parts = re.split(r"\s+[-–—]\s+", text.strip(), maxsplit=1)
    return (parts[0].strip(), parts[1].strip()) if len(parts) == 2 and all(p.strip() for p in parts) else None


# Letters that don't break down into a plain letter plus an accent.
_PLAIN_LETTERS = str.maketrans(
    {"æ": "ae", "œ": "oe", "ø": "o", "ß": "ss", "ð": "d", "þ": "th", "ł": "l", "đ": "d", "ı": "i"}
)


def slug(text: str) -> Optional[str]:
    """'Ágætis byrjun' -> 'agaetis-byrjun'. None if it can't be written in plain letters."""
    plain = normalise(text.casefold().translate(_PLAIN_LETTERS)).translate(_PLAIN_LETTERS)
    words = re.findall(r"\w+", plain)
    result = "-".join(words)
    return result if result and result.isascii() else None


def count(number: int, thing: str) -> str:
    """'1 album', '2 albums'"""
    return f"{number:,} {thing}{'' if number == 1 else 's'}"


def join_within(items: list[str], limit: int, separator: str = ", ") -> str:
    """Join as many items as fit, then say how many were left out."""
    text = ""
    for index, item in enumerate(items):
        longer = f"{text}{separator}{item}" if text else item
        if len(longer) > limit - 12:
            return f"{text} +{len(items) - index} more" if text else shorten(item, limit)
        text = longer
    return text
