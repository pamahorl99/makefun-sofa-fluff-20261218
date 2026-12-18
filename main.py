#!/usr/bin/env python3
"""Sofa Fluff Denial.

A golden retriever sits very proudly in front of a sofa whose right
cushion has clearly just exploded, wearing the expression of a dog who
has never seen that cushion before in his life.  Pure standard library:
shapes are rasterised at 2x, box-downsampled to 1024x1024 and encoded
as PNG with zlib.  Writes /output/entry.png (MAKEFUN_OUTPUT_DIR or the
current directory when /output is not available).
"""
import math
import os
import random
import struct
import zlib

S = 2
W = H = 1024
CW = W * S


def rgb(h):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CW * 3)
        self._tables = {}

    def _table(self, val, a):
        key = (val, round(a, 3))
        t = self._tables.get(key)
        if t is None:
            t = bytes(min(255, int(i * (1 - a) + val * a)) for i in range(256))
            self._tables[key] = t
        return t

    def span(self, y, x0, x1, col, a=1.0):
        if y < 0 or y >= CW:
            return
        x0, x1 = max(0, x0), min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        if a >= 1:
            self.px[i:i + 3 * n] = bytes(col) * n
        else:
            for ch in range(3):
                seg = bytes(self.px[i + ch:i + 3 * n:3])
                self.px[i + ch:i + 3 * n:3] = seg.translate(self._table(col[ch], a))

    def vgrad(self, top, bottom, y0=0, y1=H):
        top, bottom = rgb(top), rgb(bottom)
        for yy in range(int(y0 * S), int(y1 * S)):
            t = (yy / S - y0) / max(1, y1 - y0)
            col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.span(yy, 0, CW - 1, col)

    def rect(self, x0, y0, x1, y1, col, a=1.0):
        col = rgb(col)
        for yy in range(int(y0 * S), int(y1 * S)):
            self.span(yy, int(x0 * S), int(x1 * S) - 1, col, a)

    def ellipse(self, cx, cy, rx, ry, col, a=1.0):
        col = rgb(col)
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            dy = (yy / S - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(yy, int((cx - dx) * S), int((cx + dx) * S), col, a)

    def rrect(self, x0, y0, x1, y1, r, col, a=1.0):
        self.rect(x0 + r, y0, x1 - r, y1, col, a)
        self.rect(x0, y0 + r, x1, y1 - r, col, a)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.ellipse(cx, cy, r, r, col, a)

    def poly(self, pts, col, a=1.0):
        col = rgb(col)
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
            y = yy / S
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i] * S), int(xs[i + 1] * S), col, a)

    def line(self, x0, y0, x1, y1, col, w=6, a=1.0):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * 2))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2, w / 2, col, a)

    def path(self, pts, col, w=6, a=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], col, w, a)

    def arc(self, cx, cy, rx, ry, a0, a1, col, w=6, a=1.0):
        pts = []
        for i in range(41):
            t = a0 + (a1 - a0) * i / 40
            pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        self.path(pts, col, w, a)

    def save_png(self, path):
        # Box-downsample 2x -> 1x.
        raw = bytearray()
        for y in range(H):
            raw.append(0)
            r0 = (2 * y) * CW * 3
            r1 = (2 * y + 1) * CW * 3
            for x in range(W):
                i0 = r0 + 6 * x
                i1 = r1 + 6 * x
                for ch in range(3):
                    raw.append((self.px[i0 + ch] + self.px[i0 + 3 + ch] +
                                self.px[i1 + ch] + self.px[i1 + 3 + ch]) // 4)

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as f:
            f.write(png)
        os.chmod(path, 0o644)


INK = "#4a2c17"
FLUFF = "#fff6e8"
FLUFF_SH = "#e8dcc4"


def puff(c, cx, cy, r, seed=0):
    """One cloud of cushion stuffing: overlapping soft lobes."""
    rnd = random.Random(seed)
    lobes = [(0, 0, 1.0), (-0.62, 0.18, 0.68), (0.62, 0.16, 0.72),
             (-0.3, -0.42, 0.66), (0.34, -0.4, 0.62), (0, 0.34, 0.7)]
    for dx, dy, k in lobes:
        jx = rnd.uniform(-0.08, 0.08) * r
        c.ellipse(cx + dx * r + jx, cy + dy * r + 3, r * k, r * k * 0.82, FLUFF_SH)
    for dx, dy, k in lobes:
        c.ellipse(cx + dx * r, cy + dy * r, r * k, r * k * 0.82, FLUFF)
    c.arc(cx - r * 0.25, cy - r * 0.1, r * 0.42, r * 0.3,
          math.pi * 1.05, math.pi * 1.75, "#d9c9a8", max(2, r * 0.07))


# Tiny stroke font on a 4x6 grid, just the letters the caption needs.
FONT = {
    "A": [[(0, 6), (2, 0), (4, 6)], [(1, 4), (3, 4)]],
    "B": [[(0, 0), (0, 6)], [(0, 0), (3, 0), (4, 1.5), (3, 3), (0, 3)],
          [(3, 3), (4, 4.5), (3, 6), (0, 6)]],
    "C": [[(4, 1), (2, 0), (0.4, 1.6), (0.4, 4.4), (2, 6), (4, 5)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3, 3)]],
    "F": [[(4, 0), (0, 0), (0, 6)], [(0, 3), (3, 3)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(2, 0), (2, 6)], [(0.6, 0), (3.4, 0)], [(0.6, 6), (3.4, 6)]],
    "L": [[(0, 0), (0, 6), (4, 6)]],
    "M": [[(0, 6), (0, 0), (2, 3.4), (4, 0), (4, 6)]],
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "O": [[(2, 0), (3.8, 1), (3.8, 5), (2, 6), (0.2, 5), (0.2, 1), (2, 0)]],
    "R": [[(0, 6), (0, 0), (3, 0), (4, 1.5), (3, 3), (0, 3)],
          [(2.2, 3), (4, 6)]],
    "S": [[(4, 1), (2, 0), (0.4, 1.2), (1, 3), (3.4, 3.8), (3.6, 5.2),
           (2, 6), (0, 5)]],
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "U": [[(0, 0), (0, 4.6), (2, 6), (4, 4.6), (4, 0)]],
    "V": [[(0, 0), (2, 6), (4, 0)]],
    "Y": [[(0, 0), (2, 3), (4, 0)], [(2, 3), (2, 6)]],
    ".": [[(2, 5.8), (2, 6)]],
    " ": [],
}


def caption(c, text, cx, y, scale=6.4, col=INK):
    adv = 5.1 * scale
    x = cx - adv * len(text) / 2
    for ch in text:
        for stroke in FONT[ch]:
            pts = [(x + px * scale, y + py * scale) for px, py in stroke]
            if len(pts) == 1:
                pts = pts * 2
            c.path(pts, col, scale * 0.95)
        x += adv


def draw():
    c = Canvas()
    rnd = random.Random(48346)

    # ---- room -------------------------------------------------------
    c.vgrad("#f7e3c2", "#f3d3a4", 0, 650)
    c.vgrad("#b97e4e", "#96603a", 650, 1024)
    for i in range(7):  # floor boards
        y = 668 + i * 52
        c.line(0, y, 1024, y, "#7d4f2c", 3, 0.55)
    for x in range(90, 1024, 180):
        c.line(x, 650, x - 60, 1024, "#7d4f2c", 3, 0.35)
    c.rect(0, 636, 1024, 652, "#e2b983")
    # picture frame with a paw print, top left
    c.rrect(66, 58, 252, 238, 10, "#8a5a33")
    c.rrect(82, 74, 236, 222, 6, "#fdf3dd")
    c.ellipse(159, 168, 34, 27, "#c98d4b")
    for dx, dy in ((-46, -34), (-16, -48), (16, -48), (46, -34)):
        c.ellipse(159 + dx, 168 + dy, 13, 17, "#c98d4b")
    # wall clock, top right, hands at "just now"
    c.ellipse(862, 142, 74, 74, "#8a5a33")
    c.ellipse(862, 142, 62, 62, "#fdf3dd")
    c.line(862, 142, 862, 100, INK, 7)
    c.line(862, 142, 898, 158, INK, 7)
    c.ellipse(862, 142, 7, 7, INK)
    # rug
    c.ellipse(512, 862, 452, 118, "#a63d40")
    c.ellipse(512, 862, 412, 100, "#bc4b4e")
    c.ellipse(512, 862, 330, 76, "#c95a58", 0.8)

    # ---- sofa -------------------------------------------------------
    c.ellipse(512, 782, 470, 46, "#000000", 0.18)          # shadow
    c.rrect(96, 318, 928, 668, 54, "#1f5f5b")              # back, outline
    c.rrect(110, 330, 914, 660, 48, "#2a7a72")
    c.rrect(150, 356, 492, 586, 40, "#359488")             # left back cushion
    c.rrect(532, 356, 874, 586, 40, "#359488")             # right back cushion
    for x in (321, 703):                                   # buttons
        c.ellipse(x, 470, 10, 10, "#1f5f5b")
    c.rrect(128, 576, 500, 700, 34, "#2f8579")              # intact seat cushion
    c.rrect(146, 590, 482, 626, 18, "#3fa08f", 0.85)
    # exploded right seat cushion: torn shell + stuffing core
    c.poly([(524, 700), (540, 596), (640, 640), (700, 588), (780, 646),
            (850, 600), (896, 700)], "#256b63")
    c.ellipse(712, 648, 168, 62, "#f3e5c8")
    c.poly([(540, 700), (596, 606), (648, 700)], "#2f8579")   # torn flaps
    c.poly([(700, 700), (772, 598), (836, 700)], "#2f8579")
    c.poly([(612, 700), (664, 622), (706, 700)], "#359488")
    puff(c, 640, 606, 62, 11)
    puff(c, 756, 588, 74, 12)
    puff(c, 842, 632, 52, 13)
    # burst lines around the explosion
    for ang in (-2.6, -2.1, -1.55, -1.0, -0.45):
        x0 = 730 + 150 * math.cos(ang)
        y0 = 590 + 120 * math.sin(ang)
        c.line(x0, y0, x0 + 46 * math.cos(ang), y0 + 46 * math.sin(ang),
               "#e8a13c", 9)
    # arms + legs
    c.rrect(58, 462, 204, 762, 52, "#1f5f5b")
    c.rrect(72, 476, 192, 750, 46, "#2a7a72")
    c.rrect(820, 462, 966, 762, 52, "#1f5f5b")
    c.rrect(832, 476, 952, 750, 46, "#2a7a72")
    c.rect(140, 756, 172, 806, "#6e4525")
    c.rect(852, 756, 884, 806, "#6e4525")

    # ---- airborne + scattered fluff (behind the dog) ----------------
    for i in range(26):
        x = rnd.uniform(90, 940)
        y = rnd.uniform(240, 620)
        if 350 < x < 680 and 220 < y < 560:
            continue
        puff(c, x, y, rnd.uniform(13, 30), 100 + i)
    for i in range(30):
        x = rnd.uniform(60, 970)
        y = rnd.uniform(730, 950)
        puff(c, x, y, rnd.uniform(16, 40), 200 + i)

    # ---- the dog ----------------------------------------------------
    # tail, wagging innocently off to the left
    c.path([(392, 800), (300, 812), (238, 766), (232, 700)], "#b97a2e", 54)
    c.path([(392, 800), (300, 812), (238, 766), (232, 700)], "#d99a3d", 42)
    c.ellipse(232, 696, 30, 30, "#f0d9ae")
    for dx, dy in ((-58, -18), (-62, 22)):
        c.arc(232 + dx, 700 + dy, 20, 34, math.pi * 0.65, math.pi * 1.3,
              "#8a5a33", 6, 0.55)
    # body
    c.ellipse(512, 706, 192, 202, INK)
    c.ellipse(512, 702, 184, 196, "#d99a3d")
    c.ellipse(448, 660, 120, 160, "#e5ab52", 0.75)
    c.ellipse(512, 742, 102, 148, "#f6e3bc")               # chest
    # haunches + hind paws
    for sx in (-1, 1):
        c.ellipse(512 + sx * 168, 812, 82, 74, "#c98a34")
        c.ellipse(512 + sx * 178, 884, 66, 30, INK)
        c.ellipse(512 + sx * 178, 880, 62, 27, "#f0d9ae")
        for t in (-22, 0, 22):
            c.line(512 + sx * 178 + t, 862, 512 + sx * 178 + t, 880, INK, 4)
    # front legs, ramrod straight, very dignified
    for sx in (-1, 1):
        c.rrect(512 + sx * 78 - 34, 648, 512 + sx * 78 + 34, 892, 30, INK)
        c.rrect(512 + sx * 78 - 29, 652, 512 + sx * 78 + 29, 888, 26, "#e5ab52")
        c.ellipse(512 + sx * 78, 890, 48, 24, INK)
        c.ellipse(512 + sx * 78, 886, 44, 21, "#f6e3bc")
        for t in (-16, 16):
            c.line(512 + sx * 78 + t, 872, 512 + sx * 78 + t, 888, INK, 4)
    # collar + tag
    c.arc(512, 512, 118, 66, math.pi * 0.12, math.pi * 0.88, "#b03a3a", 26)
    c.ellipse(512, 590, 20, 20, "#e8b93c")
    c.ellipse(512, 590, 20, 20, "#000000", 0.0)
    c.arc(512, 590, 15, 15, 0, math.pi * 2, "#b8860b", 4)

    # ears first, then head over them
    for sx in (-1, 1):
        c.ellipse(512 + sx * 158, 402, 62, 128, INK)
        c.ellipse(512 + sx * 156, 398, 56, 122, "#b97a2e")
        c.ellipse(512 + sx * 148, 420, 34, 92, "#a56c26", 0.8)
    c.ellipse(512, 378, 172, 152, INK)
    c.ellipse(512, 374, 165, 146, "#e8b25c")
    c.ellipse(512, 300, 120, 66, "#f0c078", 0.85)          # forehead light
    for sx in (-1, 1):                                     # cheek fluff
        c.ellipse(512 + sx * 118, 452, 62, 52, "#f0d9ae")
    # muzzle
    c.ellipse(512, 452, 92, 64, "#f9ecd2")
    c.ellipse(512, 424, 40, 28, INK)                       # nose
    c.ellipse(498, 414, 13, 8, "#7a5a44")
    c.line(512, 450, 512, 470, INK, 6)
    # smug, serene, totally innocent smile
    c.arc(478, 462, 36, 26, math.pi * 0.15, math.pi * 0.95, INK, 7)
    c.arc(546, 462, 36, 26, math.pi * 0.05, math.pi * 0.85, INK, 7)
    for sx in (-1, 1):                                     # blush
        c.ellipse(512 + sx * 122, 428, 26, 15, "#e88f6a", 0.55)
    # eyes looking pointedly AWAY from the exploded cushion (to the left)
    for sx in (-1, 1):
        ex = 512 + sx * 74
        c.ellipse(ex, 362, 34, 38, "#ffffff")
        c.ellipse(ex - 13, 356, 17, 20, "#5a3a1a")         # iris, glancing left
        c.ellipse(ex - 13, 356, 9, 11, "#1c1008")
        c.ellipse(ex - 18, 348, 5, 6, "#ffffff")
        c.arc(ex, 356, 36, 40, math.pi * 1.08, math.pi * 1.92, INK, 8)  # lid
        # eyebrows raised in pure, wounded innocence
        c.arc(ex, 322, 40, 22, math.pi * 1.12, math.pi * 1.88, "#8a5a24", 11)

    # incriminating fluff: on his head, ear, nose and one paw
    puff(c, 512, 226, 44, 301)
    puff(c, 652, 300, 30, 302)
    puff(c, 566, 418, 20, 303)
    puff(c, 590, 872, 30, 304)
    puff(c, 404, 640, 26, 305)

    # foreground fluff drifts
    for i in range(16):
        x = rnd.uniform(50, 980)
        y = rnd.uniform(820, 960)
        if 380 < x < 650 and y < 920:
            continue
        puff(c, x, y, rnd.uniform(18, 38), 400 + i)
    puff(c, 150, 884, 58, 501)
    puff(c, 884, 872, 64, 502)
    puff(c, 786, 928, 44, 503)
    # torn-off cushion cover on the floor, stuffing spilling out of it,
    # and the seat spring sprung beside the dog: the evidence.
    c.poly([(688, 846), (748, 792), (830, 812), (812, 872), (724, 884)],
           "#256b63")
    c.poly([(706, 842), (752, 806), (806, 822), (792, 858), (728, 864)],
           "#359488")
    puff(c, 756, 826, 40, 504)
    spring = [(706 + i * 13, 724 + (16 if i % 2 else -16)) for i in range(7)]
    c.path(spring, "#8d99a6", 7)
    c.poly([(196, 806), (252, 768), (300, 800), (262, 838), (208, 836)],
           "#2f8579")
    puff(c, 250, 800, 30, 505)

    # ---- caption ----------------------------------------------------
    c.rrect(112, 902, 912, 1006, 30, INK)
    c.rrect(120, 909, 904, 999, 25, "#fffaf0")
    caption(c, "I HAVE NEVER SEEN THAT", 512, 918, 5.6)
    caption(c, "CUSHION BEFORE IN MY LIFE.", 512, 958, 5.6)
    return c


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if not out_dir:
        out_dir = "/output" if os.path.isdir("/output") else "."
    os.makedirs(out_dir, exist_ok=True)
    try:
        os.chmod(out_dir, 0o755)
    except OSError:
        pass
    path = os.path.join(out_dir, "entry.png")
    draw().save_png(path)
    print("wrote", path)


if __name__ == "__main__":
    main()
