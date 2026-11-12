"""Interfejs adaptera źródła. Każde źródło (OLX, Allegro, Vinted, eBay...) to osobna klasa."""

import abc
from collections.abc import Iterator

from app.schemas import RawListing


class SourceBlocked(RuntimeError):
    """Źródło odmówiło dostępu (np. 403/429). Nie ponawiamy agresywnie – kończymy przebieg."""


class SourceAdapter(abc.ABC):
    name: str

    @abc.abstractmethod
    def search(self, query: str) -> Iterator[RawListing]:
        """Zwraca ogłoszenia dla zapytania, z zachowaniem limitów tempa."""
