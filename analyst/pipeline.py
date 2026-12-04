"""The agent loop: merge the telemetry and frame streams in time order, parse each frame,
update cross-frame memory, run the alert rules, and write the human-readable log."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import SiteConfig
from .models import (Alert, Entity, LogLine, Observation, ParsedFrame, RawFrame, TelemetryPoint,
                     fmt_clock, parse_clock)
from .parser import parse_frame, parse_location
from .rules import SEVERITY_ORDER, RuleEngine
from .tracker import Tracker

_VERB = {
    "enters": "entered at", "exits": "left", "parked": "parked at", "standing": "standing at",
    "loitering": "loitering at", "walking": "walking near", "running": "running near",
    "climbing": "climbing the", "carrying": "carrying something at", "approaching": "approaching",
    "inspecting": "looking around at", "knocking": "knocking at", "forcing": "forcing entry at",
    "down": "on the ground at",
}


@dataclass
class FrameRecord:
    raw: RawFrame
    parsed: ParsedFrame
    telemetry: TelemetryPoint | None        # latest drone telemetry at or before this frame


@dataclass
class Analysis:
    cfg: SiteConfig
    telemetry: list[TelemetryPoint]
    frames: list[FrameRecord]
    observations: list[Observation]
    logs: list[LogLine]
    alerts: list[Alert]
    entities: dict[str, Entity]
    start_t: int = 0
    end_t: int = 0

    @property
    def unparsed(self) -> list[FrameRecord]:
        return [f for f in self.frames if f.parsed.unparsed]

    def sorted_alerts(self) -> list[Alert]:
        return sorted(self.alerts, key=lambda a: (a.t, SEVERITY_ORDER[a.severity]))

    def stats(self) -> dict:
        kinds: dict[str, int] = {}
        for e in self.entities.values():
            kinds[e.kind] = kinds.get(e.kind, 0) + 1
        sev: dict[str, int] = {}
        for a in self.alerts:
            sev[a.severity] = sev.get(a.severity, 0) + 1
        return {"frames": len(self.frames), "telemetry_points": len(self.telemetry),
                "entities": len(self.entities), "by_kind": kinds, "alerts": len(self.alerts),
                "by_severity": sev, "unparsed_frames": len(self.unparsed)}


class Analyst:
    def __init__(self, cfg: SiteConfig | None = None, tracker_factory=Tracker) -> None:
        self.cfg = cfg or SiteConfig()
        self._tracker_factory = tracker_factory     # swapped in the no-memory ablation experiment

    def run(self, telemetry: list[TelemetryPoint], frames: list[RawFrame]) -> Analysis:
        cfg = self.cfg
        tracker, rules = self._tracker_factory(cfg), RuleEngine(cfg)
        rules.entities = tracker.entities
        events = sorted([(p.t, 0, i, p) for i, p in enumerate(telemetry)] +
                        [(f.t, 1, i, f) for i, f in enumerate(frames)], key=lambda x: x[:3])
        records: list[FrameRecord] = []
        observations: list[Observation] = []
        logs: list[LogLine] = []
        last_action: dict[str, str | None] = {}
        current: TelemetryPoint | None = None

        for t, order, _, item in events:
            if order == 0:
                current = item
                rules.on_telemetry(item)
                continue
            parsed = parse_frame(item.text)
            records.append(FrameRecord(item, parsed, current))
            if parsed.unparsed:
                logs.append(LogLine(t, f"Frame {item.frame_id} not understood by the parser: "
                                       f"\"{item.text.strip()}\", {fmt_clock(t)}.", item.frame_id,
                                    None, None, "unknown", "unparsed", "event"))
            for obs in tracker.update(item.frame_id, t, parsed.detections):
                observations.append(obs)
                logs.append(self._log_line(obs, last_action))
                rules.on_observation(obs)

        end_t = max([f.t for f in frames] + [p.t for p in telemetry] + [0])
        start_t = min([f.t for f in frames] + [p.t for p in telemetry] + [end_t])
        rules.finalize(end_t)
        return Analysis(cfg, sorted(telemetry, key=lambda p: p.t), records, observations,
                        logs, rules.alerts, tracker.entities, start_t, end_t)

    # ------------------------------------------------------------------ logging
    @staticmethod
    def _log_line(obs: Observation, last_action: dict) -> LogLine:
        det, v = obs.det, obs.visit
        zone = det.zone or "the property"
        clock = fmt_clock(obs.t)
        name = det.name()
        level = "event"
        if det.kind == "state":
            text = f"{name} at {zone}, {clock}." if det.label == "gate_open" else f"{name} at {zone}, {clock}."
            if not obs.new_visit:
                level = "continuing"
        elif det.kind == "hazard":
            text = f"{name} detected at {zone}, {clock}." if obs.new_visit else f"{name} still visible at {zone}, {clock}."
            level = "event" if obs.new_visit else "continuing"
        elif obs.new_visit:
            phrase = _VERB.get(det.action or "", "spotted at")
            text = f"{name} {phrase} {zone}, {clock}."
        elif det.action == "exits":
            text = f"{name} left {zone}, {clock}."
        elif det.action and det.action != last_action.get(v.visit_id):
            text = f"{name} {_VERB.get(det.action, 'seen at')} {zone}, {clock}."
        elif obs.zone_changed:
            text = f"{name} moved to {zone}, {clock}."
        else:
            text = f"{name} still at {zone}, {clock}."
            level = "continuing"
        if det.action:
            last_action[v.visit_id] = det.action
        return LogLine(obs.t, text, obs.frame_id, obs.entity.entity_id, det.zone, det.kind, det.label, level)


# ------------------------------------------------------- tolerant text input (for the dashboard)
_TIME_AT_START = re.compile(r"^\s*(?:time\s*)?(\d{1,2}:\d{2}(?::\d{2})?)\s*[|,;:\-–]*\s*(.*)$", re.I)


def parse_frame_lines(text: str) -> list[RawFrame]:
    """'00:01:00 Person standing near the main gate' per line -> RawFrame list."""
    frames: list[RawFrame] = []
    for line in (text or "").splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        m = _TIME_AT_START.match(line)
        if not m:
            raise ValueError(f"line must start with a time like 00:01 or 00:01:30: {line!r}")
        frames.append(RawFrame(len(frames) + 1, parse_clock(m.group(1)), m.group(2).strip()))
    return frames


def parse_telemetry_lines(text: str) -> list[TelemetryPoint]:
    """'00:01 location: gate, altitude: 30, battery: 88' per line -> TelemetryPoint list."""
    points: list[TelemetryPoint] = []
    for line in (text or "").splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        m = _TIME_AT_START.match(line)
        if not m:
            raise ValueError(f"line must start with a time like 00:01 or 00:01:30: {line!r}")
        rest = m.group(2)
        loc = re.search(r"location\s*[:=]\s*([^,|;]+)", rest, re.I)
        alt = re.search(r"alt(?:itude)?\s*[:=]?\s*(-?\d+(?:\.\d+)?)", rest, re.I)
        bat = re.search(r"batt(?:ery)?\s*[:=]?\s*(\d+(?:\.\d+)?)", rest, re.I)
        location = loc.group(1).strip() if loc else re.split(r"[,|;]", rest)[0].strip()
        points.append(TelemetryPoint(parse_clock(m.group(1)), parse_location(location),
                                     float(alt.group(1)) if alt else None,
                                     float(bat.group(1)) if bat else None))
    return points
