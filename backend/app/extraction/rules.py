"""Ekstrakcja regułowa – działa zawsze, bez GPU. Jest też weryfikatorem wyników LLM."""

import re

from app.knowledge.catalog import Catalog, load_catalog
from app.schemas import ExtractedDevice, TriState
from app.text import fold

A_NUMBER = re.compile(r"\ba ?(1[0-9]\d{2}|2\d{3}|3\d{3})\b")
BOARD_NUMBER = re.compile(r"\b820-?(\d{5})\b")
CHIP = re.compile(r"\bm([1-5])(?: ?(pro|max|ultra))?\b")
INTEL = re.compile(r"\bintel\b|\bcore ?i[3579]\b|\bi[3579][ -]\d{4}|\bi[3579]\b")
RAM = re.compile(r"\b(\d{1,2}) ?gb (?:ram|ramu|pamieci|pamieci ram|ddr\d|unified)|\bram:? ?(\d{1,2}) ?gb")
STORAGE = re.compile(
    r"\b(\d{3,4}) ?gb (?:ssd|dysk|dysku|pamieci masowej)|\b(?:ssd|dysk):? ?(\d{3,4}) ?gb|\b([124]) ?tb\b"
)
RAM_FALLBACK = re.compile(r"\b(8|16|18|24|32|36|48|64|96|128) ?gb\b(?! ?(?:ssd|dysk|pamieci masowej))")
# 13", 13,3", 13.6 cala, 14,2"… → część całkowita (21,5" zostaje); "pro 13", "air 15" bez jednostki
SCREEN = re.compile(r"\b(11|12|13|14|15|16|17|21[.,]5|24|27)(?:[.,']\d)? ?(?:cali|cala|cal|\"|''|inch|in\b)")
SCREEN_AFTER_NAME = re.compile(r"\b(?:air|pro|macbook|imac) ?(11|12|13|14|15|16|17|24|27)\b(?![.,]?\d* ?(?:gb|tb))")
YEAR = re.compile(r"\b(20(?:0[89]|1\d|2[0-6]))\b")

FAMILIES = [
    ("mac_mini", re.compile(r"\bmac ?mini\b")),
    ("imac", re.compile(r"\bimac\b")),
    ("macbook_air", re.compile(r"\bmacbook ?air\b|\bmba\b|\bair (13|15|m[1-5])\b")),
    ("macbook_pro", re.compile(r"\bmacbook ?pro\b|\bmbp\b|\bpro (13|14|15|16)\b")),
    ("macbook", re.compile(r"\bmacbook\b")),
]

PARTS = re.compile(r"\bna czesci\b|\bdawc\w*|\bczesci zamienne\b|\bna dawce\b|\bczesci\b")
# Nazwa części gdziekolwiek w tytule – taki tytuł nie nadaje się na cenę sprawnego egzemplarza ani okazję
# ("MacBook Pro M1 a2338 kompletne skrzydło matrycy", "MacBook A1502 … 2 x Topcase")
PART_IN_TITLE = re.compile(
    r"plyt\w*|matryc\w*|skrzydl\w*|\bklap[aey]?\b|top ?case\w*|palmrest\w*|korpus\w*|kadlub\w*|podzespol\w*"
)

# Ogłoszenia kupna ("Skup MacBooków", "Kupię uszkodzonego Maca"). Sprawdzamy tylko tytuł i początek opisu –
# sklepy sprzedające sprzęt często dopisują w stopce "skupujemy telefony".
BUY_TITLE = re.compile(r"\bskup\w*|\b(?:kupie|kupuje|odkupie|odkupimy|zamienie|szukam)\b")
BUY_START = re.compile(r"^(?:opis\W*)?(?:skup\w*|kupie|kupuje|odkupie|odkupimy|szukam)\b")
SELL_TITLE = re.compile(r"\b(?:sprzedam|sprzedaz|na sprzedaz|oddam)\b")


def is_buy_request(title: str, description: str = "") -> bool:
    """True dla ogłoszeń skupu / kupna – nie są ofertami sprzedaży sprzętu."""
    t = fold(title)
    if SELL_TITLE.search(t) and not t.startswith(("skup", "kupie")):
        return False  # "Sprzedam MacBook, możliwa zamiana" to nadal sprzedaż
    return bool(BUY_TITLE.search(t) or BUY_START.search(fold(description)[:80]))

# Słowa w tej samej frazie bezpośrednio przed dopasowaniem, które je negują
NEGATORS = {"nie", "bez", "nigdy", "brak", "zadnych", "zadnego", "zero"}
CLAUSE_BREAK = re.compile(r"[.,;:!?\n()]|\b(ale|lecz|jednak|natomiast|oraz|a)\b")

# --- blokady ---
LOCK_TOPICS = {
    "icloud_lock": re.compile(
        r"icloud|blokad\w* aktywacji|activation lock|find my|znajdz moj|apple ?id|konto apple|"
        r"wylogowan\w* (ze|z) (wszystkich )?kont|wyloguj\w* (urzadzeni\w*|komputer\w*|laptop\w*|go|z)"
    ),
    "mdm_lock": re.compile(r"\bmdm\b|zdaln\w* zarzadzani\w*|remote management|zarzadzan\w* przez (firme|organizacje)"),
    "firmware_lock": re.compile(r"haslo (efi|firmware|bios)|blokad\w* (efi|firmware|bios)|efi lock|firmware lock"),
}
# Sprzedający nie wie / nie sprawdził – to NIE jest informacja o blokadzie (ani o jej braku)
LOCK_UNKNOWN = re.compile(
    r"nieznan\w*|\bnie wiem\b|nie mam pewnosci|nie jestem w stanie (sprawdzic|zweryfikowac|stwierdzic|potwierdzic)|"
    r"nie (sprawdzal\w*|sprawdzono|weryfikowal\w*)|nie moge (sprawdzic|potwierdzic|zweryfikowac)|"
    r"brak mozliwosci (sprawdzenia|weryfikacji)|nie wiadomo|trudno (powiedziec|stwierdzic)|"
    r"ewentualn\w* blokad|moze (byc|miec) (zablokowan|blokad)"
)
LOCK_FREE = re.compile(
    r"\bbez\b|\bbrak\b|\bnie ma\b|\bnie posiada|wylogowan\w*|odblokowan\w*|\bczyst\w*|usunie\w*|wolny od|"
    r"nie (jest|byl\w*) zablokowan|nie jest podpie\w*|odpie\w*|nie dotyczy|"
    r"(gotow\w*|mozliwosc|mozna) (do )?zalogowa\w*|now\w* kont\w*|wlasne konto|swoje konto|"
    r"\bwyloguj(e|emy|ę)\b"
)
LOCKED = re.compile(
    # "zalogowany/zalogowane" (stan), ale nie "do zalogowania" (możliwość)
    r"zablokowan\w*|\bblokad\w*|\bzalogowan[yae]\b|\bzalogowanym\b|nie znam hasla|nie pamieta\w* hasla|"
    r"(poprzedni\w*|bylego|innego) wlasciciela|nie (jest|byl\w*) wylogowan\w*|nie da sie wylogowac"
)

POWERS_ON = re.compile(
    r"(wlacza|uruchamia|odpala|startuje) sie|\bdziala\b|system wstaje|wchodzi do systemu|\bsprawn\w*"
)


def _clause_before(text: str, start: int, max_words: int = 3) -> list[str]:
    window = text[max(0, start - 60) : start]
    parts = CLAUSE_BREAK.split(window)
    tail = parts[-1] if parts else window
    return (tail or "").split()[-max_words:]


def _is_negated(text: str, start: int) -> bool:
    if text[max(0, start - 3) : start] == "nie":  # "niezalany", "nieuszkodzony"
        return True
    return any(w in NEGATORS for w in _clause_before(text, start))


def _context(text: str, start: int, end: int, before: int = 40, after: int = 40) -> str:
    """Fragment wokół dopasowania przycięty do granic frazy."""
    lo = max(0, start - before)
    hi = min(len(text), end + after)
    left = re.split(r"[.,;!?\n]", text[lo:start])[-1]
    right = re.split(r"[.,;!?\n]", text[end:hi])[0]
    return f"{left} {text[start:end]} {right}"


def detect_lock(text: str, topic: str) -> TriState:
    verdicts = []
    for m in LOCK_TOPICS[topic].finditer(text):
        # dłuższy kontekst po prawej: "stan blokad iCloud / EFI / MDM na płycie jest mi nieznany"
        ctx = _context(text, m.start(), m.end(), after=90)
        # kolejność ważna: "nie jest wylogowany" to blokada, choć zawiera "wylogowany";
        # "nie wiem / nieznany" – brak informacji, nawet jeśli fraza zawiera "blokad" albo "brak"
        if re.search(r"nie (jest|byl\w*) wylogowan|nie da sie wylogowac", ctx):
            verdicts.append("yes")
        elif LOCK_UNKNOWN.search(ctx):
            continue
        elif LOCK_FREE.search(ctx):
            verdicts.append("no")
        elif LOCKED.search(ctx):
            verdicts.append("yes")
    if "yes" in verdicts:  # w razie sprzeczności – ostrożnie
        return "yes"
    if "no" in verdicts:
        return "no"
    return "unknown"


def detect_faults(text: str, catalog: Catalog) -> list[str]:
    found = []
    for fault in catalog.faults.values():
        for pattern in fault.patterns:
            if any(not _is_negated(text, m.start()) for m in pattern.finditer(text)):
                found.append(fault.key)
                break
    return found


def detect_negated_faults(text: str, catalog: Catalog) -> list[str]:
    """Usterki, o których tekst wyłącznie zaprzecza ("nie był zalany", "bez pęknięć matrycy")."""
    negated = []
    for fault in catalog.faults.values():
        matches = [m for p in fault.patterns for m in p.finditer(text)]
        if matches and all(_is_negated(text, m.start()) for m in matches):
            negated.append(fault.key)
    return negated


def detect_powers_on(text: str, faults: list[str]) -> TriState:
    if "no_power" in faults:
        return "no"
    for m in POWERS_ON.finditer(text):
        if not _is_negated(text, m.start()):
            return "yes"
    return "unknown"


def _first_int(match: re.Match | None) -> int | None:
    if not match:
        return None
    return next((int(g) for g in match.groups() if g), None)


def extract_with_rules(title: str, description: str, params: dict[str, str] | None = None) -> ExtractedDevice:
    catalog = load_catalog()
    params_text = " ".join(f"{k}: {v}" for k, v in (params or {}).items())
    text = fold(f"{title}. {description}. {params_text}")
    title_f = fold(title)

    family = next((name for name, rx in FAMILIES if rx.search(title_f)), None) or next(
        (name for name, rx in FAMILIES if rx.search(text)), None
    )

    a_match = A_NUMBER.search(text)
    a_number = f"A{a_match.group(1)}" if a_match else None
    board = BOARD_NUMBER.search(text)

    model = catalog.by_a_number(a_number) or catalog.by_alias(title_f, family) or catalog.by_alias(text, family)
    if model and not family:
        family = model.family

    chip = None
    if c := CHIP.search(text):
        chip = f"m{c.group(1)}" + (f"_{c.group(2)}" if c.group(2) else "")
    elif INTEL.search(text):
        chip = "intel"
    elif model:
        chip = model.chip

    years = [int(y) for y in YEAR.findall(text)]
    if model:
        lo, hi = model.years
        in_range = [y for y in years if lo <= y <= hi]
        year = in_range[0] if in_range else (lo if lo == hi else None)
    else:
        year = years[0] if years else None

    sc = SCREEN.search(text) or SCREEN_AFTER_NAME.search(text)
    screen = float(sc.group(1).replace(",", ".")) if sc else None
    guessed = False
    if model is None:
        model = catalog.resolve(family, year, chip, screen)
    if model is None:
        model = catalog.resolve(family, year, chip, screen, guess=True)
        guessed = model is not None

    storage = None
    if s := STORAGE.search(text):
        storage = int(s.group(1) or s.group(2)) if (s.group(1) or s.group(2)) else int(s.group(3)) * 1024

    faults = detect_faults(text, catalog)

    return ExtractedDevice(
        family=family,
        model_key=model.key if model else None,
        model_guessed=guessed,
        a_number=a_number,
        board_number=f"820-{board.group(1)}" if board else None,
        year=year,
        chip=chip,
        ram_gb=_first_int(RAM.search(text)) or _first_int(RAM_FALLBACK.search(text)),
        screen_inches=screen,
        storage_gb=storage,
        icloud_lock=detect_lock(text, "icloud_lock"),
        mdm_lock=detect_lock(text, "mdm_lock"),
        firmware_lock=detect_lock(text, "firmware_lock"),
        powers_on=detect_powers_on(text, faults),
        faults=faults,
        is_for_parts=bool(PARTS.search(text)),
    )


# Słowa świadczące o usterce, których nie ma we wzorcach usterek (ogólne "do naprawy", "nie działa"…)
DAMAGE_WORDS = re.compile(
    r"\buszkodz\w*|\bdo naprawy\b|\bnie dziala\w*|\bnie wlacza\w*|\bniesprawn\w*|\bzepsut\w*"
    r"|\bawari\w*|\bzablokowan\w*|\bblokad\w*|\bdefekt\w*|\bwadliw\w*"
)


def looks_like_damaged_mac(title: str, description: str = "") -> bool:
    """Filtr automatycznego dodawania: komputer Apple (rodzina w tytule) + oznaki usterki."""
    t = fold(title)
    if not any(rx.search(t) for _, rx in FAMILIES):
        return False
    text = fold(f"{title}. {description}")
    return bool(PARTS.search(text) or DAMAGE_WORDS.search(text) or detect_faults(text, load_catalog()))


def is_mac_title(title: str) -> bool:
    """Tytuł dotyczy MacBooka (Care zajmuje się tylko MacBookami i ich częściami)."""
    return is_wanted_title(title)


# Czy ogłoszenie w ogóle porusza temat danej blokady – bez tego odpowiedź LLM to zgadywanie
LOCK_MENTION = {
    "icloud_lock": re.compile(
        r"icloud|apple ?id|\bkont[aoy]?\b|wylog|zalog|blokad|zablok|aktywac|activation|find my|znajdz moj"
    ),
    "mdm_lock": re.compile(r"\bmdm\b|zarzadz|sluzbow|firmow|remote management|dep\b"),
    "firmware_lock": re.compile(r"\befi\b|firmware|bios|haslo|hasla|blokad|zablok"),
}


def mentions_lock(text: str, topic: str) -> bool:
    return bool(LOCK_MENTION[topic].search(fold(text)))


# Wyszukiwanie nastawione na uszkodzony sprzęt – jego wyniki nie nadają się na ceny sprawnych egzemplarzy
DAMAGE_QUERY = re.compile(
    r"uszkodz|czesc|zalan|zbit|pekn|napraw|dawc|nie.?wlacz|nie.?dziala|blokad|icloud|matryc|plyt|awari|zepsut"
)


def is_damage_search(page_url: str | None) -> bool:
    """True, gdy z adresu listy wyników wynika szukanie uszkodzonego sprzętu (albo nie wiadomo, czego szukano)."""
    if not page_url:
        return True
    from urllib.parse import unquote_plus

    return bool(DAMAGE_QUERY.search(fold(unquote_plus(page_url))))


def market_device(title: str) -> ExtractedDevice | None:
    """Model + konfiguracja z samego tytułu sprawnego egzemplarza – tylko gdy model jest pewny."""
    t = fold(title)
    if looks_like_damaged_mac(title) or PARTS.search(t) or PART_IN_TITLE.search(t):
        return None
    d = extract_with_rules(title, "")
    return d if d.model_key and not d.model_guessed else None


# Tytuły, których nie chcemy w bazie: akcesoria (etui) i oferty sklepów
EXCLUDED_TITLE = re.compile(r"\b(etui|sklep)\w*")


def excluded_title(title: str) -> str | None:
    """Powód odrzucenia ogłoszenia po tytule albo None. Care ocenia tylko całe komputery."""
    m = EXCLUDED_TITLE.search(fold(title))
    if m:
        return "akcesorium (etui)" if m.group(1) == "etui" else "oferta sklepu"
    if is_service_listing(title):
        return "ogłoszenie serwisu / usługi"
    if not is_wanted_title(title):
        return "nie MacBook (iMac, Mac mini lub inny sprzęt)"
    if (is_part_listing(title) and part_types(title)[:1] == ["accessory"]) or is_accessory_title(title):
        return "akcesorium (zasilacz, kabel, etui, pudełko…), nie MacBook ani jego część"
    return None


# Akcesoria – nie interesują nas ani jako sprzęt, ani jako części do naprawy
ACCESSORY_PATTERN = (
    r"zasilacz\w*|ladowark\w*|kabel\w*|\bkabl\w*|przewod\w*|adapter\w*|\bhub\w*|przejsciowk\w*|"
    r"stacj\w* dokuj\w*|\btorb\w*|plecak\w*|pokrowc\w*|pokrowiec|\bcase\b|\bsleeve\b|\bcover\b|oslon\w*|"
    r"folia\w*|szklo hartowan\w*|filtr\w* prywatyz\w*|podstawk\w*|stojak\w*|uchwyt\w*|podkladk\w*|"
    r"pudelk\w*|opakowani\w*|naklejk\w*|\bskin\w*|nakladk\w*|\bmysz\w*|magic mouse|\bmonitor\w*|"
    r"sluchawk\w*|airpods|powerbank\w*|pendrive\w*|czytnik\w*|\bdongle\b|magsafe|"
    r"klawiatur\w* (bez)?przewodow\w*|(bez)?przewodow\w* klawiatur\w*|klawiatur\w* (usb|bluetooth)"
)
_ACCESSORY_RX = re.compile(ACCESSORY_PATTERN)
# cechy całego komputera w tytule ("MacBook Air M1 8/256 + ładowarka" to nadal MacBook, nie akcesorium)
_DEVICE_SIGNAL = re.compile(
    r"\bm[1-5]\b|\bintel\b|\bi[3579]\b|\bcore\b|\b\d{1,2} ?gb\b|\b\d{3,4} ?gb\b|\b[12] ?tb\b|\bssd\b|"
    r"\b20[01]\d\b|\b202\d\b|\blaptop\w*|\bkomputer\w*|uszkodz\w*|na czesci|retina|touch ?bar"
)
WANTED_FAMILIES = {"macbook", "macbook_air", "macbook_pro"}


def is_accessory_title(title: str) -> bool:
    """Akcesorium wymienione po nazwie MacBooka ("MacBook Pro zasilacz 85W"), gdy w tytule brak cech komputera."""
    t = fold(title)
    return bool(_ACCESSORY_RX.search(t)) and not _DEVICE_SIGNAL.search(t)


def is_wanted_title(title: str) -> bool:
    """Tylko MacBooki (Air / Pro / MacBook) – także rozpoznane po samym numerze A ("Matryca A1932")."""
    t = fold(title)
    family = next((name for name, rx in FAMILIES if rx.search(t)), None)
    if family is None:
        a = A_NUMBER.search(t)
        model = load_catalog().by_a_number(f"A{a.group(1)}") if a else None
        family = model.family if model else None
    return family in WANTED_FAMILIES


# Ogłoszenia samych części / akcesoriów (nie całego komputera). Rozpoznajemy po tytule:
# - część wymieniona PRZED nazwą komputera: "Płyta główna MacBook Pro", "Oryginalny Apple SSD 256GB A1708 MacBook",
# - albo "do / dla / z MacBooka": "Wyświetlacz 15 cali do MacBook Pro", "Bateria z MacBook Air".
PART_NOUN = (
    r"plyt\w*|matryc\w*|ekran\w*|wyswietlacz\w*|lcd|skrzydl\w*|klap\w*|top ?case\w*|palmrest\w*|obudow\w*|"
    r"korpus\w*|klawiatur\w*|klawisz\w*|keycap\w*|bateri\w*|akumulator\w*|zasilacz\w*|ladowark\w*|dysk\w*|ssd|"
    r"pamiec\w*|wentylator\w*|chlodzeni\w*|glosnik\w*|kamer\w*|tasm\w*|gladzik\w*|trackpad\w*|touch ?pad\w*|"
    r"touch ?bar\w*|zawias\w*|pokryw\w*|spod\w*|oslon\w*|folia\w*|kabel\w*|kabl\w*|przewod\w*|przejsciowk\w*|"
    r"adapter\w*|hub\w*|stacj\w* dokuj\w*|torb\w*|plecak\w*|pokrowc\w*|pokrowiec|case|czesc\w*|podzespol\w*|"
    r"logic ?board|board|srub\w*|nozk\w*|pudelk\w*|opakowani\w*|podstawk\w*|zlacz\w*"
)
_PART = re.compile(rf"\b({PART_NOUN})\b")
_FOR_MAC = re.compile(r"\b(do|dla|z|ze|od|pod|kompatybiln\w* z) (apple )?(macbook\w*|mac ?book\w*|imac\w*|mac ?mini)")
_MAC_WORD = re.compile(r"\b(macbook\w*|mac ?book\w*|macboo|imac\w*|mac ?mini)\b")
# drobiazgi, które w tytule całego komputera praktycznie się nie pojawiają
_ACCESSORY_ANYWHERE = re.compile(r"\b(srub\w*|keycap\w*|podstawk\w*)\b")
# ogłoszenia serwisów / usług, nie sprzedaży sprzętu
_SERVICE_START = re.compile(r"^\W*(naprawa|napraw|serwis\w*|wymiana)\b")
_SERVICE_WORD = re.compile(r"\bserwis\w*")


def is_part_listing(title: str) -> bool:
    t = fold(title)
    if _FOR_MAC.search(t) or _ACCESSORY_ANYWHERE.search(t):
        return True
    m = _MAC_WORD.search(t)
    prefix = t[: m.start()] if m else t  # bez słowa "MacBook" (np. "Air 13.6 … obudowa") – patrzymy na cały tytuł
    return bool(_PART.search(prefix))


def is_service_listing(title: str) -> bool:
    """"Serwis Apple MacBook…", "Naprawa laptopów…" – ale nie "MacBook Air 2012 … zalecany serwis"."""
    t = fold(title)
    if _SERVICE_START.search(t):
        return True
    m = _MAC_WORD.search(t)
    return bool(m and _SERVICE_WORD.search(t[: m.start()]))


# Typ części z tytułu ogłoszenia części. Klucze jak w donors.PART_NAMES; "mixed" = zestaw części,
# "accessory" = akcesoria (nie przyjmujemy ich do bazy).
PART_TYPE_PATTERNS = {
    "logic_board": r"plyt\w* glown\w*|\bplyt[aey]\b|\blogic ?board\b|\bboard\b",
    "display": r"matryc\w*|\bekran\w*|wyswietlacz\w*|\blcd\b|skrzydl\w*|\bklap[aey]?\b|\bklapa\w*",
    "top_case": r"top ?case\w*|palmrest\w*|klawiatur\w*|klawisz\w*|keycap\w*",
    "battery": r"bateri\w*|akumulator\w*",
    "trackpad": r"gladzik\w*|trackpad\w*|touch ?pad\w*",
    "io_board": r"plytk\w*|port\w* ladowani\w*|gniazd\w*|i/?o board",
    "housing": r"obudow\w*|korpus\w*|pokryw\w*|\bspod\w*|kadlub\w*",
    "storage": r"\bdysk\w*|\bssd\b",
    "ram": r"\bpamiec\w*|\bram\b",
    "fan": r"wentylator\w*|chlodzeni\w*",
    "small_parts": r"glosnik\w*|kamer\w*|tasm\w*|zawias\w*|srub\w*|nozk\w*|zlacz\w*|touch ?bar\w*",
    "mixed": r"\bczesci\b|\bczesc\b|podzespol\w*|\bzestaw\w*",  # nie "częściowo"
    "accessory": ACCESSORY_PATTERN,
}
_PART_TYPE_RX = {k: re.compile(v) for k, v in PART_TYPE_PATTERNS.items()}


def part_types(title: str) -> list[str]:
    """Typy części w kolejności wystąpienia w tytule (pierwszy = główny)."""
    t = fold(title)
    found = [(m.start(), k) for k, rx in _PART_TYPE_RX.items() if (m := rx.search(t))]
    return [k for _, k in sorted(found)]
