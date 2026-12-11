#!/usr/bin/env python3
"""Add subtitles from the transcripts to an edit list.

    python3 tools/make_subs.py edit.json edit.built.json

For every clip segment without its own "subs", the transcript lines that lie
inside [in, out] become subtitles on the segment's clock. "voices" in a segment
([[from, to, "Sunflower"], ...] in clip time) labels who speaks; unlabelled
lines are the narrator. FIXES corrects words Whisper misheard.
"""
import json
import os
import re
import sys

T = "transcripts"
MAX_CHARS = 110

FIXES = {
    "transferred to the summer.": "transferred to the sunflower.",
    "7.08 a.m.": "7:08 a.m.",
    "4.28 p.m.": "4:28 p.m.",
    "salmon 570 IU": "salmon (570 IU)",
    "sunshine on my badge dance break": "Sunshine on my badge! Dance break!",
    "and acts like outdoors the sun will reach what part of your body and your face and your age":
        "and asks what parts of your body the sun will reach outdoors, and your face, and your age,",
    "if you use some screen and what do you eat": "if you use sunscreen, and what you eat.",
    "the vitamin D we have collected and they reach our goal.": "the vitamin D we have collected reaches our goal.",
    "double press on the knob": "double-press the knob",
}


def transcript(clip):
    name = clip.replace("WhatsApp Video ", "").replace(".mp4", "")
    path = os.path.join(T, name + ".json")
    return json.load(open(path))["segments"] if os.path.exists(path) else []


def fix(text):
    for a, b in FIXES.items():
        text = text.replace(a, b)
    return text


def split_long(s):
    """Split a long line in two at the word nearest its middle, using word times."""
    text = fix(s["text"])
    if len(text) <= MAX_CHARS or len(s["words"]) < 4:
        return [(s["start"], s["end"], text)]
    mid = len(s["words"]) // 2
    for k in range(mid, len(s["words"]) - 1):  # prefer a comma after the middle
        if s["words"][k]["w"].strip().endswith(","):
            mid = k + 1
            break
    first = fix("".join(w["w"] for w in s["words"][:mid]).strip())
    second = "".join(w["w"] for w in s["words"][mid:]).strip()
    return [(s["start"], s["words"][mid - 1]["e"], first),
            (s["words"][mid]["s"], s["end"], fix(second))]


def speaker(seg, t):
    for a, b, who in seg.get("voices", []):
        if a <= t <= b:
            return who
    return None


edit = json.load(open(sys.argv[1]))
for seg in edit["segments"]:
    src = seg.get("src", "")
    if "subs" in seg or not src.endswith(".mp4"):
        continue
    t0, t1, speed = float(seg.get("in", 0)), float(seg.get("out", 1e9)), float(seg.get("speed", 1))
    dur = (t1 - t0) / speed
    lines = []
    for s in transcript(src):
        if s["no_speech_prob"] > 0.6 or s["start"] < t0 - 0.05 or s["end"] > t1 + 0.05:
            continue
        if s["text"].strip() in seg.get("drop", []):
            continue
        for a, b, text in split_long(s):
            lines.append([round(max((a - t0) / speed - 0.05, 0), 2), round((b - t0) / speed + 0.4, 2), text,
                          speaker(seg, a)])
    for k in range(len(lines) - 1):  # no overlap: a line ends when the next begins
        lines[k][1] = min(lines[k][1], lines[k + 1][0])
    for k, l in enumerate(lines):  # capital letter only where a new sentence starts
        if k == 0 or re.search(r"[.?!]$", lines[k - 1][2]):
            l[2] = l[2][0].upper() + l[2][1:]
    if lines:
        lines[-1][1] = round(min(lines[-1][1], dur), 2)
    seg["subs"] = [l if l[3] else l[:3] for l in lines]
json.dump(edit, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
for i, seg in enumerate(edit["segments"], 1):
    for s in seg.get("subs", []):
        print(f"{i:2d} {s[0]:6.2f}-{s[1]:6.2f} {(s[3] + ': ') if len(s) > 3 else ''}{s[2]}")
