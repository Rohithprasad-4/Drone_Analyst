"""Experiment 3: what does one drone cost at scale, and which design choices matter?

Synthetic data (seeded): one frame per second for 7 days = 604,800 frames, ~100 events a day
(vehicle visits, people walking, a loiterer, occasional smoke). Everything below is MEASURED on this
machine; absolute times depend on the machine, the ratios are the point. The scenes are text, so
'unchanged scene' means 'identical text' here; real video needs motion or embedding-distance
change detection (not built).
"""
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analyst.config import SiteConfig  # noqa: E402
from analyst.index import SYNONYMS, FrameIndex  # noqa: E402
from analyst.models import RawFrame, fmt_clock  # noqa: E402
from analyst.parser import parse_frame  # noqa: E402
from analyst.pipeline import Analyst  # noqa: E402
from analyst.sampling import select_keyframes  # noqa: E402

DAY, DAYS, SEED = 86400, 7, 7
VEHICLES = ["blue Ford F150", "white Toyota Camry", "red pickup", "black SUV", "white van",
            "silver sedan", "grey Honda Civic"]


def synth_day(rng: random.Random, day: int, events: int = 100) -> list[str]:
    active: list[list[str]] = [[] for _ in range(DAY)]

    def put(t, text):
        if 0 <= t < DAY:
            active[t].append(text)

    for _ in range(events):
        r = rng.random()
        if r < 0.55:
            v, s0, dur = rng.choice(VEHICLES), rng.randrange(0, DAY - 700), rng.randrange(60, 600)
            put(s0, f"{v} enters the main gate")
            for t in range(s0 + 1, s0 + dur):
                put(t, f"{v} parked at the garage")
            put(s0 + dur, f"{v} leaving the driveway")
        elif r < 0.90:
            s0, dur = rng.randrange(0, DAY - 100), rng.randrange(20, 90)
            for t in range(s0, s0 + dur):
                put(t, "Person walking along the driveway")
        else:
            s0, dur = rng.randrange(0, DAY - 400), rng.randrange(90, 300)
            for t in range(s0, s0 + dur):
                put(t, "Person standing near the main gate")
    if rng.random() < 0.33:
        s0 = rng.randrange(0, DAY - 200)
        for t in range(s0, s0 + rng.randrange(60, 180)):
            put(t, "Smoke rising near the garage")
    return ["; ".join(a) if a else "Driveway empty" for a in active]


def make_frames(days: int, seed: int = SEED) -> list[RawFrame]:
    rng, out = random.Random(seed), []
    for d in range(days):
        for s, text in enumerate(synth_day(rng, d)):
            out.append(RawFrame(len(out) + 1, d * DAY + s, text))
    return out


def timed(fn, repeat=1):
    runs = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        res = fn()
        runs.append(time.perf_counter() - t0)
    return res, statistics.median(runs)


def rows_for(frames: list[RawFrame]):
    cache: dict[str, list] = {}
    frs, dets, docs = [], [], []
    for f in frames:
        if f.text not in cache:
            cache[f.text] = parse_frame(f.text).detections
        frs.append((f.frame_id, f.t, fmt_clock(f.t, True), f.text, None, None, None, 0))
        words = [f.text]
        for d in cache[f.text]:
            dets.append((f.frame_id, f.t, d.kind, d.label, d.color, d.make, d.model, d.role, " ".join(d.attrs),
                         d.zone, d.action, d.count, None, None, d.name()))
            words += [d.kind, d.label, SYNONYMS.get(d.label, ""), d.color or "", d.make or "", d.model or "",
                      d.zone or "", d.action or ""]
        docs.append((f.frame_id, " ".join(w for w in words if w)))
    return frs, dets, docs


def build_index(frames, path):
    ix = FrameIndex(path)
    frs, dets, docs = rows_for(frames)
    ix.add_rows(frs, dets, docs)
    ix.con.commit()
    return ix


def query_times(ix: FrameIndex, t_lo: int, t_hi: int):
    qs = {"by_time (1 hour)": lambda: ix.by_time(t_lo, t_hi),
          "by_object('truck')": lambda: ix.by_object("truck"),
          "by_object('person at the main gate')": lambda: ix.by_object("person at the main gate"),
          "search('smoke garage')": lambda: ix.search("smoke garage", limit=1000)}
    out = {}
    for name, fn in qs.items():
        res, sec = timed(fn, repeat=7)
        out[name] = {"ms": round(sec * 1000, 2), "rows": len(res)}
    return out


def main():
    env = {"python": platform.python_version(), "cpus": os.cpu_count(), "machine": platform.machine()}
    frames = make_frames(DAYS)
    n = len(frames)
    res = {"environment": env, "frames_total": n, "days": DAYS}

    # --- 1. how many frames are worth analysing
    kf_nobeat = select_keyframes(frames, heartbeat=None)
    kf_beat, t_sel = timed(lambda: select_keyframes(frames, heartbeat=30))
    res["keyframes"] = {"all_frames": n, "changed_only": len(kf_nobeat), "changed_plus_30s_heartbeat": len(kf_beat),
                        "reduction_vs_all_%": round(100 * (1 - len(kf_beat) / n), 2),
                        "per_day_with_heartbeat": round(len(kf_beat) / DAYS), "selection_seconds": round(t_sel, 2)}

    # --- 2. does dropping frames change what the agent concludes? (day 1 only, so the full run is feasible)
    day1 = [f for f in frames if f.t < DAY]
    cfg = SiteConfig()
    full, t_full = timed(lambda: Analyst(cfg).run([], day1))
    beat, t_beat = timed(lambda: Analyst(cfg).run([], select_keyframes(day1, heartbeat=30)))
    nobeat, _ = timed(lambda: Analyst(cfg).run([], select_keyframes(day1, heartbeat=None)))
    count = lambda a: dict(sorted(Counter(x.rule for x in a.alerts).items()))  # noqa: E731
    res["day1_alerts_by_rule"] = {"all_frames": count(full), "keyframes_with_heartbeat": count(beat),
                                  "keyframes_no_heartbeat": count(nobeat)}
    res["day1_pipeline_seconds"] = {"all_86400_frames": round(t_full, 2), "keyframes_with_heartbeat": round(t_beat, 3),
                                    "speedup_x": round(t_full / t_beat, 1)}
    sample = random.Random(1).sample(frames, 20000)
    _, t_parse = timed(lambda: [parse_frame(f.text) for f in sample])
    res["parser_frames_per_second_uncached"] = round(20000 / t_parse)

    # --- 3. the index at 7 days
    tmp = tempfile.mkdtemp()
    t_lo, t_hi = 3 * DAY + 10 * 3600, 3 * DAY + 11 * 3600
    idx = {}
    for name, fs in (("all_frames", frames), ("keyframes_with_heartbeat", kf_beat)):
        path = os.path.join(tmp, f"{name}.db")
        ix, t_build = timed(lambda fs=fs, path=path: build_index(fs, path))
        idx[name] = {"rows": len(fs), "build_seconds": round(t_build, 1),
                     "db_mb": round(os.path.getsize(path) / 1e6, 1), "queries": query_times(ix, t_lo, t_hi)}
    res["index"] = idx

    # --- 4. same questions with no index at all (scan a Python list)
    def scan_time():
        return [f for f in frames if t_lo <= f.t <= t_hi]

    def scan_text():
        return [f for f in frames if "smoke" in f.text.lower() and "garage" in f.text.lower()]
    _, s_time = timed(scan_time, repeat=7)
    _, s_text = timed(scan_text, repeat=7)
    res["no_index_scan_ms"] = {"time window": round(s_time * 1000, 1), "smoke AND garage": round(s_text * 1000, 1)}

    out = Path(__file__).resolve().parent.parent / "results" / "scale.json"
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
