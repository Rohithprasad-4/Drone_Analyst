# Drone Security Analyst

A docked drone patrols one property. This agent turns the drone's telemetry and
video-frame descriptions into a searchable log, keeps track of who and what it has
seen across the whole day, raises alerts with recommended actions, and answers
follow-up questions.

Built for the FlytBase Agentic AI Engineer assignment. Frames are text descriptions
(as the brief allows), so the frame parser is a readable lexicon that stands in for a
vision-language model. Three scenarios are generated from real CCTV clips by a local object
detector (`experiments/video_to_scenario.py`). Everything runs offline; Gemini is an optional add-on for
answering questions.

## Documents

- [Feature spec](docs/FEATURE_SPEC.md)
- [Architecture](docs/ARCHITECTURE.md)
- [AI tool usage](docs/AI_USAGE.md) (author must fill in the marked sections)
- [Sample output](docs/SAMPLE_OUTPUT.md)

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
python -m pytest            # 82 tests
```

Pick a scenario from the list on the first page and press **Run analysis**, or choose "Write your own" and type lines like:

```
12:00 Blue Ford F150 at the main gate
00:15 Person standing at the main gate
```

Telemetry lines look like `00:01, location: gate, altitude 30, battery 92`.

## What is in the box

| Path | What it does |
|---|---|
| `analyst/parser.py`, `lexicon.py` | Text frame to objects (colour, make, type, zone, action) |
| `analyst/tracker.py` | Decides which sightings are the same subject; builds visits |
| `analyst/rules.py` | Alert rules (security, safety, drone health), each with a recommended action |
| `analyst/pipeline.py` | Telemetry + frames to log, alerts, subjects |
| `analyst/index.py` | SQLite + FTS5 frame index: query by time, object or free text |
| `analyst/sampling.py` | Keyframe selection (changed scenes + 30 s heartbeat) |
| `experiments/video_to_scenario.py` | Real video clip to scenario file: a local YOLOv8n detector (no API key) finds people and vehicles, mapped to zones and written as frame text |
| `analyst/qa.py`, `llm.py` | Follow-up questions: rule-based by default, Gemini optional |
| `app.py` | Streamlit app: scenario picker, then results (alerts, activity log, frame index, questions) |
| `scenarios/` | 11 scenarios with hand-written expected alerts |
| `experiments/` | Paraphrase test, memory ablation, scale benchmark |
| `results/` | Outputs of those experiments (used in the report) |
| `tests/` | 82 tests |

## Optional: Gemini for question answering

Set `GEMINI_API_KEY` (environment variable, or `st.secrets`) and a "Use Gemini for answers" switch appears in Site settings.
Without a key the app uses the built-in rule-based answers.
If a Gemini call fails, the answer falls back to the rule-based one.

## Deploy on Streamlit Community Cloud

1. Create a new **public** GitHub repo and push this folder (the `.gitignore` excludes the venv and secrets).
2. Go to share.streamlit.io, sign in with GitHub, choose **Create app**, pick the repo and branch,
   set the main file to `app.py`, and deploy.
3. Optional: in the app's **Settings > Secrets**, add `GEMINI_API_KEY = "..."`.
4. Open the live link in a private window to confirm it loads without signing in, then submit that link.

## Re-run the experiments

```bash
python experiments/paraphrase.py   # 57 differently-worded frames
python experiments/ablation.py     # tracker memory vs none, 11 scenarios
python experiments/scale.py        # 7 synthetic days, 604,800 frames

# Optional: turn your own video clips into scenarios (needs: pip install ultralytics opencv-python-headless)
# Put clips in clips/ (not committed), describe them in experiments/real_clips.json, then:
python experiments/video_to_scenario.py
```

## Known limits

- Frames are text; the parser reads a fixed vocabulary and flags frames it cannot read.
- Identity matching uses colour, make and model only. Two identical white vans would merge.
- The scenarios and their expected alerts were written by the author, so they check
  defined behaviour, not independent accuracy.
- One calendar day per timeline; multi-day input is not supported yet.
