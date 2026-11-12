"""Normalizacja tekstu: sprzedający często piszą bez polskich znaków, więc porównujemy wersje 'złożone'."""

import re

_PL = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
_WS = re.compile(r"\s+")


def fold(text: str) -> str:
    """Małe litery, bez polskich znaków, pojedyncze spacje."""
    return _WS.sub(" ", text.translate(_PL).lower()).strip()


def compile_folded(pattern: str) -> re.Pattern:
    return re.compile(fold(pattern))
