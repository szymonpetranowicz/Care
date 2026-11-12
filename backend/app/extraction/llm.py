"""Ekstrakcja przez lokalny LLM (Ollama, structured output). Wynik scalany z regułami."""

import json
import logging

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.config import get_settings
from app.extraction.rules import mentions_lock
from app.knowledge.catalog import load_catalog
from app.schemas import ExtractedDevice, TriState

log = logging.getLogger(__name__)


class LlmExtraction(BaseModel):
    family: str | None = Field(None, description="macbook_air | macbook_pro | macbook | imac | mac_mini | other")
    a_number: str | None = Field(None, description="Numer modelu z obudowy, np. A2337")
    year: int | None = None
    chip: str | None = Field(None, description="np. m1, m2_pro, intel")
    screen_inches: float | None = None
    ram_gb: int | None = None
    storage_gb: int | None = None
    icloud_lock: TriState = "unknown"
    mdm_lock: TriState = "unknown"
    firmware_lock: TriState = "unknown"
    powers_on: TriState = "unknown"
    faults: list[str] = Field(default_factory=list)
    is_for_parts: bool = False
    notes: str | None = Field(None, description="Krótko: co jeszcze istotnego dla naprawy wynika z ogłoszenia")


def _prompt(text: str) -> str:
    catalog = load_catalog()
    fault_list = "\n".join(f"- {f.key}: {f.name}" for f in catalog.faults.values())
    return f"""Jesteś technikiem serwisu Apple. Przeanalizuj ogłoszenie sprzedaży uszkodzonego komputera Apple
i zwróć WYŁĄCZNIE JSON zgodny ze schematem.

Zasady:
- Nie zgaduj. Jeśli informacji nie ma w tekście, zostaw null lub "unknown".
- icloud_lock: "yes" tylko jeśli tekst wskazuje na blokadę iCloud/aktywacji, "no" tylko jeśli
  sprzedający wprost pisze, że komputer jest wylogowany / bez blokady.
- powers_on: czy komputer się włącza (jakakolwiek reakcja na zasilanie).
- faults: wyłącznie klucze z listy poniżej; tylko usterki faktycznie opisane (nie zaprzeczone).

Dozwolone klucze usterek:
{fault_list}

Ogłoszenie:
\"\"\"
{text}
\"\"\"
"""


def extract_with_llm(text: str) -> LlmExtraction | None:
    """Zwraca None, gdy LLM jest wyłączony lub niedostępny – pipeline działa wtedy na samych regułach."""
    s = get_settings()
    if not s.llm_enabled:
        return None
    try:
        resp = httpx.post(
            f"{s.ollama_url}/api/chat",
            json={
                "model": s.llm_model,
                "messages": [{"role": "user", "content": _prompt(text[:6000])}],
                "format": LlmExtraction.model_json_schema(),
                "stream": False,
                "think": False,
                "options": {"temperature": 0},
            },
            timeout=s.llm_timeout_seconds,
        )
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        return LlmExtraction.model_validate(json.loads(content))
    except (httpx.HTTPError, KeyError, json.JSONDecodeError, ValidationError) as exc:
        log.warning("LLM extraction failed, falling back to rules: %s", exc)
        return None


def merge_lock(rules: TriState, llm: TriState) -> TriState:
    """Reguły opierają się na konkretnym zdaniu z ogłoszenia, LLM bywa nadgorliwy.

    - reguły coś wiedzą, LLM się zgadza albo nie wie → reguły,
    - reguły nie wiedzą → LLM,
    - sprzeczność "tak" (reguły) vs "nie" (LLM) → "tak" (ostrożnie),
    - sprzeczność "nie" (reguły) vs "tak" (LLM) → "unknown": nie zgadujemy, aplikacja dopyta sprzedającego.
    """
    if rules == "unknown":
        return llm
    if llm in ("unknown", rules):
        return rules
    return "yes" if rules == "yes" else "unknown"


def merge(rules: ExtractedDevice, llm: LlmExtraction | None, text: str | None = None) -> ExtractedDevice:
    """`text` – tekst, który widział LLM; służy do odrzucenia blokad "wymyślonych" przy braku wzmianki.

Reguły są twarde dla wzorców jednoznacznych (numer A, płyty), LLM uzupełnia resztę.

    Przy sprzeczności w blokadach wygrywa ostrożniejsza odpowiedź.
    """
    if llm is None:
        return rules
    catalog = load_catalog()
    merged = rules.model_copy()

    if not merged.a_number and llm.a_number:
        a = llm.a_number.upper().replace(" ", "")
        if catalog.by_a_number(a):  # akceptujemy tylko numery, które znamy – chroni przed halucynacją
            merged.a_number = a
            merged.model_key = catalog.by_a_number(a).key
            merged.model_guessed = False
    for f in ("family", "year", "chip", "screen_inches", "ram_gb", "storage_gb"):
        if getattr(merged, f) is None and getattr(llm, f) is not None:
            setattr(merged, f, getattr(llm, f))
    if merged.model_key is None or merged.model_guessed:
        # LLM mógł dopowiedzieć rozmiar / rok / chip – próbujemy najpierw dokładnie, potem przybliżenie
        model = catalog.resolve(merged.family, merged.year, merged.chip, merged.screen_inches)
        if model:
            merged.model_key, merged.model_guessed = model.key, False
        elif merged.model_key is None:
            model = catalog.resolve(merged.family, merged.year, merged.chip, merged.screen_inches, guess=True)
            if model:
                merged.model_key, merged.model_guessed = model.key, True

    for f in ("icloud_lock", "mdm_lock", "firmware_lock"):
        llm_value = getattr(llm, f)
        if text is not None and not mentions_lock(text, f):
            llm_value = "unknown"  # ogłoszenie nic o tym nie mówi – LLM zgadywał
        setattr(merged, f, merge_lock(getattr(rules, f), llm_value))

    if merged.powers_on == "unknown":
        merged.powers_on = llm.powers_on

    valid = set(catalog.faults)
    merged.faults = sorted(set(rules.faults) | {f for f in llm.faults if f in valid})
    merged.is_for_parts = rules.is_for_parts or llm.is_for_parts
    merged.notes = llm.notes
    return merged
