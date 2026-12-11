#!/usr/bin/env python3
"""D-Light final video: minimal dark layout, SF Pro text rendered by ./render (Swift), cut with ffmpeg.

    python3 build.py edit.json            # whole video
    ONLY=3 python3 build.py edit.json     # one segment, for checking
    STILLS=1 python3 build.py edit.json   # one still per segment, no video

Segment kinds (see edit.json):
  title    centred title card
  portrait 9:16 clip in a rounded window, text column on the right, timed subtitles
  wide     16:9 clip or image in a large rounded window, caption underneath
  grid     2-3 portrait photos side by side, caption underneath
"""
import json
import os
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
RENDER = os.path.join(TOOLS, "render")
W, H, FPS = 1920, 1080, 30
BG = "#0B0B0C"
WHITE, GREY, DIM, ACCENT = "#F5F5F7", "#A1A1A6", "#6E6E73", "#F5C518"

PORTRAIT = dict(x=260, y=60, w=540, h=960)
TEXT_X, TEXT_W = 940, 740
WIDE = dict(x=240, y=60, w=1440, h=810)
RADIUS = 28


def run(cmd):
    print("+", " ".join(c if " " not in c else f'"{c}"' for c in cmd)[:400], flush=True)
    subprocess.run(cmd, check=True)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                         check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    return {"duration": float(info["format"].get("duration", 0) or 0),
            "audio": any(s["codec_type"] == "audio" for s in info["streams"])}


def kicker_items(seg, x, y, w):
    items = []
    if seg.get("kicker"):
        items.append({"type": "rect", "x": x, "y": y + 8, "w": 10, "h": 10, "radius": 5, "color": ACCENT})
        items.append({"type": "text", "text": seg["kicker"].upper(), "x": x + 26, "y": y, "w": w - 26,
                      "size": 20, "weight": "medium", "color": "#8E8E93", "tracking": 180})
    return items


def text_column(seg):
    y = seg.get("text_y", 380)
    items = kicker_items(seg, TEXT_X, y, TEXT_W)
    first = not items
    if seg.get("title"):
        items.append({"type": "text", "text": seg["title"], "x": TEXT_X, "y": y if first else 22, "flow": not first,
                      "w": TEXT_W, "size": 64, "weight": "semibold", "color": WHITE, "tracking": -10,
                      "lineHeight": 1.12})
    if seg.get("body"):
        items.append({"type": "text", "text": seg["body"], "x": TEXT_X, "y": 22, "flow": True, "w": TEXT_W - 20,
                      "size": 30, "color": GREY, "lineHeight": 1.42})
    return items


def caption_below(seg, x, y, w):
    items = kicker_items(seg, x, y, w)
    if seg.get("title"):
        items.append({"type": "text", "text": seg["title"], "x": x, "y": 14 if items else y, "flow": bool(items),
                      "w": w * 0.6, "size": 40, "weight": "semibold", "color": WHITE, "tracking": -6})
    if seg.get("body"):
        items.append({"type": "text", "text": seg["body"], "x": x + w * 0.62, "y": y + 2, "w": w * 0.38,
                      "size": 24, "color": GREY, "lineHeight": 1.4})
    return items


SUB_Y = 740  # subtitles in the portrait layout start here, under the text column


def subtitle_items(seg, text, speaker=None):
    """A subtitle, with an optional small speaker label (yellow for the flower) above it."""
    if seg["kind"] != "portrait":
        return [subtitle_item(seg, text)]
    items = []
    if speaker:
        items.append({"type": "text", "text": speaker.upper(), "x": TEXT_X, "y": SUB_Y, "w": TEXT_W, "size": 18,
                      "weight": "semibold", "tracking": 200,
                      "color": ACCENT if speaker.lower() == "sunflower" else "#8E8E93"})
    items.append({"type": "text", "text": text, "x": TEXT_X, "y": 12 if speaker else SUB_Y + 30,
                  "flow": bool(speaker), "w": TEXT_W, "size": 32, "color": WHITE, "lineHeight": 1.35})
    return items


def subtitle_item(seg, text):
    kind = seg["kind"]
    if kind == "portrait":
        return {"type": "text", "text": text, "x": TEXT_X, "y": 1016, "w": TEXT_W, "size": 34,
                "color": WHITE, "lineHeight": 1.35, "anchor": "bottom"}
    return {"type": "text", "text": text, "x": WIDE["x"] + 40, "y": WIDE["y"] + WIDE["h"] - 40,
            "w": WIDE["w"] - 80, "size": 34, "color": WHITE, "lineHeight": 1.35, "anchor": "bottom",
            "align": "center"}


def layout(seg):
    """windows (holes) where pictures go, and the text items of the static layer."""
    kind = seg["kind"]
    if kind == "title":
        items = []
        if seg.get("kicker"):
            items.append({"type": "text", "text": seg["kicker"].upper(), "x": 0, "y": 380, "w": W, "align": "center",
                          "size": 22, "weight": "medium", "color": "#8E8E93", "tracking": 260})
        items.append({"type": "text", "text": seg.get("title", ""), "x": 0, "y": 430, "w": W, "align": "center",
                      "size": seg.get("title_size", 120), "weight": "semibold", "color": WHITE, "tracking": -20,
                      "lineHeight": 1.1})
        if seg.get("body"):
            items.append({"type": "text", "text": seg["body"], "x": 360, "y": 30, "flow": True, "w": W - 720,
                          "align": "center", "size": 34, "color": GREY, "lineHeight": 1.4})
        if seg.get("credits"):
            items.append({"type": "text", "text": seg["credits"], "x": 0, "y": 960, "w": W, "align": "center",
                          "size": 22, "color": DIM, "tracking": 40, "lineHeight": 1.6, "anchor": "bottom"})
        return [], items
    if kind == "portrait":
        return [dict(PORTRAIT)], text_column(seg)
    if kind == "wide":
        return [dict(WIDE)], caption_below(seg, WIDE["x"], WIDE["y"] + WIDE["h"] + 44, WIDE["w"])
    if kind == "grid":
        n = len(seg["images"])
        pw, ph, gap = 480, 640, 40
        x0 = (W - (n * pw + (n - 1) * gap)) // 2
        holes = [dict(x=x0 + i * (pw + gap), y=100, w=pw, h=ph) for i in range(n)]
        return holes, caption_below(seg, x0, 100 + ph + 64, n * pw + (n - 1) * gap)
    raise ValueError(kind)


def png_specs(seg, idx, tmp):
    holes, items = layout(seg)
    for h in holes:
        h.update(type="hole", radius=RADIUS)
    base = os.path.join(tmp, f"{idx:02d}_bg.png")
    text = os.path.join(tmp, f"{idx:02d}_text.png")
    specs = [{"out": base, "width": W, "height": H, "background": BG, "holes": holes, "items": []},
             {"out": text, "width": W, "height": H, "items": items}]
    subs = []
    for k, s in enumerate(seg.get("subs", [])):
        p = os.path.join(tmp, f"{idx:02d}_sub{k}.png")
        specs.append({"out": p, "width": W, "height": H,
                      "items": subtitle_items(seg, s[2], s[3] if len(s) > 3 else None)})
        subs.append((float(s[0]), float(s[1]), p))
    return holes, base, text, subs, specs


def seg_margin(w, h):
    return min(w, h) * 0.04


def picture_filter(label, hole, zoom=1.0, fx=0.5, fy=0.5, still=False, dur=0, fit=None, pad="#FFFFFF"):
    w, h = hole["w"], hole["h"]
    zw, zh = int(w * zoom) // 2 * 2, int(h * zoom) // 2 * 2
    f = (f"[{label}]scale={zw}:{zh}:force_original_aspect_ratio=increase,"
         f"crop={w}:{h}:(iw-{w})*{fx}:(ih-{h})*{fy},setsar=1")
    if still:  # slow push-in on photos
        frames = max(int(dur * FPS), 1)
        if fit == "contain":  # whole picture on a plain panel, e.g. renders on white
            m = int(seg_margin(w, h))
            frame = (f"[{label}]scale={(w - 2 * m) * 2}:{(h - 2 * m) * 2}:force_original_aspect_ratio=decrease,"
                     f"pad={w * 2}:{h * 2}:(ow-iw)/2:(oh-ih)/2:color={pad.replace('#', '0x')},setsar=1,")
        else:
            frame = (f"[{label}]scale={zw * 2}:{zh * 2}:force_original_aspect_ratio=increase,"
                     f"crop={w * 2}:{h * 2}:(iw-{w * 2})*{fx}:(ih-{h * 2})*{fy},setsar=1,")
        f = frame + (f"zoompan=z='1+0.03*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                     f":d={frames}:s={w}x{h}:fps={FPS}")
    return f + f",fps={FPS}"


def build_segment(seg, idx, footage, tmp, out, stills=False):
    holes, base, text, subs, specs = png_specs(seg, idx, tmp)
    spec_file = os.path.join(tmp, f"{idx:02d}_specs.json")
    with open(spec_file, "w") as fh:
        json.dump(specs, fh)
    run([RENDER, spec_file])

    speed = float(seg.get("speed", 1))
    sources = seg.get("images") or ([seg["src"]] if seg.get("src") else [])
    clip = seg.get("src") if not seg.get("images") and seg.get("src", "").lower().endswith((".mp4", ".mov")) else None
    if clip:
        info = probe(os.path.join(footage, clip))
        start = float(seg.get("in", 0))
        end = float(seg.get("out", info["duration"]))
        dur = (end - start) / speed
    else:
        dur = float(seg.get("duration", 5))
    if stills:
        dur = min(dur, 1.3)

    inputs, chains = [], []
    n = 0
    pic_labels = []
    for i, src in enumerate(sources):
        path = os.path.join(footage, src)
        if clip:
            inputs += ["-ss", f"{start + ((end - start) / 2 if stills else 0):.3f}", "-t", f"{dur * speed:.3f}", "-i", path]
            chains.append(picture_filter(f"{n}:v", holes[i], seg.get("zoom", 1.0), seg.get("fx", 0.5),
                                         seg.get("fy", 0.5)).replace(f"[{n}:v]", f"[{n}:v]setpts=(PTS-STARTPTS)/{speed},", 1)
                          + f"[p{i}]")
        else:
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", path]
            chains.append(picture_filter(f"{n}:v", holes[i], 1.0, seg.get("fx", 0.5), seg.get("fy", 0.5), still=True,
                                         dur=dur, fit=seg.get("fit"), pad=seg.get("pad", "#FFFFFF")) + f"[p{i}]")
        pic_labels.append(f"p{i}")
        n += 1
    # canvas
    inputs += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", f"color=c={BG.replace('#', '0x')}:s={W}x{H}:r={FPS}"]
    canvas = n
    n += 1
    cur = f"{canvas}:v"
    for i, lab in enumerate(pic_labels):
        h = holes[i]
        chains.append(f"[{cur}][{lab}]overlay={h['x']}:{h['y']}:eof_action=repeat[c{i}]")
        cur = f"c{i}"
    for png in (base, text):
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", png]
    bg_in, text_in = n, n + 1
    n += 2
    chains.append(f"[{cur}][{bg_in}:v]overlay=0:0[b]")
    td = seg.get("text_in", 0.35)
    if seg.get("text_fade", True):
        chains.append(f"[{text_in}:v]format=rgba,fade=t=in:st={td}:d=0.6:alpha=1[tx]")
    else:  # continues the previous segment's text: no fade
        chains.append(f"[{text_in}:v]format=rgba[tx]")
    chains.append("[b][tx]overlay=0:0[v0]")
    cur = "v0"
    for k, (a, b, p) in enumerate(subs):
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", p]
        chains.append(f"[{n}:v]format=rgba,fade=t=in:st={a:.2f}:d=0.18:alpha=1,"
                      f"fade=t=out:st={max(b - 0.18, a):.2f}:d=0.18:alpha=1[s{k}]")
        chains.append(f"[{cur}][s{k}]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[v{k + 1}]")
        cur = f"v{k + 1}"
        n += 1
    fin, fout = seg.get("fade_in", 0.3), seg.get("fade_out", 0.3)
    vf = [f"fade=t=in:st=0:d={fin}"] if fin > 0 else []
    vf += [f"fade=t=out:st={max(dur - fout, 0):.3f}:d={fout}"] if fout > 0 else []
    chains.append(f"[{cur}]" + ",".join(vf + ["format=yuv420p"]) + "[vout]")
    # audio
    keep_audio = clip and info["audio"] and not seg.get("mute") and speed == 1
    if keep_audio:
        a = f"[0:a]asetpts=PTS-STARTPTS,volume={seg.get('volume', 1.0)},"
    else:
        inputs += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        a = f"[{n}:a]"
        n += 1
    af = ["aresample=48000", "aformat=channel_layouts=stereo"]
    af += [f"afade=t=in:st=0:d={fin}"] if fin > 0 else []
    af += [f"afade=t=out:st={max(dur - fout, 0):.3f}:d={fout}"] if fout > 0 else []
    chains.append(a + ",".join(af) + "[aout]")
    if stills:
        run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains[:-1]), "-map", "[vout]",
             "-ss", "1.0", "-frames:v", "1", out.replace(".mp4", ".jpg")])
        return dur
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains),
         "-map", "[vout]", "-map", "[aout]", "-t", f"{dur:.3f}",
         "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", out])
    return dur


def main(edit_path):
    with open(edit_path) as fh:
        edit = json.load(fh)
    root = os.path.dirname(os.path.abspath(edit_path))
    footage = edit.get("footage", root)
    tmp = os.path.join(root, "work")
    os.makedirs(tmp, exist_ok=True)
    only, stills = os.environ.get("ONLY"), os.environ.get("STILLS")
    parts, total = [], 0.0
    for i, seg in enumerate(edit["segments"], 1):
        if only and str(i) not in only.split(","):
            continue
        part = os.path.join(tmp, f"{i:02d}.mp4")
        total += build_segment(seg, i, footage, tmp, part, bool(stills))
        parts.append(part)
    if stills or only:
        print("segments done:", total)
        return
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as fh:
        fh.writelines(f"file '{p}'\n" for p in parts)
    joined = os.path.join(tmp, "joined.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
    out = os.path.join(root, edit.get("output", "D-Light-final.mp4"))
    norm = ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"] if edit.get("loudnorm") else []
    run(["ffmpeg", "-v", "error", "-y", "-i", joined, "-c:v", "copy", *norm,
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", out])
    print(f"done: {out}  {total:.1f}s  {os.path.getsize(out) / 1e6:.1f} MB")


if __name__ == "__main__":
    main(sys.argv[1])
