import pytest

from analyst.pipeline import parse_frame_lines, parse_telemetry_lines
from analyst.scenarios import list_scenarios

ALL = list_scenarios()
SCENARIOS = [s for s in ALL if s.source == "authored"]     # hand-written, with expected alerts
FROM_VIDEO = [s for s in ALL if s.source == "video"]


def test_there_are_scenarios():
    assert len(SCENARIOS) >= 10


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s.name for s in SCENARIOS])
def test_scenario_alerts_match_what_a_human_expected(sc):
    result = sc.evaluate(sc.run())
    assert result["missing"] == [] and result["unexpected"] == [], result


def test_negative_scenarios_stay_silent():
    quiet = [s for s in SCENARIOS if not s.expected]
    assert {s.name for s in quiet} >= {"resident_vehicle", "daytime_passerby"}
    assert all(s.run().alerts == [] for s in quiet)


def test_assignment_text_formats_parse():
    t = parse_telemetry_lines("Time 00:01, location: gate")
    f = parse_frame_lines("00:01 Frame 1: blue truck at gate")
    assert t[0].t == 60 and t[0].location == "main gate"
    assert f[0].text.endswith("blue truck at gate")


def test_bad_line_is_reported_not_swallowed():
    with pytest.raises(ValueError):
        parse_frame_lines("blue truck at gate")


@pytest.mark.parametrize("sc", FROM_VIDEO, ids=[s.name for s in FROM_VIDEO])
def test_scenarios_generated_from_real_video_load_and_run(sc):
    """No hand-written expected alerts exist for these, so check the chain works: every generated line is
    understood by the parser, something was detected, and the drone telemetry is present."""
    a = sc.run()
    assert sc.frames and sc.telemetry
    assert not [r for r in a.frames if r.parsed.unparsed]
    assert any(r.parsed.detections for r in a.frames)
