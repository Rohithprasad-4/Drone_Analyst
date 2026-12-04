# Feature Spec: Drone Security Analyst Agent

## Who it is for
The owner or manager of a property (home, warehouse, small campus) with a docked drone that flies a fixed patrol.

## The problem
A docked drone produces hours of video and telemetry a day. Nobody watches all of it. The owner finds out about a break-in, a fire or a collapsed person the next morning, if at all. When they want to know "did that truck come yesterday?", they scrub through footage by hand.

## Value to the property owner
1. **Attention only when it matters.** The agent watches everything and speaks up only for events that need a human, with a recommended next step.
2. **A memory of the day.** It recognises the same vehicle or person across hours ("the blue Ford F150 came twice") instead of describing each frame in isolation.
3. **Searchable history.** Any frame can be found by time, object or free text, without watching footage.
4. **Drone health is part of security.** A drone low on battery or out of contact is a blind spot, so it is flagged like any other risk.

## Key requirements

### R1. Understand each frame and keep context across the whole day
- Turn each frame (text description) plus the drone's telemetry into structured detections: type, colour, make/model, zone, action.
- Decide which sightings are the same subject and group them into visits.
- **Acceptance:** a truck seen at 08:15 and again at 15:40 is logged as one vehicle with two visits, and the second arrival is reported as a return. Test: `tests/test_tracker.py`, scenario `repeat_truck`.

### R2. Raise alerts immediately, each with a recommended action
- Security: loitering, person at night, restricted area, climbing or forcing entry, suspicious descriptor, gate open at night, repeat unregistered vehicle.
- Safety: person on the ground, fire or smoke.
- Drone health: low or critical battery, altitude out of band, telemetry gap.
- Thresholds (night window, loiter time, restricted zones, known vehicles) are set per site in one config, not hard-coded in rules.
- **Acceptance:** a person standing at the main gate after midnight raises "Person loitering at main gate" at the moment the dwell threshold is crossed, not at the end of the day. Test: `tests/test_rules.py`, scenario `midnight_loiter`.

### R3. Index every frame and answer follow-up questions
- Store each frame with timestamp, drone position and detections; query by time, by object, or by free text.
- Answer questions such as "show all truck events" or "what objects were in the video?" from the stored facts only, and say so when the facts do not contain the answer.
- At scale, keep the index small by analysing keyframes (changed scenes plus a heartbeat) rather than every frame.
- **Acceptance:** "show all truck events" returns every frame with a truck, ordered by time. Tests: `tests/test_logs_and_index.py`, `tests/test_qa.py`.

## Out of scope for this prototype
- Live video: the main scenarios use text frame descriptions, which the brief allows. Three scenarios are generated offline from real CCTV clips by a local object detector (people and vehicles, position, walking or standing, rough colour). It does not recognise actions such as climbing, or clothing.
- Identifying individuals or reading plates.
- Multi-day timelines and multiple drones.
