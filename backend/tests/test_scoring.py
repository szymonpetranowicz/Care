from app.config import Settings
from app.questions.generator import build_question
from app.schemas import ExtractedDevice
from app.scoring.engine import assess

S = Settings(hourly_rate_pln=50, shipping_cost_pln=25, min_profit_pln=200, llm_enabled=False)


def screen_m1(**kw):
    base = {
        "family": "macbook_air", "model_key": "mba_13_m1", "chip": "m1",
        "icloud_lock": "no", "powers_on": "yes", "faults": ["screen_broken"],
    }
    return ExtractedDevice(**{**base, **kw})


def test_cheap_m1_with_broken_screen_is_buy():
    # realna cena sprzedaży M1 8/256 po naprawie ~1450–1950 zł (rynek 2026-11)
    r = assess(screen_m1(), price=600, settings=S)
    assert r.verdict == "buy"
    assert r.difficulty == "medium"
    assert (r.expected_profit_min + r.expected_profit_max) / 2 >= 200


def test_overpriced_is_skip():
    r = assess(screen_m1(), price=2500, settings=S)
    assert r.verdict == "skip"


def test_icloud_locked_cheap_is_donor():
    r = assess(screen_m1(icloud_lock="yes"), price=300, settings=S)
    assert r.verdict == "donor"
    assert r.difficulty == "blocked"


def test_icloud_locked_expensive_is_skip():
    r = assess(screen_m1(icloud_lock="yes"), price=1500, settings=S)
    assert r.verdict == "skip"


def test_unknown_icloud_asks():
    r = assess(screen_m1(icloud_lock="unknown"), price=900, settings=S)
    assert r.verdict == "ask"
    assert "icloud_lock" in r.missing_fields


def test_board_level_is_high_difficulty():
    r = assess(screen_m1(faults=["liquid_damage", "no_power"], powers_on="no"), price=600, settings=S)
    assert r.difficulty == "high"
    assert r.success_probability < 0.45  # zalanie + objaw liczone jako jedna naprawa płyty


def test_question_prioritizes_icloud_and_limits_count():
    text, fields = build_question(
        "MacBook", ["price", "firmware_lock", "fault_description", "powers_on", "model", "icloud_lock"]
    )
    assert fields[0] == "icloud_lock"
    assert len(fields) == 4
    assert "iCloud" in text
    assert "MacBook" not in text  # rozmowa dotyczy ogłoszenia – nie powtarzamy tytułu
    assert "ogłoszen" not in text
    assert text.splitlines()[1].startswith("1. ")


def test_no_model_and_no_hints_is_not_priced():
    r = assess(ExtractedDevice(family="macbook_pro", faults=["screen_broken"], icloud_lock="no"), 500, S)
    assert r.verdict == "ask"
    assert r.expected_profit_min is None and r.resale_min is None and r.parts_cost_min is None
    assert r.difficulty == "medium"  # trudność znana z usterki, mimo braku wyceny


def test_family_and_year_give_range_over_matching_models():
    dev = ExtractedDevice(family="macbook_pro", year=2020, faults=["screen_broken"], icloud_lock="no",
                          powers_on="yes")
    r = assess(dev, 500, S)
    # MBP 13" 2020 Intel (900–1250) i MBP 13" M1/M2 (2100–2900)
    assert (r.resale_min, r.resale_max) == (900, 2900)
    assert any("Model niepewny" in x for x in r.reasons)
    assert r.expected_profit_min is not None



def test_working_mac_is_resale_not_unknown_fault():
    dev = ExtractedDevice(model_key="mba_13_m1", family="macbook_air", icloud_lock="no", powers_on="yes")
    r = assess(dev, 1000, S)
    assert r.difficulty == "low" and r.success_probability == 1.0
    assert "fault_description" not in r.missing_fields
    assert any("Sprawny egzemplarz" in x for x in r.reasons)
    assert r.verdict in ("buy", "maybe")


def test_sprawny_word_means_powers_on():
    from app.extraction.rules import extract_with_rules

    assert extract_with_rules("MacBook Air M1 w pełni sprawny", "").powers_on == "yes"
    assert extract_with_rules("MacBook Air M1 niesprawny", "").powers_on != "yes"
    assert extract_with_rules("MacBook Air M1", "laptop nie jest sprawny").powers_on != "yes"
