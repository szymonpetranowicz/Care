"""Szkice wiadomości do sprzedającego. Aplikacja NIGDY nie wysyła ich sama – robi to użytkownik.

Styl: krótko i naturalnie, jak zwykły kupujący na czacie. Sprzedający wie, o które ogłoszenie chodzi,
więc nie powtarzamy tytułu i nie numerujemy pytań.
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
MAX_QUESTIONS = 3


def build_question(title: str, missing: list[str]) -> tuple[str, list[str]] | None:
    """`title` zostaje w sygnaturze na wypadek przyszłych szablonów zależnych od sprzętu."""
    fields = [f for f in PRIORITY if f in missing][:MAX_QUESTIONS]
    if not fields:
        return None
    body = " ".join(QUESTIONS[f] for f in fields)
    return f"Dzień dobry, {body[0].lower()}{body[1:]} Pozdrawiam", fields
