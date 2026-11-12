from app.scrapers.base import SourceAdapter, SourceBlocked
from app.scrapers.olx import OlxAdapter

ADAPTERS: dict[str, type[SourceAdapter]] = {"olx": OlxAdapter}

__all__ = ["ADAPTERS", "SourceAdapter", "SourceBlocked"]
