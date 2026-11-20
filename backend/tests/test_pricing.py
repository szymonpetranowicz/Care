from app.config import Settings
from app.knowledge.catalog import load_catalog
from app.pricing import ReferenceStats, config_factor, stats_from_prices
from app.schemas import ExtractedDevice
from app.scoring.engine import assess
from app.vision import PhotoFinding, apply_vision, summarize

S = Settings(hourly_rate_pln=50, shipping_cost_pln=25, min_profit_pln=200, llm_enabled=False)
M1 = load_catalog().by_key("mba_13_m1")  # baza 8 GB / 256 GB


def test_base_config_has_no_adjustment():
    assert config_factor(M1, 8, 256) == (1.0, None)
    assert config_factor(M1, None, None) == (1.0, None)


def test_bigger_config_raises_price():
    factor, reason = config_factor(M1, 16, 512)
    assert abs(factor - 1.13) < 1e-9  # +8% RAM, +5% dysk
    assert "16 GB / 512 GB" in reason


def test_1tb_written_as_1000_counts_as_two_doublings():
    factor, _ = config_factor(M1, 8, 1000)
    assert abs(factor - 1.10) < 1e-9


def test_adjustment_is_capped():
    factor, _ = config_factor(M1, 64, 8000)
    assert factor == 1.40


def test_assess_uses_config():
    dev = ExtractedDevice(model_key="mba_13_m1", family="macbook_air", icloud_lock="no", powers_on="yes",
                          faults=["screen_broken"])
    base = assess(dev, 900, S)
    big = assess(dev.model_copy(update={"ram_gb": 16, "storage_gb": 512}), 900, S)
    assert big.resale_min > base.resale_min
    assert big.expected_profit_max > base.expected_profit_max


def test_reference_stats_need_three_prices():
    assert not stats_from_prices([2000, 2200, 2400]).used
    st = stats_from_prices([2000, 2200, 2400, 2600, 9000, 50])  # 9000 i 50 – odrzucone skrajności
    # kwantyle 20% i 50% z [2000, 2200, 2400, 2600] = 2120 i 2300, × 0,92 = 1950–2116;
    # przedział węższy niż 10% → poszerzony do ±5% wokół środka
    assert st.used and st.count == 4 and (st.min, st.max) == (1932, 2135)


def test_reference_overrides_catalog():
    dev = ExtractedDevice(model_key="mba_13_m1", family="macbook_air", icloud_lock="no", powers_on="yes",
                          faults=["battery"])
    r = assess(dev, 900, S, reference=ReferenceStats(5, 1500, 1700, True))
    assert (r.resale_min, r.resale_max) == (1500, 1700)
    assert any("5 ogłoszeń" in x for x in r.reasons)


def test_vision_a_number_fills_missing_model():
    v = summarize([
        (1, PhotoFinding(shows="spód", model_text="Model A2337", damage=[], description="")),
        (2, PhotoFinding(shows="ekran", model_text=None, damage=["screen_broken"], description="")),
        (3, PhotoFinding(shows="spód", model_text="Model A9999", damage=[], description="")),
    ])
    assert v["a_numbers"] == ["A2337"] and v["unknown_a_numbers"] == ["A9999"]
    dev = apply_vision(ExtractedDevice(), v)
    assert dev.a_number == "A2337" and dev.model_key == "mba_13_m1"
    assert dev.faults == ["screen_broken"]


def test_vision_does_not_override_text_a_number():
    v = {"a_numbers": ["A2338"], "faults": []}
    dev = apply_vision(ExtractedDevice(a_number="A2337", model_key="mba_13_m1"), v)
    assert dev.a_number == "A2337"
    assert "sprawdź" in dev.notes


def test_market_search_detection():
    from app.extraction.rules import is_damage_search, market_device

    assert not is_damage_search("https://www.olx.pl/elektronika/laptopy/q-macbook-air-m1/")
    assert is_damage_search("https://www.olx.pl/oferty/q-macbook-uszkodzony/")
    assert is_damage_search("https://allegro.pl/listing?string=macbook%20na%20cz%C4%99%C5%9Bci")
    assert is_damage_search(None)
    d = market_device("MacBook Air M1 16GB 512GB stan idealny")
    assert d and d.model_key == "mba_13_m1" and d.ram_gb == 16
    assert market_device("MacBook Air M1 zbity ekran") is None
    assert market_device("MacBook Pro 2017") is None  # model niepewny (13" czy 15")


def test_part_titles_are_not_market_prices():
    from app.extraction.rules import looks_like_damaged_mac, market_device

    assert market_device("Macbook Pro TouchBar a1707 15.4” Części") is None
    assert looks_like_damaged_mac("Macbook Pro TouchBar a1707 15.4” Części")
    assert market_device("Apple Macbook Pro M1 a2338 space grey kompletne skrzydło matrycy") is None
    assert market_device("Macbook A1502 Retina części 2 x Topcase gładzik klawiatura ok") is None
    assert market_device("MacBook Air M1 8GB 256GB, bateria 90%, ładowarka") is not None
