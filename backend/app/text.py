"""Normalizacja tekstu: sprzedający często piszą bez polskich znaków, więc porównujemy wersje 'złożone'."""

import re

_PL = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
_WS = re.compile(r"\s+")
# typograficzne cudzysłowy i znaki cali (13”, 13″, 13’3) → zwykłe " i '
_QUOTES = str.maketrans({"”": '"', "“": '"', "″": '"', "„": '"', "’": "'", "‘": "'", "′": "'", "´": "'"})


def fold(text: str) -> str:
    """Małe litery, bez polskich znaków, pojedyncze spacje."""
    return _WS.sub(" ", text.translate(_PL).translate(_QUOTES).lower()).strip()


def compile_folded(pattern: str) -> re.Pattern:
    return re.compile(fold(pattern))
