"""Szkice wiadomości do sprzedającego. Aplikacja NIGDY nie wysyła ich sama – robi to użytkownik."""

QUESTIONS: dict[str, str] = {
    "model": "Jaki jest numer modelu z dolnej pokrywy (zaczyna się na „A”, np. A2337)? "
    "Wystarczy zdjęcie spodu obudowy.",
    "icloud_lock": "Czy komputer jest wylogowany z iCloud / „Znajdź mój Mac” (bez blokady aktywacji) "
    "i nie jest komputerem firmowym objętym zdalnym zarządzaniem (MDM)?",
    "firmware_lock": "Czy na komputerze jest ustawione hasło firmware (EFI)?",
    "powers_on": "Czy komputer daje jakiekolwiek oznaki życia (dźwięk startu, logo, podświetlenie "
    "klawiatury, reakcja ładowarki)?",
    "fault_description": "Co dokładnie się stało i jakie są objawy (np. upadek, zalanie, stopniowe "
    "pogorszenie)?",
    "liquid_details": "Kiedy doszło do zalania, jakim płynem i czy komputer był potem włączany "
    "lub otwierany?",
    "price": "Jaka jest proponowana cena?",
}

# Kolejność = ważność. Najważniejsze pytania na początku – sprzedający często odpowiada tylko na pierwsze.
PRIORITY = ["icloud_lock", "model", "powers_on", "fault_description", "liquid_details", "firmware_lock", "price"]
MAX_QUESTIONS = 4


def build_question(title: str, missing: list[str]) -> tuple[str, list[str]] | None:
    fields = [f for f in PRIORITY if f in missing][:MAX_QUESTIONS]
    if not fields:
        return None
    lines = [f"{i}. {QUESTIONS[f]}" for i, f in enumerate(fields, 1)]
    text = (
        f"Dzień dobry, interesuje mnie ogłoszenie „{title.strip()}”. Mam kilka pytań:\n\n"
        + "\n".join(lines)
        + "\n\nZ góry dziękuję i pozdrawiam!"
    )
    return text, fields
