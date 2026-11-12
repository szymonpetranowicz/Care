"""Analiza zdjęć ogłoszenia lokalnym modelem wizyjnym (Ollama, np. Qwen2.5-VL).

Każde zdjęcie oceniamy osobno (mniej tokenów, łatwiej przypisać wynik do zdjęcia), potem scalamy:
- numer A odczytany z napisu na spodzie obudowy – przyjmujemy tylko numery znane z katalogu,
- widoczne uszkodzenia → klucze usterek z katalogu.
Wynik trafia do `listing.vision` i jest uwzględniany przy każdym przeliczeniu (patrz `apply_vision`).
"""

import base64
import io
import json
import logging
import re
from datetime import UTC, datetime
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.config import get_settings
from app.knowledge.catalog import load_catalog
from app.models import Listing
from app.photos import storage
from app.schemas import ExtractedDevice

log = logging.getLogger(__name__)

MAX_SIDE = 1600  # numer A to drobny napis – nie zmniejszamy zdjęć za bardzo
A_NUMBER = re.compile(r"\bA\s?(\d{4})\b", re.IGNORECASE)

Damage = Literal["screen_broken", "case_damage", "liquid_damage", "keyboard", "missing_parts"]
# uszkodzenia widoczne na zdjęciu → klucze usterek z katalogu
DAMAGE_TO_FAULT = {
    "screen_broken": "screen_broken",
    "case_damage": "case_damage",
    "liquid_damage": "liquid_damage",
    "keyboard": "keyboard",
}


class PhotoFinding(BaseModel):
    shows: str = Field(description="Co przedstawia zdjęcie, np. 'spód obudowy', 'ekran', 'klawiatura', 'płyta główna'")
    model_text: str | None = Field(
        None, description="Dokładnie przepisany napis z numerem modelu, np. 'Model A2337' – tylko jeśli czytelny"
    )
    damage: list[Damage] = Field(default_factory=list)
    description: str = Field(description="Jedno zdanie po polsku: widoczne uszkodzenia lub ich brak")


PROMPT = """You are an Apple repair technician looking at one photo from a used-laptop sale listing.
Answer ONLY with JSON matching the schema.

- shows: what the photo shows (in Polish).
- model_text: if the bottom case regulatory text is readable, copy the "Model Axxxx" part exactly.
  Do not guess digits – use null if not clearly readable.
- damage: only damage that is clearly visible:
  screen_broken (cracked glass, ink blots, lines on the display), case_damage (dents, bent or cracked housing),
  liquid_damage (corrosion, liquid stains on the logic board or keyboard), keyboard (missing or broken keys),
  missing_parts (missing screws, feet, components). Reflections and dust are NOT damage.
- description: one short sentence in Polish."""


class VisionError(RuntimeError):
    pass


def _prepare(data: bytes) -> bytes:
    """Zmniejsza duże zdjęcia i konwertuje do JPEG (WebP/AVIF nie każdy model przyjmie)."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as img:
        img = img.convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=88)
        return out.getvalue()


def _ask(image: bytes) -> PhotoFinding:
    s = get_settings()
    try:
        resp = httpx.post(
            f"{s.ollama_url}/api/chat",
            json={
                "model": s.vision_model,
                "messages": [
                    {"role": "user", "content": PROMPT, "images": [base64.b64encode(image).decode("ascii")]}
                ],
                "format": PhotoFinding.model_json_schema(),
                "stream": False,
                "keep_alive": "2m",
                "options": {"temperature": 0},
            },
            timeout=s.vision_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise VisionError(f"Brak połączenia z Ollamą: {exc}") from exc
    if resp.status_code == 404:
        raise VisionError(
            f"Model {s.vision_model} nie jest pobrany. Uruchom: "
            f"docker compose exec ollama ollama pull {s.vision_model}"
        )
    if resp.status_code >= 400:
        raise VisionError(f"Ollama odpowiedziała {resp.status_code}: {resp.text[:200]}")
    try:
        return PhotoFinding.model_validate(json.loads(resp.json()["message"]["content"]))
    except (KeyError, json.JSONDecodeError, ValidationError) as exc:
        raise VisionError(f"Nieczytelna odpowiedź modelu: {exc}") from exc


def summarize(findings: list[tuple[int, PhotoFinding]]) -> dict:
    """Scalenie wyników z wielu zdjęć (czysta funkcja – testowalna bez modelu)."""
    catalog = load_catalog()
    a_numbers, unknown = [], []
    faults: set[str] = set()
    for _, f in findings:
        m = A_NUMBER.search(f.model_text or "")
        if m:
            a = f"A{m.group(1)}"
            (a_numbers if catalog.by_a_number(a) else unknown).append(a)
        faults |= {DAMAGE_TO_FAULT[d] for d in f.damage if d in DAMAGE_TO_FAULT}
    return {
        "model": get_settings().vision_model,
        "at": datetime.now(UTC).isoformat(),
        "a_numbers": sorted(set(a_numbers)),
        "unknown_a_numbers": sorted(set(unknown)),
        "faults": sorted(faults),
        "photos": [
            {"photo_id": pid, "shows": f.shows, "model_text": f.model_text, "damage": f.damage,
             "description": f.description}
            for pid, f in findings
        ],
    }


def analyze_listing(listing: Listing) -> dict:
    s = get_settings()
    if not s.vision_enabled:
        raise VisionError("Analiza zdjęć jest wyłączona (VISION_ENABLED=false)")
    photos = listing.stored_photos[: s.vision_max_photos]
    if not photos:
        raise VisionError("Brak zapisanych zdjęć – kliknij „I'll take care” na ogłoszeniu, żeby je pobrać")
    findings = []
    for p in photos:
        try:
            image = _prepare(storage().path(p.storage_key).read_bytes())
        except (OSError, ValueError) as exc:  # uszkodzony plik nie może zatrzymać analizy pozostałych
            log.warning("Pomijam zdjęcie %s: %s", p.id, exc)
            continue
        findings.append((p.id, _ask(image)))
    return summarize(findings)


def apply_vision(device: ExtractedDevice, vision: dict | None) -> ExtractedDevice:
    """Zdjęcia uzupełniają tekst: numer A tylko gdy go brak, usterki – suma.

    Uwagi kupującego są stosowane później i mogą to nadpisać (np. „ekran cały”).
    """
    if not vision:
        return device
    out = device.model_copy()
    catalog = load_catalog()
    found = vision.get("a_numbers") or []
    notes = []
    if found and not out.a_number:
        model = catalog.by_a_number(found[0])
        out.a_number = found[0]
        if model:
            out.model_key, out.family, out.model_guessed = model.key, model.family, False
        notes.append(f"numer {found[0]} odczytany ze zdjęcia")
    elif found and out.a_number and out.a_number not in found:
        notes.append(f"UWAGA: na zdjęciu {', '.join(found)}, w opisie {out.a_number} – sprawdź")
    new_faults = set(vision.get("faults") or []) - set(out.faults)
    if new_faults:
        out.faults = sorted(set(out.faults) | new_faults)
        notes.append("ze zdjęć: " + ", ".join(catalog.faults[f].name for f in sorted(new_faults)))
    if notes:
        out.notes = "; ".join(filter(None, [out.notes, *notes]))
    return out
