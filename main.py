#!/usr/bin/env python3
"""Deny Everything: a golden retriever sits proudly in an exploded sofa cushion.

Pure-stdlib hand-drawn raster cartoon, deterministic (fixed seed).
Writes /output/entry.png (override the directory with ENTRY_OUTPUT_DIR).
"""
import math
import os
import struct
import zlib

W = H = 1024
px = bytearray(W * H * 3)
INK = (74, 48, 38)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v + 0.5)


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def blend(x, y, color, a):
    if a <= 0 or x < 0 or y < 0 or x >= W or y >= H:
        return
    if a > 1:
        a = 1.0
    i = (y * W + x) * 3
    ia = 1.0 - a
    px[i] = clamp(px[i] * ia + color[0] * a)
    px[i + 1] = clamp(px[i + 1] * ia + color[1] * a)
    px[i + 2] = clamp(px[i + 2] * ia + color[2] * a)


class Rng:
    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFF

    def f(self):
        self.s = (self.s * 1664525 + 1013904223) & 0xFFFFFFFF
        return self.s / 4294967296.0

    def r(self, lo, hi):
        return lo + self.f() * (hi - lo)


def fill_sdf(bbox, sdf, top, bottom=None, alpha=1.0, soft=2.2):
    if bottom is None:
        bottom = top
    x0 = max(0, int(math.floor(bbox[0])))
    y0 = max(0, int(math.floor(bbox[1])))
    x1 = min(W - 1, int(math.ceil(bbox[2])))
    y1 = min(H - 1, int(math.ceil(bbox[3])))
    span = max(1.0, float(y1 - y0))
    for y in range(y0, y1 + 1):
        c = mix(top, bottom, (y - y0) / span)
        for x in range(x0, x1 + 1):
            d = sdf(x, y)
            if d < soft:
                a = alpha if d <= -soft else alpha * (0.5 - d / (2.0 * soft))
                blend(x, y, c, a)


def ellipse(cx, cy, rx, ry, top, bottom=None, alpha=1.0, rot=0.0, soft=2.2):
    ca, sa = math.cos(rot), math.sin(rot)
    ex = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2)
    ey = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
    rmin = min(rx, ry)

    def sdf(x, y):
        dx, dy = x - cx, y - cy
        u = (dx * ca + dy * sa) / rx
        v = (-dx * sa + dy * ca) / ry
        return (math.sqrt(u * u + v * v) - 1.0) * rmin

    fill_sdf((cx - ex - soft, cy - ey - soft, cx + ex + soft, cy + ey + soft),
             sdf, top, bottom, alpha, soft)


def rrect(x, y, w, h, r, top, bottom=None, alpha=1.0, soft=2.2):
    cx, cy = x + w / 2, y + h / 2
    hx, hy = w / 2 - r, h / 2 - r

    def sdf(px_, py_):
        qx = abs(px_ - cx) - hx
        qy = abs(py_ - cy) - hy
        ax, ay = max(qx, 0.0), max(qy, 0.0)
        return math.sqrt(ax * ax + ay * ay) + min(max(qx, qy), 0.0) - r

    fill_sdf((x - soft, y - soft, x + w + soft, y + h + soft), sdf, top, bottom, alpha, soft)


def capsule(x1, y1, x2, y2, width, top, bottom=None, alpha=1.0, soft=2.2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    r = width / 2

    def sdf(px_, py_):
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px_ - x1) * dx + (py_ - y1) * dy) / l2))
        ex, ey = x1 + t * dx - px_, y1 + t * dy - py_
        return math.sqrt(ex * ex + ey * ey) - r

    fill_sdf((min(x1, x2) - r - soft, min(y1, y2) - r - soft,
              max(x1, x2) + r + soft, max(y1, y2) + r + soft),
             sdf, top, bottom, alpha, soft)


def poly(points, top, bottom=None, alpha=1.0, soft=2.2):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    n = len(points)

    def sdf(x, y):
        inside = False
        dmin = 1e18
        j = n - 1
        for i in range(n):
            xi, yi = points[i]
            xj, yj = points[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            dx, dy = xj - xi, yj - yi
            l2 = dx * dx + dy * dy
            t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((x - xi) * dx + (y - yi) * dy) / l2))
            ex, ey = xi + t * dx - x, yi + t * dy - y
            dmin = min(dmin, math.sqrt(ex * ex + ey * ey))
            j = i
        return -dmin if inside else dmin

    fill_sdf((min(xs) - soft, min(ys) - soft, max(xs) + soft, max(ys) + soft),
             sdf, top, bottom, alpha, soft)


def outlined_ellipse(cx, cy, rx, ry, top, bottom=None, ow=5.0, rot=0.0, alpha=1.0):
    ellipse(cx, cy, rx + ow, ry + ow, INK, INK, alpha, rot)
    ellipse(cx, cy, rx, ry, top, bottom, alpha, rot)


def outlined_rrect(x, y, w, h, r, top, bottom=None, ow=5.0):
    rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, INK, INK)
    rrect(x, y, w, h, r, top, bottom)


def curve(points, width, color, alpha=1.0):
    for i in range(len(points) - 1):
        capsule(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1],
                width, color, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=1.0, steps=26):
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps)) for i in range(steps + 1)]
    curve(pts, width, color, alpha)


def puff(cx, cy, r, rng, alpha=1.0):
    """One blob of cushion stuffing: shaded underside, white lobes, ink flecks."""
    ellipse(cx + r * 0.08, cy + r * 0.30, r * 1.02, r * 0.78, (196, 205, 214), (178, 190, 202), alpha)
    lobes = 5
    for i in range(lobes):
        ang = i / lobes * math.tau + rng.r(-0.3, 0.3)
        lx = cx + math.cos(ang) * r * 0.52
        ly = cy + math.sin(ang) * r * 0.36
        lr = r * rng.r(0.42, 0.60)
        ellipse(lx, ly, lr, lr * 0.82, (255, 253, 247), (238, 240, 238), alpha)
    ellipse(cx, cy - r * 0.12, r * 0.62, r * 0.48, (255, 255, 252), (246, 247, 243), alpha)
    ellipse(cx - r * 0.18, cy + r * 0.30, r * 0.34, r * 0.16, (214, 221, 228), None, 0.55 * alpha)


def fluff_drift(cx, cy, spread, count, rng, rlo=16, rhi=42):
    for _ in range(count):
        puff(cx + rng.r(-spread, spread), cy + rng.r(-spread * 0.22, spread * 0.22),
             rng.r(rlo, rhi), rng)


def background(rng):
    # wall
    for y in range(0, 716):
        c = mix((246, 231, 205), (233, 211, 176), y / 716)
        row = bytes((clamp(c[0]), clamp(c[1]), clamp(c[2]))) * W
        px[y * W * 3:(y + 1) * W * 3] = row
    # faint wallpaper dots
    for gy in range(46, 700, 64):
        for gx in range(40 + (gy // 64 % 2) * 32, W, 64):
            ellipse(gx, gy, 4, 4, (226, 201, 162), None, 0.5)
    # skirting board
    rrect(-10, 690, W + 20, 30, 4, (250, 242, 226), (232, 216, 190))
    capsule(0, 690, W, 690, 4, (196, 168, 132))
    # floor planks
    for y in range(716, H):
        c = mix((176, 124, 82), (140, 94, 58), (y - 716) / (H - 716))
        row = bytes((clamp(c[0]), clamp(c[1]), clamp(c[2]))) * W
        px[y * W * 3:(y + 1) * W * 3] = row
    for i, y in enumerate(range(752, H, 46)):
        capsule(0, y, W, y, 3, (116, 76, 46), None, 0.65)
        for x in range((i * 173) % 340, W, 340):
            capsule(x, y, x - 14, y + 46, 3, (116, 76, 46), None, 0.5)
    # crooked picture frame, left
    cx, cy, ang = 168, 196, -0.14
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(x, y):
        return (cx + x * ca - y * sa, cy + x * sa + y * ca)

    poly([rot(-96, -72), rot(96, -72), rot(96, 72), rot(-96, 72)], INK)
    poly([rot(-84, -60), rot(84, -60), rot(84, 60), rot(-84, 60)], (168, 205, 216), (214, 232, 228))
    # tiny landscape in the frame: sun, hills, house
    sx, sy = rot(42, -30)
    ellipse(sx, sy, 17, 17, (250, 196, 84))
    poly([rot(-84, 60), rot(-30, 6), rot(18, 60)], (110, 168, 116))
    poly([rot(-6, 60), rot(48, 14), rot(84, 60)], (84, 146, 96))
    hx, hy = rot(-44, 22)
    poly([(hx - 20, hy + 26), (hx - 20, hy - 6), (hx + 20, hy - 6), (hx + 20, hy + 26)], (250, 240, 220))
    poly([(hx - 26, hy - 4), (hx, hy - 28), (hx + 26, hy - 4)], (196, 92, 74))
    # floor lamp, right, shade knocked askew
    capsule(944, 716, 944, 372, 10, (96, 74, 58))
    ellipse(944, 722, 48, 13, (96, 74, 58), (70, 52, 40))
    shade = [(896, 238), (972, 222), (1004, 356), (880, 372)]
    poly([(x + 4, y + 5) for x, y in shade], INK)
    poly(shade, (250, 214, 140), (238, 184, 104))
    ellipse(950, 360, 44, 12, (255, 238, 188), None, 0.9, rot=0.32)
    # rug
    ellipse(512, 902, 448, 104, (150, 66, 56), (128, 54, 48))
    ellipse(512, 898, 416, 90, (178, 84, 66), (156, 70, 56))
    ellipse(512, 896, 330, 66, (196, 104, 78), (176, 90, 68), 0.85)
    for i in range(26):
        a = i / 26 * math.tau
        x = 512 + math.cos(a) * 372
        y = 897 + math.sin(a) * 78
        ellipse(x, y, 7, 4, (240, 206, 160), None, 0.8)


def sofa_back():
    teal_t, teal_b = (62, 138, 130), (42, 106, 102)
    # shadow on floor
    ellipse(512, 806, 452, 52, (90, 58, 40), None, 0.35)
    # back frame
    outlined_rrect(128, 322, 768, 330, 64, teal_t, teal_b, 6)
    # three back cushions
    for i, x in enumerate((164, 384, 604)):
        top = (78, 156, 146) if i != 1 else (84, 162, 150)
        outlined_rrect(x, 352, 204, 252, 44, top, (54, 122, 116), 5)
        # button tufts
        for bx in (x + 56, x + 102, x + 148):
            for by in (428, 508):
                ellipse(bx, by, 7, 7, (38, 92, 88), None, 0.8)
                ellipse(bx - 2, by - 2, 2.5, 2.5, (120, 190, 178), None, 0.8)
    # arms
    outlined_rrect(76, 478, 132, 318, 52, (70, 148, 138), (46, 112, 108), 6)
    outlined_rrect(816, 478, 132, 318, 52, (70, 148, 138), (46, 112, 108), 6)
    ellipse(142, 512, 54, 30, (96, 174, 162), (70, 148, 138))
    ellipse(882, 512, 54, 30, (96, 174, 162), (70, 148, 138))
    # seat base
    outlined_rrect(168, 626, 688, 158, 40, (56, 128, 122), (40, 100, 98), 6)
    # intact seat cushions left and right
    outlined_rrect(186, 592, 196, 92, 34, (86, 166, 154), (60, 132, 126), 5)
    outlined_rrect(642, 592, 196, 92, 34, (86, 166, 154), (60, 132, 126), 5)
    capsule(206, 612, 362, 612, 5, (130, 200, 188), None, 0.7)
    capsule(662, 612, 818, 612, 5, (130, 200, 188), None, 0.7)
    # wooden feet
    for x in (196, 800):
        poly([(x, 778), (x + 30, 778), (x + 24, 824), (x + 6, 824)], (110, 74, 46))
    # the exploded centre cushion: dark torn cavity
    ellipse(512, 646, 148, 58, (30, 62, 62), (22, 48, 50))
    ellipse(512, 640, 128, 46, (18, 40, 42), None, 0.9)


def torn_flaps(rng):
    """Jagged fabric flaps around the burst seam, stuffing spilling out."""
    flap = (70, 148, 138)
    flap_d = (46, 112, 108)
    flaps = [
        [(372, 606), (438, 548), (446, 622), (392, 652)],
        [(652, 606), (588, 544), (580, 620), (634, 654)],
        [(404, 690), (470, 726), (418, 746), (378, 714)],
        [(622, 690), (556, 728), (610, 748), (650, 712)],
    ]
    for f in flaps:
        poly([(x + 3, y + 4) for x, y in f], INK)
        poly(f, flap, flap_d)
    # dashed stitching along the torn seam
    for i in range(15):
        a = i / 15 * math.tau
        x = 512 + math.cos(a) * 142
        y = 644 + math.sin(a) * 54
        capsule(x - 6, y, x + 6, y + math.sin(a) * 4, 4, (240, 230, 200), None, 0.9)


def dog(rng):
    gold_t, gold_b = (240, 178, 92), (222, 148, 66)
    gold_d = (196, 122, 50)
    cream = (252, 232, 196)
    # tail curled on the seat to his left, tip cream, dusted with fluff
    curve([(648, 690), (716, 700), (752, 664), (736, 624)], 52, gold_d)
    curve([(648, 684), (712, 692), (744, 660)], 40, gold_t)
    ellipse(738, 632, 30, 24, cream, (240, 214, 170), rot=0.6)
    # haunches
    outlined_ellipse(398, 668, 88, 92, gold_t, gold_b, 5, rot=0.35)
    outlined_ellipse(626, 668, 88, 92, gold_t, gold_b, 5, rot=-0.35)
    # body, chest out
    outlined_ellipse(512, 584, 152, 178, gold_t, gold_b, 6)
    ellipse(512, 612, 102, 138, cream, (246, 216, 170))
    # chest fur zigzags
    for i, y in enumerate(range(540, 700, 34)):
        w = 58 - i * 6
        poly([(512 - w, y), (512, y + 30), (512 + w, y), (512, y + 12)], (255, 242, 214), None, 0.75)
    # front legs planted together, very proper
    for lx in (462, 562):
        capsule(lx, 612, lx, 748, 74, INK)
        capsule(lx, 612, lx, 748, 62, gold_t, gold_b)
        capsule(lx - 14, 640, lx - 14, 730, 10, (248, 196, 116), None, 0.8)
    # paws side by side on the fluff
    for lx in (462, 562):
        outlined_ellipse(lx, 762, 46, 28, (246, 192, 112), (230, 162, 84), 5)
        for tx in (-18, 0, 18):
            capsule(lx + tx, 748, lx + tx, 766, 4, (170, 110, 56), None, 0.8)
    # collar + tag (visible below the chin, above the chest)
    arc(512, 452, 108, 74, math.radians(18), math.radians(162), 26, (178, 54, 52))
    arc(512, 452, 108, 74, math.radians(18), math.radians(162), 26, INK, alpha=0.0)
    ellipse(512, 534, 20, 20, (250, 204, 92), (232, 176, 64))
    ellipse(512, 534, 20, 20, INK, None, 0.0)
    ellipse(505, 527, 6, 6, (255, 240, 190))
    # ears: long, darker, utterly relaxed
    outlined_ellipse(378, 392, 58, 118, (214, 138, 62), (188, 112, 46), 5, rot=0.28)
    outlined_ellipse(646, 392, 58, 118, (214, 138, 62), (188, 112, 46), 5, rot=-0.28)
    ellipse(384, 404, 34, 84, (198, 122, 52), (176, 102, 42), 0.85, rot=0.28)
    ellipse(640, 404, 34, 84, (198, 122, 52), (176, 102, 42), 0.85, rot=-0.28)
    # head, chin high
    outlined_ellipse(512, 368, 156, 142, (244, 188, 104), (230, 160, 78), 6)
    # forehead tuft
    for dx, dy, r in ((-34, -132, 30), (0, -146, 36), (36, -130, 28)):
        ellipse(512 + dx, 368 + dy, r, r * 0.72, (248, 200, 122), (236, 172, 90))
    # cheek ruff
    for sx in (-1, 1):
        for i in range(3):
            ellipse(512 + sx * (132 - i * 6), 446 + i * 32, 30, 22,
                    (246, 192, 112), (236, 170, 90), 0.9, rot=sx * 0.5)
    # muzzle
    outlined_ellipse(512, 446, 84, 62, cream, (244, 218, 176), 5)
    ellipse(512, 486, 46, 26, (255, 244, 222), None, 0.8)
    # nose
    outlined_ellipse(512, 420, 34, 25, (58, 42, 40), (38, 28, 28), 4)
    ellipse(498, 410, 11, 7, (140, 118, 112), None, 0.9, rot=-0.4)
    capsule(512, 444, 512, 462, 5, INK)
    # the mouth: a small, smug, one-sided almost-smile. Nothing happened.
    curve([(512, 462), (492, 476), (468, 476)], 6, INK)
    curve([(512, 462), (536, 478), (562, 472)], 6, INK)
    capsule(562, 472, 570, 464, 6, INK)
    # eyes: half-lidded, gazing serenely up and away from the evidence
    for ex in (446, 578):
        ellipse(ex, 352, 27, 30, (255, 252, 246))
        # pupil slid hard to the side: he is looking at anything but the cushion
        ellipse(ex - 13, 356, 12, 14, (52, 36, 30))
        ellipse(ex - 17, 350, 4.5, 4.5, (255, 255, 255))
        # heavy calm lid over just the top of the eye
        poly([(ex - 30, 324), (ex + 30, 320), (ex + 28, 340), (ex - 28, 344)],
             (240, 180, 96), (232, 164, 82))
        curve([(ex - 28, 342), (ex, 348), (ex + 28, 338)], 6, INK)
        # raised innocent brows
        curve([(ex - 30, 302), (ex - 2, 290), (ex + 28, 298)], 8, (196, 122, 50))
    # a single puff of fluff, balanced on the nose. He has not noticed.
    puff(548, 396, 21, rng)
    puff(368, 330, 16, rng)   # one on the ear, too
    puff(596, 612, 19, rng)   # and one on the chest


def scene():
    rng = Rng(20261215)
    background(rng)
    sofa_back()
    # stuffing erupting behind the dog before he sits in it
    for cx, cy, r in ((392, 600, 58), (632, 596, 62), (512, 560, 54),
                      (336, 648, 48), (692, 650, 50), (452, 628, 46), (576, 630, 46)):
        puff(cx, cy, r, rng)
    torn_flaps(rng)
    dog(rng)
    for f in ([(352, 716), (420, 688), (428, 748), (368, 762)],
              [(672, 716), (604, 688), (596, 748), (656, 762)]):
        poly([(x + 3, y + 4) for x, y in f], INK)
        poly(f, (70, 148, 138), (46, 112, 108))
        puff((f[0][0] + f[2][0]) / 2, (f[0][1] + f[2][1]) / 2, 20, rng)
    # fluff mound spilling over the seat front, around his paws
    fluff_drift(512, 800, 250, 14, rng, 18, 40)
    fluff_drift(300, 700, 90, 7, rng, 16, 34)
    fluff_drift(724, 700, 90, 7, rng, 16, 34)
    # a torn cushion corner on the floor, still leaking
    poly([(806, 856), (892, 824), (918, 884), (840, 912)], INK)
    poly([(810, 852), (888, 822), (912, 880), (842, 906)], (70, 148, 138), (46, 112, 108))
    puff(862, 850, 34, rng)
    puff(820, 884, 26, rng)
    # drifts across the rug and floor
    fluff_drift(240, 900, 150, 12, rng, 16, 40)
    fluff_drift(700, 928, 170, 12, rng, 16, 42)
    fluff_drift(512, 962, 260, 10, rng, 14, 34)
    fluff_drift(128, 796, 70, 6, rng, 13, 28)
    fluff_drift(900, 788, 66, 6, rng, 13, 28)
    # fluff still in the air, everywhere
    for _ in range(46):
        x = rng.r(50, 974)
        y = rng.r(60, 640)
        if 360 < x < 664 and 210 < y < 540:
            continue  # keep his face clear; the denial needs the face
        puff(x, y, rng.r(9, 30), rng, alpha=0.96)
    # a few heroic big ones drifting past the lamp and frame
    puff(884, 196, 34, rng)
    puff(140, 420, 30, rng)
    puff(238, 128, 26, rng)
    puff(760, 110, 30, rng)
    # loose strands
    for _ in range(26):
        x, y = rng.r(70, 954), rng.r(90, 900)
        if 380 < x < 644 and 230 < y < 520:
            continue
        arc(x, y, rng.r(10, 26), rng.r(6, 14), rng.r(0, 3), rng.r(3.4, 6.2),
            3.5, (255, 252, 244), alpha=0.85, steps=12)
    # soft vignette
    for i in range(46):
        a = 0.012 * (46 - i) / 46
        capsule(0, i * 2, W, i * 2, 3, (60, 40, 30), None, alpha=a * 0.5)
        capsule(0, H - i * 2, W, H - i * 2, 3, (60, 40, 30), None, alpha=a)


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    scene()
    out_dir = os.environ.get("ENTRY_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    n = write_png(path)
    print(f"wrote {path} ({n} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
