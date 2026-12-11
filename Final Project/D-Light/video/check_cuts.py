#!/usr/bin/env python3
"""For each segment in edit.json, show the words nearest its in/out points.

A cut is safe when it falls in a pause: after the last word before it ends and
before the next word starts. Prints OK or CUTS for each in/out point.
"""
import json
import os
import sys

T = "transcripts"


def words(clip):
    name = clip.replace("WhatsApp Video ", "").replace(".mp4", "")
    path = os.path.join(T, name + ".json")
    if not os.path.exists(path):
        return []
    data = json.load(open(path))
    return [w for s in data["segments"] if s["no_speech_prob"] < 0.6 for w in s["words"]]


edit = json.load(open(sys.argv[1]))
for i, seg in enumerate(edit["segments"], 1):
    src = seg.get("src", "")
    if not src.endswith(".mp4"):
        continue
    ws = words(src)
    for label in ("in", "out"):
        t = float(seg.get(label, 0 if label == "in" else 1e9))
        inside = [w for w in ws if w["s"] < t < w["e"]]
        before = [w for w in ws if w["e"] <= t][-1:]
        after = [w for w in ws if w["s"] >= t][:1]
        b = f"{before[0]['w'].strip()}@{before[0]['e']}" if before else "-"
        a = f"{after[0]['w'].strip()}@{after[0]['s']}" if after else "-"
        state = "CUTS " + inside[0]["w"].strip() if inside else "OK"
        print(f"{i:2d} {label:3s} {t:6.2f}  {state:16s} prev {b:22s} next {a}")
