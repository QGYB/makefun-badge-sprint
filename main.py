"""Render the FIRST NOTE passport presentation with Python's standard library."""

from functools import lru_cache
from math import atan2, ceil, cos, hypot, sin, tau
from pathlib import Path
import struct
import zlib


SIZE = 1024
SS = 3
ROOT = Path(__file__).resolve().parent


def midpoint(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def quadratic(start, control, end, tolerance):
    # Subdivide until the curve's midpoint is near the chord midpoint.
    left, right = midpoint(start, control), midpoint(control, end)
    center = midpoint(left, right)
    chord = midpoint(start, end)
    if hypot(center[0] - chord[0], center[1] - chord[1]) <= tolerance:
        yield end
    else:
        yield from quadratic(start, left, center, tolerance)
        yield from quadratic(center, right, end, tolerance)


class TrueType:
    """Read unhinted TrueType outlines and horizontal metrics."""

    def __init__(self, path):
        self.data = path.read_bytes()
        self.tables = {}
        for index in range(self.read("H", 4)[0]):
            tag, _, offset, _ = self.read("4sIII", 12 + 16 * index)
            self.tables[tag] = offset
        head = self.tables[b"head"]
        self.units = self.read("H", head + 18)[0]
        count = self.read("H", self.tables[b"maxp"] + 4)[0]
        short = self.read("h", head + 50)[0] == 0
        locations = self.read(f"{count + 1}{'H' if short else 'I'}", self.tables[b"loca"])
        self.locations = [offset * (2 if short else 1) for offset in locations]
        metrics = self.read("H", self.tables[b"hhea"] + 34)[0]
        self.advances = self.read("Hh" * metrics, self.tables[b"hmtx"])[::2]
        cmap = self.tables[b"cmap"]
        candidates = []
        for index in range(self.read("H", cmap + 2)[0]):
            platform, encoding, offset = self.read("HHI", cmap + 4 + index * 8)
            if platform == 0 or (platform == 3 and encoding in (1, 10)):
                fmt = self.read("H", cmap + offset)[0]
                if fmt in (4, 12):
                    candidates.append((fmt, cmap + offset))
        self.cmap_format, self.cmap = max(candidates)

    def read(self, fmt, offset):
        return struct.unpack_from(">" + fmt, self.data, offset)

    @lru_cache(maxsize=None)
    def glyph(self, char):
        code = ord(char)
        base = self.cmap
        if self.cmap_format == 12:
            low, high = 0, self.read("I", base + 12)[0]
            while low < high:
                middle = (low + high) // 2
                first, last, glyph = self.read("III", base + 16 + 12 * middle)
                if code < first:
                    high = middle
                elif code > last:
                    low = middle + 1
                else:
                    return glyph + code - first
            return 0

        count = self.read("H", base + 6)[0] // 2
        for index in range(count):
            end = self.read("H", base + 14 + index * 2)[0]
            if code > end:
                continue
            start, = self.read("H", base + 16 + count * 2 + index * 2)
            if code < start:
                break
            delta, = self.read("h", base + 16 + count * 4 + index * 2)
            slot = base + 16 + count * 6 + index * 2
            offset, = self.read("H", slot)
            if offset:
                mapped, = self.read("H", slot + offset + (code - start) * 2)
                return (mapped + delta) & 65535 if mapped else 0
            return (code + delta) & 65535
        return 0

    def advance(self, glyph):
        return self.advances[min(glyph, len(self.advances) - 1)]

    @lru_cache(maxsize=None)
    def outlines(self, glyph):
        if self.locations[glyph] == self.locations[glyph + 1]:
            return []
        offset = self.tables[b"glyf"] + self.locations[glyph]
        count, = self.read("h", offset)
        cursor = offset + 10
        if count < 0:
            return self.components(cursor)
        if count == 0:
            return []

        ends = self.read(f"{count}H", cursor)
        cursor += 2 * count
        cursor += 2 + self.read("H", cursor)[0]
        flags = []
        while len(flags) <= ends[-1]:
            flag = self.data[cursor]
            cursor += 1
            repeat = 1
            if flag & 8:
                repeat += self.data[cursor]
                cursor += 1
            flags.extend([flag] * repeat)

        axes = []
        for short, same in ((2, 16), (4, 32)):
            coordinates = []
            value = 0
            for flag in flags:
                if flag & short:
                    value += self.data[cursor] * (1 if flag & same else -1)
                    cursor += 1
                elif not flag & same:
                    value += self.read("h", cursor)[0]
                    cursor += 2
                coordinates.append(value)
            axes.append(coordinates)
        points = [(x, y, bool(flag & 1)) for x, y, flag in zip(*axes, flags)]
        return [points[start:end + 1] for start, end in zip((0, *(e + 1 for e in ends)), ends)]

    def components(self, cursor):
        result = []
        flags = 32
        while flags & 32:
            flags, glyph = self.read("HH", cursor)
            cursor += 4
            words = bool(flags & 1)
            xy = bool(flags & 2)
            fmt = ("hh" if xy else "HH") if words else ("bb" if xy else "BB")
            first, second = self.read(fmt, cursor)
            cursor += struct.calcsize(fmt)
            a, b, c, d = 1, 0, 0, 1
            if flags & 8:
                a = d = self.read("h", cursor)[0] / 16384
                cursor += 2
            elif flags & 64:
                a, d = (value / 16384 for value in self.read("hh", cursor))
                cursor += 4
            elif flags & 128:
                a, b, c, d = (value / 16384 for value in self.read("hhhh", cursor))
                cursor += 8
            parts = [
                [(a * x + c * y, b * x + d * y, on) for x, y, on in contour]
                for contour in self.outlines(glyph)
            ]
            if xy:
                dx, dy = first, second
                if flags & 2048:
                    dx, dy = a * dx + c * dy, b * dx + d * dy
            else:
                parent = [point for contour in result for point in contour][first]
                child = [point for contour in parts for point in contour][second]
                dx, dy = parent[0] - child[0], parent[1] - child[1]
            result.extend([(x + dx, y + dy, on) for x, y, on in contour] for contour in parts)
        return result

    @lru_cache(maxsize=None)
    def paths(self, glyph, size):
        scale = size / self.units
        paths = []
        for outline in self.outlines(glyph):
            points = [((x * scale, -y * scale), on) for x, y, on in outline]
            # Consecutive controls imply an on-curve point between them.
            expanded = []
            for index, (point, on) in enumerate(points):
                previous, previous_on = points[index - 1]
                if not on and not previous_on:
                    expanded.append((midpoint(previous, point), True))
                expanded.append((point, on))
            start = next(index for index, (_, on) in enumerate(expanded) if on)
            cycle = expanded[start:] + expanded[:start + 1]
            path = [cycle[0][0]]
            index = 1
            while index < len(cycle):
                point, on = cycle[index]
                if on:
                    path.append(point)
                    index += 1
                else:
                    path.extend(quadratic(path[-1], point, cycle[index + 1][0], 0.12))
                    index += 2
            paths.append(path)
        return paths


class Canvas:
    def __init__(self):
        self.side = SIZE * SS
        self.stride = self.side * 3
        self.pixels = bytearray()
        for row in range(self.side):
            shade = row * 12 // self.side
            self.pixels.extend(bytes((8 + shade // 3, 17 + shade // 2, 31 + shade)) * self.side)

    def span(self, row, left, right, color):
        x0 = max(0, ceil(left - 0.5))
        x1 = min(self.side, ceil(right - 0.5))
        if x0 < x1:
            start = row * self.stride + x0 * 3
            self.pixels[start:start + (x1 - x0) * 3] = color * (x1 - x0)

    def fill(self, contours, color):
        crossings = {}
        for contour in contours:
            loop = [(x * SS, y * SS) for x, y in contour]
            for (x0, y0), (x1, y1) in zip(loop, loop[1:] + loop[:1]):
                if y0 == y1:
                    continue
                direction = 1 if y0 < y1 else -1
                low, high = sorted((y0, y1))
                slope = (x1 - x0) / (y1 - y0)
                for row in range(max(0, ceil(low - 0.5)), min(self.side, ceil(high - 0.5))):
                    x = x0 + (row + 0.5 - y0) * slope
                    crossings.setdefault(row, []).append((x, direction))
        for row, hits in crossings.items():
            winding = 0
            for x, direction in sorted(hits):
                if not winding:
                    left = x
                winding += direction
                if not winding:
                    self.span(row, left, x, color)

    def rect(self, x, y, width, height, color):
        for row in range(max(0, ceil(y * SS - 0.5)), min(self.side, ceil((y + height) * SS - 0.5))):
            self.span(row, x * SS, (x + width) * SS, color)

    def ellipse(self, x, y, rx, ry, color, angle=0):
        steps = max(28, min(360, ceil(max(rx, ry) * 3)))
        c, s = cos(angle), sin(angle)
        points = []
        for index in range(steps):
            phase = tau * index / steps
            u, v = rx * cos(phase), ry * sin(phase)
            points.append((x + u * c - v * s, y + u * s + v * c))
        self.fill([points], color)

    def line(self, x0, y0, x1, y1, width, color):
        angle = atan2(y1 - y0, x1 - x0)
        dx, dy = -sin(angle) * width / 2, cos(angle) * width / 2
        self.fill([[(x0 + dx, y0 + dy), (x1 + dx, y1 + dy),
                    (x1 - dx, y1 - dy), (x0 - dx, y0 - dy)]], color)

    def frame(self, x, y, width, height, weight, color):
        self.rect(x, y, width, weight, color)
        self.rect(x, y + height - weight, width, weight, color)
        self.rect(x, y, weight, height, color)
        self.rect(x + width - weight, y, weight, height, color)

    def text(self, font, label, size, x, y, color, align="left", tracking=0, angle=0):
        glyphs = [font.glyph(char) for char in label]
        if any(glyph == 0 for glyph in glyphs):
            raise ValueError(f"Missing glyph in {label!r}")
        advances = [font.advance(glyph) * size / font.units for glyph in glyphs]
        width = sum(advances) + tracking * (len(glyphs) - 1)
        cursor = {"left": 0, "center": -width / 2, "right": -width}[align]
        c, s = cos(angle), sin(angle)
        for glyph, advance in zip(glyphs, advances):
            self.fill([
                [(x + (u + cursor) * c - v * s, y + (u + cursor) * s + v * c)
                 for u, v in path]
                for path in font.paths(glyph, size)
            ], color)
            cursor += advance + tracking

    def arc_text(self, font, label, size, x, y, radius, color, tracking, lower=False):
        widths = [font.advance(font.glyph(char)) * size / font.units for char in label]
        cursor = -(sum(widths) + tracking * (len(label) - 1)) / 2
        direction = -1 if lower else 1
        for char, width in zip(label, widths):
            angle = (cursor + width / 2) / radius
            self.text(font, char, size, x + radius * sin(angle),
                      y - direction * radius * cos(angle), color,
                      align="center", angle=direction * angle)
            cursor += width + tracking

    def png(self):
        # Box-filter the supersampled RGB buffer into filter-0 PNG scanlines.
        scanlines = bytearray()
        for y in range(SIZE):
            rows = [y * SS * self.stride + row * self.stride for row in range(SS)]
            scanlines.append(0)
            for x in range(SIZE):
                offset = x * SS * 3
                for channel in range(3):
                    first, second, third = (row + offset + channel for row in rows)
                    p = self.pixels
                    total = (p[first] + p[first + 3] + p[first + 6]
                             + p[second] + p[second + 3] + p[second + 6]
                             + p[third] + p[third + 3] + p[third + 6])
                    scanlines.append((total + 4) // 9)
        return (b"\x89PNG\r\n\x1a\n"
                + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(scanlines, 9))
                + chunk(b"IEND", b""))


def chunk(kind, data):
    payload = kind + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload))


GOLD = bytes.fromhex("f8d48a")
GOLD_LIGHT = bytes.fromhex("ffeabb")
INK = bytes.fromhex("fff5e3")
MUTED = bytes.fromhex("b9cbe1")
EDGE = bytes.fromhex("344b65")
LEADER = bytes.fromhex("af8c54")


def draw_seal(canvas, bold):
    x, y = 512, 337
    for radius, color in (
        (222, GOLD), (220, bytes.fromhex("10213a")),
        (213, LEADER), (212, bytes.fromhex("14263f")),
        (169, LEADER), (168, bytes.fromhex("0c1a2e")),
    ):
        canvas.ellipse(x, y, radius, radius, color)
    canvas.arc_text(bold, "SOUNDCHECK", 22, x, y, 181, GOLD, 4.5)
    canvas.text(bold, "FIRST NOTE", 47, x, 410, GOLD_LIGHT, "center", 0.5)
    canvas.arc_text(bold, "PRELUDE EDITION", 16, x, y, 199, GOLD, 2.5, lower=True)
    for mark_x in (319, 705):
        canvas.fill([[(mark_x, 330), (mark_x + 6, 337),
                      (mark_x, 344), (mark_x - 6, 337)]], GOLD)

    # Draw a single eighth note with a curved flag.
    canvas.ellipse(489, 325, 38, 24, GOLD, -0.37)
    canvas.rect(514, 198, 12, 123, GOLD)
    flag = [(514, 197)]
    flag.extend(quadratic(flag[-1], (526, 222), (554, 235), 0.12))
    flag.extend(quadratic(flag[-1], (586, 255), (552, 287), 0.12))
    flag.extend(quadratic(flag[-1], (568, 256), (541, 250), 0.12))
    flag.extend(quadratic(flag[-1], (529, 245), (519, 232), 0.12))
    canvas.fill([flag], GOLD)


def callout(canvas, bold, label, x, baseline, tip_x, tip_y):
    canvas.text(bold, label, 16, x, baseline, MUTED, tracking=1.4)
    width = sum(bold.advance(bold.glyph(char)) for char in label) * 16 / bold.units
    start = x + width + (len(label) - 1) * 1.4 + 12
    canvas.line(start, baseline - 5, tip_x, baseline - 5, 1, LEADER)
    canvas.line(tip_x, baseline - 5, tip_x, tip_y, 1, LEADER)
    canvas.ellipse(tip_x, tip_y, 2.4, 2.4, GOLD)


def treble_clef(canvas):
    # Centerline of a treble clef, with its curl centered on the G line.
    path = [(493, 825)]
    for control, end in (
        ((486, 831), (478, 823)), ((467, 809), (485, 794)),
        ((510, 775), (501, 750)), ((495, 750), (490, 770)),
        ((486, 786), (499, 826)), ((506, 848), (492, 850)),
        ((483, 850), (483, 842)),
    ):
        path.extend(quadratic(path[-1], control, end, 0.45))
    curl = [(482, 813)]
    for control, end in (
        ((478, 804), (488, 800)), ((500, 796), (505, 807)),
        ((512, 823), (493, 825)),
    ):
        curl.extend(quadratic(curl[-1], control, end, 0.45))
    for stroke in (path, curl):
        for (x0, y0), (x1, y1) in zip(stroke, stroke[1:]):
            canvas.line(x0, y0, x1, y1, 3, INK)
            canvas.ellipse(x1, y1, 1.5, 1.5, INK)
    canvas.ellipse(484, 842, 4.5, 4.5, INK)


def draw_melody(canvas, bold):
    bottom = 823
    for line in range(5):
        canvas.rect(466, bottom - line * 18 - 0.65, 462, 1.3, MUTED)
    treble_clef(canvas)
    melody = ("C4", "E4", "G4", "A4", "G4", "E4", "D4", "C5")
    steps = (-2, 0, 2, 3, 2, 0, -1, 5)
    notes = [(548 + index * 51, bottom - step * 9) for index, step in enumerate(steps)]
    canvas.rect(notes[0][0] - 15, notes[0][1] - 0.8, 30, 1.6, MUTED)
    for (x, y), name in zip(notes, melody):
        canvas.ellipse(x, y, 10, 7, INK, -0.30)
        canvas.text(bold, name, 26, x, 891, INK, "center")
    for (left_x, left_y), (right_x, right_y) in zip(notes[::2], notes[1::2]):
        # Follow the pitches while keeping steep intervals from tilting the beams.
        tilt = max(-9, min(9, right_y - left_y))
        beam_left = min(left_y - 32, right_y - 32 - tilt)
        beam_right = beam_left + tilt
        canvas.line(left_x + 8, left_y - 2, left_x + 8, beam_left, 2.6, INK)
        canvas.line(right_x + 8, right_y - 2, right_x + 8, beam_right, 2.6, INK)
        canvas.line(left_x + 7, beam_left, right_x + 9, beam_right, 4.3, INK)
    canvas.rect(927, 751, 1.5, 72, MUTED)


def render():
    regular = TrueType(ROOT / "assets/DejaVuSans.ttf")
    bold = TrueType(ROOT / "assets/DejaVuSans-Bold.ttf")
    canvas = Canvas()
    canvas.frame(28, 28, 968, 968, 1.2, EDGE)
    canvas.text(bold, "DETAIL PASSPORT", 22, 67, 74, INK, tracking=2.3)
    canvas.text(regular, "—  SYMPHONY Prelude", 22, 957, 74, MUTED, "right")
    canvas.rect(67, 94, 890, 1, EDGE)
    draw_seal(canvas, bold)

    canvas.frame(67, 594, 890, 339, 1.2, EDGE)
    canvas.rect(67, 594, 890, 3, LEADER)
    canvas.rect(431, 623, 1.2, 282, EDGE)
    callout(canvas, bold, "ENTRANT NAME", 92, 649, 280, 670)
    canvas.text(bold, "Sage Raven", 45, 92, 722, INK)
    canvas.rect(92, 753, 310, 1, EDGE)
    callout(canvas, bold, "PRELUDE PASS", 92, 790, 278, 809)
    number = "№ 114984" if bold.glyph("№") else "No. 114984"
    canvas.text(bold, number, 44, 92, 862, GOLD_LIGHT)
    callout(canvas, bold, "PERSONAL MELODY", 466, 649, 709, 731)
    draw_melody(canvas, bold)

    canvas.text(regular, "FIRST NOTE · Earned on Soundcheck", 19, 512, 969, MUTED, "center")
    return canvas.png()


def main():
    png = render()
    if len(png) > 1_048_576:
        raise ValueError("Rendered PNG exceeds the 1 MiB limit")
    target = Path("/output/entry.png")
    try:
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(png)
    except OSError:
        target = Path("output/entry.png")
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(png)
    print(f"{target} ({SIZE} × {SIZE}, {len(png):,} bytes)")


if __name__ == "__main__":
    main()
