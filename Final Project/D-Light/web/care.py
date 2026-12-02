"""Caring for the flower: water, soil and petting (controller/PLAN.md).

Pure functions, like pet.py: the care record goes in with the time, the new
record and the outcome come out. The web app stores the record in
web_state.json; jarvis, the page and the physical flower only see what these
functions return, so all of them agree.

Moisture and soil quality are stored with the time they were last set and are
aged lazily, so nothing has to tick in the background and a restart loses
nothing. Change the numbers below to tune the game.
"""

import datetime as dt

POT_ML = 400                 # a full pot; 1 ml = 0.25 %
MAX_POUR_ML = 400
DRY_PER_HOUR = 3.0           # % moisture lost per hour (~70 % a day)
IDEAL_LOW, IDEAL_HIGH = 55, 85
START_MOISTURE = 50
DRY_BELOW = 30               # the flower mentions thirst
BONE_DRY_BELOW = 15          # health drops a step

SOIL_DECAY_PER_DAY = 10.0
SOIL_DROWN_LOSS = 15
SOIL_TIRED_BELOW = 40
SOIL_FRESH_ABOVE = 80        # changing soil this good is wasted
SOGGY_HOURS = 6

PET_WINDOW_S = 120
PET_LIMIT = 5                # more pets than this inside the window: "enough!"

LOG_SIZE = 20
ACTIONS = ("water", "soil", "pet")

LINES = {
    ("water", "too_little"): "Still thirsty... a little more, please?",
    ("water", "just_right"): "Ahh, perfect! That's just what I needed.",
    ("water", "too_much"): "Whoa, that's a lot of water!",
    ("water", "drowning"): "Glub glub... I'm drowning! Too much!",
    ("soil", "fresh"): "Fresh soil! My roots feel brand new.",
    ("soil", "wasted"): "But I just got new soil! It's still lovely.",
    ("pet", "delighted"): "Hehe, that tickles! I love you too.",
    ("pet", "hint_dry"): "Thanks... I'm a bit thirsty, though.",
    ("pet", "hint_soggy"): "Thanks... my feet are soaking wet, though.",
    ("pet", "hint_soil"): "Thanks... my soil is getting tired, though.",
    ("pet", "hint_sad"): "Thanks... I'd feel better with some sunshine.",
    ("pet", "refused"): "Hmph. Petting won't fix this. I need sun.",
    ("pet", "enough"): "Okay, okay, that's enough petting!",
}


def new_record(now):
    """A pot with half-wet soil, fresh soil, nothing done yet."""
    t = now.timestamp()
    return {
        "moisture": float(START_MOISTURE), "moisture_at": t,
        "soil": 100.0, "soil_at": t,
        "soggy_until": 0.0,
        "pets": [],              # timestamps inside the last PET_WINDOW_S
        "pet_days": [],          # dates the flower was petted (for an achievement)
        "just_right": 0,         # count, for an achievement
        "fresh_start": False,    # changed soil when it was tired
        "log": [],               # last LOG_SIZE actions
    }


def aged(rec, now):
    """The record with moisture and soil worn down to `now`. Does not change rec."""
    r = dict(rec)
    t = now.timestamp()
    hours = max(0.0, t - r["moisture_at"]) / 3600
    r["moisture"], r["moisture_at"] = max(0.0, r["moisture"] - DRY_PER_HOUR * hours), t
    days = max(0.0, t - r["soil_at"]) / 86400
    r["soil"], r["soil_at"] = max(0.0, r["soil"] - SOIL_DECAY_PER_DAY * days), t
    return r


def judge_pour(moisture_after):
    """Moisture after pouring, before clamping, -> outcome."""
    if moisture_after > 100:
        return "drowning"
    if moisture_after > IDEAL_HIGH:
        return "too_much"
    if moisture_after >= IDEAL_LOW:
        return "just_right"
    return "too_little"


def ideal_ml(moisture):
    """The (low, high) pour in ml that lands in the ideal band, or None if it's already too wet."""
    low = max(0.0, (IDEAL_LOW - moisture) * POT_ML / 100)
    high = (IDEAL_HIGH - moisture) * POT_ML / 100
    if high < 0:
        return None
    return round(low), round(high)


def flags(rec, now):
    t = now.timestamp()
    return {
        "dry": rec["moisture"] < DRY_BELOW,
        "bone_dry": rec["moisture"] < BONE_DRY_BELOW,
        "soggy": rec["soggy_until"] > t,
        "tired_soil": rec["soil"] < SOIL_TIRED_BELOW,
    }


def apply(rec, action, now, ml=0, mood=None):
    """Do one action. Returns (new record, outcome, line).

    mood: what pet.compute_state() says, {"sulking": bool, "health": str}; only
    petting looks at it."""
    if action not in ACTIONS:
        raise ValueError("action must be water, soil or pet")
    mood = mood or {}
    r = aged(rec, now)
    t = now.timestamp()
    entry = {"at": t, "action": action}

    if action == "water":
        ml = max(0, min(MAX_POUR_ML, int(ml)))
        after = r["moisture"] + ml * 100 / POT_ML
        outcome = judge_pour(after)
        r["moisture"] = min(100.0, after)
        if outcome == "drowning":
            r["soggy_until"] = t + SOGGY_HOURS * 3600
            r["soil"] = max(0.0, r["soil"] - SOIL_DROWN_LOSS)
        if outcome == "just_right":
            r["just_right"] += 1
        entry["ml"] = ml

    elif action == "soil":
        if r["soil"] > SOIL_FRESH_ABOVE:
            outcome = "wasted"
        else:
            outcome = "fresh"
            if r["soil"] < SOIL_TIRED_BELOW:
                r["fresh_start"] = True
            r["soil"], r["moisture"], r["soggy_until"] = 100.0, float(START_MOISTURE), 0.0

    else:  # pet
        r["pets"] = [p for p in r["pets"] if t - p < PET_WINDOW_S] + [t]
        day = now.date().isoformat()
        if day not in r["pet_days"]:
            r["pet_days"] = (r["pet_days"] + [day])[-30:]
        f = flags(r, now)
        if len(r["pets"]) > PET_LIMIT:
            outcome = "enough"
        elif mood.get("sulking"):
            outcome = "refused"
        elif f["soggy"]:
            outcome = "hint_soggy"
        elif f["dry"]:
            outcome = "hint_dry"
        elif f["tired_soil"]:
            outcome = "hint_soil"
        elif mood.get("health") in ("thirsty", "wilting"):
            outcome = "hint_sad"
        else:
            outcome = "delighted"

    entry["outcome"] = outcome
    entry["moisture"] = round(r["moisture"])
    r["log"] = (r["log"] + [entry])[-LOG_SIZE:]
    return r, outcome, LINES[(action, outcome)]


def view(rec, now):
    """What the page and jarvis show."""
    r = aged(rec, now)
    f = flags(r, now)
    if f["soggy"]:
        word = "soaked"
    elif r["moisture"] > IDEAL_HIGH:
        word = "wet"
    elif r["moisture"] >= IDEAL_LOW:
        word = "moist"
    elif r["moisture"] >= DRY_BELOW:
        word = "drying"
    else:
        word = "dry"
    return {
        "moisture": round(r["moisture"]),
        "moisture_word": word,
        "soil": round(r["soil"]),
        "ideal": [IDEAL_LOW, IDEAL_HIGH],
        "ideal_ml": ideal_ml(r["moisture"]),
        "pot_ml": POT_ML,
        "max_pour_ml": MAX_POUR_ML,
        "flags": f,
        "soggy_hours_left": round(max(0.0, r["soggy_until"] - now.timestamp()) / 3600, 1),
        "log": list(reversed(r["log"][-5:])),
    }


HEALTH_STEPS = ["wilting", "thirsty", "okay", "thriving"]


def merge_into(state, rec, now):
    """Add care to pet.compute_state()'s result: a `care` block, one health step
    down when the pot is badly kept, care achievements and care lines.
    Care never pays sunlight debt or ends sulking: only sun does that."""
    c = view(rec, now)
    state["care"] = c
    f = c["flags"]
    if (f["soggy"] or f["bone_dry"] or f["tired_soil"]) and state.get("health") in HEALTH_STEPS:
        i = HEALTH_STEPS.index(state["health"])
        state["health"] = HEALTH_STEPS[max(0, i - 1)]

    ach = state.setdefault("achievements", [])
    r = aged(rec, now)
    if r["just_right"] >= 5:
        ach.append({"id": "green_thumb", "name": "Green Thumb", "desc": "Watered just right 5 times"})
    if r["fresh_start"]:
        ach.append({"id": "fresh_start", "name": "Fresh Start", "desc": "Changed tired soil"})
    if len(r["pet_days"]) >= 3:
        ach.append({"id": "gentle_hands", "name": "Gentle Hands", "desc": "Petted the flower on 3 days"})

    # Care lines come after the UV warning and sulking, which matter more.
    detail = state.get("today_detail") or {}
    if detail.get("flower_state") != "too_much" and not state.get("sulking") and not state.get("is_night"):
        if f["soggy"]:
            state["message"] = "My roots are soaking wet... no more water for a while, please."
        elif f["bone_dry"]:
            state["message"] = "So... dry... could you water me?"
        elif f["tired_soil"]:
            state["message"] = "My soil feels worn out. Could I get fresh soil?"
    return state


def now_utc():
    return dt.datetime.now(dt.timezone.utc)
