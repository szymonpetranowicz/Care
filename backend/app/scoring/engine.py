"""Ocena opłacalności i trudności naprawy (wersja regułowa).

Oczekiwany zysk = P(sukces) × cena_sprzedaży + (1 − P) × wartość_jako_dawca
                − cena_zakupu − wysyłka − części − robocizna

Liczymy przedział [pesymistycznie, optymistycznie], bo dane z ogłoszeń są niepełne.
Werdykt "buy", gdy środek przedziału przekracza min_profit_pln; "maybe", gdy tylko optymistyczny > 0.
Wersja ML (gdy uzbiera się tabela `outcomes`) dostanie ten sam interfejs i inną `scoring_version`.
"""

from app.config import Settings, get_settings
from app.knowledge.catalog import DIFFICULTY_ORDER, Catalog, load_catalog
from app.schemas import AssessmentResult, ExtractedDevice

SCORING_VERSION = "rules-v1"
FALLBACK = {"working": [800, 3000], "donor": [200, 600]}
DIAGNOSIS_HOURS = 0.5
BOARD_EXTRA_HOURS = 1.0
BOARD_EXTRA_PENALTY = 0.9
HIDDEN_DAMAGE_FACTOR = 0.85  # nieznany stan zasilania = ryzyko ukrytej usterki płyty

# Hasło firmware na Intelu to nie wyrok, ale wymaga przeprogramowania kości EFI (lutowanie)
FIRMWARE_LOCK = {"difficulty": "high", "hours": 2.0, "success": 0.85, "parts": (20.0, 60.0)}


def missing_fields(device: ExtractedDevice, price: float | None, catalog: Catalog) -> list[str]:
    model = catalog.by_key(device.model_key)
    missing = []
    if price is None:
        missing.append("price")
    if model is None:
        missing.append("model")
    if device.icloud_lock == "unknown" and device.mdm_lock != "yes":
        missing.append("icloud_lock")
    if device.chip and device.chip.startswith("intel") and device.firmware_lock == "unknown":
        missing.append("firmware_lock")
    if device.powers_on == "unknown":
        missing.append("powers_on")
    if not device.faults:
        missing.append("fault_description")
    if "liquid_damage" in device.faults:
        missing.append("liquid_details")
    return missing


def assess(
    device: ExtractedDevice, price: float | None, settings: Settings | None = None
) -> AssessmentResult:
    s = settings or get_settings()
    catalog = load_catalog()
    model = catalog.by_key(device.model_key)
    reasons: list[str] = []
    confidence = 1.0

    if model:
        ref = {"working": model.working, "donor": model.donor}
        reasons.append(f"Model: {model.name}")
    elif device.family in catalog.family_defaults:
        ref = catalog.family_defaults[device.family]
        confidence -= 0.2
        reasons.append(f"Nie rozpoznano dokładnego modelu – przyjęto widełki dla rodziny {device.family}")
    else:
        ref = FALLBACK
        confidence -= 0.35
        reasons.append("Nie rozpoznano modelu ani rodziny – szerokie widełki cenowe")

    resale_min, resale_max = map(float, ref["working"])
    donor_min, donor_max = map(float, ref["donor"])
    missing = missing_fields(device, price, catalog)

    base = {
        "scoring_version": SCORING_VERSION,
        "resale_min": resale_min,
        "resale_max": resale_max,
        "donor_value_min": donor_min,
        "donor_value_max": donor_max,
        "missing_fields": missing,
    }

    # --- blokady wykluczające sprzedaż jako sprawny ---
    if device.icloud_lock == "yes" or device.mdm_lock == "yes":
        reasons.append("Blokada iCloud/MDM – egzemplarz ma wartość wyłącznie jako dawca części")
        if price is None:
            return AssessmentResult(**base, verdict="ask", difficulty="blocked", confidence=0.3, reasons=reasons)
        cost = price + s.shipping_cost_pln
        verdict = "donor" if cost < donor_min else "skip"
        if verdict == "skip":
            reasons.append(f"Cena {price:.0f} zł przewyższa wartość części ({donor_min:.0f}–{donor_max:.0f} zł)")
        return AssessmentResult(
            **base,
            verdict=verdict,
            difficulty="blocked",
            confidence=round(max(confidence, 0.05), 2),
            expected_profit_min=round(donor_min - cost),
            expected_profit_max=round(donor_max - cost),
            reasons=reasons,
        )

    # --- usterki ---
    parts_min = parts_max = 0.0
    hours = DIAGNOSIS_HOURS
    p_success = 1.0
    difficulty = "unknown" if not device.faults else "low"
    board_faults = []
    for key in device.faults:
        f = catalog.faults.get(key)
        if not f:
            continue
        if DIFFICULTY_ORDER[f.difficulty] > DIFFICULTY_ORDER[difficulty]:
            difficulty = f.difficulty
        reasons.append(f"Usterka: {f.name} (trudność: {f.difficulty}, szansa ~{f.success:.0%})")
        if f.difficulty == "high":
            board_faults.append(f)
            continue
        parts_min += f.parts_ratio[0] * resale_min
        parts_max += f.parts_ratio[1] * resale_max
        hours += f.labor_hours
        p_success *= f.success

    # Usterki płyty to zwykle jeden problem z kilkoma objawami (zalanie → nie włącza się),
    # więc liczymy je jako jedną naprawę: najgorszy przypadek + kara za każdy dodatkowy objaw.
    if board_faults:
        extra = len(board_faults) - 1
        parts_min += max(f.parts_ratio[0] for f in board_faults) * resale_min
        parts_max += max(f.parts_ratio[1] for f in board_faults) * resale_max
        hours += max(f.labor_hours for f in board_faults) + extra * BOARD_EXTRA_HOURS
        p_success *= min(f.success for f in board_faults) * BOARD_EXTRA_PENALTY**extra

    if device.firmware_lock == "yes":
        parts_min += FIRMWARE_LOCK["parts"][0]
        parts_max += FIRMWARE_LOCK["parts"][1]
        hours += FIRMWARE_LOCK["hours"]
        p_success *= FIRMWARE_LOCK["success"]
        difficulty = "high"
        reasons.append("Hasło firmware (EFI) – wymaga przeprogramowania kości")

    if not device.faults:
        confidence -= 0.2
        p_success *= 0.6
        reasons.append("Nie udało się ustalić usterki – duża niepewność")
    if device.powers_on == "unknown" and "no_power" not in device.faults:
        p_success *= HIDDEN_DAMAGE_FACTOR
        confidence -= 0.1
    if device.icloud_lock == "unknown":
        confidence -= 0.25
        reasons.append("Nieznany status iCloud – kluczowe pytanie do sprzedającego")

    for key in device.faults:
        if model and key in model.known_issues:
            reasons.append(f"Znana przypadłość tego modelu: {catalog.faults[key].name}")

    labor_cost = hours * s.hourly_rate_pln
    result = dict(
        **base,
        difficulty=difficulty,
        parts_cost_min=round(parts_min),
        parts_cost_max=round(parts_max),
        labor_hours=round(hours, 1),
        success_probability=round(p_success, 2),
    )

    if price is None:
        reasons.append("Brak ceny w ogłoszeniu")
        return AssessmentResult(**result, verdict="ask", confidence=0.2, reasons=reasons)

    cost = price + s.shipping_cost_pln + labor_cost
    ev_min = p_success * resale_min + (1 - p_success) * donor_min - cost - parts_max
    ev_max = p_success * resale_max + (1 - p_success) * donor_max - cost - parts_min
    confidence = round(min(max(confidence, 0.05), 1.0), 2)

    critical_missing = {"model", "icloud_lock"} & set(missing) or (
        "powers_on" in missing and "fault_description" in missing
    )
    cheap_donor = price + s.shipping_cost_pln < donor_min
    if cheap_donor:
        reasons.append(f"Cena poniżej wartości części ({donor_min:.0f}+ zł) – opłaca się nawet jako dawca")

    if critical_missing:
        verdict = "ask" if ev_max > 0 or cheap_donor else "skip"
    elif (ev_min + ev_max) / 2 >= s.min_profit_pln:
        verdict = "buy"
    elif ev_max > 0:
        verdict = "maybe"
    elif cheap_donor:
        verdict = "donor"
    else:
        verdict = "skip"

    return AssessmentResult(
        **result,
        verdict=verdict,
        confidence=confidence,
        expected_profit_min=round(ev_min),
        expected_profit_max=round(ev_max),
        reasons=reasons,
    )
