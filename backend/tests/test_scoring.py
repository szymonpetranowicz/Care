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
    r = assess(screen_m1(), price=900, settings=S)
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
