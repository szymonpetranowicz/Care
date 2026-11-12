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
