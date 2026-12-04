# Architecture

## Data flow

```mermaid
flowchart LR
    VID[Real video clip<br/>offline, run once] --> DET[YOLOv8n detector<br/>people and vehicles, zone, motion] --> FRM
    TEL[Drone telemetry<br/>time, location, altitude, battery] --> PIPE
    FRM[Video frames<br/>text descriptions at 1 fps] --> KF[Keyframe selection<br/>changed scene + 30 s heartbeat]
    KF --> PAR[Frame parser<br/>objects, zone, action]
    PAR --> TRK[Entity tracker<br/>same subject across frames, visits]
    TRK --> PIPE[Pipeline]
    PIPE --> RUL[Rule engine<br/>security, safety, drone health]
    RUL --> ALR[(Alerts + recommended action)]
    PIPE --> LOG[(Event log)]
    PIPE --> IDX[(Frame index<br/>SQLite + FTS5)]
    IDX --> QA[Q&A agent<br/>rule-based, Gemini optional]
    ALR --> UI[Streamlit dashboard]
    LOG --> UI
    IDX --> UI
    QA --> UI
```

Plain-text version:

```
telemetry ----------------------------------+
                                             v
frames -> keyframe select -> parser -> tracker -> pipeline -> rules -> alerts
                                  |                   |
                                  +-------> frame index (SQLite + FTS5) -> Q&A
                                                      |
                                      alerts + log + index + Q&A -> dashboard
```

## Components

| Stage | File | Responsibility |
|---|---|---|
| Sampling | `analyst/sampling.py` | Keeps a frame when the description changes, plus a heartbeat every 30 s while something is present |
| Parser | `analyst/parser.py`, `lexicon.py` | Text to detections (kind, label, colour, make, model, zone, action) |
| Tracker | `analyst/tracker.py` | Decides which detections are the same entity; groups sightings into visits using per-type time gaps |
| Rules | `analyst/rules.py` | Named alert functions over tracker state; each alert carries a recommended action |
| Config | `analyst/config.py` | One `SiteConfig` holds all thresholds |
| Pipeline | `analyst/pipeline.py` | Merges telemetry and frames in time order; produces log, alerts, entities |
| Index | `analyst/index.py` | SQLite: `frames`, `detections`, `telemetry`, plus an FTS5 table for free text |
| Q&A | `analyst/qa.py`, `llm.py` | Answers from structured memory; optional LLM sees only those facts |

## Storage

- `frames`: one row per frame (time, text, drone location, altitude, battery).
- `detections`: one row per object per frame, with entity and visit ids.
- `frames_fts`: FTS5 document per frame for free-text search, with synonyms (truck matches pickup).
- B-tree indexes on time, label, kind, zone and entity.
- Query paths: by time range, by object (label/colour/zone), by free text.

## Alerting

- Alerts fire when the condition is first met (for example, when dwell time crosses the threshold), not at end of day.
- Each alert is de-duplicated per visit, so one person standing for ten minutes gives one alert.
- Severity: critical, high, medium, low. Night raises loitering from medium to high.
- Telemetry rules run on the same clock, so a drone gap is reported alongside video events.

## Scaling (measured, `results/scale.json`)

| Measure | Result |
|---|---|
| Frames processed (7 synthetic days, 1 fps) | 604,800 |
| Keyframes kept (changed + heartbeat) | 6,279 (about 1%) |
| Day-1 pipeline time | 1.26 s all frames, 0.09 s keyframes |
| Index size | 97.5 MB all frames, 2.4 MB keyframes |
| Query time, all frames | 10 ms by time, 136 ms by object (40k rows) |
| Dropping the heartbeat | Day-1 loitering alerts fall from 21 to 3 |

Design consequences for production:
- Per drone, the pipeline is stateless apart from the tracker and rule state, so drones can be sharded across workers.
- Replace the text parser with a vision-language model on keyframes only; the heartbeat keeps its cost bounded.
- Move SQLite to Postgres (or a vector store for embeddings) and put a queue between ingest and analysis.
- Keep rules and thresholds in config so each property can differ.

## Sanity check of the design (assumptions and known weak points)

- Identity uses colour, make and model only, so two identical white vans merge. Production needs plate reading or appearance embeddings.
- The heartbeat is a trade-off: a shorter interval catches more but costs more. Measured, not guessed.
- Memory is in-process for one day; persistence and multi-day tracking are not built.
