"""Vocabulary the rule-based frame parser understands.

This is deliberately a small, readable lexicon. It is the part a production system would
replace with a vision-language model; see the report for how far this gets and where it breaks.
"""
from __future__ import annotations

ZONES = {
    ("main", "gate"): "main gate", ("front", "gate"): "main gate", ("gate",): "main gate",
    ("entrance",): "main gate", ("main", "entrance"): "main gate", ("front", "entrance"): "main gate",
    ("side", "gate"): "side gate", ("back", "gate"): "back gate", ("rear", "gate"): "back gate",
    ("garage",): "garage", ("driveway",): "driveway",
    ("front", "door"): "front door", ("back", "door"): "back door", ("rear", "door"): "back door",
    ("back", "entrance"): "back door",
    ("backyard",): "backyard", ("back", "yard"): "backyard", ("yard",): "backyard",
    ("front", "yard"): "front yard", ("lawn",): "front yard",
    ("fence",): "fence line", ("fence", "line"): "fence line", ("fenceline",): "fence line",
    ("perimeter", "fence"): "fence line", ("perimeter",): "fence line",
    ("parking", "lot"): "parking lot", ("parking",): "parking lot", ("car", "park"): "parking lot",
    ("lot",): "parking lot", ("loading", "dock"): "loading dock",
    ("roof",): "roof", ("rooftop",): "roof", ("mailbox",): "mailbox",
    ("street",): "street", ("road",): "street", ("sidewalk",): "street",
    ("warehouse",): "warehouse", ("office",): "office", ("shed",): "shed", ("patio",): "patio",
    ("pool",): "pool", ("garden",): "garden", ("lobby",): "lobby",
}

# (kind, label, role, extra attrs)
_V = "vehicle"
_P = "person"
NOUNS = {
    ("truck",): (_V, "truck", None, ()), ("pickup",): (_V, "truck", None, ()),
    ("pickup", "truck"): (_V, "truck", None, ()), ("lorry",): (_V, "truck", None, ()),
    ("delivery", "truck"): (_V, "truck", None, ("delivery",)),
    ("van",): (_V, "van", None, ()), ("minivan",): (_V, "van", None, ()),
    ("delivery", "van"): (_V, "van", None, ("delivery",)),
    ("car",): (_V, "car", None, ()), ("sedan",): (_V, "car", None, ()),
    ("hatchback",): (_V, "car", None, ()), ("taxi",): (_V, "car", None, ()), ("cab",): (_V, "car", None, ()),
    ("suv",): (_V, "suv", None, ()),
    ("motorcycle",): (_V, "motorcycle", None, ()), ("motorbike",): (_V, "motorcycle", None, ()),
    ("scooter",): (_V, "motorcycle", None, ()), ("bicycle",): (_V, "bicycle", None, ()),
    ("bike",): (_V, "bicycle", None, ()), ("bus",): (_V, "bus", None, ()),
    ("tractor",): (_V, "tractor", None, ()), ("trailer",): (_V, "trailer", None, ()),
    ("vehicle",): (_V, "vehicle", None, ()),

    ("person",): (_P, "person", None, ()), ("persons",): (_P, "person", None, ()),
    ("people",): (_P, "person", None, ()), ("man",): (_P, "person", None, ()),
    ("men",): (_P, "person", None, ()), ("woman",): (_P, "person", None, ()),
    ("women",): (_P, "person", None, ()), ("individual",): (_P, "person", None, ()),
    ("individuals",): (_P, "person", None, ()), ("figure",): (_P, "person", None, ()),
    ("pedestrian",): (_P, "person", None, ()), ("pedestrians",): (_P, "person", None, ()),
    ("visitor",): (_P, "person", None, ()), ("child",): (_P, "person", None, ()),
    ("kid",): (_P, "person", None, ()), ("kids",): (_P, "person", None, ()),
    ("boy",): (_P, "person", None, ()), ("girl",): (_P, "person", None, ()),
    ("intruder",): (_P, "person", None, ("intruder",)),
    ("stranger",): (_P, "person", None, ("unfamiliar",)),
    ("guard",): (_P, "person", "guard", ()), ("security", "guard"): (_P, "person", "guard", ()),
    ("security", "officer"): (_P, "person", "guard", ()),
    ("courier",): (_P, "person", "courier", ()), ("worker",): (_P, "person", "worker", ()),
    ("workers",): (_P, "person", "worker", ()), ("driver",): (_P, "person", "driver", ()),
    ("resident",): (_P, "person", "resident", ()), ("owner",): (_P, "person", "owner", ()),
    ("delivery", "person"): (_P, "person", "delivery", ()), ("delivery", "man"): (_P, "person", "delivery", ()),
    ("delivery", "driver"): (_P, "person", "delivery", ()), ("delivery", "guy"): (_P, "person", "delivery", ()),
    ("delivery", "worker"): (_P, "person", "delivery", ()),

    ("dog",): ("animal", "dog", None, ()), ("cat",): ("animal", "cat", None, ()),
    ("deer",): ("animal", "deer", None, ()), ("fox",): ("animal", "fox", None, ()),
    ("raccoon",): ("animal", "raccoon", None, ()), ("coyote",): ("animal", "coyote", None, ()),
    ("bird",): ("animal", "bird", None, ()), ("animal",): ("animal", "animal", None, ()),

    ("fire",): ("hazard", "fire", None, ()), ("flames",): ("hazard", "fire", None, ()),
    ("flame",): ("hazard", "fire", None, ()), ("on", "fire"): ("hazard", "fire", None, ()),
    ("smoke",): ("hazard", "smoke", None, ()),

    ("package",): ("object", "package", None, ()), ("parcel",): ("object", "package", None, ()),
    ("bag",): ("object", "bag", None, ()), ("backpack",): ("object", "bag", None, ()),
    ("ladder",): ("object", "ladder", None, ()), ("box",): ("object", "box", None, ()),
}
# Plural tokens that should read as a group even without a number.
PLURAL_GROUP = {"people", "persons", "men", "women", "individuals", "pedestrians", "kids", "workers", "flames"}

COLORS = {"red", "blue", "green", "white", "black", "grey", "gray", "silver", "yellow", "orange",
          "brown", "beige", "maroon", "purple", "pink", "gold"}
COLOR_MODIFIERS = {"dark", "light"}
ADJECTIVES = {"masked": "masked", "hooded": "hooded", "suspicious": "suspicious",
              "unfamiliar": "unfamiliar", "unknown": "unfamiliar", "unidentified": "unfamiliar"}
GARMENTS = {"jacket", "hoodie", "coat", "shirt", "cap", "hat", "vest", "uniform", "jeans", "sweater", "dress"}

MAKES = {"ford": "ford", "toyota": "toyota", "honda": "honda", "chevrolet": "chevrolet", "chevy": "chevrolet",
         "dodge": "dodge", "ram": "ram", "nissan": "nissan", "bmw": "bmw", "mercedes": "mercedes",
         "tesla": "tesla", "volkswagen": "volkswagen", "vw": "volkswagen", "hyundai": "hyundai",
         "kia": "kia", "jeep": "jeep", "mahindra": "mahindra", "tata": "tata", "suzuki": "suzuki",
         "maruti": "maruti", "audi": "audi", "gmc": "gmc", "subaru": "subaru", "mazda": "mazda",
         "volvo": "volvo", "lexus": "lexus"}
MODEL_TYPES = {"f150": "truck", "f250": "truck", "f350": "truck", "silverado": "truck", "ranger": "truck",
               "tacoma": "truck", "hilux": "truck", "camry": "car", "civic": "car", "corolla": "car",
               "accord": "car", "model3": "car", "mustang": "car", "wrangler": "suv", "explorer": "suv",
               "fortuner": "suv", "innova": "suv", "scorpio": "suv", "creta": "suv",
               "transit": "van", "sprinter": "van"}

NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "several": 3, "multiple": 3,
                ("group", "of"): 3, ("couple", "of"): 2, ("pair", "of"): 2}

ACTIONS = {
    "enters": ["enters", "entering", "entered", "enter", "arrives", "arriving", "arrived", "arrive",
               ("pulls", "in"), ("pulling", "in"), ("drives", "in"), ("driving", "in")],
    "exits": ["exits", "exiting", "exited", "exit", "leaves", "leaving", "left", "leave", "departs",
              "departing", "departed", ("drives", "away"), ("driving", "away"), ("drove", "off"),
              ("pulls", "out"), ("pulling", "out")],
    "parked": ["parked", "stopped", "stops", "idling", "idles"],
    "standing": ["standing", "stands", "waiting", "waits", "stationary"],
    "loitering": ["loitering", "loiters", "lingering", "lingers", "lurking", ("hanging", "around"),
                  ("hangs", "around")],
    "walking": ["walking", "walks", "strolling", "strolls", "passing", "passes", "crossing", "crosses",
                ("walks", "past"), ("walking", "past")],
    "running": ["running", "runs", "jogging", "sprinting", "fleeing", ("running", "away")],
    "climbing": ["climbing", "climbs", "scaling", ("jumping", "over"), ("jumps", "over"),
                 ("hopping", "over"), ("climbing", "over")],
    "carrying": ["carrying", "carries"],
    "approaching": ["approaching", "approaches", "nearing"],
    "inspecting": ["peering", "peers", "looking", "looks", "inspecting", "checking"],
    "knocking": ["knocking", "knocks", "ringing"],
    "forcing": ["forcing", "forces", "breaking", "smashing", "prying", "tampering", ("breaking", "into")],
    "down": ["collapsed", "fallen", "lying", ("lying", "down"), ("on", "the", "ground"), ("on", "ground")],
}

EMPTY_WORDS = {"empty", "nothing", "quiet", "clear", "closed", "locked", "secured", "nobody", "idle"}
EMPTY_PHRASES = [("no", "activity"), ("no", "movement"), ("all", "clear"), ("no", "one"),
                 ("no", "people"), ("no", "vehicles"), ("nothing", "unusual")]
NEGATORS = {"no", "without", "nobody"}
ARTICLES = {"a", "an", "the", "one", "some", "another"}
STOPWORDS = {"the", "a", "an", "at", "in", "on", "near", "by", "of", "to", "from", "and", "or", "with",
             "while", "is", "are", "was", "were", "then", "into", "onto", "next", "beside", "behind",
             "outside", "inside", "along", "around", "toward", "towards", "through", "again", "also"}


def _phrase_table() -> dict:
    table: dict = {}
    for key, val in ZONES.items():
        table[key] = ("zone", val)
    for key, val in NOUNS.items():
        table[key] = ("noun", val)
    for c in COLORS:
        table[(c,)] = ("color", "grey" if c == "gray" else c)
    for c in COLOR_MODIFIERS:
        table[(c,)] = ("colormod", c)
    for k, v in ADJECTIVES.items():
        table[(k,)] = ("adj", v)
    for g in GARMENTS:
        table[(g,)] = ("garment", g)
    for k, v in MAKES.items():
        table[(k,)] = ("make", v)
    for k, v in NUMBER_WORDS.items():
        table[k if isinstance(k, tuple) else (k,)] = ("count", v)
    for action, forms in ACTIONS.items():
        for f in forms:
            table[f if isinstance(f, tuple) else (f,)] = ("action", action)
    return table


PHRASES = _phrase_table()
MAX_PHRASE = max(len(k) for k in PHRASES)
