"""Experiment 2: what does cross-frame memory buy? Run every scenario twice: with the tracker, and
with a tracker that forgets everything between detections (a 'describe each frame on its own' agent)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analyst.index import FrameIndex  # noqa: E402
from analyst.pipeline import Analyst  # noqa: E402
from analyst.qa import Agent  # noqa: E402
from analyst.scenarios import list_scenarios, load_scenario  # noqa: E402
from analyst.tracker import Tracker  # noqa: E402


class NoMemoryTracker(Tracker):
    def _match(self, det, t, used):
        return None     # every detection is a brand-new thing


def run(sc, tracker):
    return Analyst(sc.site_config(), tracker_factory=tracker).run(sc.telemetry, sc.frames)


def main():
    rows = []
    for sc in (s for s in list_scenarios() if s.source == "authored"):
        with_mem, without = sc.evaluate(run(sc, Tracker)), sc.evaluate(run(sc, NoMemoryTracker))
        rows.append({"scenario": sc.name, "expected": with_mem["expected"],
                     "with_memory": {"matched": with_mem["matched"], "missing": len(with_mem["missing"]),
                                     "unexpected": len(with_mem["unexpected"])},
                     "no_memory": {"matched": without["matched"], "missing": len(without["missing"]),
                                   "unexpected": len(without["unexpected"]),
                                   "missing_rules": sorted({r for r, _ in without["missing"]}),
                                   "unexpected_rules": sorted({r for r, _ in without["unexpected"]})}})
    tot = lambda k, f: sum(r[k][f] for r in rows)  # noqa: E731
    summary = {"expected_alerts": sum(r["expected"] for r in rows),
               "with_memory": {f: tot("with_memory", f) for f in ("matched", "missing", "unexpected")},
               "no_memory": {f: tot("no_memory", f) for f in ("matched", "missing", "unexpected")}}

    # the follow-up question the assignment itself uses as an example
    sc = load_scenario(Path(__file__).resolve().parent.parent / "scenarios" / "full_day.json")
    answers = {}
    for name, tr in (("with_memory", Tracker), ("no_memory", NoMemoryTracker)):
        a = run(sc, tr)
        ag = Agent(a, FrameIndex().add_analysis(a))
        answers[name] = {"how many times did the blue truck enter?": ag.answer("How many times did the blue truck enter?").text,
                         "how many trucks were there?": ag.answer("How many trucks were there?").text}
    out = Path(__file__).resolve().parent.parent / "results"
    (out / "ablation.json").write_text(json.dumps({"summary": summary, "per_scenario": rows, "answers": answers}, indent=1))
    print(json.dumps(summary, indent=1))
    for r in rows:
        n = r["no_memory"]
        if n["missing"] or n["unexpected"]:
            print(f"{r['scenario']:18s} no-memory: missing {n['missing_rules']} extra {n['unexpected_rules']}")
    for k, v in answers.items():
        print(k, v)


if __name__ == "__main__":
    main()
