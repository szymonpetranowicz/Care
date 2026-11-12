"""Dopasowanie dawców części spośród ogłoszeń w bazie.

Biorca potrzebuje części wynikających z jego usterek. Dawca musi być tym samym modelem (klucz katalogu)
i mieć daną część sprawną – czyli nie mieć usterki, która ją uszkadza.

Uproszczenia (do weryfikacji przy zakupie):
- zgodność po kluczu modelu z katalogu; dokładną zgodność części potwierdza numer płyty / numer części,
- zalanie traktujemy jako uszkodzenie płyty i klawiatury dawcy,
- parowanie części (Touch ID, True Tone, bateria w nowszych modelach) może ograniczać funkcje po wymianie.
"""

from dataclasses import dataclass, field

from app.config import get_settings
from app.knowledge.catalog import AppleModel, Catalog, load_catalog

# usterka biorcy → część, której potrzebuje
FAULT_NEEDS: dict[str, str] = {
    "screen_broken": "display",
    "backlight": "display",
    "keyboard": "top_case",
    "battery": "battery",
    "trackpad": "trackpad",
    "charging": "io_board",
    "no_power": "logic_board",
    "liquid_damage": "logic_board",
    "gpu": "logic_board",
    "no_image": "display",  # najczęstsza tania ścieżka; czasem jednak płyta
    "case_damage": "housing",
    "missing_storage": "storage",
    "peripherals": "small_parts",
    "overheating": "fan",
}

# usterka dawcy → części, które przez nią NIE nadają się do przełożenia
FAULT_DAMAGES: dict[str, set[str]] = {
    "screen_broken": {"display"},
    "backlight": {"display"},
    "no_image": {"display"},
    "keyboard": {"top_case"},
    "battery": {"battery"},
    "trackpad": {"trackpad"},
    "charging": {"io_board"},
    "no_power": {"logic_board"},
    "no_boot": {"storage"},
    "liquid_damage": {"logic_board", "top_case", "io_board"},
    "gpu": {"logic_board"},
    "case_damage": {"housing"},
    "missing_storage": {"storage"},
    "peripherals": {"small_parts"},
    "overheating": {"fan"},
}

PART_NAMES: dict[str, str] = {
    "display": "matryca / klapa",
    "top_case": "top case z klawiaturą",
    "battery": "bateria",
    "trackpad": "gładzik",
    "io_board": "płytka I/O / port ładowania",
    "logic_board": "płyta główna",
    "housing": "elementy obudowy",
    "storage": "dysk",
    "ram": "pamięć RAM (moduł)",
    "small_parts": "drobne podzespoły",
    "fan": "wentylator",
}

REMOVABLE = {"removable", "proprietary"}

HARDWARE_LABELS = {
    "soldered": "wlutowany w płytę główną",
    "removable": "wymienny (standardowe złącze)",
    "proprietary": "wymienny (złącze Apple – do dysku M.2 potrzebna przejściówka)",
    "varies": "zależy od rocznika / wersji – sprawdź",
}

# usterka, z której katalogu bierzemy orientacyjny koszt części
PART_VALUE_FAULT = {
    "display": "screen_broken",
    "top_case": "keyboard",
    "battery": "battery",
    "trackpad": "trackpad",
    "io_board": "charging",
    "housing": "case_damage",
    "small_parts": "peripherals",
    "fan": "overheating",
}

# Części bez odpowiadającej usterki w katalogu – ułamek ceny sprawnego egzemplarza (do kalibracji).
# Płyta jako część (sprawna, odblokowana) to zwykle ponad 1/3 wartości całego komputera.
PART_VALUE_RATIO = {
    "logic_board": (0.35, 0.60),
    "storage": (0.04, 0.12),
    "ram": (0.03, 0.08),
}


def part_value(model: AppleModel | None, part: str, catalog: Catalog) -> tuple[float, float] | None:
    """Orientacyjna cena części kupionej osobno (używana)."""
    if not model:
        return None
    if part in PART_VALUE_RATIO:
        ratio = PART_VALUE_RATIO[part]
    elif part in PART_VALUE_FAULT:
        ratio = catalog.faults[PART_VALUE_FAULT[part]].parts_ratio
    else:
        return None
    return ratio[0] * model.working[0], ratio[1] * model.working[1]


def has_paired_touch_id(model: AppleModel | None) -> bool:
    """T2 i Apple Silicon: czujnik Touch ID jest sparowany z płytą (Secure Enclave)."""
    return bool(model) and model.chip != "intel" and model.family in ("macbook_air", "macbook_pro")


def hardware(model: AppleModel | None, a_number: str | None) -> dict:
    """Czy RAM i dysk są osobnymi częściami – ważne dla dawców, rozbudowy i odzysku danych."""
    ram = model.ram if model else "varies"
    storage = model.storage_for(a_number) if model else "varies"
    return {
        "ram": {"type": ram, "label": HARDWARE_LABELS[ram], "removable": ram in REMOVABLE},
        "storage": {"type": storage, "label": HARDWARE_LABELS[storage], "removable": storage in REMOVABLE},
    }


def separable_parts(model: AppleModel | None, a_number: str | None) -> set[str]:
    """Części, które fizycznie da się wyjąć jako osobny element."""
    parts = set(PART_NAMES)
    hw = hardware(model, a_number)
    if not hw["ram"]["removable"]:
        parts.discard("ram")
    if not hw["storage"]["removable"]:
        parts.discard("storage")
    if model and model.fanless:
        parts.discard("fan")
    return parts


@dataclass
class Unit:
    """Minimalny opis egzemplarza potrzebny do dopasowania (niezależny od ORM – łatwy w testach)."""

    id: int
    title: str
    model_key: str | None
    a_number: str | None
    faults: list[str]
    icloud_lock: str
    price: float | None
    url: str | None = None
    verdict: str | None = None


@dataclass
class Match:
    unit: Unit  # dawca
    recipient: Unit
    covers: list[str]
    missing: list[str]
    parts_value_min: float
    parts_value_max: float
    donor_cost: float | None
    net_min: float | None
    net_max: float | None
    warnings: list[str] = field(default_factory=list)


def needed_parts(faults: list[str]) -> list[str]:
    return sorted({FAULT_NEEDS[f] for f in faults if f in FAULT_NEEDS})


def _damaged(unit: Unit) -> set[str]:
    return set().union(*(FAULT_DAMAGES.get(f, set()) for f in unit.faults)) if unit.faults else set()


def usable_parts(donor: Unit, catalog: Catalog | None = None) -> set[str]:
    catalog = catalog or load_catalog()
    usable = separable_parts(catalog.by_key(donor.model_key), donor.a_number) - _damaged(donor)
    if donor.icloud_lock == "yes":
        usable.discard("logic_board")  # płyta jest związana z kontem / Secure Enclave
    return usable


def inventory(unit: Unit, catalog: Catalog | None = None) -> list[dict]:
    """Z jakich części ten egzemplarz może być dawcą – ze stanem i orientacyjną wartością."""
    catalog = catalog or load_catalog()
    model = catalog.by_key(unit.model_key)
    hw = hardware(model, unit.a_number)
    damaged = _damaged(unit)
    out = []
    exists = separable_parts(model, unit.a_number) | {"ram", "storage"}  # RAM/dysk pokazujemy zawsze
    for part, name in PART_NAMES.items():
        if part not in exists:
            continue  # np. wentylator w modelu bez wentylatora
        item = {"part": part, "name": name, "value_min": None, "value_max": None, "note": None}
        if part in ("ram", "storage") and not hw[part]["removable"]:
            item["status"] = "integrated"
            item["note"] = hw[part]["label"]
        elif part in damaged:
            item["status"] = "damaged"
        elif part == "logic_board" and unit.icloud_lock == "yes":
            item["status"] = "locked"
            item["note"] = "blokada iCloud – płyta bezużyteczna jako część"
        elif part == "logic_board" and unit.icloud_lock == "unknown":
            item["status"] = "check"
            item["note"] = "użyteczna tylko, jeśli egzemplarz jest wylogowany z iCloud – dopytaj"
        elif not unit.faults:
            item["status"] = "unknown"
            item["note"] = "usterka nieznana"
        else:
            item["status"] = "ok"
        if part in ("ram", "storage") and hw[part]["removable"] and item["note"] is None:
            item["note"] = hw[part]["label"]
        if part == "logic_board" and item["status"] != "damaged":
            extras = []
            if not hw["ram"]["removable"] or not hw["storage"]["removable"]:
                extras.append("razem z wlutowanym RAM/dyskiem")
            if has_paired_touch_id(model):
                extras.append("Touch ID działa tylko z czujnikiem z tej samej płyty")
            if extras:
                item["note"] = "; ".join(filter(None, [item["note"], *extras]))
        value = part_value(model, part, catalog)
        if value and item["status"] in ("ok", "unknown", "check"):
            item["value_min"], item["value_max"] = round(value[0]), round(value[1])
        out.append(item)
    order = {"ok": 0, "unknown": 1, "check": 2, "locked": 3, "integrated": 4, "damaged": 5}
    return sorted(out, key=lambda i: order[i["status"]])


def _part_value(recipient: Unit, part: str, catalog: Catalog) -> tuple[float, float]:
    """Ile kosztowałaby część kupiona osobno (ta sama tabela co w liście części do odzysku)."""
    return part_value(catalog.by_key(recipient.model_key), part, catalog) or (0.0, 0.0)


def match(recipient: Unit, donor: Unit, catalog: Catalog | None = None) -> Match | None:
    catalog = catalog or load_catalog()
    if donor.id == recipient.id or not recipient.model_key or donor.model_key != recipient.model_key:
        return None
    needs = needed_parts(recipient.faults)
    if not needs:
        return None
    usable = usable_parts(donor, catalog)
    covers = [p for p in needs if p in usable]
    if not covers:
        return None

    vmin = sum(_part_value(recipient, p, catalog)[0] for p in covers)
    vmax = sum(_part_value(recipient, p, catalog)[1] for p in covers)
    cost = donor.price + get_settings().shipping_cost_pln if donor.price is not None else None

    warnings = []
    if recipient.a_number and donor.a_number and recipient.a_number != donor.a_number:
        warnings.append(f"Inny numer A ({donor.a_number} vs {recipient.a_number}) – sprawdź zgodność części")
    if not donor.faults:
        warnings.append("Usterka dawcy nieznana – stan części niepewny")
    if donor.icloud_lock == "yes":
        warnings.append("Dawca z blokadą iCloud – tylko części poza płytą")
    if "display" in covers:
        warnings.append("Matryca z innego egzemplarza: możliwa utrata True Tone bez kalibracji")
    if "logic_board" in covers:
        if donor.icloud_lock == "unknown":
            warnings.append("Płyta tylko jeśli dawca jest wylogowany z iCloud – dopytaj przed zakupem")
        if has_paired_touch_id(catalog.by_key(recipient.model_key)):
            warnings.append("Po wymianie płyty Touch ID zadziała tylko z czujnikiem z dawcy")

    return Match(
        unit=donor,
        recipient=recipient,
        covers=covers,
        missing=[p for p in needs if p not in usable],
        parts_value_min=round(vmin),
        parts_value_max=round(vmax),
        donor_cost=cost,
        net_min=round(round(vmin) - cost) if cost is not None else None,
        net_max=round(round(vmax) - cost) if cost is not None else None,
        warnings=warnings,
    )


def rank(matches: list[Match]) -> list[Match]:
    """Najpierw najwięcej pokrytych części, potem największa oszczędność."""
    return sorted(matches, key=lambda m: (-len(m.covers), -(m.net_max if m.net_max is not None else -1e9)))
