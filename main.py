#!/usr/bin/env python3
"""The World Today - Friday 4 December 2026.

Draws a one-page newspaper front page summing up the world news of
Friday 4 December 2026 and writes it to /output/entry.png
(MAKEFUN_OUTPUT_DIR stands in for /output outside the grader).

Pure standard library: the picture is rasterised by this program at
run time (2x supersampling, box downsample) and encoded as a PNG
with zlib. No randomness, no timestamps: two runs write identical
bytes.
"""

import binascii
import math
import os
import zlib

W = 1024
H = 1024
SS = 2  # supersampling factor

# ---------------------------------------------------------------- colours

PAPER = (246, 241, 231)
INK = (25, 25, 34)
NAVY = (29, 53, 87)
RED = (192, 57, 43)
GOLD = (201, 151, 0)
WHITE = (255, 255, 255)
GREY = (96, 94, 104)
STRIP_BG = (22, 40, 63)
STRIP_TXT = (242, 238, 227)
STRIP_GOLD = (232, 185, 60)

GREEN = (78, 154, 45)
TEAL = (14, 124, 123)
BLUE = (47, 93, 158)
ORANGE = (217, 108, 30)
SLATE = (68, 84, 106)
PURPLE = (108, 74, 176)


def lerp(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


# ---------------------------------------------------------------- canvas

class Canvas:
    """RGB raster, drawn in final-pixel coordinates, stored at SS x."""

    def __init__(self, w, h, bg):
        self.w = w * SS
        self.h = h * SS
        self.buf = bytearray(bytes(bg) * (self.w * self.h))
        self._cache = {}

    def _cb(self, color):
        b = self._cache.get(color)
        if b is None:
            b = bytes(color)
            self._cache[color] = b
        return b

    def _span(self, y, x0, x1, cb):
        if y < 0 or y >= self.h:
            return
        if x0 < 0:
            x0 = 0
        if x1 > self.w:
            x1 = self.w
        if x1 <= x0:
            return
        base = (y * self.w + x0) * 3
        self.buf[base:base + (x1 - x0) * 3] = cb * (x1 - x0)

    def rect(self, x0, y0, x1, y1, color):
        cb = self._cb(color)
        xa, xb = int(round(x0 * SS)), int(round(x1 * SS))
        for y in range(int(round(y0 * SS)), int(round(y1 * SS))):
            self._span(y, xa, xb, cb)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cb = self._cb(color)
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0 = int(math.floor(cy - ry))
        y1 = int(math.ceil(cy + ry))
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / ry
            if dy * dy >= 1.0:
                continue
            hw = rx * math.sqrt(1.0 - dy * dy)
            self._span(y, int(math.floor(cx - hw)), int(math.ceil(cx + hw)), cb)

    def ring(self, cx, cy, rx, ry, thick, color):
        cb = self._cb(color)
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        irx, iry = rx - thick * SS, ry - thick * SS
        y0 = int(math.floor(cy - ry))
        y1 = int(math.ceil(cy + ry))
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / ry
            if dy * dy >= 1.0:
                continue
            hw = rx * math.sqrt(1.0 - dy * dy)
            xa, xb = int(math.floor(cx - hw)), int(math.ceil(cx + hw))
            if iry > 0:
                idy = (y + 0.5 - cy) / iry
                if idy * idy < 1.0:
                    ihw = irx * math.sqrt(1.0 - idy * idy)
                    self._span(y, xa, int(math.floor(cx - ihw)), cb)
                    self._span(y, int(math.ceil(cx + ihw)), xb, cb)
                    continue
            self._span(y, xa, xb, cb)

    def poly(self, pts, color):
        cb = self._cb(color)
        P = [(x * SS, y * SS) for (x, y) in pts]
        ys = [p[1] for p in P]
        y0 = int(math.floor(min(ys)))
        y1 = int(math.ceil(max(ys)))
        n = len(P)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, yy1 = P[i]
                x2, yy2 = P[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(math.floor(xs[i])), int(math.ceil(xs[i + 1])), cb)

    def line(self, x0, y0, x1, y1, w, color):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln < 1e-9:
            self.circle(x0, y0, w / 2.0, color)
            return
        nx, ny = -dy / ln * w / 2.0, dx / ln * w / 2.0
        self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)
        self.circle(x0, y0, w / 2.0, color)
        self.circle(x1, y1, w / 2.0, color)

    def polyline(self, pts, w, color):
        if len(pts) == 1:
            self.circle(pts[0][0], pts[0][1], w / 2.0, color)
            return
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, color)

    def arc_stroke(self, cx, cy, rx, ry, a0, a1, w, color, steps=24):
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, w, color)

    def rrect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        self.circle(x0 + r, y0 + r, r, color)
        self.circle(x1 - r, y0 + r, r, color)
        self.circle(x0 + r, y1 - r, r, color)
        self.circle(x1 - r, y1 - r, r, color)

    def rrect_outline(self, x0, y0, x1, y1, r, thick, color, inner):
        self.rrect(x0, y0, x1, y1, r, color)
        self.rrect(x0 + thick, y0 + thick, x1 - thick, y1 - thick,
                   max(1.0, r - thick), inner)


def star_pts(cx, cy, r_out, r_in, n=5, rot=-90.0):
    pts = []
    for i in range(2 * n):
        a = math.radians(rot + i * 180.0 / n)
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def sparkle_pts(cx, cy, r):
    k = r * 0.22
    return [(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k),
            (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)]


# ---------------------------------------------------------------- PNG out

def downsample(cv):
    """Box-average the SS x buffer down to final size; returns RGB bytes."""
    sw, sh = cv.w, cv.h
    src = cv.buf
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * sw * 3
        r1 = (2 * y + 1) * sw * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4] + 2) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5] + 2) >> 2
    return bytes(out)


def _chunk(tag, data):
    return (len(data).to_bytes(4, "big") + tag + data
            + (binascii.crc32(tag + data) & 0xFFFFFFFF).to_bytes(4, "big"))


def write_png(path, rgb):
    stride = W * 3
    raw = bytearray()
    prev = bytes(stride)
    for y in range(H):
        row = rgb[y * stride:(y + 1) * stride]
        sub = bytes((row[i] - (row[i - 3] if i >= 3 else 0)) & 0xFF
                    for i in range(stride))
        up = bytes((row[i] - prev[i]) & 0xFF for i in range(stride))
        cands = ((0, row), (1, sub), (2, up))
        best = min(cands, key=lambda c: sum(b if b < 128 else 256 - b for b in c[1]))
        raw.append(best[0])
        raw += best[1]
        prev = row
    ihdr = W.to_bytes(4, "big") + H.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
    png = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
           + _chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- font
# Single-stroke grotesque. Glyph space: baseline y=0, cap height 10,
# x-height 7, descenders to about -2.6. Each glyph: (advance, strokes),
# a stroke is a list of (x, y) points; a one-point stroke is a dot.

def _A(cx, cy, rx, ry, a0, a1, n=16):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def _L(*pts):
    return list(pts)


GLYPHS = {
    # uppercase
    'A': (7.4, [_L((0, 0), (3.5, 10), (7, 0)), _L((1.75, 3.5), (5.25, 3.5))]),
    'B': (6.8, [_L((0.2, 0), (0.2, 10)),
                _L((0.2, 10), (3.5, 10)) + _A(3.5, 7.8, 1.95, 2.2, 90, -90) + _L((0.2, 5.6)),
                _L((0.2, 5.6), (3.9, 5.6)) + _A(3.9, 2.8, 2.15, 2.8, 90, -90) + _L((0.2, 0))]),
    'C': (7.0, [_A(3.4, 5, 3.1, 5, 52, 308, 24)]),
    'D': (7.0, [_L((0.2, 0), (0.2, 10)),
                _L((0.2, 10), (3.2, 10)) + _A(3.2, 5, 3.2, 5, 90, -90, 20) + _L((0.2, 0))]),
    'E': (6.2, [_L((5.8, 10), (0.2, 10), (0.2, 0), (5.8, 0)), _L((0.2, 5.1), (4.7, 5.1))]),
    'F': (6.0, [_L((5.6, 10), (0.2, 10), (0.2, 0)), _L((0.2, 5.1), (4.5, 5.1))]),
    'G': (7.2, [_A(3.5, 5, 3.2, 5, 50, 318, 24), _L((3.7, 4.3), (6.7, 4.3), (6.7, 1.7))]),
    'H': (7.2, [_L((0.2, 0), (0.2, 10)), _L((6.8, 0), (6.8, 10)), _L((0.2, 5), (6.8, 5))]),
    'I': (3.6, [_L((0.2, 10), (3.4, 10)), _L((1.8, 10), (1.8, 0)), _L((0.2, 0), (3.4, 0))]),
    'J': (5.6, [_L((1.2, 10), (5.2, 10)),
                _L((4.4, 10), (4.4, 3.0), (3.6, 1.0), (2.2, 0.2), (0.9, 0.6), (0.4, 1.8))]),
    'K': (6.8, [_L((0.2, 0), (0.2, 10)), _L((6.2, 10), (0.6, 4.4)), _L((1.8, 5.6), (6.4, 0))]),
    'L': (6.0, [_L((0.2, 10), (0.2, 0), (5.6, 0))]),
    'M': (8.0, [_L((0.2, 0), (0.2, 10), (3.8, 4.0), (7.6, 10), (7.6, 0))]),
    'N': (7.2, [_L((0.2, 0), (0.2, 10), (6.8, 0), (6.8, 10))]),
    'O': (7.4, [_A(3.5, 5, 3.4, 5, 0, 360, 28)]),
    'P': (6.6, [_L((0.2, 0), (0.2, 10)),
                _L((0.2, 10), (3.6, 10)) + _A(3.6, 7.5, 2.3, 2.5, 90, -90) + _L((0.2, 5))]),
    'Q': (7.4, [_A(3.5, 5, 3.4, 5, 0, 360, 28), _L((4.5, 2.3), (6.9, -0.9))]),
    'R': (6.8, [_L((0.2, 0), (0.2, 10)),
                _L((0.2, 10), (3.6, 10)) + _A(3.6, 7.5, 2.3, 2.5, 90, -90) + _L((0.2, 5)),
                _L((3.3, 5), (6.3, 0))]),
    'S': (6.6, [_A(3.15, 7.4, 2.75, 2.65, 55, 245, 18) + _A(3.05, 2.6, 2.85, 2.65, 95, -120, 18)]),
    'T': (6.8, [_L((0.2, 10), (6.6, 10)), _L((3.4, 10), (3.4, 0))]),
    'U': (7.2, [_L((0.2, 10), (0.2, 3.3)) + _A(3.4, 3.3, 3.2, 3.3, 180, 360, 20) + _L((6.6, 10))]),
    'V': (7.2, [_L((0, 10), (3.4, 0), (6.8, 10))]),
    'W': (8.4, [_L((0, 10), (1.9, 0), (4.0, 7.2), (6.1, 0), (8.0, 10))]),
    'X': (6.6, [_L((0, 0), (6.2, 10)), _L((0, 10), (6.2, 0))]),
    'Y': (6.8, [_L((0, 10), (3.2, 5), (6.4, 10)), _L((3.2, 5), (3.2, 0))]),
    'Z': (6.6, [_L((0.2, 10), (6.2, 10), (0, 0), (6.2, 0))]),
    # lowercase
    'a': (5.9, [_A(2.55, 3.5, 2.45, 3.5, 0, 360, 24), _L((5.0, 7), (5.0, 0))]),
    'b': (6.2, [_L((0.6, 10), (0.6, 0)), _A(3.15, 3.5, 2.55, 3.5, 0, 360, 24)]),
    'c': (5.4, [_A(2.6, 3.5, 2.4, 3.5, 50, 310, 20)]),
    'd': (6.2, [_A(2.65, 3.5, 2.55, 3.5, 0, 360, 24), _L((5.2, 10), (5.2, 0))]),
    'e': (5.6, [_L((0.3, 3.95), (5.0, 3.95)), _A(2.6, 3.5, 2.5, 3.5, 18, 322, 22)]),
    'f': (3.8, [_L((3.1, 10), (2.0, 10), (1.3, 8.9), (1.3, 0)), _L((0.3, 6.6), (2.9, 6.6))]),
    'g': (5.9, [_A(2.6, 3.6, 2.4, 3.4, 0, 360, 24),
                _L((5.0, 7), (5.0, -0.7)) + _A(3.3, -0.7, 1.7, 1.9, 0, -170, 14)]),
    'h': (6.2, [_L((0.6, 10), (0.6, 0)),
                _L((0.6, 4.3)) + _A(3.05, 4.3, 2.45, 2.7, 165, 0, 14) + _L((5.5, 0))]),
    'i': (3.0, [_L((1.3, 7), (1.3, 0)), _L((1.3, 9.4))]),
    'j': (3.4, [_L((2.3, 7), (2.3, -1.1), (1.5, -2.3), (0.4, -2.1)), _L((2.3, 9.4))]),
    'k': (5.8, [_L((0.6, 10), (0.6, 0)), _L((5.0, 7), (1.0, 3.1)), _L((2.0, 4.3), (5.2, 0))]),
    'l': (3.0, [_L((1.3, 10), (1.3, 0))]),
    'm': (9.0, [_L((0.6, 7), (0.6, 0)),
                _L((0.6, 4.3)) + _A(2.45, 4.3, 1.9, 2.7, 165, 0, 12) + _L((4.35, 0)),
                _L((4.35, 4.3)) + _A(6.25, 4.3, 1.9, 2.7, 165, 0, 12) + _L((8.15, 0))]),
    'n': (6.2, [_L((0.6, 7), (0.6, 0)),
                _L((0.6, 4.3)) + _A(3.05, 4.3, 2.45, 2.7, 165, 0, 14) + _L((5.5, 0))]),
    'o': (6.0, [_A(2.8, 3.5, 2.6, 3.5, 0, 360, 24)]),
    'p': (6.2, [_L((0.6, 7), (0.6, -2.6)), _A(3.15, 3.5, 2.55, 3.5, 0, 360, 24)]),
    'q': (6.2, [_A(2.65, 3.5, 2.55, 3.5, 0, 360, 24), _L((5.2, 7), (5.2, -2.2), (4.5, -2.7))]),
    'r': (4.4, [_L((0.6, 7), (0.6, 0)), _L((0.6, 4.2), (1.5, 6.3), (2.9, 7), (3.9, 6.5))]),
    's': (5.2, [_A(2.45, 5.05, 2.15, 1.95, 55, 245, 16) + _A(2.4, 1.95, 2.25, 1.95, 95, -120, 16)]),
    't': (4.0, [_L((1.8, 9.6), (1.8, 1.5), (2.5, 0.3), (3.5, 0.2)), _L((0.2, 6.7), (3.4, 6.7))]),
    'u': (6.2, [_L((0.6, 7), (0.6, 2.5)) + _A(3.05, 2.5, 2.45, 2.5, 180, 360, 16) + _L((5.5, 7))]),
    'v': (5.8, [_L((0, 7), (2.7, 0), (5.4, 7))]),
    'w': (8.0, [_L((0, 7), (1.8, 0), (3.8, 5.5), (5.8, 0), (7.6, 7))]),
    'x': (5.4, [_L((0, 0), (5, 7)), _L((0, 7), (5, 0))]),
    'y': (5.8, [_L((0, 7), (2.7, 1.7), (5.4, 7)), _L((2.7, 1.7), (2.1, -1.2), (1.3, -2.5), (0.3, -2.3))]),
    'z': (5.2, [_L((0.2, 7), (4.8, 7), (0, 0), (4.8, 0))]),
    # digits
    '0': (6.6, [_A(3.1, 5, 2.9, 5, 0, 360, 28)]),
    '1': (6.2, [_L((1.4, 8.2), (3.4, 10), (3.4, 0)), _L((1.2, 0), (5.4, 0))]),
    '2': (6.6, [_A(3.15, 7.0, 2.75, 3.0, 140, -35, 18) + _L((0.6, 0.1), (5.8, 0.1))]),
    '3': (6.6, [_A(3.0, 7.5, 2.6, 2.5, 130, -80, 16), _A(3.1, 2.5, 2.8, 2.5, 80, -150, 16)]),
    '4': (6.6, [_L((4.4, 10), (0.4, 3.2), (6.2, 3.2)), _L((4.4, 10), (4.4, 0))]),
    '5': (6.6, [_L((5.6, 10), (1.1, 10), (0.9, 5.9)) + _A(3.1, 2.95, 2.7, 2.95, 118, -148, 18)]),
    '6': (6.6, [_L((5.7, 8.7), (3.8, 10), (2.0, 8.9), (0.8, 6.2)) + _A(3.2, 3.2, 2.8, 3.2, 125, 485, 24)]),
    '7': (6.4, [_L((0.4, 10), (6.0, 10), (3.0, 0))]),
    '8': (6.6, [_A(3.1, 7.5, 2.4, 2.5, 0, 360, 22), _A(3.1, 2.5, 2.8, 2.5, 0, 360, 22)]),
    '9': (6.6, [_A(3.0, 6.8, 2.8, 3.2, 0, 360, 24), _L((5.8, 6.8), (5.5, 3.6), (3.8, 0.9), (1.8, 0.1))]),
    # punctuation and symbols
    ' ': (3.4, []),
    '.': (3.0, [_L((1.3, 0.6))]),
    ',': (3.0, [_L((1.6, 1.0), (1.2, -1.6))]),
    "'": (2.6, [_L((1.4, 10), (1.1, 7.8))]),
    '\u2018': (2.6, [_L((1.1, 10), (1.4, 7.8))]),
    '\u2019': (2.6, [_L((1.4, 10), (1.1, 7.8))]),
    '"': (4.0, [_L((1.1, 10), (0.8, 7.8)), _L((2.7, 10), (2.4, 7.8))]),
    '\u201c': (4.0, [_L((0.8, 10), (1.1, 7.8)), _L((2.4, 10), (2.7, 7.8))]),
    '\u201d': (4.0, [_L((1.1, 10), (0.8, 7.8)), _L((2.7, 10), (2.4, 7.8))]),
    '-': (4.0, [_L((0.2, 3.6), (3.8, 3.6))]),
    '\u2013': (5.0, [_L((0.2, 3.6), (4.8, 3.6))]),
    '\u2014': (7.4, [_L((0.2, 3.6), (7.2, 3.6))]),
    ':': (3.0, [_L((1.3, 6.4)), _L((1.3, 1.2))]),
    ';': (3.0, [_L((1.3, 6.4)), _L((1.5, 1.6), (1.1, -1.4))]),
    '!': (3.0, [_L((1.3, 10), (1.3, 3.0)), _L((1.3, 0.8))]),
    '?': (5.8, [_A(2.8, 7.2, 2.5, 2.8, 130, -60, 16) + _L((2.8, 3.8), (2.8, 2.6)), _L((2.8, 0.6))]),
    '(': (3.8, [_A(3.8, 5, 2.7, 5.4, 55, 305, 18)]),
    ')': (3.8, [_A(0.0, 5, 2.7, 5.4, -55, 55, 18)]),
    '/': (4.4, [_L((3.8, 10), (0.4, 0))]),
    '|': (2.4, [_L((1.2, 10), (1.2, 0))]),
    '%': (8.4, [_A(2.0, 7.6, 1.7, 2.2, 0, 360, 16), _L((6.6, 10), (1.8, 0)),
                _A(6.2, 2.4, 1.7, 2.2, 0, 360, 16)]),
    '$': (6.6, [_A(3.2, 7.4, 2.7, 2.6, 55, 245, 16) + _A(3.0, 2.6, 2.8, 2.6, 95, -120, 16),
                _L((3.1, 10.9), (3.1, -0.9))]),
    '\u20ac': (6.6, [_A(3.5, 5, 3.0, 5, 50, 310, 22), _L((0.5, 6.3), (3.9, 6.3)),
                     _L((0.5, 3.7), (3.9, 3.7))]),
    '~': (6.0, [_L((0.2, 4.4), (1.6, 6.0), (3.0, 4.4), (4.4, 6.0), (5.6, 4.6))]),
    '+': (5.4, [_L((2.7, 7.6), (2.7, 1.6)), _L((0.4, 4.6), (5.0, 4.6))]),
    '\u2022': (3.4, [_L((1.7, 3.5))]),
    '&': (7.0, [_A(3.3, 7.3, 2.1, 2.7, 55, 300, 16),
                _L((5.2, 5.8), (0.8, 0.3)), _L((1.4, 4.6), (5.9, 0.1))]),
}

ACCENTED = {
    '\u00c1': ('A', 'acute'), '\u00c9': ('E', 'acute'), '\u00cd': ('I', 'acute'),
    '\u00d3': ('O', 'acute'), '\u00da': ('U', 'acute'), '\u00d1': ('N', 'tilde'),
    '\u00dc': ('U', 'umlaut'),
    '\u00e1': ('a', 'acute'), '\u00e9': ('e', 'acute'), '\u00ed': ('i', 'acute'),
    '\u00f3': ('o', 'acute'), '\u00fa': ('u', 'acute'), '\u00f1': ('n', 'tilde'),
    '\u00fc': ('u', 'umlaut'),
}

BOLD = 1.78
SEMI = 1.42
REG = 1.14


def _accent_strokes(kind, cx, upper):
    if kind == 'acute':
        y = 10.9 if upper else 8.2
        return [[(cx - 1.0, y), (cx + 1.0, y + 1.7)]]
    if kind == 'tilde':
        y = 12.1 if upper else 9.2
        return [[(cx - 1.7, y), (cx - 0.6, y + 0.9), (cx + 0.5, y), (cx + 1.6, y + 0.9)]]
    y = 12.3 if upper else 9.3
    return [[(cx - 1.1, y)], [(cx + 1.1, y)]]


def glyph(ch):
    if ch in GLYPHS:
        return GLYPHS[ch]
    if ch in ACCENTED:
        base, kind = ACCENTED[ch]
        adv, strokes = GLYPHS[base]
        upper = base.isupper()
        cx = adv / 2.0
        return adv, strokes + _accent_strokes(kind, cx, upper)
    return GLYPHS['?']


def text_w(s, size, tracking=0.0):
    scale = size / 10.0
    total = 0.0
    for ch in s:
        total += glyph(ch)[0] + tracking
    if s:
        total -= tracking
    return total * scale


def draw_text(cv, x, baseline, s, size, color, weight=REG, tracking=0.0, align='left'):
    scale = size / 10.0
    w = text_w(s, size, tracking)
    if align == 'center':
        x -= w / 2.0
    elif align == 'right':
        x -= w
    sw = weight * scale
    for ch in s:
        adv, strokes = glyph(ch)
        for stroke in strokes:
            pts = [(x + gx * scale, baseline - gy * scale) for (gx, gy) in stroke]
            cv.polyline(pts, sw, color)
        x += (adv + tracking) * scale
    return w


def wrap(s, size, max_w, tracking=0.0):
    lines = []
    cur = ''
    for word in s.split(' '):
        trial = word if not cur else cur + ' ' + word
        if text_w(trial, size, tracking) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- icons

def icon_chip(cv, cx, cy, r):
    s = r * 0.44
    cv.rrect_outline(cx - s, cy - s, cx + s, cy + s, r * 0.14, r * 0.1, WHITE, (0, 0, 0))
    # inner core (drawn over the outline's hollow)
    cv.rrect(cx - s * 0.45, cy - s * 0.45, cx + s * 0.45, cy + s * 0.45, r * 0.06, WHITE)
    for t in (-0.55, 0.0, 0.55):
        cv.line(cx + t * s, cy - s, cx + t * s, cy - s - r * 0.2, r * 0.09, WHITE)
        cv.line(cx + t * s, cy + s, cx + t * s, cy + s + r * 0.2, r * 0.09, WHITE)
        cv.line(cx - s, cy + t * s, cx - s - r * 0.2, cy + t * s, r * 0.09, WHITE)
        cv.line(cx + s, cy + t * s, cx + s + r * 0.2, cy + t * s, r * 0.09, WHITE)


def icon_chip_bg(cv, cx, cy, r, bg):
    s = r * 0.44
    cv.rrect(cx - s, cy - s, cx + s, cy + s, r * 0.14, WHITE)
    cv.rrect(cx - s + r * 0.1, cy - s + r * 0.1, cx + s - r * 0.1, cy + s - r * 0.1,
             r * 0.08, bg)
    cv.rrect(cx - s * 0.45, cy - s * 0.45, cx + s * 0.45, cy + s * 0.45, r * 0.06, WHITE)
    for t in (-0.55, 0.0, 0.55):
        cv.line(cx + t * s, cy - s, cx + t * s, cy - s - r * 0.2, r * 0.09, WHITE)
        cv.line(cx + t * s, cy + s, cx + t * s, cy + s + r * 0.2, r * 0.09, WHITE)
        cv.line(cx - s, cy + t * s, cx - s - r * 0.2, cy + t * s, r * 0.09, WHITE)
        cv.line(cx + s, cy + t * s, cx + s + r * 0.2, cy + t * s, r * 0.09, WHITE)


def icon_dove(cv, cx, cy, r, bg):
    # tail
    cv.poly([(cx - 0.42 * r, cy + 0.02 * r), (cx - 0.88 * r, cy - 0.22 * r),
             (cx - 0.8 * r, cy + 0.08 * r), (cx - 0.9 * r, cy + 0.32 * r),
             (cx - 0.4 * r, cy + 0.3 * r)], WHITE)
    # body + head
    cv.ellipse(cx - 0.02 * r, cy + 0.14 * r, 0.56 * r, 0.3 * r, WHITE)
    cv.circle(cx + 0.44 * r, cy - 0.26 * r, 0.2 * r, WHITE)
    cv.poly([(cx + 0.6 * r, cy - 0.32 * r), (cx + 0.84 * r, cy - 0.2 * r),
             (cx + 0.58 * r, cy - 0.14 * r)], WHITE)
    # raised wing
    cv.poly([(cx - 0.3 * r, cy + 0.1 * r), (cx - 0.55 * r, cy - 0.62 * r),
             (cx - 0.05 * r, cy - 0.5 * r), (cx + 0.28 * r, cy + 0.02 * r)], WHITE)
    # wing separation + eye in bg colour
    cv.polyline([(cx - 0.28 * r, cy + 0.12 * r), (cx - 0.02 * r, cy - 0.3 * r),
                 (cx + 0.26 * r, cy + 0.04 * r)], r * 0.07, bg)
    cv.circle(cx + 0.48 * r, cy - 0.3 * r, r * 0.045, bg)
    # olive sprig at the beak
    cv.line(cx + 0.8 * r, cy - 0.18 * r, cx + 0.62 * r, cy + 0.22 * r, r * 0.06, WHITE)
    cv.ellipse(cx + 0.82 * r, cy + 0.02 * r, 0.1 * r, 0.05 * r, WHITE)
    cv.ellipse(cx + 0.66 * r, cy + 0.24 * r, 0.1 * r, 0.05 * r, WHITE)


def icon_shield(cv, cx, cy, r, bg):
    cv.poly([(cx, cy - 0.64 * r), (cx + 0.52 * r, cy - 0.46 * r),
             (cx + 0.52 * r, cy + 0.06 * r), (cx + 0.3 * r, cy + 0.46 * r),
             (cx, cy + 0.66 * r), (cx - 0.3 * r, cy + 0.46 * r),
             (cx - 0.52 * r, cy + 0.06 * r), (cx - 0.52 * r, cy - 0.46 * r)], WHITE)
    cv.poly(star_pts(cx, cy - 0.02 * r, 0.26 * r, 0.11 * r), bg)


def icon_sun_thermo(cv, cx, cy, r, bg):
    sx, sy = cx - 0.28 * r, cy - 0.12 * r
    for k in range(8):
        a = math.radians(k * 45 + 12)
        cv.line(sx + 0.36 * r * math.cos(a), sy + 0.36 * r * math.sin(a),
                sx + 0.55 * r * math.cos(a), sy + 0.55 * r * math.sin(a), r * 0.09, WHITE)
    cv.circle(sx, sy, 0.3 * r, WHITE)
    tx = cx + 0.42 * r
    cv.rrect(tx - 0.11 * r, cy - 0.58 * r, tx + 0.11 * r, cy + 0.34 * r, 0.11 * r, WHITE)
    cv.circle(tx, cy + 0.42 * r, 0.17 * r, WHITE)
    cv.rrect(tx - 0.05 * r, cy - 0.3 * r, tx + 0.05 * r, cy + 0.34 * r, 0.05 * r, RED)
    cv.circle(tx, cy + 0.42 * r, 0.09 * r, RED)


def icon_barrel(cv, cx, cy, r, bg):
    bx = cx - 0.18 * r
    cv.rrect(bx - 0.4 * r, cy - 0.56 * r, bx + 0.4 * r, cy + 0.56 * r, 0.12 * r, WHITE)
    cv.rect(bx - 0.4 * r, cy - 0.24 * r, bx + 0.4 * r, cy - 0.13 * r, bg)
    cv.rect(bx - 0.4 * r, cy + 0.14 * r, bx + 0.4 * r, cy + 0.25 * r, bg)
    cv.ellipse(bx, cy - 0.56 * r, 0.4 * r, 0.09 * r, WHITE)
    ax, ay = cx + 0.42 * r, cy - 0.44 * r
    bx2, by2 = cx + 0.68 * r, cy + 0.3 * r
    cv.line(ax, ay, bx2, by2, r * 0.13, (255, 107, 94))
    cv.poly([(bx2 + 0.05 * r, by2 + 0.16 * r), (bx2 - 0.22 * r, by2 + 0.08 * r),
             (bx2 + 0.1 * r, by2 - 0.16 * r)], (255, 107, 94))


def icon_planet(cv, cx, cy, r, bg):
    cv.arc_stroke(cx, cy, 0.66 * r, 0.24 * r, 0, 360, r * 0.09, WHITE, 40)
    cv.circle(cx, cy, 0.36 * r, WHITE)
    cv.arc_stroke(cx, cy, 0.66 * r, 0.24 * r, 8, 172, r * 0.09, WHITE, 24)
    cv.circle(cx - 0.12 * r, cy - 0.08 * r, 0.07 * r, bg)
    cv.poly(sparkle_pts(cx - 0.62 * r, cy - 0.55 * r, 0.14 * r), WHITE)
    cv.poly(sparkle_pts(cx + 0.66 * r, cy - 0.42 * r, 0.1 * r), WHITE)
    cv.poly(sparkle_pts(cx + 0.55 * r, cy + 0.55 * r, 0.08 * r), WHITE)


def icon_chart(cv, cx, cy, r):
    cv.line(cx - 0.62 * r, cy - 0.55 * r, cx - 0.62 * r, cy + 0.55 * r, r * 0.09, STRIP_TXT)
    cv.line(cx - 0.62 * r, cy + 0.55 * r, cx + 0.66 * r, cy + 0.55 * r, r * 0.09, STRIP_TXT)
    pts = [(cx - 0.45 * r, cy - 0.38 * r), (cx - 0.18 * r, cy - 0.1 * r),
           (cx + 0.05 * r, cy - 0.3 * r), (cx + 0.3 * r, cy + 0.12 * r),
           (cx + 0.52 * r, cy + 0.38 * r)]
    cv.polyline(pts, r * 0.11, (255, 107, 94))
    cv.poly([(cx + 0.62 * r, cy + 0.5 * r), (cx + 0.34 * r, cy + 0.42 * r),
             (cx + 0.5 * r, cy + 0.16 * r)], (255, 107, 94))


def icon_scales(cv, cx, cy, r):
    cv.line(cx, cy - 0.5 * r, cx, cy + 0.42 * r, r * 0.1, STRIP_GOLD)
    cv.line(cx - 0.55 * r, cy - 0.38 * r, cx + 0.55 * r, cy - 0.38 * r, r * 0.09, STRIP_GOLD)
    cv.circle(cx, cy - 0.5 * r, r * 0.09, STRIP_GOLD)
    for sgn in (-1, 1):
        px = cx + sgn * 0.55 * r
        cv.line(px, cy - 0.38 * r, px - 0.2 * r, cy + 0.05 * r, r * 0.06, STRIP_GOLD)
        cv.line(px, cy - 0.38 * r, px + 0.2 * r, cy + 0.05 * r, r * 0.06, STRIP_GOLD)
        cv.arc_stroke(px, cy + 0.02 * r, 0.22 * r, 0.14 * r, 8, 172, r * 0.08, STRIP_GOLD, 16)
    cv.line(cx - 0.3 * r, cy + 0.5 * r, cx + 0.3 * r, cy + 0.5 * r, r * 0.1, STRIP_GOLD)


def icon_golf(cv, cx, cy, r):
    cv.line(cx - 0.05 * r, cy - 0.55 * r, cx - 0.05 * r, cy + 0.42 * r, r * 0.09, STRIP_TXT)
    cv.poly([(cx - 0.05 * r, cy - 0.55 * r), (cx + 0.5 * r, cy - 0.4 * r),
             (cx - 0.05 * r, cy - 0.24 * r)], RED)
    cv.ellipse(cx - 0.05 * r, cy + 0.46 * r, 0.42 * r, 0.1 * r, STRIP_TXT)
    cv.circle(cx + 0.38 * r, cy + 0.34 * r, r * 0.11, WHITE)


def icon_globe(cv, cx, cy, r, color):
    cv.ring(cx, cy, r, r, 3.2, color)
    cv.arc_stroke(cx, cy, r * 0.46, r, 0, 360, 2.6, color, 36)
    cv.line(cx - r, cy, cx + r, cy, 2.6, color)
    for f in (-0.48, 0.48):
        hw = r * math.sqrt(1 - f * f)
        cv.line(cx - hw, cy + f * r, cx + hw, cy + f * r, 2.4, color)


# ---------------------------------------------------------------- lead art

def lead_art(cv, x0, y0, x1, y1):
    # dawn sky
    top = (242, 166, 90)
    bot = (251, 227, 176)
    rows = int(y1 - y0)
    for i in range(rows):
        cv.rect(x0, y0 + i, x1, y0 + i + 1, lerp(top, bot, i / max(1, rows - 1)))
    # sun + halo
    sx, sy = x1 - 104, y0 + 44
    cv.circle(sx, sy, 44, (253, 214, 130))
    cv.circle(sx, sy, 31, (255, 243, 196))
    # far ridge
    cv.poly([(x0, y0 + 96), (x0 + 90, y0 + 66), (x0 + 180, y0 + 90),
             (x0 + 270, y0 + 62), (x0 + 360, y0 + 88), (x1, y0 + 74),
             (x1, y1), (x0, y1)], (201, 123, 90))
    # skyline
    sky = (34, 48, 74)
    base = y1 - 58
    heights = [32, 46, 27, 55, 38, 62, 31, 49, 41, 58, 28, 45, 35, 52, 30, 42]
    bw = (x1 - x0) / len(heights)
    for i, hgt in enumerate(heights):
        bx = x0 + i * bw
        cv.rect(bx + 1, base - hgt, bx + bw - 1, base, sky)
        for wy in range(int(base - hgt) + 6, int(base) - 5, 11):
            for wx in range(int(bx) + 5, int(bx + bw) - 4, 9):
                if (wx * 7 + wy * 13 + i * 29) % 5 == 0:
                    cv.rect(wx, wy, wx + 3, wy + 4, (255, 217, 122))
    # crowd band: dark ground, lighter heads so the crowd reads
    band = (24, 32, 48)
    cv.rect(x0, base, x1, y1 - 18, band)
    head = (92, 108, 140)
    head2 = (56, 68, 92)
    n = 26
    for i in range(n):
        hx = x0 + 12 + i * ((x1 - x0 - 24) / (n - 1))
        hy = base + 15 + (6 if i % 2 else 0)
        cv.ellipse(hx, hy + 14, 10.5, 7.5, head2)
        cv.circle(hx, hy, 7.5, head)
        if i % 4 == 1:
            cv.line(hx + 6, hy + 7, hx + 15, hy - 11, 3.4, head)
        if i % 5 == 3:
            cv.line(hx - 6, hy + 7, hx - 14, hy - 10, 3.4, head)
    # mini flags on poles
    for fx in (x0 + 96, x0 + 228, x0 + 348):
        cv.line(fx, base + 6, fx, base - 28, 2.6, (18, 24, 38))
        cv.rect(fx, base - 28, fx + 26, base - 22, (252, 209, 22))
        cv.rect(fx, base - 22, fx + 26, base - 16, (0, 56, 168))
        cv.rect(fx, base - 16, fx + 26, base - 10, (206, 17, 38))
    # flag stripe along the bottom edge, stars on the blue band
    fy = y1 - 18
    cv.rect(x0, fy, x1, fy + 6, (252, 209, 22))
    cv.rect(x0, fy + 6, x1, fy + 12, (0, 56, 168))
    cv.rect(x0, fy + 12, x1, y1, (206, 17, 38))
    cxm = (x0 + x1) / 2
    for k in range(8):
        a = math.radians(200 + k * 20)
        cv.poly(star_pts(cxm + 52 * math.cos(a), fy + 9 + 2.6 * math.sin(a), 2.4, 1.0), WHITE)
    cv.rect(x0, y0, x1, y0 + 3, INK)
    cv.rect(x0, y1 - 3, x1, y1, INK)
    cv.rect(x0, y0, x0 + 3, y1, INK)
    cv.rect(x1 - 3, y0, x1, y1, INK)


# ---------------------------------------------------------------- page

def kicker(cv, x, y, s, color, size=19):
    cv.rect(x, y - size * 0.82, x + 9, y - size * 0.82 + size * 0.95, color)
    draw_text(cv, x + 18, y, s, size, color, BOLD, tracking=1.1)


def card(cv, x, y, w, h, accent, kick, headline, sub, icon):
    cv.rrect(x, y, x + w, y + h, 10, INK)
    cv.rrect(x + 3, y + 3, x + w - 3, y + h - 3, 8, WHITE)
    # coloured tab with the kicker
    cv.rrect(x + 3, y + 3, x + w - 3, y + 29, 8, accent)
    cv.rect(x + 3, y + 18, x + w - 3, y + 29, accent)
    draw_text(cv, x + 16, y + 22, kick, 16.5, WHITE, BOLD, tracking=1.2)
    # icon disc
    icx, icy, ir = x + 52, y + 29 + (h - 29) / 2, 31
    cv.circle(icx, icy, ir, accent)
    icon(cv, icx, icy, ir, accent)
    tx = x + 100
    tw = w - 100 - 16
    hy = y + 56
    nlines = 0
    for ln in wrap(headline, 24, tw, 0.2):
        draw_text(cv, tx, hy, ln, 24, INK, BOLD, tracking=0.2)
        hy += 27
        nlines += 1
    sy = y + 56 + 27 * (nlines - 1) + 23
    for ln in wrap(sub, 17.5, tw):
        draw_text(cv, tx, sy, ln, 17.5, (52, 52, 62), SEMI)
        sy += 20.5


def build():
    cv = Canvas(W, H, PAPER)
    M = 34
    CW = W - 2 * M

    # ---- masthead
    draw_text(cv, M, 34, 'THE DAY IN ONE PAGE', 15, GREY, SEMI, tracking=1.6)
    draw_text(cv, W - M, 34, 'WORLD NEWS', 15, GREY, SEMI, tracking=1.6, align='right')
    cv.rect(M, 44, W - M, 46, INK)
    icon_globe(cv, 66, 88, 29, NAVY)
    draw_text(cv, W / 2, 118, 'THE WORLD TODAY', 68, NAVY, BOLD, tracking=0.8, align='center')
    # calendar block
    cx0, cy0 = W - M - 62, 50
    cv.rrect(cx0, cy0, cx0 + 62, cy0 + 72, 6, INK)
    cv.rrect(cx0 + 2.5, cy0 + 2.5, cx0 + 59.5, cy0 + 69.5, 5, WHITE)
    cv.rrect(cx0 + 2.5, cy0 + 2.5, cx0 + 59.5, cy0 + 18, 5, RED)
    cv.rect(cx0 + 2.5, cy0 + 12, cx0 + 59.5, cy0 + 18, RED)
    draw_text(cv, cx0 + 31, cy0 + 50, '4', 32, INK, BOLD, align='center')
    draw_text(cv, cx0 + 31, cy0 + 64, 'DEC 2026', 10, GREY, SEMI, tracking=0.6, align='center')
    # date band
    cv.rect(M, 130, W - M, 133, RED)
    cv.rect(M, 136, W - M, 188, INK)
    draw_text(cv, W / 2, 176, 'FRIDAY 4 DECEMBER 2026', 39, WHITE, BOLD, tracking=2.2, align='center')
    cv.rect(M, 191, W - M, 194, RED)

    # ---- lead story: Venezuela
    kicker(cv, M, 216, 'VENEZUELA \u2014 SOUTH AMERICA', RED, 19)
    draw_text(cv, M, 300, 'GONZ\u00c1LEZ COMES HOME', 60, INK, BOLD, tracking=0.4)
    sub = ('Exiled opposition leader Edmundo Gonz\u00e1lez returns to Venezuela '
           'after Maduro\u2019s removal.')
    sy = 332
    for ln in wrap(sub, 21, 496):
        draw_text(cv, M, sy, ln, 21, (52, 52, 62), SEMI)
        sy += 26.5
    draw_text(cv, M, sy + 24, '\u201cELECTIONS NOW\u201d', 32, RED, BOLD, tracking=0.5)
    sy += 56
    for ln in wrap('Crowds chant as Mar\u00eda Corina Machado greets him.', 21, 496):
        draw_text(cv, M, sy, ln, 21, (52, 52, 62), SEMI)
        sy += 26.5
    lead_art(cv, 560, 306, W - M, 452)
    draw_text(cv, 560, 472, 'VENEZUELA \u2014 crowds chant \u2018elections now\u2019',
              15.5, GREY, SEMI, tracking=0.4)

    cv.rect(M, 484, W - M, 487, INK)

    # ---- story grid, 2 x 3
    gy = 494
    gw = (CW - 18) / 2
    gh = 128
    gap = 10
    cards = [
        (GREEN, 'TECH \u2014 UNITED STATES', 'CHIP CHIEF GRILLED',
         'Nvidia\u2019s Jensen Huang faces the US Senate over AI chips '
         'smuggled to China. He acknowledged improper smuggling.',
         lambda c, a, b, r, bg: icon_chip_bg(c, a, b, r, bg)),
        (TEAL, 'GAZA \u2014 MIDDLE EAST', 'TROOPS IN 60 DAYS',
         '~500 international stabilization troops to deploy to Gaza '
         'within about 60 days.',
         icon_dove),
        (BLUE, 'UKRAINE WAR \u2014 EUROPE', 'BERLIN SUMMONS MOSCOW',
         'Drone strike hit Germany\u2019s Kyiv embassy; Berlin pledges '
         'more IRIS-T air defence.',
         icon_shield),
        (ORANGE, 'CLIMATE \u2014 EUROPE', '\u20ac112BN WEATHER BILL',
         'EU extreme summer weather damage \u2014 double last year\u2019s. '
         'WMO: supersized El Ni\u00f1o to persist into 2027.',
         icon_sun_thermo),
        (SLATE, 'OIL \u2014 MARKETS', 'OIL SLIDES ~$2',
         'Brent $92.94 (-2.5%), WTI $84.36 (-3%) as oversupply weighs '
         'on prices.',
         icon_barrel),
        (PURPLE, 'SCIENCE \u2014 SPACE', 'NEW WORLDS FOUND',
         'Gaia unveils thousands of exoplanet candidates and 23 dormant '
         'black holes.',
         icon_planet),
    ]
    for i, (accent, kick, head, sub, icon) in enumerate(cards):
        cx = M + (i % 2) * (gw + 18)
        cy = gy + (i // 2) * (gh + gap)
        card(cv, cx, cy, gw, gh, accent, kick, head, sub, icon)

    # ---- also-today strip
    sy0 = gy + 3 * gh + 2 * gap + 12
    sh = 66
    cv.rrect(M, sy0, W - M, sy0 + sh, 10, STRIP_BG)
    cv.rrect(M, sy0, M + 118, sy0 + sh, 10, RED)
    cv.rect(M + 100, sy0, M + 118, sy0 + sh, RED)
    draw_text(cv, M + 59, sy0 + 28, 'ALSO', 21, WHITE, BOLD, tracking=1.0, align='center')
    draw_text(cv, M + 59, sy0 + 52, 'TODAY', 21, WHITE, BOLD, tracking=1.0, align='center')
    items = [
        ('CRYPTO', 'Bitcoin\u2019s sharpest daily sell-off in 4 years; year low', icon_chart),
        ('HONG KONG', 'Abby Choi murder: ex-husband, in-laws guilty', icon_scales),
        ('SPORT', 'Tiger Woods returns at the Hero World Challenge', icon_golf),
    ]
    iw = (CW - 118 - 24) / 3
    for i, (label, txt, icon) in enumerate(items):
        ix = M + 118 + 16 + i * iw
        icon(cv, ix + 19, sy0 + sh / 2, 19)
        tx = ix + 44
        draw_text(cv, tx, sy0 + 22, label, 15, STRIP_GOLD, BOLD, tracking=1.2)
        ty = sy0 + 41
        for ln in wrap(txt, 16, iw - 50):
            draw_text(cv, tx, ty, ln, 16, STRIP_TXT, SEMI)
            ty += 18.5

    # ---- footer
    fy = sy0 + sh + 10
    cv.rect(M, fy, W - M, fy + 2, INK)
    draw_text(cv, W / 2, fy + 22, 'FRIDAY 4 DECEMBER 2026 \u2022 THE DAY IN ONE PAGE',
              15, GREY, SEMI, tracking=1.4, align='center')
    return cv


def main():
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    os.makedirs(out_dir, exist_ok=True)
    cv = build()
    rgb = downsample(cv)
    write_png(os.path.join(out_dir, 'entry.png'), rgb)


if __name__ == '__main__':
    main()
