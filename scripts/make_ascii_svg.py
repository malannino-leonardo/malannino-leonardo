#!/usr/bin/env python3
"""
Convert prepped portrait image into a monochrome ASCII-art SVG
that types itself in line-by-line using SVG SMIL animations.
Output matches the 840x880 dimensions of stats.svg for side-by-side terminal layout.
"""
import html
import os
import sys

from PIL import Image, ImageEnhance, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "source-prepped.png")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "..", "leonardo-ascii.svg")

COLS = int(os.environ.get("COLS", 180))
ART_W_TARGET = 800
CELL_W = ART_W_TARGET / COLS
CELL_H = CELL_W * 15 / 8
ROWS = round(COLS * 8 / 15)
RAMP = " .`:-=+*cs#%@"

CONTRAST = 1.05
BRIGHTNESS = 1.0
GAMMA = 1.18
SHARPEN = False
WHITE_FLOOR = 0.80

PAD = 20
TITLEBAR_H = 30
STATUS_H = 30
ART_W = COLS * CELL_W
ART_H = ROWS * CELL_H
CANVAS_W = ART_W + PAD * 2
CANVAS_H = TITLEBAR_H + ART_H + STATUS_H + PAD

BG = "#0d1117"
BG2 = "#111722"
FRAME = "#30363d"
TITLE_TEXT = "#7d8590"
INK = "#c9d1d9"
CURSOR = "#c9d1d9"

ROW_DUR = 5.8 / ROWS
STAGGER = ROW_DUR
CURSOR_STEPS = int(os.environ.get("CURSOR_STEPS", 2))
BLINKS = 6  # finite on purpose: an endless blink repaints the whole portrait forever


def main():
    if not os.path.exists(SRC):
        print(f"Prepped image not found: {SRC}", file=sys.stderr)
        sys.exit(1)

    im = Image.open(SRC).convert("L")
    if SHARPEN:
        im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=140, threshold=2))
    im = ImageEnhance.Brightness(im).enhance(BRIGHTNESS)
    im = ImageEnhance.Contrast(im).enhance(CONTRAST)
    im = im.resize((COLS, ROWS), Image.LANCZOS)
    px = im.load()

    STATIC = bool(os.environ.get("STATIC"))

    rows_txt = []
    for y in range(ROWS):
        chars = []
        for x in range(COLS):
            lum = px[x, y] / 255.0
            lum = pow(lum, GAMMA)
            if lum >= WHITE_FLOOR:
                chars.append(" ")
                continue
            idx = int((1.0 - lum) * (len(RAMP) - 1) + 0.5)
            idx = max(0, min(len(RAMP) - 1, idx))
            chars.append(RAMP[idx])
        rows_txt.append("".join(chars))

    art_top = TITLEBAR_H + PAD * 0.35

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANVAS_W}" height="{CANVAS_H}" '
        f'viewBox="0 0 {CANVAS_W} {CANVAS_H}" font-family="ui-monospace, SFMono-Regular, '
        f'Menlo, Consolas, monospace">',
        '<defs>'
        f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{BG2}"/><stop offset="1" stop-color="{BG}"/>'
        '</linearGradient></defs>',
        f'<rect width="{CANVAS_W}" height="{CANVAS_H}" rx="12" fill="url(#bg)"/>',
        f'<rect x="0.5" y="0.5" width="{CANVAS_W-1}" height="{CANVAS_H-1}" rx="12" '
        f'fill="none" stroke="{FRAME}" stroke-width="1"/>',
        f'<line x1="0" y1="{TITLEBAR_H}" x2="{CANVAS_W}" y2="{TITLEBAR_H}" stroke="{FRAME}"/>',
    ]

    for i, dotcol in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        parts.append(f'<circle cx="{PAD + i*16}" cy="{TITLEBAR_H/2}" r="5" fill="{dotcol}"/>')
    parts.append(f'<text x="{CANVAS_W/2}" y="{TITLEBAR_H/2 + 4}" fill="{TITLE_TEXT}" font-size="12" '
                 f'text-anchor="middle">leonardo@github: ~$ ./portrait.sh</text>')

    font_size = CELL_H * 0.86
    typing_end = ROWS * STAGGER

    # Every repaint redraws the whole SVG, so keep each frame cheap: trim the
    # blank cells, reveal rows with a plain <set> instead of one animated
    # clipPath per row, and share a single cursor between all the rows.
    for ry, line in enumerate(rows_txt):
        body = line.strip(" ")
        if not body:
            continue
        lead = len(line) - len(line.lstrip(" "))
        x = PAD + lead * CELL_W
        y = art_top + ry * CELL_H + CELL_H * 0.74
        attrs = (f'xml:space="preserve" x="{x:.2f}" y="{y:.1f}" '
                 f'textLength="{len(body) * CELL_W:.2f}" lengthAdjust="spacing"')
        safe = html.escape(body)
        if STATIC:
            parts.append(f'<text {attrs} fill="{INK}" font-size="{font_size:.1f}">{safe}</text>')
            continue
        parts.append(
            f'<text {attrs} fill="{INK}" font-size="{font_size:.1f}" visibility="hidden">{safe}'
            f'<set attributeName="visibility" to="visible" begin="{(ry + 1) * STAGGER:.3f}s"/></text>'
        )

    if not STATIC:
        # One cursor, stepping across and down in discrete moves.
        xs, ys = [], []
        for ry in range(ROWS):
            for step in range(CURSOR_STEPS):
                xs.append(f"{PAD + ART_W * (step + 0.5) / CURSOR_STEPS:.0f}")
                ys.append(f"{art_top + ry * CELL_H + 1:.1f}")
        timing = f'dur="{typing_end:.2f}s" calcMode="discrete"'
        parts.append(
            f'<rect width="{CELL_W:.2f}" height="{CELL_H - 2:.2f}" fill="{CURSOR}" opacity="0.85">'
            f'<animate attributeName="x" values="{";".join(xs)}" {timing}/>'
            f'<animate attributeName="y" values="{";".join(ys)}" {timing}/>'
            f'<set attributeName="opacity" to="0" begin="{typing_end:.2f}s"/></rect>'
        )

    # Status bar with blinking terminal cursor
    status_line_y = TITLEBAR_H + ART_H + PAD * 0.35
    status_y = status_line_y + 19
    parts.append(f'<line x1="0" y1="{status_line_y:.1f}" x2="{CANVAS_W}" y2="{status_line_y:.1f}" stroke="{FRAME}"/>')
    prompt_str = "leonardo@github:~$ whoami "
    user_str = "Leonardo Malannino"
    parts.append(f'<text x="{PAD}" y="{status_y:.1f}" fill="{TITLE_TEXT}" font-size="13">'
                 f'{prompt_str}<tspan fill="{INK}">{user_str}</tspan></text>')
    status_chars = len(f"{prompt_str}{user_str} ")
    parts.append(f'<rect x="{PAD + status_chars * 13 * 0.6:.1f}" y="{status_y-12:.1f}" width="8" height="14" fill="{INK}">'
                 + ("" if STATIC else
                    f'<animate attributeName="opacity" values="1;0" calcMode="discrete" '
                    f'begin="{typing_end:.2f}s" dur="1s" repeatCount="{BLINKS}"/>')
                 + '</rect>')

    parts.append("</svg>")
    svg = "".join(parts)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"wrote {OUT}: {len(svg)} bytes; {CANVAS_W} x {CANVAS_H}")


if __name__ == "__main__":
    main()

