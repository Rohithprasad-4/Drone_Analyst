import pytest

from analyst.parser import find_zone, parse_frame, parse_location


def one(text):
    dets = parse_frame(text).detections
    assert len(dets) == 1, dets
    return dets[0]


def test_assignment_example_blue_truck_at_gate():
    d = one("Frame 1: blue truck at gate")
    assert (d.kind, d.label, d.color, d.zone) == ("vehicle", "truck", "blue", "main gate")


def test_assignment_example_make_and_model():
    d = one("Blue Ford F150 spotted at garage")
    assert (d.label, d.color, d.make, d.model, d.zone) == ("truck", "blue", "ford", "f150", "garage")
    assert d.name() == "Blue Ford F150"


def test_model_with_hyphen_and_pickup_noun():
    d = one("blue Ford F-150 pickup leaving driveway")
    assert (d.label, d.model, d.action, d.zone) == ("truck", "f150", "exits", "driveway")


def test_pickup_is_a_truck():
    assert one("A red pickup near the garage").label == "truck"


def test_person_with_clothing_and_zone():
    d = one("A person in a red jacket near the main gate")
    assert d.kind == "person" and d.attrs == ("red jacket",) and d.zone == "main gate"


def test_each_object_gets_its_own_zone():
    dets = parse_frame("a person at the main gate and a white van at the garage").detections
    assert [(d.label, d.zone) for d in dets] == [("person", "main gate"), ("van", "garage")]


def test_shared_zone_applies_to_both():
    dets = parse_frame("A person and a white van near the garage").detections
    assert [(d.label, d.zone) for d in dets] == [("person", "garage"), ("van", "garage")]


def test_counts():
    d = one("Two people walking along the fence line")
    assert d.count == 2 and d.action == "walking" and d.zone == "fence line"


def test_negation_is_ignored():
    dets = parse_frame("No vehicles, one person at the gate").detections
    assert [d.label for d in dets] == ["person"]


@pytest.mark.parametrize("text", ["Driveway empty, no activity", "Gate closed", "Garage quiet"])
def test_empty_frames_are_empty_not_unparsed(text):
    r = parse_frame(text)
    assert r.empty and not r.unparsed and not r.detections


@pytest.mark.parametrize("text", ["Lights flickering at the garage", "Unclear shape near the fence"])
def test_unreadable_frames_are_flagged_not_guessed(text):
    r = parse_frame(text)
    assert r.unparsed and not r.detections


def test_gate_left_open_is_a_state():
    d = one("The side gate is left open")
    assert (d.kind, d.label, d.zone) == ("state", "gate_open", "side gate")


def test_actions():
    assert one("Person loitering near the main gate").action == "loitering"
    assert one("Masked person climbing the fence").action == "climbing"
    assert one("A man lying on the ground near the driveway").action == "down"


def test_zone_helpers():
    assert parse_location("gate") == "main gate"
    assert parse_location("Docking Station") == "dock"
    assert find_zone("what happened near the back door?") == "back door"
