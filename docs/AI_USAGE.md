# AI tool usage

Facts below are what I can state from the work itself. Items marked **[FILL IN]** are things only the author knows. Replace them with your own account before submitting; do not leave placeholders and do not claim steps that did not happen.

## What AI did (confirmed)
- Claude read the assignment PDF and produced the first full prototype: parser, tracker, rule engine, SQLite/FTS5 index, Q&A, Streamlit dashboard, scenarios and 79 tests.
- Claude later wrote `experiments/video_to_scenario.py`, which runs a local YOLOv8n detector over a real video clip and writes the result as a scenario, plus the three "Real ..." scenarios and 3 extra tests (82 in total).
- The UI was redesigned in several rounds from my feedback: a plain HTML mock-up first, then the Streamlit page.
- Claude also wrote the experiment scripts (paraphrase test, memory ablation, scale benchmark) and the README.
- In this review session, Claude audited the prototype against the brief and wrote the feature spec, architecture note and this file.

## What I did **[FILL IN]**
Write in first person, with specifics. Examples of the level of detail wanted:
- My first prompt was: "..." and before it I decided that "...".
- I changed the alert threshold for ___ from ___ to ___ because ___.
- I rewrote ___ because the first version ___.
- I ran `python -m pytest` and ___ failed until I ___.
- I added scenario ___ because I thought of the case where ___.

## What I learned **[FILL IN]**
- SQLite FTS5 / frame indexing: ___ (the brief says this may be new).
- Keyframe sampling and why the heartbeat matters: dropping it cut day-1 loitering alerts from 21 to 3.
- Entity tracking vs per-frame description: with tracking 25/25 expected alerts matched; without, 21 matched with 10 duplicates.

## Things I must be able to explain in the video
1. Why frames are text and what the parser stands in for.
2. How the tracker decides two sightings are the same truck, and when it gets that wrong.
3. Why alerts fire at the threshold, not end of day.
4. What the 86% paraphrase result means: 49 of 57 frames exactly right, 5 silent errors.
5. Why the scenarios cannot prove independent accuracy (I wrote the expected alerts).
6. How this would scale to many drones.
