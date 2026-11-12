from app.donors import Unit, match, usable_parts


def unit(id, faults, icloud="no", price=500.0, model="mba_13_m1", a="A2337"):
    return Unit(id=id, title=f"#{id}", model_key=model, a_number=a, faults=faults, icloud_lock=icloud, price=price)


def test_board_dead_donor_covers_screen():
    recipient = unit(1, ["screen_broken"])
    donor = unit(2, ["liquid_damage", "no_power"], price=400)
    m = match(recipient, donor)
    assert m.covers == ["display"]
    assert m.parts_value_max > 0
    assert m.net_max == m.parts_value_max - (400 + 25)


def test_same_fault_is_not_a_donor():
    assert match(unit(1, ["screen_broken"]), unit(2, ["screen_broken"])) is None


def test_different_model_is_not_a_donor():
    assert match(unit(1, ["screen_broken"]), unit(2, ["no_power"], model="mba_13_m2")) is None


def test_locked_donor_never_gives_logic_board():
    assert "logic_board" not in usable_parts(unit(2, ["screen_broken"], icloud="yes"))
    assert "logic_board" in usable_parts(unit(2, ["screen_broken"], icloud="no"))


def test_board_from_donor_with_unknown_icloud_needs_confirmation():
    from app.donors import inventory

    m = match(unit(1, ["no_power"]), unit(2, ["screen_broken"], icloud="unknown"))
    assert m.covers == ["logic_board"]
    assert any("iCloud" in w for w in m.warnings)
    assert any("Touch ID" in w for w in m.warnings)
    board = next(i for i in inventory(unit(2, ["screen_broken"], icloud="unknown")) if i["part"] == "logic_board")
    assert board["status"] == "check"
    assert board["value_max"] > board["value_min"] > 0


def test_partial_cover_reports_missing_parts():
    recipient = unit(1, ["screen_broken", "keyboard"])
    donor = unit(2, ["keyboard"])
    m = match(recipient, donor)
    assert m.covers == ["display"]
    assert m.missing == ["top_case"]


def test_match_keeps_both_sides():
    r, d = unit(1, ["screen_broken"]), unit(2, ["no_power"])
    m = match(r, d)
    assert m.unit is d and m.recipient is r


def test_soldered_storage_is_not_a_donor_part_but_removable_is():
    from app.donors import inventory

    m1 = {i["part"]: i for i in inventory(unit(1, ["screen_broken"]))}
    assert m1["storage"]["status"] == "integrated"
    assert m1["ram"]["status"] == "integrated"
    assert m1["display"]["status"] == "damaged"
    assert m1["trackpad"]["status"] == "ok" and m1["trackpad"]["value_max"] > 0

    old_air = {i["part"]: i for i in inventory(unit(2, ["no_power"], model="mba_13_2012_2017", a="A1466"))}
    assert old_air["storage"]["status"] == "ok"
    assert "przejściówka" in old_air["storage"]["note"]


def test_storage_depends_on_a_number():
    from app.donors import hardware
    from app.knowledge.catalog import load_catalog

    m = load_catalog().by_key("mbp_13_2016_2017")
    assert hardware(m, "A1708")["storage"]["removable"] is True
    assert hardware(m, "A1706")["storage"]["removable"] is False


def test_fanless_air_has_no_fan_part_and_old_air_is_known():
    from app.donors import inventory
    from app.extraction.rules import extract_with_rules

    assert "fan" not in {i["part"] for i in inventory(unit(1, ["screen_broken"]))}
    assert extract_with_rules("Macbook Air A1369", "").model_key == "mba_13_2010_2011"
