"""Scenario files: simulated telemetry + text-described frames + the alerts a human expects.

The expected alerts are written by hand BEFORE running the agent. They are a regression harness
for behaviour I defined, not an independent measure of detection accuracy (see report).
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .config import SiteConfig
from .models import RawFrame, TelemetryPoint, fmt_clock, parse_clock
from .parser import parse_location
from .pipeline import Analysis, Analyst

SCENARIO_DIR = Path(__file__).resolve().parent.parent / "scenarios"


@dataclass
class Scenario:
    name: str
    title: str
    description: str
    config: dict
    telemetry: list[TelemetryPoint]
    frames: list[RawFrame]
    expected: list[dict] = field(default_factory=list)
    source: str = "authored"      # 'authored' (hand-written, with expected alerts) or 'video' (generated from a clip)

    def site_config(self) -> SiteConfig:
        cfg = SiteConfig()
        for k, v in self.config.items():
            if k in {"restricted_zones", "authorized_roles", "dock_locations"}:
                v = frozenset(v)
            elif k == "known_vehicles":
                v = tuple(v)
            setattr(cfg, k, v)
        return cfg

    def run(self) -> Analysis:
        return Analyst(self.site_config()).run(self.telemetry, self.frames)

    def evaluate(self, analysis: Analysis) -> dict:
        want = Counter((e["rule"], e["time"]) for e in self.expected)
        got = Counter((a.rule, fmt_clock(a.t)) for a in analysis.alerts)
        return {"missing": sorted((want - got).elements()), "unexpected": sorted((got - want).elements()),
                "expected": sum(want.values()), "matched": sum((want & got).values())}


def load_scenario(path: str | Path) -> Scenario:
    d = json.loads(Path(path).read_text())
    tel = [TelemetryPoint(parse_clock(p["time"]), parse_location(p["location"]),
                          p.get("altitude"), p.get("battery")) for p in d.get("telemetry", [])]
    frames = sorted(d.get("frames", []), key=lambda f: parse_clock(f["time"]))
    raw = [RawFrame(i + 1, parse_clock(f["time"]), f["text"]) for i, f in enumerate(frames)]
    return Scenario(d["name"], d.get("title", d["name"]), d.get("description", ""),
                    d.get("config", {}), tel, raw, d.get("expected", []), d.get("source", "authored"))


def list_scenarios() -> list[Scenario]:
    return [load_scenario(p) for p in sorted(SCENARIO_DIR.glob("*.json"))]
