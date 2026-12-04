"""Site configuration: every threshold the alert rules use lives here, in one place."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SiteConfig:
    # Night window, seconds since midnight. 22:00 -> 05:00 wraps past midnight.
    night_start: int = 22 * 3600
    night_end: int = 5 * 3600

    # Loitering: a person staying in one zone this long (seconds). Halved when the
    # frame text itself says "loitering"/"lingering".
    loiter_seconds: int = 60

    # Visit continuity: the longest silence (seconds) after which a new sighting is a NEW visit.
    person_gap: int = 120
    vehicle_gap: int = 900
    # An unlabelled person changing zone is treated as the same person only if seen this recently.
    person_move_gap: int = 60

    restricted_zones: frozenset = frozenset({"back door", "fence line", "roof", "backyard"})
    # Vehicles that belong here, written as words, e.g. "white toyota camry".
    known_vehicles: tuple = ()
    authorized_roles: frozenset = frozenset({"guard", "security", "resident", "owner"})
    repeat_vehicle_visits: int = 2

    # Drone health.
    battery_low: float = 25.0
    battery_critical: float = 15.0
    altitude_min: float = 10.0   # only checked while airborne
    altitude_max: float = 120.0
    telemetry_gap: int = 120
    dock_locations: frozenset = frozenset({"dock", "docking station", "base", "charging pad"})

    def is_night(self, t: int) -> bool:
        s, e = self.night_start, self.night_end
        t %= 86400
        return (t >= s or t < e) if s > e else (s <= t < e)
