#!/usr/bin/env python3
"""Transcribe the source clips with word timings (mlx-whisper, runs locally).

    .venv/bin/python tools/transcribe.py            # all clips listed below
Writes transcripts/<clip>.json and prints each sentence with its start/end.
"""
import json
import os
import sys

import mlx_whisper

FOOTAGE = "footage"
OUT = "transcripts"
MODEL = "mlx-community/whisper-large-v3-turbo"
CLIPS = [
    "WhatsApp Video 2026-12-09 at 16.39.51.mp4",
    "WhatsApp Video 2026-12-09 at 16.40.01.mp4",
    "WhatsApp Video 2026-12-09 at 16.40.05.mp4",
    "WhatsApp Video 2026-12-09 at 16.40.12.mp4",
    "WhatsApp Video 2026-12-09 at 16.41.30.mp4",
    "WhatsApp Video 2026-12-09 at 16.41.51.mp4",
    "WhatsApp Video 2026-12-07 at 19.35.37.mp4",
]

os.makedirs(OUT, exist_ok=True)
for clip in sys.argv[1:] or CLIPS:
    r = mlx_whisper.transcribe(os.path.join(FOOTAGE, clip), path_or_hf_repo=MODEL, word_timestamps=True,
                               condition_on_previous_text=False)
    segs = [{"start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"].strip(),
             "no_speech_prob": round(s.get("no_speech_prob", 0), 2),
             "words": [{"w": w["word"], "s": round(w["start"], 2), "e": round(w["end"], 2),
                        "p": round(w.get("probability", 0), 2)} for w in s.get("words", [])]}
            for s in r["segments"]]
    name = clip.replace("WhatsApp Video ", "").replace(".mp4", "")
    with open(os.path.join(OUT, name + ".json"), "w") as fh:
        json.dump({"clip": clip, "language": r.get("language"), "segments": segs}, fh, indent=1)
    print(f"\n== {name}  [{r.get('language')}]")
    for s in segs:
        print(f"  {s['start']:6.2f}-{s['end']:6.2f}  (nsp {s['no_speech_prob']})  {s['text']}")
