"""Rule-based frame parser: turns a text description of one frame into structured detections.

Input  : "Frame 7: blue Ford F150 parked at garage, a person in a red jacket near the main gate"
Output : [Detection(vehicle/truck, blue, ford, f150, zone=garage, action=parked),
          Detection(person, attrs=('red jacket',), zone=main gate)]

It is a lexicon + token scan, not a language model. It handles word order and phrasing variety
within its vocabulary, and flags anything it could not interpret (``unparsed``) instead of guessing.
"""
from __future__ import annotations

import re

from . import lexicon as L
from .models import Detection, ParsedFrame

_PREFIX_RE = re.compile(r"^\s*(?:frame\s*#?\s*\d+\s*[:\-.)]\s*)", re.I)
_MODEL_HYPHEN_RE = re.compile(r"\b([A-Za-z])-(\d{2,4})\b")
_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")
_GATE_OPEN_RE = re.compile(
    r"\b(?:(main|front|side|back|rear)\s+)?gate\s+(?:(?:is|was|left|remains|stays|standing|being)\s+)*"
    r"(?:wide\s+)?open\b|\bopen\s+(?:(main|front|side|back|rear)\s+)?gate\b", re.I)
_ZONE_FOR_QUALIFIER = {"side": "side gate", "back": "back gate", "rear": "back gate"}


class _Pending:
    __slots__ = ("color", "colormod", "make", "model", "adjs", "count", "garments")

    def __init__(self) -> None:
        self.color = self.colormod = self.make = self.model = None
        self.adjs: list[str] = []
        self.count: int | None = None
        self.garments: list[str] = []

    def has_vehicle_hint(self) -> bool:
        return bool(self.make or self.model)

    def color_text(self) -> str | None:
        # "dark"/"light" alone is not a colour ("a figure in dark clothing"); only "dark blue" etc. counts
        if self.color and self.colormod:
            return f"{self.colormod} {self.color}"
        return self.color


def _normalise(text: str) -> str:
    text = _PREFIX_RE.sub("", text or "")
    text = _MODEL_HYPHEN_RE.sub(r"\1\2", text)
    return text


def _match(low: list[str], i: int):
    for n in range(min(L.MAX_PHRASE, len(low) - i), 0, -1):
        hit = L.PHRASES.get(tuple(low[i:i + n]))
        if hit:
            return hit, n
    return None, 1


def _singular(token: str) -> str | None:
    """'trucks' -> 'truck' when 'truck' is a known noun and 'trucks' is not."""
    if token.endswith("s") and (token,) not in L.PHRASES and (token[:-1],) in L.PHRASES:
        if L.PHRASES[(token[:-1],)][0] == "noun":
            return token[:-1]
    return None


def _looks_like_model(orig: str, low: str) -> bool:
    if low in L.STOPWORDS or low in L.ARTICLES or (low,) in L.PHRASES:
        return False
    return low in L.MODEL_TYPES or any(c.isdigit() for c in low) or orig[:1].isupper()


def _build_detection(noun, pend: _Pending, plural: bool, token: str) -> Detection:
    kind, label, role, extra = noun
    model = pend.model
    if kind == "vehicle" and label == "vehicle" and model in L.MODEL_TYPES:
        label = L.MODEL_TYPES[model]
    count = pend.count or (2 if plural or token in L.PLURAL_GROUP else 1)
    attrs = tuple(extra) + tuple(pend.adjs) + tuple(pend.garments)
    return Detection(kind=kind, label=label, color=pend.color_text(), make=pend.make, model=model,
                     role=role, attrs=attrs, count=count)


def _flush_vehicle(pend: _Pending, items: list) -> None:
    if pend.has_vehicle_hint():
        label = L.MODEL_TYPES.get(pend.model, "vehicle")
        items.append(("det", Detection(kind="vehicle", label=label, color=pend.color_text(),
                                       make=pend.make, model=pend.model, attrs=tuple(pend.adjs))))
        pend.__init__()


def _scan(text: str) -> list:
    toks = _TOKEN_RE.findall(text)
    low = [t.lower() for t in toks]
    items: list = []
    pend = _Pending()
    i = 0
    while i < len(toks):
        hit, n = _match(low, i)
        word = low[i]
        plural = False
        if hit is None:
            sing = _singular(word)
            if sing:
                hit, n, plural = L.PHRASES[(sing,)], 1, True
        if hit is None:
            if word not in L.ARTICLES:
                _flush_vehicle(pend, items)
            i += 1
            continue

        typ, val = hit
        if typ == "colormod":
            pend.colormod = val
        elif typ == "color":
            if i + 1 < len(toks) and low[i + 1] in L.GARMENTS:
                garment = f"{val} {low[i + 1]}"
                person = next((d for k, d in reversed(items) if k == "det" and d.kind == "person"), None)
                if person is not None:
                    person.attrs += (garment,)
                else:
                    pend.garments.append(garment)
                i += 2
                continue
            pend.color = val
        elif typ == "garment":
            pass                                   # a garment word with no colour adds nothing
        elif typ == "adj":
            pend.adjs.append(val)
        elif typ == "make":
            pend.make = val
            if i + 1 < len(toks) and _looks_like_model(toks[i + 1], low[i + 1]):
                pend.model = low[i + 1]
                i += 1
        elif typ == "count":
            pend.count = val
        elif typ == "noun":
            prev = low[i - 1] if i else ""
            prev2 = low[i - 2] if i > 1 else ""
            negated = prev in L.NEGATORS or (prev in {"other", "more", "any"} and prev2 in L.NEGATORS)
            if not negated:
                items.append(("det", _build_detection(val, pend, plural, word)))
            pend = _Pending()
        elif typ == "zone":
            _flush_vehicle(pend, items)
            items.append(("zone", val))
        elif typ == "action":
            _flush_vehicle(pend, items)
            items.append(("action", val))
        i += n
        # a bare model token such as "F150" with no make
        if i < len(toks) and typ != "make" and low[i] in L.MODEL_TYPES and (low[i],) not in L.PHRASES:
            pend.model = low[i]
            i += 1
    _flush_vehicle(pend, items)
    return items


def _assign(items: list) -> list[Detection]:
    """Give each detection the zone and action that sit closest to it in the sentence."""
    det_idx = [i for i, (k, _) in enumerate(items) if k == "det"]
    claimed: set[int] = set()
    for pos, i in enumerate(det_idx):
        det: Detection = items[i][1]
        nxt = det_idx[pos + 1] if pos + 1 < len(det_idx) else len(items)
        prv = det_idx[pos - 1] if pos > 0 else -1
        right = range(i + 1, nxt)
        left = range(prv + 1, i)

        zone = next((items[j][1] for j in right if items[j][0] == "zone"), None)
        if zone is None:
            zone = next((items[j][1] for j in reversed(range(0, i)) if items[j][0] == "zone"), None)
        if zone is None:
            zone = next((items[j][1] for j in range(i + 1, len(items)) if items[j][0] == "zone"), None)
        det.zone = zone

        action = next((items[j][1] for j in right if items[j][0] == "action" and j not in claimed), None)
        if action is not None:
            claimed.add(next(j for j in right if items[j][0] == "action" and j not in claimed))
        else:
            for j in reversed(left):
                if items[j][0] == "action" and j not in claimed and i - j <= 3:
                    action = items[j][1]
                    claimed.add(j)
                    break
        if det.kind == "vehicle" and action not in (None, "enters", "exits", "parked", "approaching"):
            action = None          # a van cannot "walk past": drop actions that only make sense for people
        det.action = action
    return [items[i][1] for i in det_idx]


def parse_frame(text: str) -> ParsedFrame:
    s = _normalise(text)
    states: list[Detection] = []

    def _gate(m: re.Match) -> str:
        qualifier = (m.group(1) or m.group(2) or "").lower()
        zone = _ZONE_FOR_QUALIFIER.get(qualifier, "main gate")
        states.append(Detection(kind="state", label="gate_open", zone=zone))
        return " "

    s = _GATE_OPEN_RE.sub(_gate, s)
    dets = _assign(_scan(s))
    dets += states
    low = [t.lower() for t in _TOKEN_RE.findall(s)]
    empty = False
    if not dets:
        empty = any(w in L.EMPTY_WORDS for w in low) or any(
            tuple(low[i:i + len(p)]) == p for p in L.EMPTY_PHRASES for i in range(len(low)))
    unparsed = (not dets) and (not empty) and bool(s.strip())
    return ParsedFrame(detections=dets, empty=empty, unparsed=unparsed)


def parse_location(text: str) -> str:
    """Telemetry location string -> canonical zone name ('gate' -> 'main gate'); docks stay 'dock'."""
    s = (text or "").strip().lower()
    if s in {"dock", "docking station", "base", "charging pad", "home"}:
        return "dock"
    low = _TOKEN_RE.findall(s)
    i = 0
    while i < len(low):
        hit, n = _match(low, i)
        if hit and hit[0] == "zone":
            return hit[1]
        i += n
    return s


def find_zone(text: str) -> str | None:
    """First zone mentioned anywhere in free text (used for questions like 'what happened at the gate?')."""
    low = [t.lower() for t in _TOKEN_RE.findall(text or "")]
    i = 0
    while i < len(low):
        hit, n = _match(low, i)
        if hit and hit[0] == "zone":
            return hit[1]
        i += n
    return None
