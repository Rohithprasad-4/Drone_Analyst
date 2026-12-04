"""Follow-up questions and the one-sentence summary.

The rule-based path answers from the structured memory (entities, visits, alerts, index) and
always works offline. If an LLM is supplied it is given those same facts and asked to answer from
them only; any failure falls back to the rule-based answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .index import FrameIndex
from .llm import LLM
from .models import Entity, fmt_clock
from .parser import find_zone, parse_frame
from .pipeline import Analysis

_CLOCK_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")
_PARTS_OF_DAY = {"morning": (5 * 3600, 12 * 3600), "afternoon": (12 * 3600, 17 * 3600),
                 "evening": (17 * 3600, 22 * 3600)}

SYSTEM_PROMPT = (
    "You answer questions about one day of footage from a docked security drone. Use ONLY the facts "
    "provided. If the facts do not contain the answer, say so. Be brief (at most three sentences), "
    "mention clock times, and never invent objects, times or events.")


@dataclass
class Answer:
    text: str
    evidence: list[dict] = field(default_factory=list)
    intent: str = "fallback"
    used_llm: bool = False
    note: str = ""


def summary_sentence(a: Analysis) -> str:
    s = a.stats()
    if not a.frames:
        return "No frames were processed."
    kinds = s["by_kind"]
    parts = []
    for kind, word in (("vehicle", "vehicle"), ("person", "person"), ("animal", "animal"), ("hazard", "hazard")):
        n = kinds.get(kind, 0)
        if n:
            parts.append(f"{n} {word}{'s' if n > 1 else ''}" if word != "person" else f"{n} {'people' if n > 1 else 'person'}")
    tracked = ", ".join(parts) if parts else "no objects"
    repeat = [e for e in a.entities.values() if e.kind == "vehicle" and len(e.visits) > 1]
    extra = ""
    if repeat:
        e = max(repeat, key=lambda x: len(x.visits))
        extra = f", including a {e.name()} that came {len(e.visits)} times"
    if a.alerts:
        sev = s["by_severity"]
        order = [f"{sev[k]} {k}" for k in ("critical", "high", "medium", "low") if sev.get(k)]
        alert_text = f"raised {len(a.alerts)} alert{'s' if len(a.alerts) > 1 else ''} ({', '.join(order)})"
    else:
        alert_text = "raised no alerts"
    return (f"From {fmt_clock(a.start_t)} to {fmt_clock(a.end_t)} the agent processed {s['frames']} frame{'s' if s['frames'] != 1 else ''}, "
            f"tracked {tracked}{extra}, and {alert_text}.")


def _sev(s: str) -> int:
    return {"critical": 0, "high": 1, "medium": 2, "low": 3}[s]


def context_text(a: Analysis) -> str:
    """Compact facts for the LLM: event log, entity visits, alerts, telemetry range."""
    lines = ["EVENT LOG:"] + [f"- {l.text}" for l in a.logs if l.level == "event"]
    lines += ["", "SUBJECTS AND VISITS:"]
    for e in a.entities.values():
        lines.append(f"- {e.entity_id} {e.name()}: " + _visits_text(e))
    lines += ["", "ALERTS:"] + [f"- [{x.severity}] {x.title} {x.recommendation}" for x in a.sorted_alerts()]
    tel = [p for p in a.telemetry if p.battery is not None]
    if tel:
        lines += ["", f"DRONE: battery from {max(p.battery for p in tel):.0f}% down to "
                      f"{min(p.battery for p in tel):.0f}%"]
    return "\n".join(lines)


def _visits_text(e: Entity) -> str:
    out = []
    for v in e.visits:
        span = fmt_clock(v.start) if v.start == v.end else f"{fmt_clock(v.start)}-{fmt_clock(v.end)}"
        zones = " -> ".join(dict.fromkeys(v.zones)) if v.zones else "unknown zone"
        out.append(f"{span} ({zones})")
    return "; ".join(out)


def _matches(e: Entity, f: dict) -> bool:
    if f["label"] == "vehicle":
        if e.kind != "vehicle":
            return False
    elif e.label != f["label"]:
        return False
    return all(f.get(k) is None or getattr(e, k) == f[k] for k in ("color", "make", "model", "role"))


class Agent:
    def __init__(self, analysis: Analysis, index: FrameIndex, llm: LLM | None = None) -> None:
        self.a, self.index, self.llm = analysis, index, llm

    # ---------------------------------------------------------------- extraction
    def _filters(self, q: str) -> list[dict]:
        return [dict(label=d.label, color=d.color, make=d.make, model=d.model, role=d.role)
                for d in parse_frame(q).detections if d.kind in ("person", "vehicle", "animal", "hazard", "object")]

    def _windows(self, q: str) -> list[tuple[int, int]]:
        low = q.lower()
        times = [int(h) * 3600 + int(m) * 60 for h, m in _CLOCK_RE.findall(q)]
        if len(times) >= 2 and re.search(r"between|from|to|until", low):
            return [(min(times[:2]), max(times[:2]))]
        if len(times) == 1:
            return [(max(0, times[0] - 300), times[0] + 300)]
        if "midnight" in low:
            return [(0, 1800)]
        if "noon" in low:
            return [(11 * 3600 + 1800, 12 * 3600 + 1800)]
        for word, win in _PARTS_OF_DAY.items():
            if word in low:
                return [win]
        if re.search(r"\bnight|overnight|after hours\b", low):
            c = self.a.cfg
            return [(c.night_start, 86399), (0, c.night_end)]
        return []

    def _in(self, t: int, windows: list[tuple[int, int]]) -> bool:
        return not windows or any(s <= t <= e for s, e in windows)

    # -------------------------------------------------------------------- answer
    def answer(self, question: str) -> Answer:
        base = self._rule_answer(question)
        if self.llm is None:
            return base
        try:
            prompt = (f"FACTS\n{context_text(self.a)}\n\nQUESTION: {question}\n\n"
                      f"A rule-based draft answer (may be incomplete): {base.text}\n\nAnswer the question.")
            text = self.llm.complete(SYSTEM_PROMPT, prompt)
            if not text:
                raise ValueError("empty response")
            return Answer(text, base.evidence, base.intent, used_llm=True)
        except Exception as exc:    # network, quota, bad key ...
            base.note = f"LLM unavailable ({type(exc).__name__}); showing the rule-based answer."
            return base

    def summary(self) -> Answer:
        base = Answer(summary_sentence(self.a), intent="summary")
        if self.llm is None:
            return base
        try:
            text = self.llm.complete(
                SYSTEM_PROMPT, f"FACTS\n{context_text(self.a)}\n\nWrite ONE sentence summarising the day.")
            if text and "\n" not in text.strip():
                return Answer(text.strip(), intent="summary", used_llm=True)
        except Exception as exc:
            base.note = f"LLM unavailable ({type(exc).__name__}); showing the rule-based summary."
        return base

    def _rule_answer(self, q: str) -> Answer:
        a, low = self.a, q.lower()
        filters, windows, zone = self._filters(q), self._windows(q), find_zone(q)
        ents = [e for e in a.entities.values() if any(_matches(e, f) for f in filters)] if filters else []

        if re.search(r"summar|overview|recap|tl;?dr|what happened (today|overall|in the video)", low):
            return Answer(summary_sentence(a), intent="summary")

        if "how many" in low:
            if "alert" in low:
                n = len(a.alerts)
                return Answer(f"{n} alert{'s' if n != 1 else ''} were raised.", intent="count_alerts")
            if ents and re.search(r"time|visit|enter|entr|come|came|return|arriv|show", low):
                lines = [f"{e.name()} came {len(e.visits)} time{'s' if len(e.visits) != 1 else ''}: "
                         + _visits_text(e) + "." for e in ents]
                return Answer(" ".join(lines), self.index.events_for([e.entity_id for e in ents]), "count_visits")
            if ents:
                return Answer(f"{len(ents)} distinct: " + "; ".join(e.name() for e in ents) + ".",
                              self.index.events_for([e.entity_id for e in ents]), "count_entities")

        if re.search(r"alert|alarm|suspicious|threat|incident|danger|unusual|wrong|emergency|safety|security", low):
            hits = [x for x in a.sorted_alerts() if self._in(x.t, windows)
                    and (not zone or x.zone == zone) and (not ents or x.entity_id in {e.entity_id for e in ents})]
            if not hits:
                return Answer("No alerts match that.", intent="alerts")
            lines = [f"- [{x.severity}] {x.title} Recommended: {x.recommendation}" for x in hits]
            return Answer(f"{len(hits)} alert{'s' if len(hits) != 1 else ''}:\n" + "\n".join(lines),
                          self.index.events_for(sorted({x.entity_id for x in hits if x.entity_id})), "alerts")

        if re.search(r"what (objects|things|vehicles|people|animals)|list (all )?(the )?(objects|vehicles|people)|"
                     r"what did you (see|detect|spot)|what was (in|seen)|which (objects|vehicles)", low):
            by_kind: dict[str, list[str]] = {}
            for e in a.entities.values():
                by_kind.setdefault(e.kind, []).append(f"{e.name()} ({len(e.visits)} visit{'s' if len(e.visits) != 1 else ''})")
            if not by_kind:
                return Answer("Nothing was detected.", intent="objects")
            labels = {"person": "People", "vehicle": "Vehicles", "animal": "Animals", "hazard": "Hazards",
                      "object": "Objects", "state": "Conditions"}
            return Answer("\n".join(f"- {labels.get(k, k.title())}: " + ", ".join(v) for k, v in by_kind.items()),
                          intent="objects")

        if filters and not ents and re.search(
                r"^(was|were|is|are|did|does|do|any|have|has)\b|when|what time|where|how long|visit|seen|spotted|show|list", low):
            f = filters[0]
            desc = " ".join(x for x in (f.get("color"), f.get("make"), f.get("model"), f["label"]) if x)
            return Answer(f"No — no {desc} was detected.", intent="not_found")

        if ents and re.search(r"^(was|were|is|are|did|does|do|any|have|has)\b|when|what time|where|how long|visit|"
                              r"seen|spotted|enter|leave|left", low):
            lines, used = [], []
            for e in ents:
                vs = [v for v in e.visits if not zone or zone in v.zones]
                if not vs:
                    continue
                used.append(e.entity_id)
                span = "; ".join((fmt_clock(v.start) if v.start == v.end else f"{fmt_clock(v.start)}-{fmt_clock(v.end)}")
                                 + f" ({' -> '.join(dict.fromkeys(v.zones))})" for v in vs)
                lines.append(f"- {e.name()}: {span}")
            if not lines:
                return Answer(f"No — nothing like that was seen at {zone}.", intent="not_found")
            yes = "Yes.\n" if re.match(r"^(was|were|is|are|did|does|do|any|have|has)\b", low) else ""
            return Answer(yes + "\n".join(lines), self.index.events_for(used), "when_where")

        if re.search(r"battery|altitude|telemetry|flight|height|drone", low):
            tel = [p for p in a.telemetry if self._in(p.t, windows)]
            air = [p for p in tel if p.location not in a.cfg.dock_locations]
            if not air:
                return Answer("No airborne telemetry in that window.", intent="telemetry")
            bat = [p for p in air if p.battery is not None]
            alt = [p for p in air if p.altitude is not None]
            parts = [f"{len(air)} airborne telemetry points"]
            if bat:
                lo = min(bat, key=lambda p: p.battery)
                parts.append(f"lowest battery {lo.battery:.0f}% at {fmt_clock(lo.t)}")
            if alt:
                hi = max(alt, key=lambda p: p.altitude)
                parts.append(f"highest altitude {hi.altitude:.0f} m at {fmt_clock(hi.t)}")
            return Answer(", ".join(parts) + ".", intent="telemetry")

        if windows or zone or ents:
            rows = [l for l in a.logs if l.level == "event" and self._in(l.t, windows)
                    and (not zone or l.zone == zone)
                    and (not ents or l.entity_id in {e.entity_id for e in ents})]
            if not rows:
                return Answer("Nothing was logged for that.", intent="window")
            return Answer("\n".join(f"- {l.text}" for l in rows),
                          [dict(frame_id=l.frame_id, clock=fmt_clock(l.t), text=l.text) for l in rows if l.frame_id],
                          "object_events" if ents and not windows and not zone else "window")

        hits = self.index.search(q)
        if hits:
            return Answer(f"{len(hits)} frame(s) mention that:\n" + "\n".join(
                f"- {h['clock']}: {h['text']}" for h in hits[:10]), hits, "search")
        return Answer("I couldn't find that in the footage. Try asking about an object (\"blue truck\"), "
                      "a place (\"main gate\"), a time (\"at 15:40\"), or alerts.", intent="fallback")
