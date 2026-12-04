import pytest


def rules(a):
    return [(x.rule, x.title) for x in a.alerts]


def names(a):
    return [x.rule for x in a.alerts]


def test_alert_raised_at_midnight_with_assignment_wording(run):
    a = run("00:00 Person standing near the main gate\n00:00:30 Person standing near the main gate\n"
            "00:01 Person standing near the main gate")
    assert ("loitering", "Person loitering at main gate, 00:01.") in rules(a)
    assert "night_presence" in names(a)


def test_loiter_threshold_is_exact(run):
    just_under = run("00:00:00 Person standing near the main gate\n00:00:59 Person standing near the main gate")
    at_limit = run("00:00:00 Person standing near the main gate\n00:01:00 Person standing near the main gate")
    assert "loitering" not in names(just_under)
    assert "loitering" in names(at_limit)


def test_daytime_loitering_is_lower_severity(run):
    a = run("12:00:00 Person standing near the main gate\n12:01:00 Person standing near the main gate")
    (alert,) = [x for x in a.alerts if x.rule == "loitering"]
    assert alert.severity == "medium"
    assert "night_presence" not in names(a)


def test_night_window_wraps_past_midnight(run):
    assert "night_presence" in names(run("23:00 Person near the main gate"))
    assert "night_presence" in names(run("04:59 Person near the main gate"))
    assert "night_presence" not in names(run("05:00 Person near the main gate"))
    assert "night_presence" not in names(run("21:59 Person near the main gate"))


def test_guard_is_not_an_alert(run):
    a = run("00:00 Guard standing near the main gate\n00:02 Guard standing near the main gate")
    assert a.alerts == []


def test_unknown_vehicle_returning_alerts_but_known_vehicle_does_not(run):
    frames = "08:15 {} enters the driveway\n08:20 {} leaving the driveway\n15:00 {} enters the driveway"
    stranger = run(frames.format(*["Blue Ford F150"] * 3))
    resident = run(frames.format(*["White Toyota Camry"] * 3), known_vehicles=("white toyota camry",))
    assert names(stranger) == ["repeat_vehicle"]
    assert resident.alerts == []


def test_restricted_zone_alerts_in_daylight(run):
    assert "restricted_zone" in names(run("14:00 A person near the back door"))
    assert "restricted_zone" not in names(run("14:00 A person near the driveway"))


def test_smoke_raises_one_alert_not_one_per_frame(run):
    a = run("14:20 Smoke rising near the garage\n14:21 Smoke still rising near the garage")
    assert names(a) == ["fire_or_smoke"] and a.alerts[0].severity == "critical"


def test_every_alert_has_a_recommendation(run):
    a = run("02:10 Masked person climbing the fence\n23:30 The side gate is left open")
    assert a.alerts and all(x.recommendation for x in a.alerts)


def test_open_gate_only_matters_at_night(run):
    assert names(run("12:00 The side gate is left open")) == []
    assert names(run("23:30 The side gate is left open")) == ["gate_open_night"]


def test_person_down_is_critical(run):
    a = run("16:30 A man lying on the ground near the driveway")
    assert [(x.rule, x.severity) for x in a.alerts] == [("person_down", "critical")]


# ---- drone health ----------------------------------------------------------------------------
def test_low_then_critical_battery_each_alert_once(run):
    a = run("", telemetry="10:00 location: garage, altitude 30, battery 40\n10:01 location: garage, altitude 30, battery 24\n"
                          "10:02 location: garage, altitude 30, battery 23\n10:03 location: garage, altitude 30, battery 12")
    assert [(x.rule, x.severity) for x in a.alerts] == [("low_battery", "medium"), ("low_battery", "high")]


def test_docked_drone_low_battery_is_not_an_alert(run):
    assert run("", telemetry="10:00 location: dock, altitude 0, battery 10").alerts == []


def test_altitude_ceiling(run):
    a = run("", telemetry="10:00 location: garage, altitude 30\n10:01 location: garage, altitude 130")
    assert names(a) == ["altitude_high"]


def test_telemetry_gap_only_when_airborne(run):
    airborne = run("", telemetry="10:00 location: garage, altitude 30\n10:10 location: garage, altitude 30")
    docked = run("", telemetry="10:00 location: dock, altitude 0\n10:10 location: dock, altitude 0")
    assert names(airborne) == ["telemetry_gap"]
    assert docked.alerts == []


def test_drone_that_goes_silent_before_video_ends(run):
    a = run("10:20 Driveway empty", telemetry="10:00 location: garage, altitude 30, battery 90")
    assert names(a) == ["telemetry_gap"]


def test_repeat_vehicle_alerts_once_not_on_every_later_visit(run):
    frames = "\n".join(f"{h:02d}:00 Blue Ford F150 enters the driveway\n{h:02d}:05 Blue Ford F150 leaving the driveway"
                       for h in (8, 10, 12, 14))
    assert names(run(frames)) == ["repeat_vehicle"]


def test_person_beside_parked_vehicle_is_flagged_with_the_vehicle_named(run):
    a = run("02:00:00 Black car parked at the garage\n"
            "02:00:05 Black car parked at the garage. Person standing near the garage\n"
            "02:00:20 Black car parked at the garage. Person standing near the garage\n"
            "02:00:40 Black car parked at the garage. Person standing near the garage")
    hit = [x for x in a.alerts if x.rule == "person_at_vehicle"]
    assert len(hit) == 1 and "Black car" in hit[0].title


def test_person_alone_does_not_raise_vehicle_alert(run):
    a = run("02:00:05 Person standing near the garage\n02:00:40 Person standing near the garage")
    assert "person_at_vehicle" not in names(a)
