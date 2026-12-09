#!/usr/bin/env python3
"""Cut the D-Light final video with ffmpeg from a JSON edit list.

Style follows the Lab 4 / Lab 5 team videos: 1280x720, 30 fps, H.264 + AAC,
original sound, hard cuts, a time/scene label at the top left and a caption
band at the bottom (yellow kicker, white quote, grey note).

    python3 build_video.py probe  FOOTAGE_DIR            # list clips: length, size, HDR
    python3 build_video.py sheets FOOTAGE_DIR OUT_DIR    # one contact sheet per clip
    python3 build_video.py build  edit.json              # cut the video

Edit list (paths are relative to "footage"):
{
  "footage": "/path/to/Downloads/D-Light",
  "output": "out/d-light-final.mp4",
  "segments": [
    {"card": true, "duration": 6, "title": "D-Light", "subtitle": "...", "image": "photo.jpg"},
    {"src": "IMG_0001.MOV", "start": 3.5, "end": 18, "label": "08:00  Morning greeting",
     "kicker": "D-LIGHT SAYS", "quote": "Good morning!", "note": "...",
     "volume": 1.0, "export": "morning.mp4"}
  ]
}
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap

W, H, FPS = 1280, 720, 30
MARGIN = 36
FONT_DIRS = ["/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/dejavu"]
BOLD = next(p for p in [f"{FONT_DIRS[0]}/LiberationSans-Bold.ttf", f"{FONT_DIRS[1]}/DejaVuSans-Bold.ttf"] if os.path.exists(p))
REG = next(p for p in [f"{FONT_DIRS[0]}/LiberationSans-Regular.ttf", f"{FONT_DIRS[1]}/DejaVuSans.ttf"] if os.path.exists(p))
YELLOW = "0xF5C518"
GREY = "0xD0D0D0"
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".heic")
ENC_V = ["-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "3M", "-bufsize", "6M",
         "-pix_fmt", "yuv420p", "-r", str(FPS)]
ENC_A = ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]


def run(cmd):
    print("+", " ".join(f"'{c}'" if " " in c else c for c in cmd), flush=True)
    subprocess.run(cmd, check=True)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                         check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    rot = 0
    if v:
        for sd in v.get("side_data_list", []):
            rot = int(sd.get("rotation", rot) or rot)
        rot = int(v.get("tags", {}).get("rotate", rot))
    w, h = (v["width"], v["height"]) if v else (0, 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    return {
        "duration": float(info["format"].get("duration", 0) or 0),
        "width": w, "height": h,
        "hdr": bool(v and v.get("color_transfer") in ("arib-std-b67", "smpte2084")),
        "audio": a is not None,
        "codec": v["codec_name"] if v else "-",
    }


def media_files(folder):
    for root, _, files in os.walk(folder):
        for f in sorted(files):
            if f.lower().endswith(VIDEO_EXT + IMAGE_EXT) and not f.startswith("."):
                yield os.path.join(root, f)


def cmd_probe(folder):
    total = 0.0
    for p in media_files(folder):
        try:
            i = probe(p)
        except subprocess.CalledProcessError:
            print(f"?? {p}")
            continue
        total += i["duration"] if p.lower().endswith(VIDEO_EXT) else 0
        orient = "portrait" if i["height"] > i["width"] else "landscape"
        print(f"{os.path.relpath(p, folder):50s} {i['duration']:7.1f}s {i['width']}x{i['height']} {orient:9s} "
              f"{i['codec']:5s} {'HDR ' if i['hdr'] else ''}{'' if i['audio'] else 'no-audio'}")
    print(f"total video: {total / 60:.1f} min")


def cmd_sheets(folder, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for p in media_files(folder):
        if not p.lower().endswith(VIDEO_EXT):
            continue
        d = max(probe(p)["duration"], 1)
        step = d / 8
        name = os.path.relpath(p, folder).replace(os.sep, "__")
        run(["ffmpeg", "-v", "error", "-y", "-i", p, "-vf",
             f"fps=1/{step:.3f},scale=320:-2,drawtext=fontfile={BOLD}:text='%{{pts\\:hms}}':x=6:y=6:fontsize=16:"
             f"fontcolor=white:box=1:boxcolor=black@0.6,tile=8x1",
             "-frames:v", "1", os.path.join(out_dir, name + ".jpg")])


def esc(path):
    return path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


class Text:
    """drawtext reads text from files, so quotes and colons need no escaping."""

    def __init__(self, tmp):
        self.tmp, self.n = tmp, 0

    def __call__(self, text, font, size, color, x, y, extra=""):
        self.n += 1
        f = os.path.join(self.tmp, f"t{self.n}.txt")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(text)
        return (f"drawtext=fontfile={esc(font)}:textfile='{esc(f)}':fontsize={size}:fontcolor={color}:"
                f"x={x}:y={y}:line_spacing=6{extra}")


def wrap(text, size):
    chars = int((W - 2 * MARGIN) / (size * 0.5))
    return textwrap.wrap(text, chars) or [""]


def overlays(seg, txt):
    f = []
    if seg.get("label"):
        f.append(txt(seg["label"], BOLD, 28, "white", 24 + 14, 24 + 14,
                     ":box=1:boxcolor=black@0.6:boxborderw=14"))
    rows = []  # (text, font, size, color, gap_after)
    if seg.get("kicker"):
        rows.append((seg["kicker"], BOLD, 21, YELLOW, 12))
    if seg.get("quote"):
        q = seg["quote"]
        q = q if q.startswith(("“", '"')) else f"“{q}”"
        rows.append(("\n".join(wrap(q, 30)), REG, 30, "white", 22))
    if seg.get("note"):
        rows.append(("\n".join(wrap(seg["note"], 20)), REG, 20, GREY, 0))
    if rows:
        heights = [(t.count("\n") + 1) * (s + 6) for t, _, s, _, _ in rows]
        band = sum(heights) + sum(r[4] for r in rows) + 2 * 22
        y = H - band
        f.append(f"drawbox=x=0:y={y}:w=iw:h={band}:color=black@0.55:t=fill")
        y += 22
        for (t, font, size, color, gap), hgt in zip(rows, heights):
            f.append(txt(t, font, size, color, MARGIN, y))
            y += hgt + gap
    return f


def fades(seg, dur):
    v, a = [], []
    if seg.get("fade_in"):
        v.append(f"fade=t=in:st=0:d={seg['fade_in']}")
        a.append(f"afade=t=in:st=0:d={seg['fade_in']}")
    if seg.get("fade_out"):
        st = max(dur - seg["fade_out"], 0)
        v.append(f"fade=t=out:st={st:.3f}:d={seg['fade_out']}")
        a.append(f"afade=t=out:st={st:.3f}:d={seg['fade_out']}")
    return v, a


def fill_frame(src_label, hdr):
    """Fit the picture into 1280x720; empty sides get a blurred, darker copy of it."""
    pre = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=yuv420p," if hdr else "")
    return (f"[{src_label}]{pre}setsar=1,split[a][b];"
            f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:2,eq=brightness=-0.12[bg];"
            f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},format=yuv420p")


def build_segment(seg, footage, out, tmp):
    txt = Text(tmp)
    if seg.get("card"):
        dur = float(seg.get("duration", 5))
        if seg.get("image"):
            inputs = ["-loop", "1", "-t", str(dur), "-i", os.path.join(footage, seg["image"])]
            base = fill_frame("0:v", False) + ",eq=brightness=-0.15"
        else:
            inputs = ["-f", "lavfi", "-t", str(dur), "-i", f"color=c=0x1d1a14:s={W}x{H}:r={FPS}"]
            base = "[0:v]setsar=1,format=yuv420p"
        inputs += ["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=48000:cl=stereo"]
        layers = [txt(seg.get("title", ""), BOLD, 64, "white", "(w-text_w)/2", "(h-text_h)/2-40")]
        if seg.get("subtitle"):
            layers.append(txt(seg["subtitle"], REG, 28, YELLOW, "(w-text_w)/2", "(h/2)+30"))
        if seg.get("credits"):
            layers.append(txt(seg["credits"], REG, 22, GREY, "(w-text_w)/2", "(h/2)+90"))
        seg = {"fade_in": 0.3, "fade_out": 0.3, **seg}
        vf, af = fades(seg, dur)
        graph = ",".join([base] + layers + vf) + "[v]"
        audio = ["-map", "1:a"] + (["-af", ",".join(af)] if af else [])
    else:
        src = os.path.join(footage, seg["src"])
        info = probe(src)
        start = float(seg.get("start", 0))
        end = float(seg.get("end", info["duration"]))
        dur = end - start
        inputs = ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", src]
        if not info["audio"]:
            inputs += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        vf, af = fades(seg, dur)
        graph = ",".join([fill_frame("0:v", info["hdr"])] + overlays(seg, txt) + vf) + "[v]"
        af = ["aresample=48000", f"volume={seg.get('volume', 1.0)}"] + af
        audio = ["-map", "0:a:0" if info["audio"] else "1:a", "-af", ",".join(af)]
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[v]", *audio,
         *ENC_V, *ENC_A, "-t", f"{dur:.3f}", "-movflags", "+faststart", out])
    return dur


def loudnorm(src, dst):
    run(["ffmpeg", "-v", "error", "-y", "-i", src, "-c:v", "copy",
         "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", *ENC_A, "-movflags", "+faststart", dst])


def cmd_build(edit_path):
    with open(edit_path, encoding="utf-8") as fh:
        edit = json.load(fh)
    base = os.path.dirname(os.path.abspath(edit_path))
    footage = os.path.join(base, edit.get("footage", "."))
    output = os.path.join(base, edit.get("output", "out/d-light-final.mp4"))
    os.makedirs(os.path.dirname(output), exist_ok=True)
    only = os.environ.get("ONLY")  # ONLY=3 rebuilds segment 3 alone, for checking captions
    with tempfile.TemporaryDirectory() as tmp:
        parts, total = [], 0.0
        for i, seg in enumerate(edit["segments"], 1):
            if only and str(i) != only:
                continue
            part = os.path.join(tmp, f"{i:02d}.mp4")
            total += build_segment(seg, footage, part, tmp)
            parts.append(part)
            if seg.get("export"):
                loudnorm(part, os.path.join(os.path.dirname(output), seg["export"]))
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w") as fh:
            fh.writelines(f"file '{p}'\n" for p in parts)
        joined = os.path.join(tmp, "joined.mp4")
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
        loudnorm(joined, output)
    size = os.path.getsize(output) / 1e6
    print(f"done: {output}  {total:.1f}s  {size:.1f} MB")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    {"probe": lambda: cmd_probe(sys.argv[2]),
     "sheets": lambda: cmd_sheets(sys.argv[2], sys.argv[3]),
     "build": lambda: cmd_build(sys.argv[2])}[sys.argv[1]]()
