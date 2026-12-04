from analyst.index import FrameIndex
from analyst.models import parse_clock


def test_log_wording_matches_the_assignment_examples(run):
    a = run("12:00 Blue Ford F150 at the garage")
    assert [l.text for l in a.logs] == ["Blue Ford F150 spotted at garage, 12:00."]


def test_continuing_sightings_are_marked_so_the_ui_can_hide_them(run):
    a = run("12:00 Person standing near the main gate\n12:00:20 Person standing near the main gate")
    assert [l.level for l in a.logs] == ["event", "continuing"]


def test_unparsed_frame_is_logged_not_dropped(run):
    a = run("12:00 Lights flickering at the garage")
    assert "not understood" in a.logs[0].text and len(a.unparsed) == 1


def build(run):
    a = run("08:15 Blue Ford F150 enters the main gate\n08:16 Blue Ford F150 parked at the garage\n"
            "09:00 White van at the driveway\n09:05 A person near the back door\n10:00 Driveway empty")
    return FrameIndex().add_analysis(a)


def test_query_by_time(run):
    ix = build(run)
    got = ix.by_time(parse_clock("08:00"), parse_clock("09:00"))
    assert [f["clock"] for f in got] == ["08:15:00", "08:16:00", "09:00:00"]
    assert got[0]["detections"][0]["label"] == "truck"


def test_show_all_truck_events(run):
    ix = build(run)
    assert [e["clock"] for e in ix.by_object("truck")] == ["08:15:00", "08:16:00"]
    assert len(ix.by_object("pickup")) == 2          # synonym
    assert len(ix.by_object("vehicles")) == 3        # kind-level query
    assert ix.by_object("blue truck") and not ix.by_object("red truck")


def test_object_query_with_time_and_zone_filters(run):
    ix = build(run)
    assert len(ix.by_object("truck", zone="garage")) == 1
    assert len(ix.by_object("vehicles", start=parse_clock("09:00"))) == 1


def test_free_text_search(run):
    ix = build(run)
    assert [f["clock"] for f in ix.search("pickup")] == ["08:15:00", "08:16:00"]
    assert [f["clock"] for f in ix.search("person back door")] == ["09:05:00"]
    assert ix.search("unicorn") == []


def test_search_survives_odd_input(run):
    ix = build(run)
    assert ix.search('"; DROP TABLE frames; --') == []
    assert ix.counts()["frames"] == 5


def test_by_time_returns_detections_for_every_frame_in_one_pass(run):
    ix = build(run)
    got = ix.by_time(0, 86399)
    assert [len(f["detections"]) for f in got] == [1, 1, 1, 1, 0]
