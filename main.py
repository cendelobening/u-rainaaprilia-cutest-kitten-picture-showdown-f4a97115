#!/usr/bin/env python3
"""Cutest Kitten Picture Showdown -- procedural kitten portrait.

Draws one endearing kitten with pure-stdlib Python and writes a PNG
(own encoder built on zlib) to $OUTPUT_DIR/entry.png (default /output).
No external files, no network, no third-party packages.
"""

import math
import os
import random
import struct
import zlib

W = 640
H = 640

# ---------------------------------------------------------------- palette
CREAM_BG_TOP = (255, 233, 214)
CREAM_BG_BOT = (255, 214, 190)
GLOW = (255, 246, 225)
FUR = (246, 178, 107)          # warm orange tabby
FUR_DARK = (224, 142, 62)      # stripes / shading
FUR_LIGHT = (253, 235, 208)    # muzzle, belly, chest
FUR_SHADOW = (214, 128, 60)
PINK_EAR = (247, 168, 184)
PINK_NOSE = (232, 106, 122)
PINK_NOSE_D = (206, 78, 96)
BLUSH = (244, 150, 150)
IRIS = (122, 84, 40)           # warm amber-brown iris
IRIS_LIGHT = (178, 128, 66)
PUPIL = (30, 20, 16)
WHITE = (255, 255, 255)
WHISKER = (120, 90, 70)
YARN = (226, 84, 110)
YARN_DARK = (190, 58, 86)
BUTTERFLY_A = (244, 164, 196)
BUTTERFLY_B = (164, 196, 244)

# ---------------------------------------------------------------- canvas
buf = bytearray(W * H * 3)


def put(x, y, rgb, a=1.0):
    """Blend rgb onto pixel (x, y) with coverage a in [0, 1]."""
    if x < 0 or y < 0 or x >= W or y >= H or a <= 0.0:
        return
    if a > 1.0:
        a = 1.0
    i = (y * W + x) * 3
    ia = 1.0 - a
    buf[i] = int(buf[i] * ia + rgb[0] * a)
    buf[i + 1] = int(buf[i + 1] * ia + rgb[1] * a)
    buf[i + 2] = int(buf[i + 2] * ia + rgb[2] * a)


def mix(c1, c2, t):
    return (int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t))


def smoothstep(edge0, edge1, x):
    t = (x - edge0) / (edge1 - edge0)
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return t * t * (3.0 - 2.0 * t)


def ellipse(cx, cy, rx, ry, rgb, a=1.0, soft=1.5):
    """Filled ellipse with analytic anti-aliased edge."""
    x0 = max(0, int(cx - rx - soft - 1))
    x1 = min(W - 1, int(cx + rx + soft + 1))
    y0 = max(0, int(cy - ry - soft - 1))
    y1 = min(H - 1, int(cy + ry + soft + 1))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            d = dx * dx + dy * dy
            if d >= 1.0:
                # outside: only the soft rim
                cov = 1.0 - smoothstep(1.0, 1.0 + soft / max(rx, ry), d)
                if cov <= 0.0:
                    continue
                put(x, y, rgb, a * cov)
            else:
                put(x, y, rgb, a)


def circle(cx, cy, r, rgb, a=1.0, soft=1.5):
    ellipse(cx, cy, r, r, rgb, a, soft)


def line(x0, y0, x1, y1, rgb, width=1.5, a=1.0):
    """Anti-aliased-ish line segment (distance falloff)."""
    dx = x1 - x0
    dy = y1 - y0
    length = math.hypot(dx, dy)
    if length == 0:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    steps = int(length) + 2
    half = width / 2.0
    for s in range(steps + 1):
        t = s / steps
        bx = x0 + dx * t
        by = y0 + dy * t
        for off in range(-2, 3):
            px = int(round(bx + nx * off * 0.7))
            py = int(round(by + ny * off * 0.7))
            dist = abs(off * 0.7)
            cov = 1.0 - smoothstep(half - 0.6, half + 0.6, dist)
            if cov > 0:
                put(px, py, rgb, a * cov)


def arc(cx, cy, r, a0, a1, rgb, width=2.0, a=1.0, steps=48):
    """Arc from angle a0 to a1 (radians)."""
    for i in range(steps):
        t0 = a0 + (a1 - a0) * i / steps
        t1 = a0 + (a1 - a0) * (i + 1) / steps
        line(cx + r * math.cos(t0), cy + r * math.sin(t0),
             cx + r * math.cos(t1), cy + r * math.sin(t1),
             rgb, width, a)


def triangle(p1, p2, p3, rgb, a=1.0):
    """Filled triangle, scanline rasterised."""
    pts = sorted([p1, p2, p3], key=lambda p: p[1])
    (x0, y0), (x1, y1), (x2, y2) = pts
    for y in range(max(0, int(y0)), min(H - 1, int(y2)) + 1):
        if y < y1:
            xa = x0 + (x1 - x0) * (y - y0) / max(1.0, y1 - y0) if y1 != y0 else x0
        else:
            xa = x1 + (x2 - x1) * (y - y1) / max(1.0, y2 - y1) if y2 != y1 else x1
        xb = x0 + (x2 - x0) * (y - y0) / max(1.0, y2 - y0) if y2 != y0 else x0
        xa, xb = min(xa, xb), max(xa, xb)
        for x in range(max(0, int(xa)), min(W - 1, int(xb)) + 1):
            # soft edge: fade 1px at the rim
            edge = min(x - xa, xb - x)
            cov = a * (1.0 if edge > 1.0 else max(0.0, edge))
            put(x, y, rgb, cov)


# ---------------------------------------------------------------- background
def background():
    for y in range(H):
        t = y / (H - 1)
        c = mix(CREAM_BG_TOP, CREAM_BG_BOT, t)
        for x in range(W):
            i = (y * W + x) * 3
            buf[i], buf[i + 1], buf[i + 2] = c
    # warm radial glow behind the kitten
    for y in range(60, 560):
        for x in range(60, 580):
            d = math.hypot((x - 320) / 260.0, (y - 330) / 250.0)
            if d < 1.0:
                put(x, y, GLOW, 0.55 * (1.0 - d) * (1.0 - d))
    # soft vignette
    for y in range(H):
        for x in range(W):
            d = math.hypot((x - 320) / 330.0, (y - 320) / 330.0)
            if d > 0.85:
                put(x, y, (226, 170, 140), 0.25 * smoothstep(0.85, 1.25, d))


def heart(cx, cy, s, rgb, a=0.9):
    circle(cx - s * 0.35, cy - s * 0.25, s * 0.42, rgb, a)
    circle(cx + s * 0.35, cy - s * 0.25, s * 0.42, rgb, a)
    triangle((cx - s * 0.72, cy - s * 0.05), (cx + s * 0.72, cy - s * 0.05),
             (cx, cy + s * 0.75), rgb, a)


def paw_print(cx, cy, s, rgb, a=0.5):
    ellipse(cx, cy + s * 0.35, s * 0.55, s * 0.42, rgb, a)
    for dx, dy in ((-0.55, -0.35), (0.0, -0.55), (0.55, -0.35)):
        circle(cx + dx * s, cy + dy * s, s * 0.22, rgb, a)


# ---------------------------------------------------------------- the kitten
def draw_kitten():
    # ---- tail curling out on the right
    arc(430, 520, 95, math.radians(-30), math.radians(150), FUR, 34, 1.0, 60)
    # tail tip (lighter)
    circle(430 + 95 * math.cos(math.radians(150)),
           520 + 95 * math.sin(math.radians(150)), 17, FUR_LIGHT, 1.0)
    # tail stripes
    for ang in (20, 70, 115):
        ax = 430 + 95 * math.cos(math.radians(ang))
        ay = 520 + 95 * math.sin(math.radians(ang))
        line(ax - 14, ay - 10, ax + 14, ay + 12, FUR_DARK, 7, 0.55)

    # ---- soft ground shadow
    ellipse(320, 585, 190, 26, (190, 120, 90), 0.30)

    # ---- body (sitting, slightly tilted)
    ellipse(320, 500, 138, 105, FUR)
    # belly / chest patch
    ellipse(320, 520, 88, 78, FUR_LIGHT)
    # back shading on the left side
    ellipse(232, 500, 70, 95, FUR_SHADOW, 0.18)
    # tabby stripes on body
    for i, (sx, sy) in enumerate(((250, 445), (285, 425), (395, 425), (360, 448))):
        line(sx - 16, sy - 8, sx + 14, sy + 14, FUR_DARK, 8, 0.5)

    # ---- back paws peeking at the sides
    ellipse(196, 560, 34, 20, FUR)
    ellipse(444, 560, 34, 20, FUR)

    # ---- ears (floppy, wide apart, tall so the pink shows) -- before head
    # left ear
    triangle((188, 232), (252, 105), (302, 240), FUR)
    triangle((216, 214), (250, 132), (284, 226), PINK_EAR, 0.95)
    # right ear
    triangle((452, 232), (388, 105), (338, 240), FUR)
    triangle((424, 214), (390, 132), (356, 226), PINK_EAR, 0.95)
    # ear fluff tufts
    for (ex, ey) in ((204, 196), (224, 172), (436, 196), (416, 172)):
        circle(ex, ey, 7, FUR_LIGHT, 0.7)

    # ---- head
    circle(320, 315, 152, FUR)
    # cheek fluff
    circle(185, 380, 30, FUR, 0.9)
    circle(455, 380, 30, FUR, 0.9)
    # forehead stripes
    for (sx, sy, ex, ey) in ((300, 178, 292, 210), (320, 172, 320, 206),
                              (340, 178, 348, 210)):
        line(sx, sy, ex, ey, FUR_DARK, 9, 0.55)
    # muzzle patch
    ellipse(320, 385, 78, 58, FUR_LIGHT)
    # chin
    ellipse(320, 425, 42, 26, FUR_LIGHT)

    # ---- eyes: big, round, glossy
    for ex in (255, 385):
        # eye white glow ring
        circle(ex, 300, 48, WHITE, 0.95)
        # iris
        circle(ex, 300, 40, IRIS)
        circle(ex, 300, 34, IRIS_LIGHT, 0.85)
        # radial iris fibres
        for k in range(14):
            ang = math.radians(k * 360.0 / 14 + 7)
            line(ex + 8 * math.cos(ang), 300 + 8 * math.sin(ang),
                 ex + 36 * math.cos(ang), 300 + 36 * math.sin(ang),
                 (90, 58, 26), 2.0, 0.35)
        # vertical slit pupil
        ellipse(ex, 300, 11, 26, PUPIL)
        # catchlights: big glossy highlight + small one
        circle(ex - 13, 286, 12, WHITE, 0.98)
        circle(ex + 14, 314, 6, WHITE, 0.9)
        # upper eyelid line (soft)
        arc(ex, 300, 47, math.radians(200), math.radians(340), FUR_DARK, 4, 0.5)
    # tiny lashes fanning from the outer top corner of each eye
    for ex, sgn in ((255, -1), (385, 1)):
        ox = ex + sgn * 44
        for i, dy in enumerate((-14, -4, 6)):
            line(ox, 272 + i * 6, ox + sgn * (16 - i * 3), 258 + dy + i * 6,
                 FUR_DARK, 2.5, 0.55)

    # ---- blush cheeks
    ellipse(232, 368, 26, 15, BLUSH, 0.55)
    ellipse(408, 368, 26, 15, BLUSH, 0.55)

    # ---- nose: tiny pink triangle-heart
    triangle((306, 352), (334, 352), (320, 368), PINK_NOSE)
    circle(313, 352, 7, PINK_NOSE)
    circle(327, 352, 7, PINK_NOSE)
    # nose shine
    circle(315, 356, 3, (255, 200, 205), 0.9)

    # ---- mouth: little cat smile (two curves under the nose)
    arc(306, 368, 13, math.radians(10), math.radians(170), (150, 90, 70), 2.5, 0.8, 20)
    arc(334, 368, 13, math.radians(10), math.radians(170), (150, 90, 70), 2.5, 0.8, 20)

    # ---- tiny tongue peeking out, just below the smile
    ellipse(320, 398, 11, 13, (240, 130, 145))
    line(320, 392, 320, 406, (206, 90, 105), 2.0, 0.7)

    # soft shadow where the chin meets the chest
    ellipse(320, 450, 74, 14, FUR_SHADOW, 0.16)

    # ---- whiskers (long, curved, pale)
    for side in (-1, 1):
        base_x = 320 + side * 62
        for i, (dy, droop) in enumerate(((-6, -14), (6, 2), (18, 18))):
            line(base_x, 372 + dy,
                 base_x + side * (118 + i * 6), 372 + dy + droop,
                 (255, 250, 240), 2.0, 0.75)

    # ---- front paws (tucked, with toe beans)
    for px in (268, 372):
        ellipse(px, 578, 42, 26, FUR_LIGHT)
        line(px - 14, 560, px - 14, 584, FUR_DARK, 2.5, 0.5)
        line(px + 14, 560, px + 14, 584, FUR_DARK, 2.5, 0.5)
    # tiny toe beans
    for px in (268, 372):
        for dx in (-16, 0, 16):
            circle(px + dx, 590, 5, PINK_EAR, 0.85)


def draw_yarn_ball():
    cx, cy, r = 128, 545, 52
    ellipse(cx, cy + 8, r + 6, 12, (190, 120, 90), 0.28)
    circle(cx, cy, r, YARN)
    # yarn wrap curves
    for k, (rr, a0, a1) in enumerate(((r - 6, 200, 330), (r - 16, 20, 160),
                                      (r - 26, 190, 320), (r - 36, 10, 150))):
        arc(cx, cy, rr, math.radians(a0), math.radians(a1),
            YARN_DARK if k % 2 else (240, 120, 140), 3.5, 0.8, 40)
    # loose strand to the paw
    arc(170, 560, 60, math.radians(250), math.radians(330), YARN_DARK, 3.0, 0.9, 30)
    line(196, 585, 240, 578, YARN_DARK, 3.0, 0.9)
    # highlight
    circle(cx - 18, cy - 20, 12, (255, 170, 185), 0.8)


def draw_bow():
    """Little pink bow perched on the kitten's right ear."""
    bx, by = 402, 196
    triangle((bx, by), (bx - 30, by - 18), (bx - 30, by + 16), (238, 110, 140))
    triangle((bx, by), (bx + 30, by - 18), (bx + 30, by + 16), (238, 110, 140))
    circle(bx, by, 9, (214, 84, 116))
    circle(bx - 2, by - 2, 3, (255, 190, 200), 0.9)


def draw_butterfly():
    cx, cy = 520, 150
    # wings
    ellipse(cx - 22, cy - 8, 24, 16, BUTTERFLY_A, 0.95)
    ellipse(cx + 22, cy - 8, 24, 16, BUTTERFLY_B, 0.95)
    ellipse(cx - 18, cy + 14, 16, 11, BUTTERFLY_B, 0.9)
    ellipse(cx + 18, cy + 14, 16, 11, BUTTERFLY_A, 0.9)
    # wing dots
    circle(cx - 22, cy - 8, 7, WHITE, 0.8)
    circle(cx + 22, cy - 8, 7, WHITE, 0.8)
    # body + antennae
    ellipse(cx, cy, 5, 16, (90, 70, 80), 0.95)
    line(cx - 2, cy - 14, cx - 12, cy - 30, (90, 70, 80), 2.0, 0.9)
    line(cx + 2, cy - 14, cx + 12, cy - 30, (90, 70, 80), 2.0, 0.9)


def fur_texture():
    """Fine short fur strokes on head and body for a soft fluffy feel."""
    rnd = random.Random(20261202)
    # head rim strokes
    for _ in range(260):
        ang = rnd.uniform(0, 2 * math.pi)
        rr = rnd.uniform(138, 152)
        x = 320 + rr * math.cos(ang)
        y = 315 + rr * math.sin(ang)
        if y < 200:
            continue
        line(x, y, x + rnd.uniform(-6, 6), y + rnd.uniform(2, 8),
             FUR_DARK if rnd.random() < 0.4 else FUR_LIGHT, 1.5, 0.35)
    # body strokes
    for _ in range(160):
        ang = rnd.uniform(0, 2 * math.pi)
        rr = rnd.uniform(0.55, 0.98)
        x = 320 + 138 * rr * math.cos(ang)
        y = 500 + 105 * rr * math.sin(ang)
        if y < 430 or abs(x - 320) < 70:
            continue
        line(x, y, x + rnd.uniform(-5, 5), y + rnd.uniform(3, 9),
             FUR_DARK if rnd.random() < 0.5 else FUR_LIGHT, 1.5, 0.3)


# ---------------------------------------------------------------- PNG encoder
def png_chunk(kind, data):
    c = struct.pack(">I", len(data)) + kind + data
    c += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return c


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)  # filter: none
        raw.extend(buf[y * W * 3:(y + 1) * W * 3])
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += png_chunk(b"IHDR", ihdr)
    png += png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += png_chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    return len(png)


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    background()
    # faint background decorations
    heart(96, 120, 16, (244, 150, 160), 0.75)
    heart(560, 420, 13, (244, 150, 160), 0.6)
    heart(88, 330, 11, (244, 150, 160), 0.5)
    paw_print(540, 560, 14, (226, 170, 140), 0.45)
    paw_print(90, 470, 12, (226, 170, 140), 0.4)
    draw_kitten()
    fur_texture()
    draw_bow()
    draw_yarn_ball()
    draw_butterfly()
    size = write_png(os.path.join(out_dir, "entry.png"))
    print(f"wrote {os.path.join(out_dir, 'entry.png')} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
