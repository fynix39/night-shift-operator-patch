#!/usr/bin/env python3
"""Night Shift Operator - retro-futuristic mission patch.

Pure-stdlib renderer: draws the emblem with span-filled shapes on a
2x supersampled canvas, box-downsamples for antialiasing, and writes
a PNG with a hand-rolled encoder. Lettering is a vector stroke font
drawn along arcs, so no font files or third-party libraries are
needed and the output is byte-for-byte deterministic.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersample factor
W = 1024 * SS
H = 1024 * SS
CX = W / 2.0
CY = H / 2.0

# Mid-century screen-print palette.
NAVY_DEEP = (8, 24, 43)
NAVY = (16, 42, 68)
NAVY_MID = (23, 58, 88)
TEAL = (27, 127, 122)
TEAL_DARK = (13, 74, 78)
ORANGE = (232, 106, 44)
ORANGE_DARK = (196, 74, 28)
CREAM = (244, 230, 196)
CREAM_DIM = (222, 199, 152)
INK = (10, 26, 44)

buf = bytearray(W * H * 3)


def span(y, x0, x1, color):
    """Fill one horizontal run [x0, x1) on row y."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W, int(x1))
    if x1 <= x0:
        return
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0) * 3] = bytes(color) * (x1 - x0)


def fill_all(color):
    buf[:] = bytes(color) * (W * H)


def circle(cx, cy, r, color):
    r = float(r)
    y0 = max(0, int(cy - r))
    y1 = min(H - 1, int(cy + r))
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        d2 = r * r - dy * dy
        if d2 < 0:
            continue
        dx = math.sqrt(d2)
        span(y, cx - dx, cx + dx, color)


def ring(cx, cy, r_out, r_in, color):
    """Annulus: outer circle minus inner circle, row by row."""
    y0 = max(0, int(cy - r_out))
    y1 = min(H - 1, int(cy + r_out))
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        d2 = r_out * r_out - dy * dy
        if d2 < 0:
            continue
        dxo = math.sqrt(d2)
        d2i = r_in * r_in - dy * dy
        if d2i <= 0:
            span(y, cx - dxo, cx + dxo, color)
        else:
            dxi = math.sqrt(d2i)
            span(y, cx - dxo, cx - dxi, color)
            span(y, cx + dxi, cx + dxo, color)


def polygon(points, color):
    """Scanline polygon fill (even-odd)."""
    ys = [p[1] for p in points]
    y0 = max(0, int(min(ys)))
    y1 = min(H - 1, int(max(ys)))
    n = len(points)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        nodes = []
        for i in range(n):
            x1, yy1 = points[i]
            x2, yy2 = points[(i + 1) % n]
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                nodes.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, nodes[i], nodes[i + 1], color)


def segment(p1, p2, width, color):
    """Thick line segment with round caps."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length == 0:
        circle(x1, y1, width / 2.0, color)
        return
    nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
    circle(x1, y1, width / 2.0, color)
    circle(x2, y2, width / 2.0, color)


def polyline(points, width, color):
    for a, b in zip(points, points[1:]):
        segment(a, b, width, color)


def arc_points(cx, cy, rx, ry, a0, a1, steps=64, rot=0.0):
    pts = []
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    return pts


def rounded_rect(x0, y0, x1, y1, r, color):
    polygon([(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
             (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)], color)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x1 - r, y1 - r), (x0 + r, y1 - r)):
        circle(cx, cy, r, color)


def star4(cx, cy, r, color, waist=0.22):
    """Four-point sparkle star."""
    w = r * waist
    polygon([(cx, cy - r), (cx + w, cy - w), (cx + r, cy), (cx + w, cy + w),
             (cx, cy + r), (cx - w, cy + w), (cx - r, cy), (cx - w, cy - w)],
            color)


def star5(cx, cy, r, color, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * 0.45
        a = rot + i * math.pi / 5
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    polygon(pts, color)


# ----------------------------------------------------------------------
# Vector stroke font. Glyphs live in a 0.7 x 1.0 box, y up.
# Each glyph is a list of strokes; each stroke is a list of (x, y).
# ----------------------------------------------------------------------
def _arc(cx, cy, rx, ry, a0, a1, steps=14):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
             cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
            for i in range(steps + 1)]


GLYPHS = {
    'A': [[(0, 0), (0.35, 1), (0.7, 0)], [(0.13, 0.34), (0.57, 0.34)]],
    'E': [[(0.62, 1), (0, 1), (0, 0), (0.62, 0)], [(0, 0.52), (0.52, 0.52)]],
    'F': [[(0.62, 1), (0, 1), (0, 0)], [(0, 0.52), (0.52, 0.52)]],
    'G': [_arc(0.35, 0.5, 0.35, 0.5, math.radians(55), math.radians(360)),
          [(0.36, 0.44), (0.7, 0.44), (0.7, 0.12)]],
    'H': [[(0, 0), (0, 1)], [(0.7, 0), (0.7, 1)], [(0, 0.5), (0.7, 0.5)]],
    'I': [[(0.35, 0), (0.35, 1)], [(0.08, 1), (0.62, 1)],
          [(0.08, 0), (0.62, 0)]],
    'M': [[(0, 0), (0, 1), (0.35, 0.38), (0.7, 1), (0.7, 0)]],
    'N': [[(0, 0), (0, 1), (0.7, 0), (0.7, 1)]],
    'O': [_arc(0.35, 0.5, 0.35, 0.5, 0, 2 * math.pi, 28)],
    'P': [[(0, 0), (0, 1), (0.42, 1)] + _arc(0.42, 0.76, 0.26, 0.24,
                                            math.pi / 2, -math.pi / 2, 12)
          + [(0, 0.52)]],
    'R': [[(0, 0), (0, 1), (0.42, 1)] + _arc(0.42, 0.76, 0.26, 0.24,
                                            math.pi / 2, -math.pi / 2, 12)
          + [(0, 0.52)], [(0.32, 0.52), (0.7, 0)]],
    'S': [[(0.62, 0.86), (0.45, 1), (0.2, 0.98), (0.06, 0.82), (0.1, 0.64),
           (0.3, 0.54), (0.55, 0.44), (0.66, 0.3), (0.58, 0.12),
           (0.34, 0.0), (0.12, 0.04), (0.02, 0.16)]],
    'T': [[(0, 1), (0.7, 1)], [(0.35, 1), (0.35, 0)]],
    'U': [[(0, 1), (0, 0.3)] + _arc(0.35, 0.3, 0.35, 0.3, math.pi,
                                     2 * math.pi, 14) + [(0.7, 1)]],
    ' ': [],
}


def draw_glyph(ch, center, tangent, up, height, color, weight):
    """Draw one glyph; tangent/up are unit vectors, height in pixels."""
    width = height * 0.7
    for stroke in GLYPHS[ch]:
        pts = []
        for gx, gy in stroke:
            lx = (gx - 0.35) / 0.7 * width
            ly = (gy - 0.5) * height
            pts.append((center[0] + tangent[0] * lx + up[0] * ly,
                        center[1] + tangent[1] * lx + up[1] * ly))
        if len(pts) == 1:
            circle(pts[0][0], pts[0][1], weight / 2, color)
        else:
            polyline(pts, weight, color)


def curved_text(text, radius, height, color, weight, top=True,
                span_deg=None):
    """Lettering along a circular arc, centred on the vertical axis."""
    n = len(text)
    # Angular pitch from the letter height so spacing stays even.
    pitch = (height * 0.92) / radius
    if span_deg is not None:
        pitch = math.radians(span_deg) / max(1, n - 1) if n > 1 else 0
    for i, ch in enumerate(text):
        a = (i - (n - 1) / 2.0) * pitch
        if top:
            center = (CX + radius * math.sin(a), CY - radius * math.cos(a))
            tangent = (math.cos(a), math.sin(a))
            up = (math.sin(a), -math.cos(a))
        else:
            center = (CX + radius * math.sin(a), CY + radius * math.cos(a))
            tangent = (math.cos(a), -math.sin(a))
            up = (-math.sin(a), -math.cos(a))
        if ch != ' ':
            draw_glyph(ch, center, tangent, up, height, color, weight)


def s(v):
    """Scale a design coordinate (1024 space) to canvas pixels."""
    return v * SS


def draw():
    fill_all(NAVY_DEEP)

    # --- patch body -------------------------------------------------
    circle(CX, CY, s(492), ORANGE_DARK)          # merrowed edge
    circle(CX, CY, s(478), ORANGE)
    circle(CX, CY, s(452), CREAM)                # lettering band
    circle(CX, CY, s(348), NAVY)                 # inner field

    # --- sky: screen-print bands inside the field -------------------
    # Horizontal strata, clipped later by re-laying the band.
    band_colors = [NAVY_MID, NAVY, NAVY_MID, NAVY, TEAL_DARK]
    y = CY - s(348)
    band_h = s(348) * 2 / len(band_colors)
    for i, col in enumerate(band_colors):
        yy0 = int(y + i * band_h)
        yy1 = int(y + (i + 1) * band_h)
        for row in range(max(0, yy0), min(H, yy1)):
            span(row, CX - s(348), CX + s(348), col)

    # --- crescent moon, upper right ---------------------------------
    # Crescent as a true two-circle intersection polygon, so no cut
    # disc shows against the banded sky. Bulge faces left.
    mx, my, mr = CX - s(222), CY - s(196), s(80)
    ix, iy, ir = mx + s(44), my - s(14), mr * 0.86
    dx, dy = ix - mx, iy - my
    d = math.hypot(dx, dy)
    a = (mr * mr - ir * ir + d * d) / (2 * d)
    h = math.sqrt(max(0.0, mr * mr - a * a))
    px, py = mx + a * dx / d, my + a * dy / d
    p_top = (px - h * dy / d, py + h * dx / d)
    p_bot = (px + h * dy / d, py - h * dx / d)
    if p_top[1] > p_bot[1]:
        p_top, p_bot = p_bot, p_top

    def arc_between(cx, cy, r, p_from, p_to, through_left):
        a0 = math.atan2(p_from[1] - cy, p_from[0] - cx)
        a1 = math.atan2(p_to[1] - cy, p_to[0] - cx)
        # Walk from a0 to a1 the way that passes angle pi (left)
        # when through_left, else the short way back.
        while a1 - a0 > math.pi:
            a1 -= 2 * math.pi
        while a1 - a0 < -math.pi:
            a1 += 2 * math.pi
        if through_left and not (a0 < math.pi < a1 or a1 < -math.pi < a0
                                 or a0 > -math.pi and a1 < a0):
            a1 += 2 * math.pi if a1 < a0 else -2 * math.pi
        return arc_points(cx, cy, r, r, a0, a1, 56)

    outer = arc_between(mx, my, mr, p_top, p_bot, True)
    inner = arc_between(ix, iy, ir, p_bot, p_top, False)
    polygon(outer + inner, ORANGE)

    # --- stars --------------------------------------------------------
    star4(CX + s(252), CY - s(172), s(20), CREAM)
    star4(CX - s(96), CY - s(286), s(20), CREAM)
    star4(CX + s(262), CY - s(64), s(24), CREAM)
    star4(CX - s(272), CY - s(58), s(20), ORANGE)
    circle(CX - s(268), CY - s(96), s(9), CREAM)
    circle(CX + s(96), CY - s(292), s(8), CREAM)
    circle(CX + s(286), CY - s(168), s(8), CREAM)

    # --- orbit swoosh behind the operator ---------------------------
    orbit = arc_points(CX, CY - s(6), s(318), s(118),
                       math.radians(168), math.radians(392), 72,
                       rot=math.radians(-14))
    polyline(orbit, s(13), TEAL)
    circle(orbit[-1][0], orbit[-1][1], s(21), CREAM)
    circle(orbit[-1][0], orbit[-1][1], s(12), ORANGE)

    # --- operator bust ------------------------------------------------
    # Shoulders / flight jacket.
    polygon([(CX - s(212), CY + s(348)), (CX - s(206), CY + s(168)),
             (CX - s(96), CY + s(96)), (CX + s(96), CY + s(96)),
             (CX + s(206), CY + s(168)), (CX + s(212), CY + s(348))],
            ORANGE)
    # Jacket shading wedge + centre zip.
    polygon([(CX + s(40), CY + s(110)), (CX + s(206), CY + s(168)),
             (CX + s(212), CY + s(348)), (CX + s(40), CY + s(348))],
            ORANGE_DARK)
    segment((CX, CY + s(128)), (CX, CY + s(348)), s(12), INK)
    # Collar.
    polygon([(CX - s(96), CY + s(96)), (CX, CY + s(168)),
             (CX + s(96), CY + s(96)), (CX + s(62), CY + s(74)),
             (CX, CY + s(128)), (CX - s(62), CY + s(74))], CREAM)
    # Chest badge: crescent disc.
    circle(CX - s(112), CY + s(226), s(38), CREAM)
    circle(CX - s(112), CY + s(226), s(30), NAVY)
    circle(CX - s(120), CY + s(218), s(19), ORANGE)
    circle(CX - s(108), CY + s(210), s(16), NAVY)
    # Console lights on the chest.
    for i, col in enumerate((TEAL, CREAM, TEAL)):
        circle(CX + s(84) + i * s(40), CY + s(226), s(13), col)

    # Neck ring.
    rounded_rect(CX - s(58), CY + s(52), CX + s(58), CY + s(104),
                 s(18), TEAL_DARK)

    # Helmet dome.
    circle(CX, CY - s(58), s(158), CREAM)
    polygon([(CX - s(158), CY - s(58)), (CX + s(158), CY - s(58)),
             (CX + s(140), CY + s(74)), (CX - s(140), CY + s(74))], CREAM)
    # Dome shade stripe.
    polyline(arc_points(CX, CY - s(58), s(138), s(138),
                        math.radians(196), math.radians(300), 40),
             s(16), CREAM_DIM)
    # Ear pods.
    circle(CX - s(152), CY - s(6), s(34), TEAL)
    circle(CX + s(152), CY - s(6), s(34), TEAL)
    circle(CX - s(152), CY - s(6), s(16), ORANGE)
    circle(CX + s(152), CY - s(6), s(16), ORANGE)

    # Visor.
    rounded_rect(CX - s(116), CY - s(138), CX + s(116), CY + s(38),
                 s(64), NAVY_DEEP)
    # Visor glass sweep.
    polygon([(CX - s(88), CY - s(120)), (CX - s(30), CY - s(128)),
             (CX - s(74), CY + s(16)), (CX - s(104), CY + s(2))], NAVY_MID)
    # Eyes: two bold glowing arcs.
    polyline(arc_points(CX - s(52), CY - s(52), s(30), s(24),
                        math.radians(195), math.radians(345), 24),
             s(15), ORANGE)
    polyline(arc_points(CX + s(52), CY - s(52), s(30), s(24),
                        math.radians(195), math.radians(345), 24),
             s(15), ORANGE)
    # Mouth: small status line with a pulse.
    polyline([(CX - s(46), CY + s(6)), (CX - s(16), CY + s(6)),
              (CX - s(4), CY - s(12)), (CX + s(10), CY + s(18)),
              (CX + s(20), CY + s(6)), (CX + s(46), CY + s(6))],
             s(10), TEAL)

    # Antenna with a star tip.
    segment((CX + s(104), CY - s(178)), (CX + s(150), CY - s(252)),
            s(11), CREAM)
    star5(CX + s(158), CY - s(268), s(30), ORANGE)

    # --- re-lay the lettering band over scene overflow --------------
    ring(CX, CY, s(452), s(348), CREAM)
    ring(CX, CY, s(478), s(452), ORANGE)
    ring(CX, CY, s(492), s(478), ORANGE_DARK)
    # Thin rules framing the band.
    ring(CX, CY, s(444), s(436), NAVY)
    ring(CX, CY, s(362), s(354), NAVY)

    # Stitching dashes just inside the merrowed edge.
    for i in range(72):
        a = i * 2 * math.pi / 72
        if i % 2 == 0:
            p1 = (CX + s(484) * math.cos(a), CY + s(484) * math.sin(a))
            a2 = a + 2 * math.pi / 72 * 0.62
            p2 = (CX + s(484) * math.cos(a2), CY + s(484) * math.sin(a2))
            segment(p1, p2, s(6), CREAM)

    # --- lettering ----------------------------------------------------
    curved_text("NIGHT SHIFT", s(400), s(63), INK, s(13.5), top=True)
    curved_text("AUTONOMOUS OPERATOR", s(400), s(53), INK, s(11.5),
                top=False)
    # Side separator stars.
    star5(CX - s(400), CY, s(26), ORANGE_DARK)
    star5(CX + s(400), CY, s(26), ORANGE_DARK)


def downsample():
    """2x2 box average from the supersampled canvas to 1024x1024."""
    out = bytearray(1024 * 1024 * 3)
    src = buf
    row = W * 3
    for y in range(1024):
        base0 = (2 * y) * row
        base1 = base0 + row
        obase = y * 1024 * 3
        for x in range(1024):
            i0 = base0 + x * 6
            i1 = base1 + x * 6
            o = obase + x * 3
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1]
                          + src[i1 + 4] + 2) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2]
                          + src[i1 + 5] + 2) >> 2
    return bytes(out)


def png_bytes(rgb, width=1024, height=1024):
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes(downsample())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
