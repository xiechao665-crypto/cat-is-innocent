#!/usr/bin/env python3
"""The Cat Is Innocent.

A single-frame visual joke drawn entirely in code with the Python
standard library only: a prim white cat sits up very straight, halo
tilted, whistling and looking the other way, one front paw raised in
a friendly wave. The raised paw is covered in bright blue paint, and
a trail of blue pawprints leads from a tipped-over paint can straight
to the cat. No caption: the paw solves the crime.

The scene is rasterised at twice the final size with scanline fills
(ellipses, polygons and thick polylines) and box-downsampled, which
gives clean anti-aliased edges without any imaging library. The PNG
is encoded by hand with zlib, so the program runs anywhere Python 3
runs and always produces byte-identical output.
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- canvas

SS = 2                      # supersampling factor
SIZE = 1024                 # final image is SIZE x SIZE
W = SIZE * SS
H = SIZE * SS


class Canvas:
    """An RGB framebuffer with scanline shape fills.

    All drawing coordinates are given in final-image units (0..1024)
    and scaled by SS internally.
    """

    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def _span(self, y, x0, x1, color):
        """Fill one horizontal run of pixels on row y."""
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        start = (y * W + x0) * 3
        self.buf[start:start + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(y, int(x0 * SS), int(x1 * SS), color)

    def vgradient(self, y0, y1, top, bottom):
        """Vertical colour gradient across the full width."""
        rows = max(1, int((y1 - y0) * SS))
        for i in range(rows + 1):
            t = i / rows
            color = tuple(round(top[c] + (bottom[c] - top[c]) * t)
                          for c in range(3))
            self._span(int(y0 * SS) + i, 0, W - 1, color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        """Filled ellipse, optionally rotated by rot degrees."""
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        reach = math.hypot(rx, ry)
        cosr = math.cos(math.radians(rot))
        sinr = math.sin(math.radians(rot))
        # For each row, solve the rotated-ellipse quadratic for x.
        a = (cosr / rx) ** 2 + (sinr / ry) ** 2
        for y in range(int(cy - reach), int(cy + reach) + 1):
            dy = y - cy
            b = 2.0 * dy * cosr * sinr * (1.0 / rx ** 2 - 1.0 / ry ** 2)
            c = dy * dy * ((sinr / rx) ** 2 + (cosr / ry) ** 2) - 1.0
            disc = b * b - 4.0 * a * c
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = cx + (-b - root) / (2.0 * a)
            x1 = cx + (-b + root) / (2.0 * a)
            self._span(y, round(x0), round(x1), color)

    def polygon(self, points, color):
        """Filled polygon via even-odd scanline crossings."""
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            crossings = []
            for i in range(len(pts)):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % len(pts)]
                if (y_a <= y < y_b) or (y_b <= y < y_a):
                    t = (y - y_a) / (y_b - y_a)
                    crossings.append(x_a + t * (x_b - x_a))
            crossings.sort()
            for i in range(0, len(crossings) - 1, 2):
                self._span(y, round(crossings[i]),
                           round(crossings[i + 1]), color)

    def capsule(self, p0, p1, width, color):
        """A thick line segment with round ends."""
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
        self.polygon([(p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny),
                      (p1[0] - nx, p1[1] - ny), (p0[0] - nx, p0[1] - ny)],
                     color)
        self.ellipse(p0[0], p0[1], width / 2.0, width / 2.0, color)
        self.ellipse(p1[0], p1[1], width / 2.0, width / 2.0, color)

    def polyline(self, points, width, color):
        for i in range(len(points) - 1):
            self.capsule(points[i], points[i + 1], width, color)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, width, color,
            rot=0.0):
        """Thick elliptical arc (also used for rings and the halo)."""
        steps = max(12, int(abs(end_deg - start_deg) / 4))
        cosr = math.cos(math.radians(rot))
        sinr = math.sin(math.radians(rot))
        points = []
        for i in range(steps + 1):
            ang = math.radians(start_deg
                               + (end_deg - start_deg) * i / steps)
            ex, ey = rx * math.cos(ang), ry * math.sin(ang)
            points.append((cx + ex * cosr - ey * sinr,
                           cy + ex * sinr + ey * cosr))
        self.polyline(points, width, color)

    def outlined_ellipse(self, cx, cy, rx, ry, fill, ink, line=7,
                         rot=0.0):
        self.ellipse(cx, cy, rx + line, ry + line, ink, rot)
        self.ellipse(cx, cy, rx, ry, fill, rot)

    def outlined_polygon(self, points, fill, ink, line=7):
        self.polyline(points + [points[0]], line * 2, ink)
        self.polygon(points, fill)

    def downsample(self):
        """Box-average the supersampled buffer down to SIZE x SIZE."""
        out = bytearray(SIZE * SIZE * 3)
        src = self.buf
        row = W * 3
        for y in range(SIZE):
            base0 = (2 * y) * row
            base1 = base0 + row
            dst = y * SIZE * 3
            for x in range(SIZE):
                s0 = base0 + 6 * x
                s1 = base1 + 6 * x
                d = dst + 3 * x
                out[d] = (src[s0] + src[s0 + 3]
                          + src[s1] + src[s1 + 3] + 2) >> 2
                out[d + 1] = (src[s0 + 1] + src[s0 + 4]
                              + src[s1 + 1] + src[s1 + 4] + 2) >> 2
                out[d + 2] = (src[s0 + 2] + src[s0 + 5]
                              + src[s1 + 2] + src[s1 + 5] + 2) >> 2
        return bytes(out)


def encode_png(rgb, width, height):
    """Encode raw RGB bytes as a PNG (filter 0 rows, zlib stream)."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


# ---------------------------------------------------------------- palette

INK = (62, 40, 32)
CREAM = (255, 246, 231)
CREAM_SHADE = (243, 219, 185)
WHITE = (255, 252, 246)
GINGER = (243, 146, 62)
GINGER_DARK = (214, 104, 38)
PINK = (246, 150, 165)
BLUSH = (250, 183, 170)
BLUE = (22, 102, 226)
BLUE_DARK = (14, 70, 172)
BLUE_LIGHT = (96, 166, 250)
GOLD = (250, 196, 64)
GOLD_LIGHT = (255, 232, 160)
RED = (205, 62, 58)


def rotated(points, cx, cy, deg):
    cosr = math.cos(math.radians(deg))
    sinr = math.sin(math.radians(deg))
    return [(cx + (x - cx) * cosr - (y - cy) * sinr,
             cy + (x - cx) * sinr + (y - cy) * cosr) for x, y in points]


def pawprint(cv, cx, cy, size, deg, color):
    """One paint pawprint: a pad plus four toes, rotated by deg."""
    pad = rotated([(cx, cy)], cx, cy, deg)[0]
    cv.ellipse(pad[0], pad[1], size * 0.55, size * 0.44, color, deg)
    for dx, dy, r in ((-0.78, -0.72, 0.21), (-0.28, -1.02, 0.23),
                      (0.28, -1.02, 0.23), (0.78, -0.72, 0.21)):
        toe = rotated([(cx + dx * size, cy + dy * size)], cx, cy, deg)[0]
        cv.ellipse(toe[0], toe[1], size * r, size * r * 1.25, color, deg)


def sparkle(cv, cx, cy, r, color):
    cv.polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
                (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
                (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
                (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)], color)


# ---------------------------------------------------------------- scene

def draw_room(cv):
    cv.vgradient(0, 706, (252, 224, 182), (244, 186, 130))
    cv.vgradient(706, SIZE, (42, 128, 122), (22, 92, 94))
    cv.rect(0, 688, SIZE, 712, (255, 240, 216))          # baseboard
    cv.rect(0, 706, SIZE, 714, (18, 76, 78))
    for x in range(-200, 1200, 170):                     # floorboards
        cv.capsule((x, SIZE), (x + 260, 714), 5, (26, 102, 100))
    # Crooked picture of a fish: something else happened here too.
    frame = [(742, 92), (946, 92), (946, 268), (742, 268)]
    cv.outlined_polygon(rotated(frame, 844, 180, -9),
                        (120, 74, 48), INK, 6)
    inner = [(766, 116), (922, 116), (922, 244), (766, 244)]
    cv.polygon(rotated(inner, 844, 180, -9), (214, 238, 240))
    fish = [(792, 180), (848, 146), (884, 180), (848, 214)]
    cv.polygon(rotated(fish, 844, 180, -9), (70, 160, 200))
    tail = [(884, 180), (916, 150), (916, 210)]
    cv.polygon(rotated(tail, 844, 180, -9), (46, 128, 172))
    eye = rotated([(818, 170)], 844, 180, -9)[0]
    cv.ellipse(eye[0], eye[1], 7, 7, INK)
    # Rug.
    cv.ellipse(512, 902, 452, 108, (188, 70, 62))
    cv.ellipse(512, 902, 412, 92, (238, 204, 158))
    cv.ellipse(512, 902, 356, 74, (222, 128, 96))
    for i in range(18):
        ang = math.radians(i * 20)
        cv.ellipse(512 + 384 * math.cos(ang), 902 + 82 * math.sin(ang),
                   11, 6, (188, 70, 62))


def draw_mess(cv):
    # Shadow, then the spilled paint puddle.
    cv.ellipse(800, 898, 132, 26, (16, 70, 72))
    puddle = [(612, 876), (646, 852), (700, 840), (766, 838),
              (826, 852), (862, 880), (838, 906), (776, 922),
              (700, 924), (642, 910), (606, 894)]
    cv.polygon(puddle, BLUE)
    shine = [(672, 864), (738, 854), (800, 864), (758, 886),
             (688, 888)]
    cv.polygon(shine, BLUE_LIGHT)
    for x, y, r in ((588, 846, 13), (566, 884, 9), (896, 852, 11),
                    (912, 896, 8), (858, 934, 9)):
        cv.ellipse(x, y, r, r * 0.72, BLUE)
    # Tipped-over paint can, mouth toward the puddle: a cylinder on
    # its side, silver body, blue label, open mouth full of paint.
    cv.outlined_polygon([(748, 748), (884, 712), (926, 812),
                         (792, 852)], (210, 218, 226), INK, 6)
    cv.polygon([(782, 740), (850, 722), (888, 812), (820, 834)], BLUE)
    cv.polygon([(782, 740), (850, 722), (862, 750), (794, 770)], WHITE)
    drop = [(834, 766), (854, 796), (834, 814), (814, 796)]
    cv.polygon(drop, WHITE)
    cv.outlined_ellipse(766, 800, 40, 62, (150, 162, 174), INK, 6,
                        rot=22)
    cv.ellipse(762, 802, 30, 50, BLUE_DARK, rot=22)
    cv.ellipse(758, 806, 21, 38, BLUE, rot=22)
    cv.ellipse(750, 788, 8, 17, BLUE_LIGHT, rot=22)
    # Paint still pouring from the can mouth into the puddle.
    cv.capsule((740, 842), (726, 886), 15, BLUE)
    cv.ellipse(724, 894, 12, 15, BLUE)


def draw_trail(cv):
    """Blue pawprints leading from the puddle straight to the cat.

    Drawn last, on top of the rug and the cat's shadow, so the trail
    stays readable at thumbnail size.
    """
    pawprint(cv, 630, 906, 36, -68, BLUE)
    pawprint(cv, 554, 940, 36, -98, BLUE)
    pawprint(cv, 480, 910, 36, -74, BLUE_DARK)


def draw_cat(cv):
    cv.ellipse(392, 908, 240, 34, (196, 104, 78))       # shadow on rug
    # Tail curled neatly around the left side, ginger stripes.
    tail = [(262, 686), (164, 778), (156, 874), (238, 928), (330, 938)]
    cv.polyline(tail, 64, INK)
    cv.polyline(tail, 50, GINGER)
    for p0, p1 in (((160, 814), (206, 828)), ((180, 890), (224, 862)),
                   ((262, 918), (278, 876))):
        cv.capsule(p0, p1, 16, GINGER_DARK)
    # Body: a prim pear, sitting up very straight.
    cv.outlined_ellipse(392, 662, 192, 228, CREAM, INK, 7)
    cv.ellipse(392, 706, 118, 168, WHITE)                # chest
    cv.outlined_ellipse(232, 848, 74, 50, CREAM, INK, 6)   # haunches
    cv.outlined_ellipse(552, 848, 74, 50, CREAM, INK, 6)
    for hx in (232, 552):
        for dx in (-30, 0, 30):
            cv.capsule((hx + dx, 830), (hx + dx, 856), 6, CREAM_SHADE)
    # One front leg planted neatly on the floor...
    cv.capsule((340, 676), (340, 848), 80, INK)
    cv.capsule((340, 676), (340, 848), 66, CREAM)
    cv.outlined_ellipse(340, 870, 56, 30, CREAM, INK, 6)
    for dx in (-28, 0, 28):
        cv.capsule((340 + dx, 854), (340 + dx, 878), 6, CREAM_SHADE)
    # ...the other raised in a friendly wave. It is covered in paint.
    cv.capsule((486, 622), (578, 514), 78, INK)
    cv.capsule((486, 622), (578, 514), 64, CREAM)
    cv.ellipse(556, 540, 30, 24, BLUE, rot=-42)          # paint smear
    cv.outlined_ellipse(608, 460, 62, 70, CREAM, INK, 7, rot=-14)
    cv.ellipse(608, 480, 33, 27, BLUE, rot=-14)          # blue pad
    for dx, dy in ((-34, -26), (-12, -40), (12, -41), (34, -28)):
        cv.ellipse(608 + dx, 460 + dy, 11, 15, BLUE, rot=-14)
    cv.ellipse(596, 470, 11, 8, BLUE_LIGHT, rot=-14)
    # A drip falls from the waving paw.
    cv.polygon([(612, 540), (626, 574), (612, 590), (598, 574)], BLUE)
    cv.ellipse(612, 612, 8, 11, BLUE)
    # Ears (one ginger), then the big round head.
    cv.outlined_polygon([(258, 292), (222, 118), (392, 196)],
                        CREAM, INK, 7)
    cv.polygon([(272, 262), (252, 164), (350, 208)], PINK)
    cv.outlined_polygon([(526, 292), (562, 118), (392, 196)],
                        GINGER, INK, 7)
    cv.polygon([(512, 262), (532, 164), (434, 208)], PINK)
    cv.outlined_ellipse(392, 382, 188, 178, CREAM, INK, 7)
    cv.ellipse(392, 452, 128, 96, WHITE)                 # muzzle area
    for dx in (-46, 0, 46):                              # forehead stripes
        cv.capsule((392 + dx, 224), (392 + dx, 262), 15, GINGER)
    # Huge innocent eyes, looking up and away from the mess.
    for ex in (318, 466):
        cv.outlined_ellipse(ex, 382, 40, 54, WHITE, INK, 5)
        cv.ellipse(ex - 15, 360, 27, 40, (74, 48, 36))
        cv.ellipse(ex - 15, 360, 17, 28, (30, 20, 16))
        cv.ellipse(ex - 24, 344, 10, 13, WHITE)
        cv.ellipse(ex - 6, 376, 5, 7, WHITE)
    # Raised brows: who, me?
    cv.arc(318, 316, 46, 30, 195, 330, 9, INK)
    cv.arc(466, 316, 46, 30, 210, 345, 9, INK)
    # Blush, nose, and a small whistling mouth.
    cv.ellipse(272, 462, 34, 20, BLUSH, rot=-12)
    cv.ellipse(512, 462, 34, 20, BLUSH, rot=12)
    cv.outlined_polygon([(372, 440), (412, 440), (392, 464)],
                        PINK, INK, 4)
    cv.outlined_ellipse(438, 490, 12, 15, (122, 62, 58), INK, 5)
    # Two little whistled notes drifting away to the left.
    for nx, ny, s in ((176, 486, 1.0), (128, 428, 0.78)):
        cv.ellipse(nx, ny, 15 * s, 11 * s, INK, rot=-18)
        cv.capsule((nx + 13 * s, ny - 4 * s), (nx + 13 * s, ny - 52 * s),
                   6 * s, INK)
        cv.polygon([(nx + 13 * s, ny - 52 * s), (nx + 38 * s, ny - 40 * s),
                    (nx + 13 * s, ny - 26 * s)], INK)
    # Whiskers.
    for side in (-1, 1):
        for dy, tilt in ((-16, -14), (2, 0), (20, 14)):
            cv.capsule((392 + side * 92, 452 + dy),
                       (392 + side * 196, 452 + dy + tilt), 5,
                       (150, 116, 92))
    # Collar and bell, because this is a respectable cat.
    cv.arc(392, 528, 104, 62, 25, 155, 26, RED)
    cv.outlined_ellipse(392, 592, 24, 24, GOLD, INK, 5)
    cv.ellipse(384, 584, 7, 7, GOLD_LIGHT)
    cv.capsule((380, 602), (404, 602), 6, INK)
    # The halo, tilted just slightly. Nothing to see here.
    cv.arc(392, 86, 118, 30, 0, 360, 30, GOLD_LIGHT, rot=-8)
    cv.arc(392, 86, 118, 30, 0, 360, 15, GOLD, rot=-8)
    sparkle(cv, 238, 84, 22, GOLD)
    sparkle(cv, 556, 60, 16, GOLD)
    sparkle(cv, 520, 150, 12, GOLD_LIGHT)


def render():
    cv = Canvas()
    draw_room(cv)
    draw_mess(cv)
    draw_cat(cv)
    draw_trail(cv)
    return encode_png(cv.downsample(), SIZE, SIZE)


def main():
    png = render()
    targets = ["/output/entry.png",
               os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "entry.png")]
    written = []
    for target in targets:
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(png)
            written.append(target)
        except OSError:
            continue
    if not written:
        raise SystemExit("could not write entry.png anywhere")
    print("wrote %s (%d bytes, %dx%d)"
          % (", ".join(written), len(png), SIZE, SIZE))


if __name__ == "__main__":
    main()
