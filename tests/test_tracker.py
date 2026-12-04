def visits(a, name_part):
    e = [x for x in a.entities.values() if name_part in x.name()]
    assert len(e) == 1, [x.name() for x in a.entities.values()]
    return e[0].visits


def test_same_truck_twice_in_a_day_is_one_entity_two_visits(run):
    a = run("08:15 Blue Ford F150 enters the main gate\n08:40 Blue Ford F150 leaving the driveway\n"
            "15:40 Blue Ford F150 at the main gate")
    assert len(visits(a, "F150")) == 2


def test_less_detailed_sighting_joins_the_known_entity(run):
    a = run("08:15 Blue Ford F150 at the main gate\n08:16 blue truck parked at the garage")
    assert len(a.entities) == 1


def test_different_colour_is_a_different_vehicle(run):
    a = run("08:15 blue truck at the main gate\n08:16 red truck at the main gate")
    assert len(a.entities) == 2


def test_two_people_in_one_frame_are_two_entities(run):
    a = run("00:00 a person at the main gate and a person at the garage")
    assert len(a.entities) == 2


def test_person_continues_across_frames_then_expires(run):
    a = run("12:00:00 Person at the main gate\n12:00:30 Person at the main gate\n12:10:00 Person at the main gate")
    assert len(a.entities) == 2          # 10 minutes of silence = a new person we cannot link


def test_exit_closes_the_visit(run):
    a = run("08:15 Blue Ford F150 at the main gate\n08:16 Blue Ford F150 leaving the driveway\n"
            "08:17 Blue Ford F150 at the main gate")
    assert len(visits(a, "F150")) == 2


def test_parked_vehicle_stays_one_visit(run):
    a = run("08:16 Blue Ford F150 parked at the garage\n08:25 Blue Ford F150 parked at the garage")
    assert len(visits(a, "F150")) == 1
