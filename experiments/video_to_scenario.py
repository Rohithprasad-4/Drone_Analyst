"""Turn a real video clip into a scenario file the app can run.

A local object detector (YOLOv8n, no API key, runs on CPU) reads one frame per second. For every
frame it finds people and vehicles, works out where in the picture they are (mapped to named zones),
whether a person is walking or standing, and a vehicle's colour. That becomes one line of frame text
in exactly the format the rest of the system already reads, plus simulated drone telemetry.

    python experiments/video_to_scenario.py                 # all clips in real_clips.json
    python experiments/video_to_scenario.py real_balcony    # one clip

Needs:  pip install ultralytics opencv-python-headless
The model weights (about 6 MB) download automatically the first time.
Source clips live in clips/ and are not committed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent
PERSON = 0
VEHICLES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
CONF = 0.35
MOVE = 0.025          # normalised centre movement per second above which a person counts as walking


def clk(t: int) -> str:
    return f"{t // 3600 % 24:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def sec(s: str) -> int:
    p = [int(x) for x in s.split(":")]
    return p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0)


def zone_of(cx: float, cy: float, rules: list, default: str) -> str:
    for x0, x1, y0, y1, name in rules:
        if x0 <= cx <= x1 and y0 <= cy <= y1:
            return name
    return default


def colour_of(frame, xyxy) -> str:
    """Rough vehicle colour from the middle of its box (hue, saturation, brightness)."""
    x0, y0, x1, y1 = [int(v) for v in xyxy]
    w, h = x1 - x0, y1 - y0
    crop = frame[y0 + h // 4: y1 - h // 4, x0 + w // 4: x1 - w // 4]
    if crop.size == 0:
        return ""
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    hue, sat, val = [float(hsv[..., i].mean()) for i in range(3)]
    if val < 70:
        return "black"
    if sat < 45:
        return "white" if val > 185 else "grey"
    for upper, name in ((10, "red"), (22, "orange"), (35, "yellow"), (85, "green"), (130, "blue"), (165, "purple"), (180, "red")):
        if hue <= upper:
            return name
    return ""


def read_clip(clip: dict, model: YOLO) -> tuple[list[dict], dict]:
    cap = cv2.VideoCapture(str(ROOT / clip["file"]))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    seconds = int(n / fps)
    rules, default = clip.get("zones", []), clip.get("default_zone", "garage")
    start = sec(clip["start"])
    rows, prev_people, stats = [], [], {"seconds": seconds, "person_detections": 0, "vehicle_detections": 0, "conf_sum": 0.0}
    for t in range(seconds + 1):
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(int(t * fps), n - 1))
        ok, frame = cap.read()
        if not ok:
            break
        res = model(frame, verbose=False, conf=CONF, classes=[PERSON, *VEHICLES])[0]
        parts, people, lead_zone = [], [], None
        for b in res.boxes:
            cls, conf = int(b.cls), float(b.conf)
            cx, cy, bw, bh = [float(v) for v in b.xywhn[0]]
            zone = zone_of(cx, cy, rules, default)
            if cls == PERSON:
                near = min(prev_people, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2, default=None)
                moved = near is not None and ((near[0] - cx) ** 2 + (near[1] - cy) ** 2) ** 0.5 > MOVE
                people.append((cx, cy))
                action = "" if near is None else ("walking " if moved else "standing ")
                parts.append(f"Person {action}near the {zone}")
                lead_zone = lead_zone or zone
                stats["person_detections"] += 1
            elif bw * bh >= clip.get("min_vehicle_area", 0.05):
                colour = colour_of(frame, b.xyxy[0].tolist()) if clip.get("color") else ""
                parts.append(f"{(colour + ' ') if colour else ''}{VEHICLES[cls]} parked at the {zone}".capitalize())
                lead_zone = lead_zone or zone
                stats["vehicle_detections"] += 1
            else:
                continue
            stats["conf_sum"] += conf
        prev_people = people
        rows.append({"t": start + t, "text": ". ".join(parts) if parts else f"{default.capitalize()} empty",
                     "zone": lead_zone or default})
    return rows, stats


def build(clip: dict, model: YOLO) -> dict:
    rows, stats = read_clip(clip, model)
    start, end = rows[0]["t"], rows[-1]["t"]
    telemetry = [{"time": clk(start - 30), "location": "dock", "altitude": 0, "battery": 100.0}]
    for r in rows[::5] + [rows[-1]]:
        telemetry.append({"time": clk(r["t"]), "location": r["zone"], "altitude": 30,
                          "battery": round(100 - (r["t"] - start) / 60, 1)})
    telemetry.append({"time": clk(end + 30), "location": "dock", "altitude": 0, "battery": round(100 - (end - start) / 60, 1)})
    n_det = stats["person_detections"] + stats["vehicle_detections"]
    summary = {"clip": clip["name"], "seconds": stats["seconds"], "frames": len(rows),
               "person_detections": stats["person_detections"], "vehicle_detections": stats["vehicle_detections"],
               "mean_confidence": round(stats["conf_sum"] / n_det, 3) if n_det else None,
               "frames_with_detections": sum(1 for r in rows if not r["text"].endswith(" empty"))}
    out = {"name": clip["name"], "title": clip["title"], "description": clip["description"],
           "source": "video", "config": clip.get("config", {}), "telemetry": telemetry,
           "frames": [{"time": clk(r["t"]), "text": r["text"]} for r in rows], "expected": []}
    return out, summary


def main() -> None:
    clips = json.loads((Path(__file__).parent / "real_clips.json").read_text())
    wanted = set(sys.argv[1:])
    model = YOLO("yolov8n.pt")
    (ROOT / "results").mkdir(exist_ok=True)
    summaries = []
    for clip in clips:
        if wanted and clip["name"] not in wanted:
            continue
        data, summary = build(clip, model)
        (ROOT / "scenarios" / f"{clip['name']}.json").write_text(json.dumps(data, indent=1))
        summaries.append(summary)
        print(f"{clip['name']}: {summary['frames']} frames, {summary['frames_with_detections']} with detections, "
              f"mean confidence {summary['mean_confidence']}")
    if summaries:
        (ROOT / "results" / "video_to_scenario.json").write_text(json.dumps(summaries, indent=1))


if __name__ == "__main__":
    main()
