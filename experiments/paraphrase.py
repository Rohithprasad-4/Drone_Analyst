"""Experiment 1: how well does the rule-based parser cope with wording it was NOT built around?

The sentences below were written BEFORE the first run of this script and are fixed. The truth for
each is what a person would say is in the frame, as (label, colour, zone, action); None means
"not stated / not applicable". A prediction counts only if all four fields match.
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analyst.parser import parse_frame  # noqa: E402

A, B, C, D, E = "canonical", "word order", "synonyms", "distractors", "realistic captions"
CASES = [
    # --- canonical: the style the scenarios use
    (A, "Frame 3: red car at driveway", [("car", "red", "driveway", None)]),
    (A, "Person standing near the garage", [("person", None, "garage", "standing")]),
    (A, "Blue Ford F150 parked at garage", [("truck", "blue", "garage", "parked")]),
    (A, "A white van enters the main gate", [("van", "white", "main gate", "enters")]),
    (A, "Two people walking along the fence line", [("person", None, "fence line", "walking")]),
    (A, "Black SUV leaving the parking lot", [("suv", "black", "parking lot", "exits")]),
    (A, "Dog near the mailbox", [("dog", None, "mailbox", None)]),
    (A, "Person climbing the fence", [("person", None, "fence line", "climbing")]),
    (A, "Smoke near the garage", [("smoke", None, "garage", None)]),
    (A, "Delivery man carrying a package to the front door",
     [("person", None, "front door", "carrying"), ("package", None, "front door", None)]),
    # --- word order and phrasing
    (B, "At the main gate, a person is loitering", [("person", None, "main gate", "loitering")]),
    (B, "Near the garage there is a parked blue truck", [("truck", "blue", "garage", "parked")]),
    (B, "The blue truck is parked in front of the garage", [("truck", "blue", "garage", "parked")]),
    (B, "There's a man standing by the back door", [("person", None, "back door", "standing")]),
    (B, "Parked at the garage is a red sedan", [("car", "red", "garage", "parked")]),
    (B, "A white van was seen entering the driveway", [("van", "white", "driveway", "enters")]),
    (B, "Blue Ford F150 truck at the main gate leaving", [("truck", "blue", "main gate", "exits")]),
    (B, "Truck, blue, near the gate", [("truck", "blue", "main gate", None)]),
    (B, "The gate has a person standing next to it", [("person", None, "main gate", "standing")]),
    (B, "A man in a black hoodie is loitering near the side gate", [("person", None, "side gate", "loitering")]),
    (B, "Two vehicles: a white van at the gate, a black car at the garage",
     [("van", "white", "main gate", None), ("car", "black", "garage", None)]),
    # --- synonyms and vocabulary breadth
    (C, "A lorry parked near the loading dock", [("truck", None, "loading dock", "parked")]),
    (C, "A motorbike at the gate", [("motorcycle", None, "main gate", None)]),
    (C, "A pedestrian crossing the street", [("person", None, "street", "walking")]),
    (C, "A cyclist near the fence", [("person", None, "fence line", None)]),
    (C, "A pickup truck idling in the driveway", [("truck", None, "driveway", "parked")]),
    (C, "A silver hatchback near the garage", [("car", "silver", "garage", None)]),
    (C, "An individual walking past the mailbox", [("person", None, "mailbox", "walking")]),
    (C, "A raccoon near the shed", [("raccoon", None, "shed", None)]),
    (C, "Someone is walking along the driveway", [("person", None, "driveway", "walking")]),
    (C, "A courier waiting at the front door", [("person", None, "front door", "standing")]),
    (C, "A crowd of people at the gate", [("person", None, "main gate", None)]),
    (C, "A burglar climbing over the back fence", [("person", None, "fence line", "climbing")]),
    (C, "Flames visible at the garage", [("fire", None, "garage", None)]),
    (C, "A dog and a cat in the garden", [("dog", None, "garden", None), ("cat", None, "garden", None)]),
    # --- frames where the right answer is "nothing", or where negation matters
    (D, "No one is near the gate", []),
    (D, "The gate is closed and the driveway is empty", []),
    (D, "Nothing unusual at the garage", []),
    (D, "A person is not at the gate", []),
    (D, "The garage door is open", []),
    (D, "The side gate is left open", [("gate_open", None, "side gate", None)]),
    (D, "Gate wide open, no person visible", [("gate_open", None, "main gate", None)]),
    (D, "Car park empty", []),
    (D, "Sign near the gate reads no parking", []),
    (D, "A person walks by the car", [("person", None, None, "walking"), ("car", None, None, None)]),
    # --- the kind of caption a vision-language model would write
    (E, "A figure in dark clothing lurking by the hedge", [("person", None, None, "loitering")]),
    (E, "Under the porch light, a delivery driver drops a parcel at the front door",
     [("person", None, "front door", None), ("package", None, "front door", None)]),
    (E, "A dark-colored sedan slowly passes the entrance", [("car", None, "main gate", None)]),
    (E, "Blue pickup and a white van both parked near the garage",
     [("truck", "blue", "garage", "parked"), ("van", "white", "garage", "parked")]),
    (E, "The blue truck from earlier is back at the main gate", [("truck", "blue", "main gate", None)]),
    (E, "A grey Honda Civic entering the driveway slowly", [("car", "grey", "driveway", "enters")]),
    (E, "An unfamiliar white van circling the property", [("van", "white", None, None)]),
    (E, "A man wearing a mask is at the front gate", [("person", None, "main gate", None)]),
    (E, "Truck at gate then truck at garage", [("truck", None, "main gate", None), ("truck", None, "garage", None)]),
    (E, "Motion detected near the garage, shape unclear", []),
    (E, "The driveway has three cars parked", [("car", None, "driveway", "parked")]),
    (E, "Someone left a package at the gate", [("package", None, "main gate", None)]),
]


def predicted(text):
    r = parse_frame(text)
    return Counter((d.label, d.color, d.zone, d.action) for d in r.detections), r.unparsed


def main():
    rows, per_cat = [], {}
    tp = fp = fn = 0
    for cat, text, truth in CASES:
        pred, flagged = predicted(text)
        want = Counter(truth)
        t = sum((pred & want).values())
        f_p, f_n = sum((pred - want).values()), sum((want - pred).values())
        exact = pred == want
        # a frame is a "silent error" when it is wrong AND the parser did not say it was unsure
        silent = (not exact) and not flagged
        rows.append({"category": cat, "text": text, "truth": truth, "predicted": sorted(pred.elements()),
                     "exact": exact, "flagged_unparsed": flagged, "silent_error": silent})
        tp, fp, fn = tp + t, fp + f_p, fn + f_n
        c = per_cat.setdefault(cat, {"frames": 0, "exact": 0, "flagged_wrong": 0, "silent_errors": 0})
        c["frames"] += 1
        c["exact"] += exact
        c["flagged_wrong"] += (not exact) and flagged
        c["silent_errors"] += silent
    precision, recall = tp / (tp + fp), tp / (tp + fn)
    summary = {"frames": len(CASES), "exact_frames": sum(r["exact"] for r in rows),
               "exact_rate": round(sum(r["exact"] for r in rows) / len(CASES), 3),
               "detection_precision": round(precision, 3), "detection_recall": round(recall, 3),
               "detection_f1": round(2 * precision * recall / (precision + recall), 3),
               "silent_errors": sum(r["silent_error"] for r in rows),
               "wrong_but_flagged": sum((not r["exact"]) and r["flagged_unparsed"] for r in rows),
               "by_category": per_cat}
    out = Path(__file__).resolve().parent.parent / "results"
    out.mkdir(exist_ok=True)
    (out / "paraphrase.json").write_text(json.dumps({"summary": summary, "cases": rows}, indent=1))
    print(json.dumps(summary, indent=1))
    print("\nFAILURES")
    for r in rows:
        if not r["exact"]:
            print(f"- [{r['category']}] {r['text']!r}\n    truth={r['truth']}\n    got  ={r['predicted']}"
                  f"{'  (flagged unparsed)' if r['flagged_unparsed'] else '  (SILENT)'}")


if __name__ == "__main__":
    main()
