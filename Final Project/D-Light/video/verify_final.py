#!/usr/bin/env python3
"""Transcribe the finished video and check that no word runs across a cut.

    .venv/bin/python tools/verify_final.py edit.built.json D-Light-final.mp4
"""
import json
import sys

import mlx_whisper

edit = json.load(open(sys.argv[1]))
bounds, t = [], 0.0
segs = edit["segments"]
for i, seg in enumerate(segs, 1):
    if "in" in seg or "out" in seg:
        d = (float(seg["out"]) - float(seg.get("in", 0))) / float(seg.get("speed", 1))
    else:
        d = float(seg.get("duration", 5))
    t += d
    nxt = segs[i] if i < len(segs) else {}
    seamless = (nxt.get("src") == seg.get("src") and nxt.get("in") == seg.get("out")
                and seg.get("fade_out", 0.3) == 0 and nxt.get("fade_in", 0.3) == 0)
    if not seamless:  # a seamless join continues the same audio, so speech may run across it
        bounds.append((i, round(t, 2)))

r = mlx_whisper.transcribe(sys.argv[2], path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
                           word_timestamps=True, condition_on_previous_text=False)
words = [w for s in r["segments"] for w in s.get("words", [])]
bad = 0
for i, b in bounds[:-1]:
    near = [w for w in words if w["start"] - 0.08 < b < w["end"] + 0.08]
    state = "CUT " + " ".join(w["word"].strip() for w in near) if near else "ok"
    bad += bool(near)
    print(f"after segment {i:2d} at {b:7.2f}s: {state}")
print(f"\n{bad} boundaries with speech across them")
print("\n".join(f"{s['start']:7.2f}-{s['end']:7.2f} {s['text'].strip()}" for s in r["segments"]))
