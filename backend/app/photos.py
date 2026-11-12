"""Przechowywanie zdjęć ogłoszeń.

Storage jest za interfejsem – dziś katalog na wolumenie Dockera, przy migracji do chmury
wystarczy dopisać implementację S3 (MinIO / AWS / R2) z tymi samymi metodami.
"""

import hashlib
import logging
from pathlib import Path
from typing import Protocol

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import ListingPhoto

log = logging.getLogger(__name__)

MAX_BYTES = 10 * 1024 * 1024
MAX_PER_LISTING = 30

# Typ rozpoznajemy po magicznych bajtach, nie po nagłówku – nagłówkom z zewnątrz nie ufamy.
SIGNATURES: list[tuple[bytes, int, str, str]] = [
    (b"\xff\xd8\xff", 0, "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", 0, "image/png", "png"),
    (b"GIF8", 0, "image/gif", "gif"),
    (b"WEBP", 8, "image/webp", "webp"),
    (b"ftypavif", 4, "image/avif", "avif"),
]


class PhotoError(ValueError):
    pass


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def path(self, key: str) -> Path: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, data: bytes) -> None:
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def path(self, key: str) -> Path:
        return self.root / key

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)


_storage: Storage | None = None


def storage() -> Storage:
    global _storage
    if _storage is None:
        _storage = LocalStorage(get_settings().photos_dir)
    return _storage


def sniff(data: bytes) -> tuple[str, str]:
    for magic, offset, ctype, ext in SIGNATURES:
        if data[offset : offset + len(magic)] == magic:
            return ctype, ext
    raise PhotoError("Nieobsługiwany format pliku (dozwolone: JPEG, PNG, WebP, AVIF, GIF)")


def save_photo(session: Session, listing_id: int, data: bytes, source_url: str | None) -> ListingPhoto | None:
    """Zapisuje zdjęcie. Zwraca None, jeśli to samo zdjęcie już jest przy ogłoszeniu."""
    if len(data) > MAX_BYTES:
        raise PhotoError("Plik większy niż 10 MB")
    if not data:
        raise PhotoError("Pusty plik")
    ctype, ext = sniff(data)
    digest = hashlib.sha256(data).hexdigest()

    existing = session.scalar(
        select(ListingPhoto).where(ListingPhoto.listing_id == listing_id, ListingPhoto.sha256 == digest)
    )
    if existing:
        return None
    count = session.scalar(select(func.count()).where(ListingPhoto.listing_id == listing_id)) or 0
    if count >= MAX_PER_LISTING:
        raise PhotoError(f"Limit {MAX_PER_LISTING} zdjęć na ogłoszenie")

    key = f"{listing_id}/{digest[:32]}.{ext}"
    storage().put(key, data)
    photo = ListingPhoto(
        listing_id=listing_id,
        position=count,
        source_url=source_url,
        storage_key=key,
        content_type=ctype,
        size_bytes=len(data),
        sha256=digest,
    )
    session.add(photo)
    return photo


def download_photos(session_factory, listing_id: int, urls: list[str]) -> dict:
    """Pobranie zdjęć, których nie udało się pobrać w przeglądarce. Jednorazowo, na żądanie użytkownika."""
    s = get_settings()
    stats = {"saved": 0, "skipped": 0, "failed": 0}
    with httpx.Client(headers={"User-Agent": s.scraper_user_agent}, timeout=15, follow_redirects=True) as client:
        for url in urls[:MAX_PER_LISTING]:
            if not url.startswith("https://"):
                stats["failed"] += 1
                continue
            try:
                resp = client.get(url)
                resp.raise_for_status()
                with session_factory() as session:
                    saved = save_photo(session, listing_id, resp.content, url)
                    session.commit()
                stats["saved" if saved else "skipped"] += 1
            except (httpx.HTTPError, PhotoError) as exc:
                log.warning("Nie pobrano zdjęcia %s: %s", url, exc)
                stats["failed"] += 1
    log.info("Zdjęcia ogłoszenia %s: %s", listing_id, stats)
    return stats
