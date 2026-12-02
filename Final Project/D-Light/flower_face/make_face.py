"""Paper face for the sunflower's head, at true size on one US Letter sheet.

Writes sunflower_face_letter_<size>mm.svg. Standard library only:

    python3 make_face.py            # 64 mm and 80 mm sheets
    python3 make_face.py 70         # any other diameter, in mm

The head that is printed is the teammates' mock-up head (cad/stl/head.stl in
their repository): a seed disc 84 mm across whose front rises 6 mm to a flat
top 66 mm across.
  64 mm  sits on the flat top; the disc's sloping rim stays visible around it.
  80 mm  covers the whole disc (Jason measured it at 82 mm) and leaves 1 mm of
         its edge showing; the outer 7 mm of paper hangs over the slope.
"""
import math
from pathlib import Path

import sys

FACE_D = 64.0            # mm, diameter of the cut circle (set per sheet in __main__)
NOTES = {64.0: "for the 66 mm flat top of the head; the sloping rim stays visible",
         80.0: "covers the whole 82 mm seed disc, edge to edge"}
PAGE_W, PAGE_H = 215.9, 279.4   # US Letter, mm
BLEED = 1.5              # mm of colour outside the cut line, brown style only

DARK = "#2b1608"
R = K = 0.0              # cut radius, and scale against the R = 32 drawing; set by set_size()


def set_size(d):
    global FACE_D, R, K
    FACE_D, R, K = d, d / 2, d / 64.0


def seeds(color, opacity, r_in, r_out):
    """Seed dots on a sunflower spiral, only in the band r_in..r_out."""
    out = []
    n, c = 1, 1.62 * K
    while True:
        r = c * math.sqrt(n)
        if r > r_out:
            break
        if r >= r_in:
            a = math.radians(n * 137.508)
            size = (0.45 + 0.45 * (r - r_in) / (r_out - r_in)) * K
            out.append(f'<circle cx="{r * math.cos(a):.2f}" cy="{r * math.sin(a):.2f}" r="{size:.2f}"/>')
        n += 1
    return f'<g fill="{color}" fill-opacity="{opacity}">' + "".join(out) + "</g>"


def features():
    """Eyes, cheeks and smile. +y is down."""
    s = []
    for sx in (-1, 1):
        ex, ey = sx * 10.5 * K, -5.0 * K
        s.append(f'<ellipse cx="{sx * 17.5 * K:.2f}" cy="{4.0 * K:.2f}" rx="{4.4 * K:.2f}" ry="{2.7 * K:.2f}" '
                 f'fill="#ff7f6e" fill-opacity="0.8"/>')
        s.append(f'<ellipse cx="{ex:.2f}" cy="{ey:.2f}" rx="{3.7 * K:.2f}" ry="{5.2 * K:.2f}" fill="{DARK}"/>')
        s.append(f'<circle cx="{ex + 1.3 * K:.2f}" cy="{ey - 2.0 * K:.2f}" r="{1.35 * K:.2f}" fill="#ffffff"/>')
        s.append(f'<circle cx="{ex - 1.2 * K:.2f}" cy="{ey + 2.2 * K:.2f}" r="{0.65 * K:.2f}" fill="#ffffff"/>')
    s.append(f'<path d="M {-9.5 * K:.2f} {5.0 * K:.2f} Q 0 {15.5 * K:.2f} {9.5 * K:.2f} {5.0 * K:.2f}" '
             f'fill="none" stroke="{DARK}" stroke-width="{1.9 * K:.2f}" stroke-linecap="round"/>')
    return "".join(s)


def cut_marks(color):
    s = [f'<circle r="{R:.2f}" fill="none" stroke="{color}" stroke-width="0.25" stroke-dasharray="1.2 1.2"/>']
    for a in range(0, 360, 45):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        r0, r1 = R + BLEED + 1.0, R + BLEED + 4.0
        s.append(f'<line x1="{r0 * ca:.2f}" y1="{r0 * sa:.2f}" x2="{r1 * ca:.2f}" y2="{r1 * sa:.2f}" '
                 f'stroke="#777777" stroke-width="0.25"/>')
    return "".join(s)


def face_brown():
    return (f'<circle r="{R + BLEED:.2f}" fill="url(#seedbrown)"/>'
            + seeds("#3a2210", 0.7, 20.5 * K, R + BLEED - 1.3 * K)
            + features() + cut_marks("#d9b37a"))


def face_light():
    return (f'<circle r="{R:.2f}" fill="#fff4c4"/>'
            + seeds("#b9812a", 0.9, 20.5 * K, R - 2.0 * K)
            + f'<circle r="{R - 1.0 * K:.2f}" fill="none" stroke="#6b4423" stroke-width="{0.9 * K:.2f}"/>'
            + features() + cut_marks("#999999"))


def text(x, y, s, size=3.2, anchor="middle", weight="normal"):
    return (f'<text x="{x}" y="{y}" font-family="Helvetica, Arial, sans-serif" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}" fill="#333333">{s}</text>')


def sheet():
    half = R + BLEED + 4.0                    # out to the ends of the cut ticks
    cx1, cx2 = PAGE_W / 2 - half - 3.0, PAGE_W / 2 + half + 3.0
    cy1 = 46.0 + half
    cy2 = cy1 + 2 * half + 13.0
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="8.5in" height="11in" '
         f'viewBox="0 0 {PAGE_W} {PAGE_H}">',
         '<defs><radialGradient id="seedbrown" cx="50%" cy="45%" r="60%">'
         '<stop offset="0" stop-color="#9a6630"/><stop offset="0.6" stop-color="#7a4d22"/>'
         '<stop offset="1" stop-color="#553315"/></radialGradient></defs>',
         f'<rect width="{PAGE_W}" height="{PAGE_H}" fill="#ffffff"/>',
         text(PAGE_W / 2, 24, "D-Light sunflower face", 5.5, weight="bold"),
         text(PAGE_W / 2, 31.5, 'US Letter. Print at 100% ("Actual size"). Do not use "Fit to page".'),
         text(PAGE_W / 2, 37, f"Cut on the dashed circle: {FACE_D:.0f} mm across, " + NOTES.get(FACE_D, "custom size") + ".")]
    for cx, cy, body, label in ((cx1, cy1, face_brown(), "A  seed brown"),
                                (cx2, cy1, face_brown(), "A  seed brown (spare)"),
                                (cx1, cy2, face_light(), "B  light (also for black-and-white printers)"),
                                (cx2, cy2, face_light(), "B  light (spare)")):
        p.append(f'<g transform="translate({cx} {cy})">{body}</g>')
        p.append(text(cx, cy + R + BLEED + 9.5, label, 3.0))
    # scale check
    x0, y0 = PAGE_W / 2 - 25.0, cy2 + half + 16.0
    p.append(f'<path d="M {x0} {y0 - 2.5} v 5 M {x0} {y0} h 50 M {x0 + 50} {y0 - 2.5} v 5" '
             f'fill="none" stroke="#000000" stroke-width="0.3"/>')
    p.append(text(PAGE_W / 2, y0 + 7, "This line must measure 50 mm (1.97 in). If it does not, the page was scaled."))
    p.append("</svg>")
    return "\n".join(p)


if __name__ == "__main__":
    for d in ([float(a) for a in sys.argv[1:]] or [64.0, 80.0]):
        set_size(d)
        out = Path(__file__).with_name(f"sunflower_face_letter_{d:.0f}mm.svg")
        out.write_text(sheet())
        print(f"wrote {out.name}: face {d} mm on a {PAGE_W} x {PAGE_H} mm page")
