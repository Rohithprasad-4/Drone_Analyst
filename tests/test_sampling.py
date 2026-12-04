from analyst.config import SiteConfig
from analyst.models import RawFrame
from analyst.pipeline import Analyst
from analyst.sampling import select_keyframes


def frames(text, start, end, step=1):
    return [RawFrame(i, t, text) for i, t in enumerate(range(start, end + 1, step))]


def test_unchanged_empty_scene_collapses_to_one_frame():
    assert len(select_keyframes(frames("Driveway empty", 0, 3600), heartbeat=30)) == 1


def test_a_change_is_always_kept():
    fs = frames("Driveway empty", 0, 59) + frames("Blue truck at the main gate", 60, 119) + frames("Driveway empty", 120, 179)
    kept = select_keyframes(fs, heartbeat=None)
    assert [f.t for f in kept] == [0, 60, 120]


def test_heartbeat_repeats_only_while_something_is_present():
    fs = frames("Blue truck at the main gate", 0, 100)
    assert [f.t for f in select_keyframes(fs, heartbeat=30)] == [0, 30, 60, 90]


def test_loitering_is_lost_without_heartbeat_and_kept_with_it():
    fs = frames("Person standing near the main gate", 0, 120)          # one person, 2 minutes, night
    full = Analyst(SiteConfig()).run([], fs)
    no_beat = Analyst(SiteConfig()).run([], select_keyframes(fs, heartbeat=None))
    beat = Analyst(SiteConfig()).run([], select_keyframes(fs, heartbeat=30))
    assert "loitering" in [a.rule for a in full.alerts]
    assert "loitering" not in [a.rule for a in no_beat.alerts]
    assert "loitering" in [a.rule for a in beat.alerts]
