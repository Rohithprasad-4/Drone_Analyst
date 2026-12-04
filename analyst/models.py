"""Plain data types shared by every stage of the pipeline."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


def parse_clock(value: str | int | float) -> int:
    """'08:15' or '08:15:30' (or a number of seconds) -> seconds since midnight."""
    if isinstance(value, (int, float)):
        return int(value)
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*", str(value))
    if not m:
        raise ValueError(f"not a clock time: {value!r}")
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if h > 23 or mi > 59 or s > 59:
        raise ValueError(f"not a clock time: {value!r}")
    return h * 3600 + mi * 60 + s


def fmt_clock(t: int, seconds: bool = False) -> str:
    t = int(t) % 86400
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if seconds else f"{h:02d}:{m:02d}"


@dataclass(frozen=True)
class TelemetryPoint:
    t: int
    location: str
    altitude: float | None = None
    battery: float | None = None


@dataclass(frozen=True)
class RawFrame:
    frame_id: int
    t: int
    text: str


@dataclass
class Detection:
    kind: str                      # person | vehicle | animal | hazard | object | state
    label: str                     # canonical: truck, van, car, person, fire, gate_open ...
    color: str | None = None
    make: str | None = None
    model: str | None = None
    role: str | None = None        # guard, courier, delivery ...
    attrs: tuple = ()              # extra descriptors: ('red jacket', 'masked')
    zone: str | None = None
    action: str | None = None      # enters, exits, parked, standing, loitering, climbing ...
    count: int = 1

    def name(self) -> str:
        """Human-readable subject, e.g. 'Blue Ford F150' or 'Person in red jacket'."""
        if self.kind == "person":
            roles = {"delivery": "delivery person", "guard": "guard", "courier": "courier", "worker": "worker",
                     "driver": "driver", "resident": "resident", "owner": "owner"}
            base = roles.get(self.role, "person") if self.count == 1 else f"{self.count} people"
            worn = [a for a in self.attrs if a not in {"masked", "hooded", "suspicious", "unfamiliar", "intruder"}]
            mods = [a for a in self.attrs if a in {"masked", "hooded", "suspicious", "unfamiliar", "intruder"}]
            text = " ".join(mods + [base])
            if worn:
                text += " in " + worn[0]
            return text[0].upper() + text[1:]
        if self.kind == "vehicle":
            parts = [self.color, self.make.title() if self.make else None]
            if self.model:
                parts.append(self.model.upper() if any(c.isdigit() for c in self.model) else self.model.title())
            else:
                parts.append(self.label)
            text = " ".join(p for p in parts if p)
            if self.count > 1:
                text = f"{self.count} {text}s"
            return text[0].upper() + text[1:]
        if self.label == "gate_open":
            return "Gate left open"
        text = " ".join(p for p in [self.color, self.label.replace("_", " ")] if p)
        if self.count > 1:
            text = f"{self.count} {text}s"
        return text[0].upper() + text[1:]


@dataclass
class ParsedFrame:
    detections: list[Detection]
    empty: bool = False            # text explicitly says nothing is there
    unparsed: bool = False         # text had content we could not interpret


@dataclass
class Visit:
    visit_id: str
    entity_id: str
    start: int
    end: int
    zone: str | None               # current zone
    zone_since: int                # when the entity entered the current zone
    zones: list[str] = field(default_factory=list)
    frame_ids: list[int] = field(default_factory=list)
    closed: bool = False


@dataclass
class Entity:
    entity_id: str
    kind: str
    label: str
    color: str | None = None
    make: str | None = None
    model: str | None = None
    role: str | None = None
    attrs: tuple = ()
    max_count: int = 1
    visits: list[Visit] = field(default_factory=list)
    last_seen: int = 0

    def detection(self) -> Detection:
        return Detection(self.kind, self.label, self.color, self.make, self.model,
                         self.role, self.attrs, count=self.max_count)

    def name(self) -> str:
        return self.detection().name()

    def words(self) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9]+", " ".join(
            x for x in [self.color, self.make, self.model, self.label, self.role] if x).lower())}


@dataclass
class Observation:
    frame_id: int
    t: int
    det: Detection
    entity: Entity
    visit: Visit
    new_visit: bool
    new_entity: bool
    zone_changed: bool
    prev_zone: str | None


@dataclass
class LogLine:
    t: int
    text: str
    frame_id: int | None
    entity_id: str | None
    zone: str | None
    kind: str
    label: str
    level: str = "event"           # 'event' (something changed) | 'continuing'


@dataclass
class Alert:
    alert_id: str
    rule: str
    severity: str                  # critical | high | medium | low
    t: int
    title: str
    details: str
    recommendation: str
    zone: str | None = None
    frame_ids: tuple = ()
    entity_id: str | None = None
    source: str = "video"          # video | telemetry
