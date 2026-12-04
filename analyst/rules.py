"""Security, safety and drone-health alert rules.

Every rule is a small, named, readable function of (observation, site config), and every alert
carries a recommended action. Thresholds live in SiteConfig, not here.
"""
from __future__ import annotations

from .config import SiteConfig
from .models import Alert, Observation, TelemetryPoint, fmt_clock

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
SUSPICIOUS_ATTRS = {"masked", "hooded", "suspicious", "unfamiliar", "intruder"}
INTRUSION_ACTIONS = {"climbing", "forcing"}
_INTRUSION_PHRASE = {"climbing": "climbing the", "forcing": "forcing entry at"}


class RuleEngine:
    def __init__(self, cfg: SiteConfig) -> None:
        self.cfg = cfg
        self.alerts: list[Alert] = []
        self._fired: set[tuple] = set()
        self._last_telemetry: TelemetryPoint | None = None
        self._battery_level: str | None = None
        self._altitude_state: str | None = None
        self.entities: dict = {}            # set by the pipeline; lets a rule see other subjects on site

    # ------------------------------------------------------------------ helpers
    def _emit(self, key: tuple, **kw) -> Alert | None:
        if key in self._fired:
            return None
        self._fired.add(key)
        alert = Alert(alert_id=f"A-{len(self.alerts) + 1:03d}", **kw)
        self.alerts.append(alert)
        return alert

    def _known_vehicle(self, entity) -> bool:
        words = entity.words()
        return any(set(k.lower().split()) <= words for k in self.cfg.known_vehicles)

    # ------------------------------------------------------------ video rules
    def on_observation(self, obs: Observation) -> list[Alert]:
        cfg, det, e, v = self.cfg, obs.det, obs.entity, obs.visit
        zone = det.zone or "the property"
        clock = fmt_clock(obs.t)
        night = cfg.is_night(obs.t)
        new: list[Alert | None] = []
        authorized = det.role in cfg.authorized_roles
        who = det.name()

        if det.kind == "person" and not authorized:
            if night and obs.new_visit:
                new.append(self._emit(
                    ("night_presence", v.visit_id), rule="night_presence", severity="high", t=obs.t,
                    title=f"Person detected at {zone} at night, {clock}.",
                    details=f"{who} seen at {zone} at {fmt_clock(obs.t, True)}, inside the night window "
                            f"({fmt_clock(cfg.night_start)}-{fmt_clock(cfg.night_end)}).",
                    recommendation="Send the drone for a closer look and notify on-site security.",
                    zone=det.zone, frame_ids=(obs.frame_id,), entity_id=e.entity_id))

            threshold = cfg.loiter_seconds // 2 if det.action == "loitering" else cfg.loiter_seconds
            dwell = obs.t - v.zone_since
            if dwell >= threshold and not obs.new_visit:
                new.append(self._emit(
                    ("loitering", v.visit_id, v.zone), rule="loitering",
                    severity="high" if night else "medium", t=obs.t,
                    title=f"Person loitering at {zone}, {clock}.",
                    details=f"{who} has stayed at {zone} for {dwell} s (threshold {threshold} s), "
                            f"first seen {fmt_clock(v.zone_since, True)}.",
                    recommendation="Keep the drone on station, capture a close-up, and ask security to check."
                    if night else "Keep watching; ask security to check if it continues.",
                    zone=det.zone, frame_ids=tuple(v.frame_ids[-3:]), entity_id=e.entity_id))

            car = next((x for x in self.entities.values() if x.kind == "vehicle" and x.visits
                        and obs.t - x.last_seen <= 10 and x.visits[-1].zone == det.zone
                        and not self._known_vehicle(x)), None)
            if car is not None and dwell >= max(threshold // 2, 5) and not obs.new_visit:
                new.append(self._emit(
                    ("near_vehicle", v.visit_id, car.entity_id), rule="person_at_vehicle",
                    severity="high" if night else "medium", t=obs.t,
                    title=f"Person lingering beside a parked {car.name()}, {clock}.",
                    details=f"{who} has stayed beside the parked {car.name()} at {zone} for {dwell} s, "
                            f"first seen {fmt_clock(v.zone_since, True)}. The vehicle is not on the known list.",
                    recommendation="Possible tampering or theft: check the owner is present, "
                                   "keep the drone on the vehicle and call security.",
                    zone=det.zone, frame_ids=tuple(v.frame_ids[-3:]) + (car.visits[-1].frame_ids[-1],),
                    entity_id=e.entity_id))

            if det.zone in cfg.restricted_zones and (obs.new_visit or obs.zone_changed):
                new.append(self._emit(
                    ("restricted_zone", v.visit_id, det.zone), rule="restricted_zone", severity="high",
                    t=obs.t, title=f"Person in restricted area ({zone}), {clock}.",
                    details=f"{who} detected in {zone}, which is marked restricted.",
                    recommendation="Verify who it is; dispatch security if the person is not expected.",
                    zone=det.zone, frame_ids=(obs.frame_id,), entity_id=e.entity_id))

        if det.kind in ("person", "vehicle") and (SUSPICIOUS_ATTRS & set(det.attrs)) and not authorized:
            new.append(self._emit(
                ("suspicious_descriptor", e.entity_id, v.visit_id), rule="suspicious_descriptor",
                severity="high" if night else "medium", t=obs.t,
                title=f"{who} at {zone}, {clock}.",
                details=f"Description includes {', '.join(sorted(SUSPICIOUS_ATTRS & set(det.attrs)))}.",
                recommendation="Capture a close-up and review before deciding whether to escalate.",
                zone=det.zone, frame_ids=(obs.frame_id,), entity_id=e.entity_id))

        if det.kind == "person" and det.action in INTRUSION_ACTIONS:
            new.append(self._emit(
                ("intrusion", v.visit_id, det.action), rule="intrusion_behaviour", severity="critical",
                t=obs.t, title=f"Possible intrusion: person {_INTRUSION_PHRASE[det.action]} {zone}, {clock}.",
                details=f"{who} is {_INTRUSION_PHRASE[det.action]} {zone}.",
                recommendation="Treat as a break-in attempt: alert security and police, keep the drone overhead.",
                zone=det.zone, frame_ids=(obs.frame_id,), entity_id=e.entity_id))

        if det.kind == "person" and det.action == "down":
            new.append(self._emit(
                ("person_down", v.visit_id), rule="person_down", severity="critical", t=obs.t,
                title=f"Person on the ground at {zone}, {clock}.",
                details=f"{who} appears to be lying on the ground at {zone}.",
                recommendation="Possible medical emergency: call on-site staff or emergency services; "
                               "keep the drone overhead for visual updates.",
                zone=det.zone, frame_ids=(obs.frame_id,), entity_id=e.entity_id))

        if det.kind == "hazard":
            new.append(self._emit(
                ("hazard", det.label, det.zone, v.visit_id), rule="fire_or_smoke", severity="critical",
                t=obs.t, title=f"{det.label.title()} detected at {zone}, {clock}.",
                details=f"{det.label.title()} seen at {zone} at {fmt_clock(obs.t, True)}.",
                recommendation="Alert emergency services and site staff; keep the drone clear of the plume.",
                zone=det.zone, frame_ids=(obs.frame_id,), entity_id=e.entity_id))

        if det.kind == "state" and det.label == "gate_open" and night:
            new.append(self._emit(
                ("gate_open_night", det.zone), rule="gate_open_night", severity="high", t=obs.t,
                title=f"Gate left open at {zone} at night, {clock}.",
                details=f"The {zone} is open during the night window.",
                recommendation="Ask security to close the gate and check for anything that came through.",
                zone=det.zone, frame_ids=(obs.frame_id,), entity_id=e.entity_id))

        if det.kind == "vehicle" and obs.new_visit and not self._known_vehicle(e):
            n = len(e.visits)
            if n == cfg.repeat_vehicle_visits:      # once, when it first returns; not on every later visit
                new.append(self._emit(
                    ("repeat_vehicle", e.entity_id, n), rule="repeat_vehicle", severity="medium", t=obs.t,
                    title=f"Unregistered {who} returned (visit {n}), {clock}.",
                    details=f"{who} is not on the known-vehicle list and has now arrived {n} times; "
                            f"earlier visits: " + ", ".join(
                                fmt_clock(x.start) for x in e.visits[:-1]) + ".",
                    recommendation="Check whether the owner is expected; consider adding it to the "
                                   "known-vehicle list or asking security to check.",
                    zone=det.zone, frame_ids=(obs.frame_id,), entity_id=e.entity_id))
        return [a for a in new if a]

    # --------------------------------------------------------- telemetry rules
    def on_telemetry(self, p: TelemetryPoint) -> list[Alert]:
        cfg = self.cfg
        out: list[Alert | None] = []
        prev = self._last_telemetry
        clock = fmt_clock(p.t)
        if prev is not None and prev.location not in cfg.dock_locations and p.t - prev.t > cfg.telemetry_gap:
            out.append(self._emit(
                ("telemetry_gap", prev.t), rule="telemetry_gap", severity="medium", t=p.t,
                title=f"Telemetry gap of {p.t - prev.t} s, {clock}.", source="telemetry",
                details=f"No telemetry between {fmt_clock(prev.t, True)} and {fmt_clock(p.t, True)}; "
                        f"video analysis in that window cannot be tied to the drone's position.",
                recommendation="Check the datalink; treat sightings in the gap as lower confidence."))
        self._last_telemetry = p
        docked = p.location in cfg.dock_locations

        if p.battery is not None and not docked:
            level = ("critical" if p.battery <= cfg.battery_critical
                     else "low" if p.battery <= cfg.battery_low else None)
            if level and level != self._battery_level and not (level == "low" and self._battery_level == "critical"):
                out.append(self._emit(
                    ("battery", level), rule="low_battery", t=p.t, source="telemetry",
                    severity="high" if level == "critical" else "medium",
                    title=f"Drone battery {'critically ' if level == 'critical' else ''}low ({p.battery:.0f}%), {clock}.",
                    details=f"Battery at {p.battery:.0f}% while airborne at {p.location}.",
                    recommendation="Return to dock now." if level == "critical"
                    else "Plan the return to dock; avoid starting new tasks."))
            self._battery_level = level or self._battery_level

        if p.altitude is not None and not docked:
            if p.altitude > cfg.altitude_max:
                state = "high"
            elif 0 < p.altitude < cfg.altitude_min:
                state = "low"
            else:
                state = None
            if state and state != self._altitude_state:
                limit = cfg.altitude_max if state == "high" else cfg.altitude_min
                out.append(self._emit(
                    ("altitude", state, p.t), rule=f"altitude_{state}", severity="high" if state == "high" else "medium",
                    t=p.t, source="telemetry",
                    title=f"Drone altitude {'above ceiling' if state == 'high' else 'too low'} "
                          f"({p.altitude:.0f} m), {clock}.",
                    details=f"Altitude {p.altitude:.0f} m vs limit {limit:.0f} m at {p.location}.",
                    recommendation="Descend to the allowed band." if state == "high"
                    else "Climb to the minimum safe height to clear obstacles."))
            self._altitude_state = state
        return [a for a in out if a]

    def finalize(self, end_t: int) -> list[Alert]:
        """Called once at the end: a drone that went silent before the video ended is a gap too."""
        p = self._last_telemetry
        if p is not None and end_t - p.t > self.cfg.telemetry_gap and p.location not in self.cfg.dock_locations:
            a = self._emit(
                ("telemetry_gap_end", p.t), rule="telemetry_gap", severity="medium", t=end_t,
                title=f"Telemetry stopped at {fmt_clock(p.t)}, {fmt_clock(end_t)}.", source="telemetry",
                details=f"Last telemetry at {fmt_clock(p.t, True)}; video continues to {fmt_clock(end_t, True)}.",
                recommendation="Check the datalink and the drone's last known position.")
            return [a] if a else []
        return []
