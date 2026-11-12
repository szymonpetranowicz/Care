"""Uwagi użytkownika – korekty tego, co aplikacja źle odczytała z ogłoszenia.

Uwagi mają pierwszeństwo przed opisem: wszystko, co da się z nich jednoznacznie wyczytać, nadpisuje
wynik ekstrakcji. Zaprzeczenia ("nie był zalany") usuwają usterki wykryte w opisie.
"""

from app.extraction.rules import detect_negated_faults, extract_with_rules
from app.knowledge.catalog import load_catalog
from app.schemas import ExtractedDevice
from app.text import fold

TRI_FIELDS = ("icloud_lock", "mdm_lock", "firmware_lock", "powers_on")
SPEC_FIELDS = ("year", "chip", "ram_gb", "storage_gb", "screen_inches", "board_number")


def apply_user_notes(device: ExtractedDevice, notes: str, llm_faults: list[str] | None) -> ExtractedDevice:
    """`llm_faults` – usterki od LLM, który widział uwagi; None, gdy LLM był niedostępny."""
    if not notes.strip():
        return device
    from_notes = extract_with_rules("", notes)
    out = device.model_copy()

    for f in TRI_FIELDS:
        if getattr(from_notes, f) != "unknown":
            setattr(out, f, getattr(from_notes, f))

    if from_notes.model_key:
        model = load_catalog().by_key(from_notes.model_key)
        out.model_key = model.key
        out.family = model.family
        out.model_guessed = from_notes.model_guessed
        out.a_number = from_notes.a_number or (out.a_number if out.a_number in model.a_numbers else None)
    elif from_notes.family:
        out.family = from_notes.family
    for f in SPEC_FIELDS:
        if getattr(from_notes, f) is not None:
            setattr(out, f, getattr(from_notes, f))

    # LLM widział uwagi z instrukcją, że są ważniejsze od opisu – jego lista usterek jest wtedy
    # pewniejsza niż reguły na samym opisie (np. "ekran jest cały" reguły nie rozumieją).
    base = set(llm_faults) if llm_faults is not None else set(out.faults)
    negated = set(detect_negated_faults(fold(notes), load_catalog()))
    out.faults = sorted((base | set(from_notes.faults)) - negated)

    if from_notes.is_for_parts:
        out.is_for_parts = True
    if from_notes.powers_on == "yes" and "no_power" in out.faults:
        out.faults.remove("no_power")  # użytkownik potwierdził, że się włącza
    return out
