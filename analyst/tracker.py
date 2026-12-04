"""Cross-frame memory: decides which detections are the SAME thing across frames and groups
sightings into visits. This is what lets the agent say "the blue F150 entered twice today"
instead of describing each frame in isolation.
"""
from __future__ import annotations

from .config import SiteConfig
from .models import Detection, Entity, Observation, Visit

_EXIT_ACTIONS = {"exits"}


def _compatible(det: Detection, e: Entity) -> bool:
    """A detection may be the same entity if everything it states agrees with what we know."""
    if det.kind != e.kind:
        return False
    if det.kind == "vehicle":
        if det.label != e.label and "vehicle" not in (det.label, e.label):
            return False
        return all(getattr(det, f) in (None, getattr(e, f)) or getattr(e, f) is None
                   for f in ("color", "make", "model"))
    if det.kind == "person":
        if det.role and e.role and det.role != e.role:
            return False
        worn = {a for a in det.attrs if " " in a}
        known = {a for a in e.attrs if " " in a}
        return not (worn and known and worn.isdisjoint(known))
    return det.label == e.label


def _has_identity(det: Detection) -> bool:
    """True when the description carries enough to recognise this subject again later."""
    if det.kind == "vehicle":
        return bool(det.color or det.make or det.model)
    if det.kind == "person":
        return bool(det.role in {"guard", "resident", "owner", "courier"} or any(" " in a for a in det.attrs))
    return False


class Tracker:
    def __init__(self, cfg: SiteConfig) -> None:
        self.cfg = cfg
        self.entities: dict[str, Entity] = {}
        self._n_entity = 0
        self._n_visit = 0

    # ------------------------------------------------------------------ helpers
    def _gap(self, kind: str) -> int:
        return self.cfg.person_gap if kind == "person" else self.cfg.vehicle_gap

    def _open_visit(self, e: Entity, t: int, leaving: bool = False) -> Visit | None:
        if not e.visits:
            return None
        v = e.visits[-1]
        if v.closed:
            return None
        # Something cannot leave without having arrived: an exit always closes the open visit,
        # however long ago it was last seen (frames are sparse; a parked truck may go unseen for an hour).
        return v if leaving or t - v.end <= self._gap(e.kind) else None

    def _new_entity(self, det: Detection, t: int) -> Entity:
        self._n_entity += 1
        prefix = {"vehicle": "veh", "person": "per"}.get(det.kind, det.kind[:3])
        e = Entity(entity_id=f"{prefix}-{self._n_entity}", kind=det.kind, label=det.label, color=det.color,
                   make=det.make, model=det.model, role=det.role, attrs=det.attrs, max_count=det.count,
                   last_seen=t)
        self.entities[e.entity_id] = e
        return e

    def _match(self, det: Detection, t: int, used: set[str]) -> Entity | None:
        pool = [e for e in self.entities.values() if e.entity_id not in used and _compatible(det, e)]
        if det.kind in ("vehicle",):
            pool.sort(key=lambda e: e.last_seen, reverse=True)
            return pool[0] if pool else None
        if det.kind == "person":
            if _has_identity(det):
                known = [e for e in pool if _has_identity(e.detection()) or e.role == det.role]
                known.sort(key=lambda e: e.last_seen, reverse=True)
                return known[0] if known else None
            # Unlabelled person: continue the most recent live anonymous track, preferring the same zone.
            live = []
            for e in pool:
                v = self._open_visit(e, t)
                if v is None or _has_identity(e.detection()):
                    continue
                same_zone = v.zone == det.zone
                if same_zone or t - v.end <= self.cfg.person_move_gap:
                    live.append((same_zone, e.last_seen, e))
            live.sort(key=lambda x: (x[0], x[1]), reverse=True)
            return live[0][2] if live else None
        # animals, hazards, objects, states: same label in the same zone
        pool = [e for e in pool if e.visits and e.visits[-1].zone == det.zone]
        pool.sort(key=lambda e: e.last_seen, reverse=True)
        return pool[0] if pool else None

    # --------------------------------------------------------------------- API
    def update(self, frame_id: int, t: int, detections: list[Detection]) -> list[Observation]:
        out: list[Observation] = []
        used: set[str] = set()
        for det in detections:
            e = self._match(det, t, used)
            new_entity = e is None
            if e is None:
                e = self._new_entity(det, t)
            else:
                # fill in details learned later ("blue truck" then "blue Ford F150")
                for f in ("color", "make", "model", "role"):
                    if getattr(e, f) is None and getattr(det, f):
                        setattr(e, f, getattr(det, f))
                if det.kind == "vehicle" and e.label == "vehicle" and det.label != "vehicle":
                    e.label = det.label
                e.attrs = tuple(dict.fromkeys(e.attrs + det.attrs))
                e.max_count = max(e.max_count, det.count)
            used.add(e.entity_id)

            visit = self._open_visit(e, t, leaving=det.action in _EXIT_ACTIONS)
            new_visit = visit is None
            prev_zone = None if new_visit else visit.zone
            if visit is None:
                self._n_visit += 1
                visit = Visit(visit_id=f"{e.entity_id}/v{len(e.visits) + 1}", entity_id=e.entity_id,
                              start=t, end=t, zone=det.zone, zone_since=t,
                              zones=[det.zone] if det.zone else [])
                e.visits.append(visit)
            zone_changed = (not new_visit) and det.zone is not None and det.zone != visit.zone
            if zone_changed:
                visit.zone, visit.zone_since = det.zone, t
                visit.zones.append(det.zone)
            elif visit.zone is None and det.zone:
                visit.zone, visit.zone_since = det.zone, t
                visit.zones.append(det.zone)
            visit.end = t
            visit.frame_ids.append(frame_id)
            e.last_seen = t
            if det.action in _EXIT_ACTIONS:
                visit.closed = True
            out.append(Observation(frame_id=frame_id, t=t, det=det, entity=e, visit=visit,
                                   new_visit=new_visit, new_entity=new_entity,
                                   zone_changed=zone_changed, prev_zone=prev_zone))
        return out
