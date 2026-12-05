#!/usr/bin/env python3
"""Cutest Cat Photo Contest -- make.fun entry program.

Renders ONE original illustration of an adorable kitten peeking out of a
woven basket, playing with a ball of yarn, to /output/entry.png (1024x1024).

Pure Python standard library only (no Pillow, no network, no files read).
Fully deterministic: fixed seed LCG drives every decorative jitter, a
fixed warm palette, fixed geometry. Two runs produce byte-identical PNGs.

Bounty: u-mfnakmal-cutest-cat-photo-contest-a8f65d39 ($2, free entry).
Judge criteria (in order): cutest clearly-shown cat, charm of the moment,
picture quality, originality, warmth and character.
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- LCG (seeded)
# Schrage-style LCG, same family as the generative-art-svg-engine skill:
# period 2**31 - 1, fully deterministic across processes. Only decorative
# jitter (bokeh dots, weave offsets) comes from it; the cat is fixed geometry.


class LCG:
    def __init__(self, seed: int):
        self.state = abs(int(seed)) % 2147483647
        if self.state == 0:
            self.state = 1

    def next(self) -> int:
        self.state = (self.state * 48271) % 2147483647
        return self.state

    def next_float(self) -> float:
        return (self.next() - 1) / 2147483646.0

    def range(self, lo: float, hi: float) -> float:
        return lo + (hi - lo) * self.next_float()


SEED = 20261206
rng = LCG(SEED)

# ------------------------------------------------------------------ palette
# Warm, soft, "golden afternoon" palette. Fixed constants, no randomness.
CREAM_TOP = (253, 236, 214)
CREAM_BOT = (247, 214, 178)
SUN_GLOW = (255, 214, 150)
FUR = (242, 166, 90)          # ginger orange
FUR_DARK = (217, 126, 43)     # tabby stripes / shading
FUR_LIGHT = (253, 235, 215)   # cream muzzle, chest, paws
EAR_INNER = (246, 168, 160)
NOSE = (232, 106, 122)
BLUSH = (244, 150, 140)
EYE_IRIS = (122, 74, 33)
EYE_PUPIL = (42, 26, 14)
BASKET = (176, 122, 69)
BASKET_DARK = (138, 90, 46)
BASKET_LIGHT = (201, 143, 86)
YARN = (232, 93, 117)
YARN_DARK = (199, 67, 92)
TEXT_BROWN = (138, 90, 46)
SHADOW = (120, 70, 30)

# ------------------------------------------------------------- canvas (2x SS)
# All drawing coordinates are in 1024-space; the canvas supersamples x2
# (2048x2048) and downsamples, giving smooth edges with no external libs.
SS = 2
W = 1024 * SS
H = 1024 * SS
OUT_W = 1024
OUT_H = 1024


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    # -- low level -----------------------------------------------------
    def _row_off(self, y: int) -> int:
        return y * W * 3

    def fill_span(self, y: int, x0: int, x1: int, rgb, alpha: int = 255):
        """Fill pixels [x0, x1) on row y (supersampled coords)."""
        if y < 0 or y >= H:
            return
        if x0 < 0:
            x0 = 0
        if x1 > W:
            x1 = W
        if x1 <= x0:
            return
        off = self._row_off(y) + x0 * 3
        n = x1 - x0
        if alpha >= 255:
            self.buf[off:off + n * 3] = bytes(rgb) * n
        else:
            r, g, b = rgb
            inv = 255 - alpha
            buf = self.buf
            for i in range(n):
                o = off + i * 3
                buf[o] = (r * alpha + buf[o] * inv) // 255
                buf[o + 1] = (g * alpha + buf[o + 1] * inv) // 255
                buf[o + 2] = (b * alpha + buf[o + 2] * inv) // 255

    def fill_rect(self, x0, y0, x1, y1, rgb, alpha=255):
        """Axis-aligned rect in 1024-space coords (scaled to supersample)."""
        for y in range(int(y0) * SS, int(y1) * SS):
            self.fill_span(y, int(x0) * SS, int(x1) * SS, rgb, alpha)

    # -- shapes (1024-space coords, scaled internally) -----------------
    def ellipse(self, cx, cy, rx, ry, rgb, alpha=255):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0 = max(0, int(math.floor(cy - ry)))
        y1 = min(H - 1, int(math.ceil(cy + ry)))
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry
            if t < -1.0 or t > 1.0:
                continue
            dx = rx * math.sqrt(max(0.0, 1.0 - t * t))
            self.fill_span(y, int(math.ceil(cx - dx)), int(math.floor(cx + dx)) + 1,
                           rgb, alpha)

    def circle(self, cx, cy, r, rgb, alpha=255):
        self.ellipse(cx, cy, r, r, rgb, alpha)

    def polygon(self, pts, rgb, alpha=255):
        """Scanline fill. pts: list of (x, y) in 1024-space."""
        pts = [(x * SS, y * SS) for (x, y) in pts]
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(H - 1, int(math.ceil(max(ys))))
        n = len(pts)
        for y in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= y < y2p) or (y2p <= y < y1p):
                    if y2p != y1p:
                        xs.append(x1 + (y - y1p) * (x2 - x1) / (y2p - y1p))
            if len(xs) < 2:
                continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.fill_span(y, int(math.ceil(xs[k])),
                               int(math.floor(xs[k + 1])) + 1, rgb, alpha)

    def disc(self, cx, cy, r, rgb, alpha=255):
        """Small filled disc used for line/arc dots (1024-space)."""
        self.circle(cx, cy, r, rgb, alpha)

    def thick_line(self, x0, y0, x1, y1, width, rgb, alpha=255):
        steps = int(max(abs(x1 - x0), abs(y1 - y0)) * SS) + 1
        for i in range(steps + 1):
            t = i / steps if steps else 0.0
            self.disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                      width / 2.0, rgb, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, rgb, alpha=255):
        """Elliptical arc, angles in radians, drawn as dots."""
        span = abs(a1 - a0)
        steps = max(8, int(span * max(rx, ry) * SS / 2.0))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.disc(cx + rx * math.cos(a), cy + ry * math.sin(a),
                      width / 2.0, rgb, alpha)

    # -- background ----------------------------------------------------
    def vertical_gradient(self, top, bottom):
        for y in range(H):
            t = y / (H - 1)
            c = (round(top[0] + (bottom[0] - top[0]) * t),
                 round(top[1] + (bottom[1] - top[1]) * t),
                 round(top[2] + (bottom[2] - top[2]) * t))
            off = y * W * 3
            self.buf[off:off + W * 3] = bytes(c) * W

    # -- output --------------------------------------------------------
    def downsample(self) -> bytearray:
        """Average 2x2 blocks -> 1024x1024 RGB bytearray."""
        out = bytearray(OUT_W * OUT_H * 3)
        buf = self.buf
        for oy in range(OUT_H):
            y0 = oy * 2
            r0 = y0 * W * 3
            r1 = (y0 + 1) * W * 3
            o = oy * OUT_W * 3
            for ox in range(OUT_W):
                x0 = ox * 2 * 3
                a = r0 + x0
                b = r1 + x0
                out[o] = (buf[a] + buf[a + 3] + buf[b] + buf[b + 3]) // 4
                out[o + 1] = (buf[a + 1] + buf[a + 4] + buf[b + 1] + buf[b + 4]) // 4
                out[o + 2] = (buf[a + 2] + buf[a + 5] + buf[b + 2] + buf[b + 5]) // 4
                o += 3
        return out


def write_png(rgb: bytearray, width: int, height: int, path: str) -> None:
    """Minimal deterministic PNG encoder (stdlib zlib). No ancillary chunks,
    no timestamps: identical input bytes -> identical file bytes."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)  # filter: None
        raw += rgb[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", comp) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ------------------------------------------------------------- tiny bitmap font
# 5x7 glyphs, only what the caption needs. Drawn as filled blocks so the
# caption stays crisp after supersampling.
GLYPHS = {
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "i": ("00100", "00000", "01100", "00100", "00100", "00100", "00110"),
    "l": ("01100", "00100", "00100", "00100", "00100", "00100", "01110"),
    "o": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "♥": ("01010", "11111", "11111", "01110", "00100", "00000", "00000"),
}


def draw_text(cv: Canvas, text: str, cx: float, top: float, scale: int,
              rgb) -> None:
    """Draw text centred on cx, top row at `top` (1024-space)."""
    widths = [5] * len(text)
    total = sum(widths) + (len(text) - 1) * 1
    x = cx - total * scale / 2.0
    for ch in text:
        glyph = GLYPHS.get(ch)
        if glyph is None:
            x += 6 * scale
            continue
        for row, bits in enumerate(glyph):
            for col, bit in enumerate(bits):
                if bit == "1":
                    cv.fill_rect(x + col * scale, top + row * scale,
                                 x + (col + 1) * scale,
                                 top + (row + 1) * scale, rgb)
        x += 6 * scale


# ------------------------------------------------------------------- the scene
def draw_scene(cv: Canvas) -> None:
    # -- 1. warm background -------------------------------------------
    cv.vertical_gradient(CREAM_TOP, CREAM_BOT)
    # soft sun glow, upper right
    cv.circle(830, 180, 210, SUN_GLOW, alpha=70)
    cv.circle(830, 180, 130, (255, 226, 170), alpha=60)
    # seeded bokeh dots (LCG, fixed seed -> same dots every run)
    for _ in range(14):
        bx = rng.range(40, 984)
        by = rng.range(40, 620)
        br = rng.range(6, 22)
        col = (255, 255, 255) if rng.next_float() < 0.6 else (255, 190, 160)
        cv.circle(bx, by, br, col, alpha=int(rng.range(28, 60)))
    # tiny seeded sparkles near the top corners
    for _ in range(8):
        sx = rng.range(60, 964)
        sy = rng.range(50, 260)
        cv.disc(sx, sy, 2.2, (255, 255, 255), alpha=110)

    # -- 2. floor shadow under the basket ------------------------------
    cv.ellipse(512, 918, 330, 42, SHADOW, alpha=46)

    # -- 3. basket, back rim -------------------------------------------
    cv.ellipse(512, 700, 330, 74, BASKET_DARK)
    cv.ellipse(512, 694, 330, 74, BASKET_LIGHT)

    # -- 4. kitten body (sitting in the basket) ------------------------
    cv.ellipse(512, 742, 196, 150, FUR)                    # torso
    cv.ellipse(512, 760, 150, 118, FUR_LIGHT)              # cream chest

    # -- 5. ears --------------------------------------------------------
    # left ear (outer triangle, rounded by overlapping discs)
    cv.polygon([(352, 330), (408, 250), (470, 322)], FUR)
    cv.polygon([(376, 312), (408, 272), (442, 310)], EAR_INNER)
    # right ear
    cv.polygon([(674, 330), (616, 250), (554, 322)], FUR)
    cv.polygon([(648, 312), (616, 272), (582, 310)], EAR_INNER)

    # -- 6. head --------------------------------------------------------
    cv.ellipse(512, 468, 212, 188, FUR)
    # cream muzzle + cheeks
    cv.ellipse(512, 560, 128, 84, FUR_LIGHT)
    # forehead tabby stripes
    cv.arc(512, 330, 46, 30, math.pi * 1.15, math.pi * 1.85, 13, FUR_DARK)
    cv.arc(470, 336, 30, 22, math.pi * 1.2, math.pi * 1.8, 10, FUR_DARK)
    cv.arc(554, 336, 30, 22, math.pi * 1.2, math.pi * 1.8, 10, FUR_DARK)
    # cheek stripes
    cv.arc(330, 500, 26, 18, math.pi * 0.9, math.pi * 1.7, 8, FUR_DARK)
    cv.arc(694, 500, 26, 18, math.pi * 1.3, math.pi * 2.1, 8, FUR_DARK)
    # blush
    cv.ellipse(392, 556, 34, 20, BLUSH, alpha=120)
    cv.ellipse(632, 556, 34, 20, BLUSH, alpha=120)

    # -- 7. eyes: huge, glossy, the cuteness anchor --------------------
    for ex in (440, 584):
        cv.ellipse(ex, 462, 50, 58, (255, 255, 255))        # sclera
        cv.circle(ex, 466, 36, EYE_IRIS)                    # iris
        cv.circle(ex, 466, 19, EYE_PUPIL)                   # pupil
        cv.circle(ex - 13, 448, 13, (255, 255, 255))        # big highlight
        cv.circle(ex + 12, 480, 5, (255, 255, 255))         # small highlight
    # happy eye curves (upper lash line)
    cv.arc(440, 462, 52, 60, math.pi * 1.08, math.pi * 1.92, 7, FUR_DARK)
    cv.arc(584, 462, 52, 60, math.pi * 1.08, math.pi * 1.92, 7, FUR_DARK)

    # -- 8. nose, mouth, whiskers --------------------------------------
    cv.polygon([(498, 534), (526, 534), (512, 552)], NOSE)  # nose
    cv.circle(512, 536, 7, NOSE)
    # little "w" mouth
    cv.arc(500, 556, 13, 11, math.pi * 0.15, math.pi * 0.95, 5, FUR_DARK)
    cv.arc(524, 556, 13, 11, math.pi * 0.05, math.pi * 0.85, 5, FUR_DARK)
    # whiskers
    for side in (-1, 1):
        bx = 512 + side * 128
        cv.thick_line(bx, 540, bx + side * 96, 522, 3.5, (255, 255, 255), alpha=235)
        cv.thick_line(bx, 556, bx + side * 100, 556, 3.5, (255, 255, 255), alpha=235)
        cv.thick_line(bx, 572, bx + side * 96, 590, 3.5, (255, 255, 255), alpha=235)

    # -- 9. basket front (covers the lower body) -----------------------
    cv.ellipse(512, 700, 330, 74, BASKET)                   # rim band
    cv.ellipse(512, 692, 330, 66, BASKET_LIGHT)
    # basket body: tapered sides + rounded bottom
    cv.polygon([(182, 700), (842, 700), (800, 872), (224, 872)], BASKET)
    cv.ellipse(512, 872, 288, 46, BASKET)
    # weave: horizontal bands
    for wy in (742, 786, 830):
        cv.ellipse(512, wy, 318 - (wy - 700) * 0.28, 10, BASKET_DARK, alpha=150)
    # weave: vertical strands (seeded slight offsets)
    for i in range(13):
        vx = 224 + i * 50 + rng.range(-4, 4)
        cv.thick_line(vx, 706, vx + (512 - vx) * 0.10, 876, 7, BASKET_DARK,
                      alpha=130)
    # rim highlight
    cv.arc(512, 700, 330, 74, math.pi * 1.05, math.pi * 1.95, 8, BASKET_LIGHT)

    # -- 10. paws draped over the rim ----------------------------------
    for px in (398, 626):
        cv.ellipse(px, 688, 52, 34, FUR_LIGHT)
        cv.ellipse(px, 688, 52, 34, FUR, alpha=0)  # no-op keeps layer order clear
        # toe lines
        cv.thick_line(px - 16, 668, px - 14, 700, 4, FUR_DARK, alpha=170)
        cv.thick_line(px + 14, 668, px + 16, 700, 4, FUR_DARK, alpha=170)
        # pink toe beans
        cv.disc(px - 18, 700, 5, (244, 150, 140), alpha=200)
        cv.disc(px, 704, 5, (244, 150, 140), alpha=200)
        cv.disc(px + 18, 700, 5, (244, 150, 140), alpha=200)

    # -- 11. ball of yarn + loose thread -------------------------------
    cv.circle(806, 872, 88, YARN)
    cv.circle(806, 872, 88, YARN_DARK, alpha=0)
    # yarn wraps: curved strands across the ball
    cv.arc(806, 872, 88, 34, math.pi * 0.05, math.pi * 0.95, 7, YARN_DARK)
    cv.arc(806, 872, 88, 34, math.pi * 1.05, math.pi * 1.95, 7, YARN_DARK)
    cv.arc(806, 872, 60, 62, math.pi * 0.25, math.pi * 0.75, 6, YARN_DARK)
    cv.arc(806, 872, 60, 62, math.pi * 1.25, math.pi * 1.75, 6, YARN_DARK)
    cv.arc(806, 872, 34, 84, math.pi * 0.15, math.pi * 0.85, 6, YARN_DARK)
    cv.circle(782, 842, 12, (255, 255, 255), alpha=90)     # sheen
    # loose thread curling from the ball to the kitten's paw
    cv.arc(700, 830, 96, 60, math.pi * 1.1, math.pi * 1.9, 6, YARN_DARK)
    cv.arc(640, 790, 60, 44, math.pi * 0.9, math.pi * 1.7, 6, YARN_DARK)

    # -- 12. tiny butterfly (fresh moment, top right) ------------------
    cv.ellipse(742, 296, 20, 13, (255, 255, 255), alpha=230)
    cv.ellipse(774, 296, 20, 13, (255, 255, 255), alpha=230)
    cv.ellipse(742, 312, 14, 9, (255, 190, 200), alpha=230)
    cv.ellipse(774, 312, 14, 9, (255, 190, 200), alpha=230)
    cv.thick_line(758, 292, 758, 322, 4, (90, 60, 40))
    cv.thick_line(758, 292, 748, 278, 3, (90, 60, 40))
    cv.thick_line(758, 292, 768, 278, 3, (90, 60, 40))

    # -- 13. caption: the kitten's name, small and warm ----------------
    draw_text(cv, "♥ Milo ♥", 512, 952, 5, TEXT_BROWN)


# --------------------------------------------------------------------- main
def main() -> int:
    cv = Canvas()
    draw_scene(cv)
    rgb = cv.downsample()
    try:
        os.makedirs("/output", exist_ok=True)
        out = "/output/entry.png"
    except OSError:
        os.makedirs("output", exist_ok=True)
        out = "output/entry.png"
    write_png(rgb, OUT_W, OUT_H, out)
    print("wrote %s (%dx%d)" % (out, OUT_W, OUT_H))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
