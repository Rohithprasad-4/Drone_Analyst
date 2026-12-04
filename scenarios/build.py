"""Writes the scenario JSON files. Edit here, then run:  python scenarios/build.py"""
import json
from pathlib import Path

OUT = Path(__file__).parent


def clk(t):
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def sec(s):
    p = [int(x) for x in s.split(":")]
    return p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0)


def flight(start, end, route, battery=100.0, drain_per_min=1.0, altitude=30, step=30):
    """Telemetry for one flight: dock -> route zones in turn -> dock. Battery drains steadily."""
    t0, t1 = sec(start), sec(end)
    pts = [{"time": clk(t0 - 30), "location": "dock", "altitude": 0, "battery": battery}] if t0 >= 30 else []
    n = 0
    for t in range(t0, t1 + 1, step):
        loc = route[(n // 4) % len(route)]
        pts.append({"time": clk(t), "location": loc, "altitude": altitude,
                    "battery": round(battery - drain_per_min * (t - t0) / 60, 1)})
        n += 1
    pts.append({"time": clk(t1 + 30), "location": "dock", "altitude": 0, "battery": round(battery - drain_per_min * (t1 - t0) / 60, 1)})
    return pts


def frames(*pairs):
    return [{"time": t, "text": x} for t, x in pairs]


def exp(*pairs):
    return [{"rule": r, "time": t} for r, t in pairs]


def write(name, title, description, telemetry, frs, expected, config=None):
    data = {"name": name, "title": title, "description": description, "config": config or {},
            "telemetry": telemetry, "frames": frs, "expected": expected}
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=1))


ROUTE = ["main gate", "driveway", "garage", "backyard"]
KNOWN = {"known_vehicles": ["white toyota camry"]}

write("midnight_loiter", "Person lingering at the gate after midnight",
      "A person stands at the main gate for 90 s at midnight. No single frame is alarming; the dwell time is.",
      flight("00:00", "00:03", ["main gate"]),
      frames(("00:00:00", "Person standing near the main gate"), ("00:00:30", "Person standing near the main gate"),
             ("00:01:00", "Person standing near the main gate"), ("00:01:30", "Person standing near the main gate"),
             ("00:02:00", "Driveway empty")),
      exp(("night_presence", "00:00"), ("loitering", "00:01")))

write("repeat_truck", "The same blue truck returns twice in one day",
      "A blue Ford F150 that is not on the known-vehicle list visits at 08:15 and again at 15:40.",
      flight("08:10", "08:45", ROUTE) + flight("15:35", "15:55", ROUTE),
      frames(("08:15:00", "Blue Ford F150 enters the main gate"), ("08:16:00", "Blue Ford F150 parked at the garage"),
             ("08:25:00", "Blue Ford F150 parked at the garage"), ("08:40:00", "Blue Ford F150 leaving the driveway"),
             ("15:40:00", "Blue Ford F150 at the main gate"), ("15:42:00", "Blue Ford F150 parked at the garage"),
             ("15:50:00", "Blue Ford F150 leaving the driveway")),
      exp(("repeat_vehicle", "15:40")))

write("resident_vehicle", "Resident car comes and goes (no alert expected)",
      "A known car visits twice. A system that alerted on every repeat visit would be noise.",
      flight("07:25", "07:35", ROUTE) + flight("18:00", "18:05", ROUTE),
      frames(("07:30:00", "White Toyota Camry parked in the driveway"), ("07:33:00", "White Toyota Camry leaving the driveway"),
             ("18:00:30", "White Toyota Camry enters the driveway")),
      [], KNOWN)

write("daytime_passerby", "Passer-by and delivery in daylight (no alert expected)",
      "A person walks along the street and a delivery man spends 30 s at the front door. Neither should alert.",
      flight("11:00", "11:07", ROUTE),
      frames(("11:00:00", "Person walking along the street"), ("11:00:20", "Person walking along the street"),
             ("11:05:00", "Delivery man carrying a package to the front door"),
             ("11:05:30", "Delivery man at the front door"), ("11:06:30", "Package at the front door")),
      [])

write("smoke_garage", "Smoke near the garage", "Smoke is visible for two consecutive frames; one alert, not two.",
      flight("14:18", "14:26", ROUTE),
      frames(("14:20:00", "Smoke rising near the garage"), ("14:21:00", "Smoke still rising near the garage"),
             ("14:25:00", "Garage clear")),
      exp(("fire_or_smoke", "14:20")))

write("restricted_zone", "Person at the back door in daylight",
      "A restricted zone alerts at any time of day, unlike the night rule.",
      flight("13:58", "14:03", ROUTE),
      frames(("14:00:00", "A person near the back door"), ("14:00:30", "A person near the back door")),
      exp(("restricted_zone", "14:00")))

write("night_climbing", "Masked person climbing the fence at night",
      "One frame trips four different rules; each is a separate alert with its own recommendation.",
      flight("02:08", "02:14", ROUTE),
      frames(("02:10:00", "Masked person climbing the fence")),
      exp(("night_presence", "02:10"), ("restricted_zone", "02:10"), ("suspicious_descriptor", "02:10"),
          ("intrusion_behaviour", "02:10")))

write("gate_open", "Side gate left open",
      "An open gate is normal at noon and an alert at 23:30.",
      flight("12:00", "12:03", ROUTE) + flight("23:30", "23:33", ROUTE),
      frames(("12:01:00", "The side gate is left open"), ("23:31:00", "The side gate is left open")),
      exp(("gate_open_night", "23:31")))

write("person_down", "Person lying on the ground", "A safety (not security) alert.",
      flight("16:28", "16:33", ROUTE),
      frames(("16:30:00", "A man lying on the ground near the driveway")),
      exp(("person_down", "16:30")))

write("telemetry_faults", "Drone health: battery, altitude and a datalink gap",
      "No video content at all; the drone's own telemetry raises the alerts.",
      [{"time": "10:00:00", "location": "driveway", "altitude": 30, "battery": 40},
       {"time": "10:01:00", "location": "driveway", "altitude": 30, "battery": 30},
       {"time": "10:02:00", "location": "garage", "altitude": 30, "battery": 24},
       {"time": "10:03:00", "location": "garage", "altitude": 135, "battery": 22},
       {"time": "10:04:00", "location": "garage", "altitude": 30, "battery": 21},
       {"time": "10:14:00", "location": "backyard", "altitude": 30, "battery": 12},
       {"time": "10:15:00", "location": "dock", "altitude": 0, "battery": 11}],
      frames(("10:00:00", "Driveway empty")),
      exp(("low_battery", "10:02"), ("altitude_high", "10:03"), ("telemetry_gap", "10:14"), ("low_battery", "10:14")))

full = (flight("00:00", "00:03", ["main gate"]) + flight("08:10", "08:45", ROUTE) + flight("11:00", "11:10", ROUTE)
        + flight("14:00", "14:26", ROUTE) + flight("15:35", "15:55", ROUTE) + flight("18:00", "18:05", ROUTE)
        + flight("23:30", "23:40", ROUTE))
write("full_day", "A full day at the property",
      "Seven drone flights across one day: midnight loiterer, a returning truck, a resident car, a delivery, "
      "a back-door visitor, smoke, a left-open gate and a masked climber.",
      full,
      frames(("00:00:00", "Person standing near the main gate"), ("00:00:30", "Person standing near the main gate"),
             ("00:01:00", "Person standing near the main gate"), ("00:01:30", "Person standing near the main gate"),
             ("00:02:00", "Driveway empty"),
             ("08:10:00", "Garage quiet, no activity"), ("08:15:00", "Blue Ford F150 enters the main gate"),
             ("08:16:00", "Blue Ford F150 parked at the garage"), ("08:25:00", "Blue Ford F150 parked at the garage"),
             ("08:30:00", "White Toyota Camry parked in the driveway"),
             ("08:40:00", "Blue Ford F150 leaving the driveway"), ("08:45:00", "Driveway empty"),
             ("11:00:00", "Person walking along the street"), ("11:00:20", "Person walking along the street"),
             ("11:05:00", "Delivery man carrying a package to the front door"),
             ("11:05:30", "Delivery man at the front door"), ("11:06:30", "Package at the front door"),
             ("11:08:00", "A dog near the mailbox"),
             ("14:00:00", "A person near the back door"), ("14:00:30", "A person near the back door"),
             ("14:05:00", "Back door quiet"), ("14:20:00", "Smoke rising near the garage"),
             ("14:21:00", "Smoke still rising near the garage"), ("14:25:00", "Garage clear"),
             ("15:40:00", "Blue Ford F150 at the main gate"), ("15:42:00", "Blue Ford F150 parked at the garage"),
             ("15:50:00", "Blue Ford F150 leaving the driveway"),
             ("18:00:30", "White Toyota Camry enters the driveway"),
             ("18:02:00", "Lights flickering at the garage"),
             ("23:30:30", "The side gate is left open"), ("23:32:00", "Unclear shape near the fence"),
             ("23:35:00", "Masked person climbing the fence")),
      exp(("night_presence", "00:00"), ("loitering", "00:01"), ("restricted_zone", "14:00"),
          ("fire_or_smoke", "14:20"), ("repeat_vehicle", "15:40"), ("gate_open_night", "23:30"),
          ("night_presence", "23:35"), ("restricted_zone", "23:35"), ("suspicious_descriptor", "23:35"),
          ("intrusion_behaviour", "23:35")), KNOWN)
print("wrote", len(list(OUT.glob('*.json'))), "scenarios")
