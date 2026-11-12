"""Szkice wiadomości do sprzedającego. Aplikacja NIGDY nie wysyła ich sama – robi to użytkownik.

Styl: krótko, konkretnie, ponumerowane pytania. Rozmowa na czacie zawsze dotyczy danego ogłoszenia,
więc nie piszemy "w sprawie ogłoszenia..." ani nie powtarzamy tytułu.
"""

QUESTIONS: dict[str, str] = {
    "icloud_lock": "Czy jest wylogowany z iCloud, bez blokady aktywacji?",
    "model": "Jaki numer modelu jest na spodzie obudowy (taki zaczynający się na A)?",
    "powers_on": "Daje jakieś oznaki życia po podłączeniu ładowarki?",
    "fault_description": "Co mu się właściwie stało?",
    "liquid_details": "Czym został zalany i czy był potem włączany?",
    "firmware_lock": "Nie ma założonego hasła firmware?",
    "price": "Jaka cena?",
}

# Kolejność = ważność. Sprzedający często odpowiada tylko na pierwsze pytanie.
PRIORITY = ["icloud_lock", "model", "powers_on", "fault_description", "liquid_details", "firmware_lock", "price"]
MAX_QUESTIONS = 4


def build_question(title: str, missing: list[str]) -> tuple[str, list[str]] | None:
    """`title` zostaje w sygnaturze na wypadek przyszłych szablonów zależnych od sprzętu."""
    fields = [f for f in PRIORITY if f in missing][:MAX_QUESTIONS]
    if not fields:
        return None
    lines = "\n".join(f"{i}. {QUESTIONS[f]}" for i, f in enumerate(fields, 1))
    return f"Dzień dobry,\n{lines}\nPozdrawiam", fields
