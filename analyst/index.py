"""Frame-by-frame index in SQLite.

Every frame is stored with its timestamp, text, the drone's position at that moment and the
structured detections found in it, so it can be queried by time, by object or by free text.
Free-text search uses SQLite FTS5; object queries use ordinary indexed columns.
"""
from __future__ import annotations

import re
import sqlite3

from .models import fmt_clock
from .parser import find_zone, parse_frame
from .pipeline import Analysis

SCHEMA = """
CREATE TABLE frames (frame_id INTEGER PRIMARY KEY, t INTEGER, clock TEXT, text TEXT,
                     drone_location TEXT, altitude REAL, battery REAL, unparsed INTEGER);
CREATE TABLE detections (id INTEGER PRIMARY KEY AUTOINCREMENT, frame_id INTEGER, t INTEGER, kind TEXT,
                         label TEXT, color TEXT, make TEXT, model TEXT, role TEXT, attrs TEXT, zone TEXT,
                         action TEXT, count INTEGER, entity_id TEXT, visit_id TEXT, name TEXT);
CREATE TABLE telemetry (t INTEGER, location TEXT, altitude REAL, battery REAL);
CREATE VIRTUAL TABLE frames_fts USING fts5(doc);
CREATE INDEX ix_frames_t ON frames(t);
CREATE INDEX ix_det_t ON detections(t);
CREATE INDEX ix_det_label ON detections(label);
CREATE INDEX ix_det_kind ON detections(kind);
CREATE INDEX ix_det_zone ON detections(zone);
CREATE INDEX ix_det_entity ON detections(entity_id);
CREATE INDEX ix_tel_t ON telemetry(t);
"""

# Extra words that should find a frame: asking for "pickup" or "people" must reach truck/person frames.
SYNONYMS = {"truck": "pickup lorry", "person": "people man woman individual", "car": "sedan",
            "van": "minivan", "motorcycle": "motorbike scooter bike", "fire": "flames burning",
            "package": "parcel delivery", "bicycle": "bike"}


class FrameIndex:
    def __init__(self, path: str = ":memory:") -> None:
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)

    # ------------------------------------------------------------------ loading
    def add_analysis(self, a: Analysis) -> "FrameIndex":
        obs_by_frame: dict[int, list] = {}
        for o in a.observations:
            obs_by_frame.setdefault(o.frame_id, []).append(o)
        frames, dets, docs = [], [], []
        for rec in a.frames:
            f, tel = rec.raw, rec.telemetry
            frames.append((f.frame_id, f.t, fmt_clock(f.t, True), f.text, tel.location if tel else None,
                           tel.altitude if tel else None, tel.battery if tel else None, int(rec.parsed.unparsed)))
            words = [f.text]
            for o in obs_by_frame.get(f.frame_id, []):
                d = o.det
                dets.append((f.frame_id, f.t, d.kind, d.label, d.color, d.make, d.model, d.role,
                             " ".join(d.attrs), d.zone, d.action, d.count, o.entity.entity_id,
                             o.visit.visit_id, d.name()))
                words += [d.kind, d.label, SYNONYMS.get(d.label, ""), d.color or "", d.make or "",
                          d.model or "", d.role or "", " ".join(d.attrs), d.zone or "", d.action or ""]
            docs.append((f.frame_id, " ".join(w for w in words if w)))
        with self.con:
            self.con.executemany("INSERT INTO frames VALUES (?,?,?,?,?,?,?,?)", frames)
            self.con.executemany("INSERT INTO detections (frame_id,t,kind,label,color,make,model,role,attrs,"
                                 "zone,action,count,entity_id,visit_id,name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", dets)
            self.con.executemany("INSERT INTO telemetry VALUES (?,?,?,?)",
                                 [(p.t, p.location, p.altitude, p.battery) for p in a.telemetry])
            self.con.executemany("INSERT INTO frames_fts(rowid, doc) VALUES (?,?)", docs)
        return self

    def add_rows(self, frames: list, dets: list, docs: list) -> None:
        """Bulk path used by the scale benchmark (rows already shaped like the tables)."""
        with self.con:
            self.con.executemany("INSERT INTO frames VALUES (?,?,?,?,?,?,?,?)", frames)
            self.con.executemany("INSERT INTO detections (frame_id,t,kind,label,color,make,model,role,attrs,"
                                 "zone,action,count,entity_id,visit_id,name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", dets)
            self.con.executemany("INSERT INTO frames_fts(rowid, doc) VALUES (?,?)", docs)

    # ----------------------------------------------------------------- queries
    _EVENT_SQL = ("SELECT d.frame_id, d.t, f.clock, f.text, f.drone_location, d.entity_id, d.visit_id, d.kind, "
                  "d.label, d.color, d.make, d.model, d.zone, d.action, d.name FROM detections d "
                  "JOIN frames f ON f.frame_id = d.frame_id")

    def by_time(self, start: int, end: int, limit: int | None = None) -> list[dict]:
        """All frames between two times (seconds since midnight), each with its detections."""
        rows = self.con.execute("SELECT * FROM frames WHERE t BETWEEN ? AND ? ORDER BY t"
                                + (f" LIMIT {int(limit)}" if limit else ""), (start, end)).fetchall()
        if not rows:
            return []
        # one query for every detection in the range (not one query per frame)
        by_frame: dict[int, list[dict]] = {}
        for d in self.con.execute(
                "SELECT frame_id, label, color, make, model, zone, action, entity_id, name FROM detections "
                "WHERE t BETWEEN ? AND ?", (rows[0]["t"], rows[-1]["t"])):
            by_frame.setdefault(d["frame_id"], []).append(dict(d))
        out = []
        for r in rows:
            d = dict(r)
            d["detections"] = by_frame.get(r["frame_id"], [])
            out.append(d)
        return out

    def by_object(self, term: str, start: int | None = None, end: int | None = None,
                  zone: str | None = None, limit: int | None = None) -> list[dict]:
        """'truck', 'blue truck', 'people', 'person at the main gate' -> every matching event, in time order."""
        where, args = self._filter_for(term)
        if where is None:
            return []
        if zone:
            where.append("d.zone = ?")
            args.append(zone)
        if start is not None:
            where.append("d.t >= ?")
            args.append(start)
        if end is not None:
            where.append("d.t <= ?")
            args.append(end)
        sql = self._EVENT_SQL + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY d.t"
        if limit:
            sql += f" LIMIT {int(limit)}"
        return [dict(r) for r in self.con.execute(sql, args)]

    @staticmethod
    def _filter_for(term: str):
        """Turn a phrase into SQL conditions using the same parser the agent uses on frames."""
        dets = parse_frame(term).detections
        if not dets:
            return None, []
        clauses, args = [], []
        for d in dets:
            c, a = [], []
            if d.label == "vehicle":
                c.append("d.kind = 'vehicle'")
            else:
                c.append("d.label = ?")
                a.append(d.label)
            for col in ("color", "make", "model", "role"):
                v = getattr(d, col)
                if v:
                    c.append(f"d.{col} = ?")
                    a.append(v)
            if d.zone:
                c.append("d.zone = ?")
                a.append(d.zone)
            clauses.append("(" + " AND ".join(c) + ")")
            args += a
        return ["(" + " OR ".join(clauses) + ")"], args

    def search(self, text: str, limit: int = 20) -> list[dict]:
        """Free-text search over frames (FTS5). Words are AND-ed; if that finds nothing, OR-ed."""
        words = [w for w in re.findall(r"[A-Za-z0-9]+", text.lower()) if w not in
                 {"the", "a", "an", "of", "at", "in", "on", "show", "me", "all", "any", "did", "was", "were"}]
        if not words:
            return []
        for joiner in (" ", " OR "):
            q = joiner.join(f'"{w}"' for w in words)
            rows = self.con.execute(
                "SELECT f.* FROM frames_fts JOIN frames f ON f.frame_id = frames_fts.rowid "
                "WHERE frames_fts MATCH ? ORDER BY f.t LIMIT ?", (q, limit)).fetchall()
            if rows:
                return [dict(r) for r in rows]
        return []

    def frame(self, frame_id: int) -> dict | None:
        r = self.con.execute("SELECT * FROM frames WHERE frame_id=?", (frame_id,)).fetchone()
        return dict(r) if r else None

    def counts(self) -> dict:
        n_frames = self.con.execute("SELECT COUNT(*) FROM frames").fetchone()[0]
        by_label = {r[0]: r[1] for r in self.con.execute(
            "SELECT label, COUNT(*) FROM detections GROUP BY label ORDER BY 2 DESC")}
        return {"frames": n_frames, "by_label": by_label}

    def telemetry_between(self, start: int, end: int) -> list[dict]:
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM telemetry WHERE t BETWEEN ? AND ? ORDER BY t", (start, end))]


def _events_for(self: "FrameIndex", entity_ids: list[str]) -> list[dict]:
    if not entity_ids:
        return []
    marks = ",".join("?" * len(entity_ids))
    return [dict(r) for r in self.con.execute(
        f"{self._EVENT_SQL} WHERE d.entity_id IN ({marks}) ORDER BY d.t", entity_ids)]


FrameIndex.events_for = _events_for
