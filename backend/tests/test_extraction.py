from app.extraction.rules import extract_with_rules


def test_m1_air_broken_screen_logged_out():
    d = extract_with_rules(
        "MacBook Air M1 zbity ekran",
        "Sprzedam MacBooka Air M1 8GB RAM 256GB SSD. Matryca pęknięta po upadku, poza tym komputer "
        "działa na zewnętrznym monitorze. Wylogowany z iCloud, bez blokad. Bateria nie wymaga wymiany.",
    )
    assert d.family == "macbook_air"
    assert d.model_key == "mba_13_m1"
    assert d.chip == "m1"
    assert d.ram_gb == 8
    assert d.storage_gb == 256
    assert d.icloud_lock == "no"
    assert d.powers_on == "yes"
    assert d.faults == ["screen_broken"]


def test_a_number_and_liquid_without_diacritics():
    d = extract_with_rules(
        "macbook pro 16 zalany na czesci",
        "Model A2141, zalany kawa, nie wlacza sie. Zablokowany na iCloud poprzedniego wlasciciela.",
    )
    assert d.a_number == "A2141"
    assert d.model_key == "mbp_16_2019"
    assert d.icloud_lock == "yes"
    assert d.powers_on == "no"
    assert {"liquid_damage", "no_power"} <= set(d.faults)
    assert d.is_for_parts


def test_negations_are_respected():
    d = extract_with_rules(
        "MacBook Pro 13 2017",
        "Nigdy nie był zalany. Ekran nie jest zbity. Klawiatura nie działa – kilka klawiszy się zacina.",
    )
    assert "liquid_damage" not in d.faults
    assert "screen_broken" not in d.faults
    assert "keyboard" in d.faults


def test_double_negation_icloud():
    d = extract_with_rules("MacBook Air", "Niestety nie jest wylogowany z iCloud.")
    assert d.icloud_lock == "yes"


def test_unrelated_bez_does_not_unlock():
    d = extract_with_rules("MacBook Pro", "Sprzedam bez ładowarki, zablokowany na iCloud.")
    assert d.icloud_lock == "yes"


def test_unknown_when_not_mentioned():
    d = extract_with_rules("Laptop Apple uszkodzony", "Nie wiem co mu jest.")
    assert d.icloud_lock == "unknown"
    assert d.model_key is None


def test_model_resolved_from_year_and_screen():
    d = extract_with_rules(
        "Macbook pro 2019 16 cali uszkodzony",
        "Coś się wylało na klawiaturę, nic nie reaguje na ładowarkę. i9, 16 gb, dysk 1tb.",
    )
    assert d.model_key == "mbp_16_2019"
    assert d.ram_gb == 16
    assert d.storage_gb == 1024


def _device(**kw):
    from app.schemas import ExtractedDevice

    base = {"family": "macbook_pro", "faults": ["liquid_damage", "no_power"], "powers_on": "no"}
    return ExtractedDevice(**{**base, **kw})


def test_notes_override_model_locks_and_negate_faults():
    from app.extraction.notes import apply_user_notes

    d = apply_user_notes(
        _device(), "To model A2338. Nie był zalany, włącza się. Wylogowany z iCloud.", llm_faults=None
    )
    assert d.model_key == "mbp_13_m1_m2"
    assert d.a_number == "A2338"
    assert d.icloud_lock == "no"
    assert d.powers_on == "yes"
    assert "liquid_damage" not in d.faults
    assert "no_power" not in d.faults


def test_notes_add_fault_and_trust_llm_list():
    from app.extraction.notes import apply_user_notes

    d = apply_user_notes(_device(faults=["screen_broken"]), "Ekran cały, ale klawiatura nie działa.", ["keyboard"])
    assert d.faults == ["keyboard"]


def test_empty_notes_change_nothing():
    from app.extraction.notes import apply_user_notes

    dev = _device()
    assert apply_user_notes(dev, "   ", None) == dev


def test_typographic_inch_marks_and_decimal_sizes():
    from app.extraction.rules import extract_with_rules

    assert extract_with_rules("MacBook Pro 13” 2017 Touch Bar", "").model_key == "mbp_13_2016_2017"
    assert extract_with_rules("MacBook Air M4 13,6″ 16 GB RAM", "rok 2025").model_key == "mba_13_m4"
    assert extract_with_rules('MacBook Pro 14,2" (2024) M4 Max', "").model_key == "mbp_14_m4pro"
    assert extract_with_rules("MacBook Pro 13 2018 i5 8GB", "").model_key == "mbp_13_2018_2019"


def test_old_a_numbers():
    from app.extraction.rules import extract_with_rules

    assert extract_with_rules("Macbook Pro A1286", "").model_key == "mbp_15_2008_2012"
    assert extract_with_rules("Apple macbook air a1304", "").model_key == "mba_13_2008_2009"


def test_unknown_size_gives_guessed_model_and_asks():
    from app.extraction.rules import extract_with_rules
    from app.scoring.engine import assess

    d = extract_with_rules("MacBook Pro 2017 TouchBar", "ekran zbity, iCloud wylogowany")
    assert d.model_key == "mbp_13_2016_2017" and d.model_guessed
    assert "model" in assess(d, 500).missing_fields


def test_buy_requests_are_detected():
    from app.extraction.rules import is_buy_request

    assert is_buy_request("Skup uszkodzonych i sprawnych iphone i urządzeń apple macbook")
    assert is_buy_request("Skup Apple MacBook Apple Laptop IPhone Telefon Warszawa")
    assert is_buy_request("Kupię MacBooka uszkodzonego")
    assert is_buy_request("Apple MacBook", "Opis Skup / Kupie Apple MacBook - sprawne - uszkodzone")
    # sprzedaż – także ze sklepową stopką "skupujemy telefony" i z możliwą zamianą
    assert not is_buy_request("Laptop Apple MacBook Air 13,3\" (2020) M1", "Sprzedaż... skupujemy nowe i używane telefony.")
    assert not is_buy_request("Sprzedam 2 sztuki MacBook możliwość zamiany na telefon")
    assert not is_buy_request("MacBook Pro 2017 kupiony w salonie, zbity ekran")


def test_auto_import_filter():
    from app.extraction.rules import looks_like_damaged_mac

    assert looks_like_damaged_mac("MacBook Air M1 zbity ekran")
    assert looks_like_damaged_mac("MacBook Pro 2017", "Sprzedam na części, nie włącza się")
    assert looks_like_damaged_mac("Macbook Pro uszkodzony")
    assert not looks_like_damaged_mac("MacBook Air M2 stan idealny", "Bateria 98%, bez rys")
    assert not looks_like_damaged_mac("Ładowarka 61W USB-C", "do macbook, uszkodzony kabel")
    assert not looks_like_damaged_mac("Laptop Lenovo uszkodzony")


def test_lock_false_positives_from_real_listings():
    from app.extraction.rules import detect_lock
    from app.text import fold

    t39 = fold(
        "Konto iCloud / blokady: brak jakiejkolwiek blokady iCloud / Activation Lock. Urządzenie jest "
        "całkowicie odblokowane i gotowe do zalogowania nowego konta Apple ID po ewentualnej naprawie."
    )
    assert detect_lock(t39, "icloud_lock") == "no"
    t114 = fold(
        "Blokady: komputer reaguje na zasilanie, ale ze względu na brak możliwości zalogowania i sprawdzenia, "
        "stan blokad iCloud / EFI / MDM na płycie głównej jest mi nieznany."
    )
    assert detect_lock(t114, "icloud_lock") == "unknown"
    assert detect_lock(t114, "mdm_lock") == "unknown"
    # prawdziwe blokady nadal wykrywane
    assert detect_lock(fold("MacBook ma blokadę iCloud, nie jest przeznaczony do korzystania."), "icloud_lock") == "yes"
    assert detect_lock(fold("Urządzenie jest objęte blokadą aktywacji (Activation Lock)."), "icloud_lock") == "yes"
    assert detect_lock(fold("Jest zalogowany na konto iCloud poprzedniego właściciela"), "icloud_lock") == "yes"


def test_lock_merge_conflicts():
    from app.extraction.llm import merge_lock

    assert merge_lock("no", "yes") == "unknown"
    assert merge_lock("yes", "no") == "yes"
    assert merge_lock("unknown", "yes") == "yes"
    assert merge_lock("no", "unknown") == "no"


def test_logged_out_phrasings():
    from app.extraction.rules import detect_lock
    from app.text import fold

    assert detect_lock(fold("Laptop wylogowany ze wszystkich kont, gotowy do użytkowania."), "icloud_lock") == "no"
    assert detect_lock(
        fold("Przed sprzedażą wyloguję urządzenie z Apple ID i wyłączę funkcję Znajdź mój Mac."), "icloud_lock"
    ) == "no"


def test_llm_lock_ignored_without_mention():
    from app.extraction.llm import LlmExtraction, merge
    from app.schemas import ExtractedDevice

    llm = LlmExtraction(icloud_lock="no", mdm_lock="no")
    text = "MacBook Pro 2016 16/1TB. Paski na ekranie, na zewnętrznym monitorze działa."
    out = merge(ExtractedDevice(), llm, text)
    assert out.icloud_lock == "unknown" and out.mdm_lock == "unknown"
    out = merge(ExtractedDevice(), llm, text + " iCloud wylogowany.")
    assert out.icloud_lock == "no"
