#!/usr/bin/env python3
"""Lettering in pictures, redrawn in English from the player's own ROM: logos, narration, character cards, cast roll. A build step; same file in bof1 and bof2.

    /usr/bin/python3 -I tools/gfx/pictures.py       # build/gfx/redrawn/*.png, each before and after, without making a ROM

The words are in src/gfx/lettering.json, and for BoF2's cast roll in src/gfx/cast.tsv. What is drawn keeps to the picture's own palette and tiles.
"""
import csv
import json
import struct
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import dump  # noqa: E402
import game  # noqa: E402
from lettering import SCALE, curve, mask  # noqa: E402

BUS = 0x08000000
WORDS = json.loads((game.REPO / 'src/gfx/lettering.json').read_text())
FONT = game.REPO / 'src/font'
RGB = tuple[int, int, int]


# --- tiles and palettes -------------------------------------------------------------------------------------------------------

def colours(rom: bytes, at: int, count: int = 256) -> list[RGB]:
    return [tuple((c >> s & 31) * 255 // 31 for s in (0, 5, 10)) for c in struct.unpack_from(f'<{count}H', rom, at)]


def squeeze(data: bytes) -> bytes:
    """BIOS LZ77, safe to unpack into video memory (never copies from one byte back)."""
    out, seen, i = bytearray(b'\x10' + len(data).to_bytes(3, 'little')), {}, 0
    while i < len(data):
        flag_at, flags = len(out), 0
        out.append(0)
        for bit in range(8):
            if i >= len(data):
                break
            best, back = 0, 0
            for j in reversed(seen.get(data[i:i + 3], ())):
                if i - j > 4096:
                    break
                if i - j < 2:
                    continue
                n = 3
                while n < 18 and i + n < len(data) and data[j + n] == data[i + n]:
                    n += 1
                if n > best:
                    best, back = n, i - j
                    if n == 18:
                        break
            step = best if best >= 3 and i + 3 <= len(data) else 1
            if step > 1:
                flags |= 0x80 >> bit
                out += bytes(((step - 3) << 4 | (back - 1) >> 8, (back - 1) & 255))
            else:
                out.append(data[i])
            for k in range(i, i + step):
                seen.setdefault(data[k:k + 3], []).append(k)
            i += step
        out[flag_at] = flags
    return bytes(out.ljust(-(-len(out) // 4) * 4, b'\0'))


class Canvas:
    """A picture of 256 colours that lies in memory as blocks of tiles: (x, y, width, height, offset of its first tile, bytes from one row of tiles to the next)."""

    def __init__(self, data: bytes, blocks, palette: list[RGB], size: tuple[int, int]):
        self.data, self.blocks, self.palette, self.size = bytearray(data), blocks, palette, size
        self.index = Image.new('L', size)
        for x, y, at in self.tiles():
            self.index.paste(Image.frombytes('L', (8, 8), bytes(self.data[at:at + 64])), (x, y))
        self.nearest: dict[RGB, int] = {}

    def tiles(self):
        for x, y, w, h, at, row in self.blocks:
            for ty in range(0, h, 8):
                for tx in range(0, w, 8):
                    yield x + tx, y + ty, at + ty // 8 * row + tx * 8

    def picture(self) -> Image.Image:
        im = Image.new('RGBA', self.size)
        im.putdata([(*self.palette[i], 255) if i else (0, 0, 0, 0) for i in self.index.tobytes()])
        return im

    def put(self, im: Image.Image, only: range) -> bytes:
        """The picture back into tiles. Pixels left alone keep their number; others take the nearest colour of `only`."""
        old, new = self.picture().tobytes(), im.tobytes()
        index = bytearray(self.index.tobytes())
        for i in range(len(index)):
            if new[i * 4:i * 4 + 4] != old[i * 4:i * 4 + 4]:
                c = tuple(new[i * 4:i * 4 + 3])
                if new[i * 4 + 3] < 128:
                    index[i] = 0
                    continue
                if c not in self.nearest:
                    self.nearest[c] = min(only, key=lambda k: sum(w * (a - b) ** 2 for w, a, b in zip((3, 6, 2), self.palette[k], c)))
                index[i] = self.nearest[c]
        self.index = Image.frombytes('L', self.size, bytes(index))
        for x, y, at in self.tiles():
            self.data[at:at + 64] = self.index.crop((x, y, x + 8, y + 8)).tobytes()
        return bytes(self.data)


# --- drawing --------------------------------------------------------------------------------------------------------------------

def down(m: Image.Image) -> Image.Image:
    return m.resize((m.width // SCALE, m.height // SCALE), Image.Resampling.BOX)


def grow(m: Image.Image, r: float) -> Image.Image:
    return m.filter(ImageFilter.MaxFilter(int(r * SCALE) * 2 // 2 | 1))


def ramp(stops: list[tuple[float, RGB]], top, bottom, size: tuple[int, int]) -> Image.Image:
    """Colours running down between two curves."""
    im = Image.new('RGB', size)
    px = im.load()
    for x in range(size[0]):
        a, b = top(x), bottom(x)
        for y in range(size[1]):
            v = min(1, max(0, (y - a) / (b - a)))
            for (p, c), (q, d) in zip(stops, stops[1:]):
                if v <= q:
                    px[x, y] = tuple(round(m + (n - m) * (v - p) / (q - p)) for m, n in zip(c, d))
                    break
    return im


def shape(points, size: tuple[int, int]) -> Image.Image:
    m = Image.new('L', (size[0] * SCALE, size[1] * SCALE))
    ImageDraw.Draw(m).polygon([(x * SCALE, y * SCALE) for x, y in points], fill=255)
    return m


def paint(im: Image.Image, m: Image.Image, fill) -> None:
    small = down(m) if m.width > im.width else m
    im.paste(fill if isinstance(fill, Image.Image) else Image.new('RGB', im.size, fill), (0, 0), small)


def text_mask(size, spot: tuple[float, float], words: str, font: str, points: float) -> Image.Image:
    """Words as a big mask, their middle at spot[0], their foot line at spot[1]."""
    m = Image.new('L', (size[0] * SCALE, size[1] * SCALE))
    ImageDraw.Draw(m).text((spot[0] * SCALE, spot[1] * SCALE), words, font=ImageFont.truetype(str(FONT / font), int(points * SCALE)), fill=255, anchor='ms')
    return m


def arched(size, words: str, face: tuple[str, int], middle: float, wide: float, high: float, line) -> Image.Image:
    """Words as a big mask on the curve `line`: `wide` dots from end to end, capitals `high` dots, the first letter of a word a fifth larger."""
    fonts = [ImageFont.truetype(str(FONT / face[0]), n) for n in (240, 200)]
    for f in fonts:
        f.set_variation_by_axes([face[1]])
    flat, x = Image.new('L', (400 * len(words), 500)), 20.0
    pen = ImageDraw.Draw(flat)
    for word in words.split(' '):
        for i, ch in enumerate(word):
            f = fonts[min(i, 1)]
            pen.text((x, 350), ch, font=f, fill=255, anchor='ls')
            x += f.getlength(ch) + 12
        x += 60
    left, _, right, _ = flat.getbbox()
    _, a, _, b = fonts[1].getbbox('H')
    k = high * SCALE / (b - a)
    flat = flat.crop((left, 0, right, 500)).resize((round(wide * SCALE), round(500 * k)), Image.Resampling.LANCZOS)
    m, start = Image.new('L', (size[0] * SCALE, size[1] * SCALE)), round((middle - wide / 2) * SCALE)
    for i in range(flat.width):
        m.paste(flat.crop((i, 0, i + 1, flat.height)), (start + i, round(line((start + i) / SCALE) * SCALE - 350 * k)))
    return m


def glow(im: Image.Image, middle: tuple[float, float], half: tuple[float, float]) -> None:
    """The inside of a flame: an oval, yellow in the middle, orange at the rim."""
    px = im.load()
    steps = [(0, (255, 248, 120)), (.35, (255, 228, 72)), (.7, (255, 176, 32)), (1, (255, 120, 16))]
    for y in range(int(middle[1] - half[1]), int(middle[1] + half[1]) + 1):
        for x in range(int(middle[0] - half[0]), int(middle[0] + half[0]) + 1):
            far = ((x - middle[0]) / half[0]) ** 2 + ((y - middle[1]) / half[1]) ** 2
            if far < 1:
                (p, c), (q, d) = next(pair for pair in zip(steps, steps[1:]) if far <= pair[1][0])
                px[x, y] = tuple(round(c[i] + (d[i] - c[i]) * (far - p) / (q - p)) for i in range(3))


# small letters, a cell a pixel: 6 rows, a 7th below the line
TINY = {
    'A': '.#.|#.#|#.#|###|#.#|#.#', 'B': '##.|#.#|##.|#.#|#.#|##.', 'C': '.##|#..|#..|#..|#..|.##', 'F': '###|#..|##.|#..|#..|#..', 'G': '.##|#..|#..|#.#|#.#|.##',
    'H': '#.#|#.#|###|#.#|#.#|#.#', 'N': '#..#|##.#|##.#|#.##|#.##|#..#', 'R': '##.|#.#|#.#|##.|#.#|#.#', 'S': '.##|#..|.#.|..#|..#|##.', 'T': '###|.#.|.#.|.#.|.#.|.#.',
    'W': '#...#|#...#|#.#.#|#.#.#|#.#.#|.#.#.',
    'a': '...|...|##.|.##|#.#|.##', 'b': '#..|#..|##.|#.#|#.#|##.', 'c': '..|..|.#|#.|#.|.#', 'd': '..#|..#|.##|#.#|#.#|.##', 'e': '...|...|.#.|###|#..|.##', 'f': '.#|#.|##|#.|#.|#.',
    'g': '...|...|.##|#.#|.##|..#|##.', 'h': '#..|#..|##.|#.#|#.#|#.#', 'i': '#|.|#|#|#|#', 'k': '#..|#..|#.#|##.|##.|#.#', 'l': '#|#|#|#|#|#', 'm': '.....|.....|####.|#.#.#|#.#.#|#.#.#', 'n': '...|...|##.|#.#|#.#|#.#',
    'o': '...|...|.#.|#.#|#.#|.#.', 'p': '...|...|##.|#.#|#.#|##.|#..', 'r': '..|..|##|#.|#.|#.', 's': '..|..|##|#.|.#|##', 't': '#.|#.|##|#.|#.|##', 'u': '...|...|#.#|#.#|#.#|.##',
    'w': '.....|.....|#...#|#.#.#|#.#.#|.#.#.', 'y': '...|...|#.#|#.#|.##|..#|##.', ' ': '.|.|.|.|.|.',
}


def dots(font: dict[str, str], words: str) -> Image.Image:
    rows = [font[c].split('|') for c in words]
    im = Image.new('L', (sum(len(r[0]) + 1 for r in rows) - 1, max(map(len, rows))))
    x = 0
    for r in rows:
        for y, line in enumerate(r):
            for i, c in enumerate(line):
                if c == '#':
                    im.putpixel((x + i, y), 255)
        x += len(r[0]) + 1
    return im


def around(m: Image.Image, corners: bool) -> Image.Image:
    """The mask and the pixels next to it."""
    if corners:
        return m.filter(ImageFilter.MaxFilter(3))
    out = m
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        moved = Image.new('L', m.size)
        moved.paste(m, (x, y))
        out = ImageChops.lighter(out, moved)
    return out


# --- the logos -----------------------------------------------------------------------------------------------------------------

def plate(im, alpha, top, bottom, ends, inside, edge: RGB, light: RGB):
    """A clean plate over the old letters, between two curves; its slanted ends run through `ends`: x at the top left, foot left, foot right, top right."""
    a, b, c, d = ends
    outline = [(x, top(x)) for x in range(a, d + 1)] + [(x, bottom(x)) for x in range(c, b - 1, -1)]
    inner = [(x, top(x) + 1.7) for x in range(a + 2, d - 1)] + [(x, bottom(x) - 1) for x in range(c - 1, b + 1, -1)]
    whole = shape(outline, im.size)
    paint(im, grow(whole, 2.2), edge)
    paint(im, whole, light)
    paint(im, shape(inner, im.size), inside)
    return ImageChops.lighter(alpha, down(grow(whole, 2.2)).point(lambda v: 255 if v > 127 else 0))


def logo_1(rom: bytearray) -> list[tuple[str, Image.Image, Image.Image]]:
    at, row = 0x27B84C, 0x400
    blocks = [(19, 4, 128, 112, 0, row), (147, 4, 96, 96, 0x4000, row), (147, 100, 64, 16, 0x7000, row)]
    c = Canvas(rom[at:at + 0x8000], blocks, colours(rom, 0x28384C), (256, 160))
    old = c.picture()
    im, alpha = old.convert('RGB'), old.getchannel('A')
    size = im.size
    top, foot = curve([(30, 49), (118, 71), (208, 49)]), curve([(46, 103), (118, 98.5), (191, 103)])
    over, under = (lambda x: top(x) - 3.5), (lambda x: foot(x) + 2.5)
    # the flame is whole again where the old letters were
    glow(im, (118, 42.5), (33, 9.5))
    # the subtitle: a blue band with a metal rim that lies on the plate, along its curve, the words in the middle of it
    line, high, up, low = (lambda x: top(x) - 8.2), 9.5, (lambda x: top(x) - 23), (lambda x: top(x) - 4.7)

    def band(d: float) -> Image.Image:
        return shape([(x, up(x) + d) for x in range(44 + d, 193 - d)] + [(x, low(x) - d * .4) for x in range(188 - d, 46 + d, -1)], size)
    rim = grow(band(0), 1.3)
    paint(im, rim, (16, 16, 24))
    alpha = ImageChops.lighter(alpha, down(rim).point(lambda v: 255 if v > 100 else 0))
    paint(im, band(0), ramp([(0, (250, 250, 255)), (1, (140, 140, 176))], up, low, size))
    paint(im, band(2), ramp([(0, (24, 16, 72)), (1, (56, 56, 144))], up, low, size))
    m = grow(arched(size, WORDS['subtitle'], ('Cinzel.ttf', 900), 118, 132, high, line), .25)
    paint(im, grow(m, .9), (8, 4, 32))
    crisp = down(m).point(lambda v: min(255, max(0, (v - 70) * 255 // 115)))
    paint(im, crisp, ramp([(0, (255, 255, 255)), (.6, (240, 244, 255)), (1, (184, 196, 240))], lambda x: line(x) - high, line, size))
    # the plate and the title
    alpha = plate(im, alpha, over, under, (27, 44, 193, 212), ramp([(0, (140, 140, 172)), (.5, (222, 222, 238)), (1, (112, 112, 152))], over, under, size), (16, 16, 24), (250, 250, 255))
    word_of = 'BREATH OF FIRE'
    m = mask(size, word_of, (30.5, 45), (208, 192), top, foot, small={1: .62})
    paint(im, grow(m, 4.4), (56, 40, 72))
    paint(im, grow(m, 2.8), (255, 255, 255))
    paint(im, m, ramp([(0, (255, 240, 0)), (.35, (255, 160, 16)), (.7, (240, 48, 8)), (1, (206, 0, 0))], top, foot, size))
    paint(im, mask(size, word_of, (30.5, 45), (208, 192), top, foot, small={1: .62}, only=1), ramp([(0, (150, 150, 200)), (.45, (104, 104, 176)), (1, (24, 16, 120))], top, foot, size))
    im = im.convert('RGBA')
    im.putalpha(alpha)
    rom[at:at + 0x8000] = c.put(im, range(1, 224))
    # the small title under the plate says the same: gone
    rom[0x283A4C:0x28424C] = bytes(0x800)
    return [('title', old, c.picture())]


def last_1(rom: bytearray) -> list[tuple[str, Image.Image, Image.Image]]:
    """The hero after the end. The line runs over three pieces: 32 dots in front of the picture, the picture, 32 dots behind it."""
    at, row, size = 0x30EB6A, 0x400, (192, 160)
    pieces = [(32, 0, 128, 160, 0, row), (0, 120, 32, 32, 20 * row, row), (160, 120, 32, 32, 20 * row + 4 * 64, row)]
    c = Canvas(rom[at:at + 0x8000], pieces, colours(rom, 0x316B6A), size)
    old = c.picture()
    im, alpha = old.convert('RGB'), old.getchannel('A')
    px, ap = im.load(), alpha.load()
    # take the old letters off: blue or green ink, and the black round it, filled from above and below
    ink = Image.new('L', size)
    ip = ink.load()
    for y in range(129, 151):
        for x in range(size[0]):
            r, g, b = px[x, y]
            if ap[x, y] and b > r + 24 and g + b > 120:
                ip[x, y] = 255
    zone = ink.filter(ImageFilter.MaxFilter(5))
    zp, near = zone.load(), ink.filter(ImageFilter.MaxFilter(3))
    for y in range(129, 151):
        for x in range(size[0]):
            r, g, b = px[x, y]
            if zp[x, y] and max(r, g, b) < 110 or near.getpixel((x, y)):
                ip[x, y] = 255
            if x < 32 or x >= 160:
                ap[x, y] = 0
    clean = im.copy()
    cp = clean.load()
    for x in range(32, 160):
        for y in range(129, 151):
            if ip[x, y]:
                up = next((k for k in range(y, 120, -1) if not ip[x, k]), 125)
                dn = next((k for k in range(y, 159) if not ip[x, k]), 155)
                k = up if y - up <= dn - y else dn
                cp[x, y] = px[x, k]
                ap[x, y] = ap[x, k]
    im = clean
    m = text_mask(size, (96, 146), WORDS['last'], 'CrimsonPro-Black.ttf', 19.5)
    edge = down(grow(m, 3.4)).point(lambda v: 255 if v > 100 else 0)
    paint(im, edge, (0, 0, 8))
    paint(im, m, ramp([(0, (150, 255, 225)), (.35, (48, 255, 190)), (.6, (0, 232, 255)), (1, (0, 104, 255))], lambda _x: 132, lambda _x: 148, size))
    alpha = ImageChops.lighter(alpha, edge)
    im = im.convert('RGBA')
    im.putalpha(alpha)
    rom[at:at + 0x8000] = c.put(im, range(1, 256))
    return [('after-the-end', old, c.picture())]


def logo_2(rom: bytearray, place) -> list[tuple[str, Image.Image, Image.Image]]:
    size = (260, 160)
    c = Canvas(dump.lz77(rom, 0x372FA0, 0x5000)[0], [(4, 40, 256, 80, 0, 0x800)], colours(rom, 0x3759C4), size)
    old = c.picture()
    im, alpha = old.convert('RGB'), old.getchannel('A')
    two = down(shape([(192.5, 0), (192.5, 48), (193, 63), (194.5, 64), (194, 89), (186.5, 90), (186.5, 99), (192, 125), (260, 125), (260, 0)], size)).point(lambda v: 255 if v > 127 else 0)
    top, foot = curve([(15, 48), (110, 64), (186, 56)]), curve([(27, 102), (110, 89), (186, 93)])
    over, under = (lambda x: top(x) - 3.5), (lambda x: foot(x) + 5)
    for x in range(20, 187):                                          # what stood out above the plate, and the subtitle
        for y in range(40, 120):
            if y < over(x) - 1 or y > max(under(x) + 6.2, 100) and 84 <= x <= 156:
                alpha.putpixel((x, y), 0)
    alpha = plate(im, alpha, over, under, (11, 25, 193, 197), ramp([(0, (112, 144, 248)), (.5, (184, 212, 255)), (1, (72, 96, 216))], over, under, size), (40, 40, 88), (232, 240, 255))
    m = mask(size, 'BREATH OF FIRE', (14.5, 27.5), (188, 184), top, foot, small={1: .62})
    paint(im, grow(m, 3.2), (56, 40, 136))
    paint(im, m, ramp([(0, (255, 236, 0)), (.3, (255, 160, 16)), (.5, (255, 64, 48)), (1, (255, 40, 48))], top, foot, size))
    for x0, x1 in ((56, 85), (155, 182)):                              # the lines beside the subtitle give way to it
        for x in range(x0, x1):
            for y in range(106, 113):
                if (x > 67 if x0 == 56 else x < 173):
                    alpha.putpixel((x, y), 0)
    m = text_mask(size, (120, 114), WORDS['subtitle'], 'CrimsonPro-Bold.ttf', 14)
    edge = down(grow(m, 2.4)).point(lambda v: 255 if v > 100 else 0)
    paint(im, edge, (48, 48, 48))
    paint(im, m, (255, 255, 255))
    alpha = ImageChops.lighter(alpha, edge)
    im = im.convert('RGBA')
    im.putalpha(alpha)
    im.paste(old, (0, 0), two)
    new = squeeze(c.put(im, range(1, 256)))
    place(new, (0x030784, 0x05B36C), 0x372FA0)
    # the small title on the dragon says the same: its tiles go blank
    for cells in SMALL_TITLE:
        for t in cells:
            rom[0x3B5978 + (t - 0x2A8) * 32:0x3B5978 + (t - 0x2A7) * 32] = bytes(32)
    return [('title', old, c.picture())]


SMALL_TITLE = range(0x2A8, 0x2B2), range(0x2C8, 0x2D2)


# --- the opening narration (BoF2) --------------------------------------------------------------------------------------------------

def narration(rom: bytearray, report, place) -> list[tuple[str, Image.Image, Image.Image]]:
    """240 dots by 20 lines of tiles in order, two to a row of words; ink 2, its edge 1. The map leaves an empty row where the list has one."""
    def look(data: bytes) -> Image.Image:
        im = dump.sheet(data[:0x5000], 32, 4)
        return im.point(lambda v: {0: 60, 17: 0, 34: 255}.get(v, v)).convert('RGBA')
    was = dump.lz77(rom, 0x386A3C, 0x5000)[0]
    font = ImageFont.truetype(str(FONT / 'CrimsonPro-Bold.ttf'), 27 * SCALE // 2)
    im = Image.new('L', (256, 160))
    lines = [w for w in WORDS['narration'] if w]
    if [bool(w) for w in WORDS['narration']] != [True] * 3 + [False] + [True] * 5 + [False] + [True] * 2:
        report.fail('pictures', 'narration', 'three rows, five, and two, with an empty one between')
        return []
    for n, words in enumerate(lines):
        m = Image.new('L', (256 * SCALE, 16 * SCALE))                  # drawn large: letters sit between dots, evenly
        ImageDraw.Draw(m).text((6 * SCALE, 12 * SCALE), words, font=font, fill=255, anchor='ls')
        m = down(m).point(lambda v: 255 if v > 104 else 0)
        if m.getbbox()[2] > 238:
            report.fail('pictures', 'narration', f'too wide by {m.getbbox()[2] - 238} dots: {words}')
        im.paste(1, (0, n * 16), around(m, True))
        im.paste(2, (0, n * 16), m)
    out = bytearray()
    for i in range(640):
        px = im.crop((i % 32 * 8, i // 32 * 8, i % 32 * 8 + 8, i // 32 * 8 + 8)).tobytes()
        out += bytes(px[k] | px[k + 1] << 4 for k in range(0, 64, 2))
    seen = look(bytes(out))
    # Tile 0 must stay empty: the game shows it wherever the map is empty. Its piece goes to tile 30, right of the screen's edge.
    spare = 30
    if any(out[spare * 32:spare * 32 + 32]) or struct.unpack_from('<H', rom, 0x3880E8)[0] != 0x2000:
        report.fail('pictures', 'narration', 'no spare tile, or not the map expected')
    out[spare * 32:spare * 32 + 32], out[:32] = out[:32], bytes(32)
    rom[0x3880E8] = spare
    place(squeeze(bytes(out)), (0x0020D0,), 0x386A3C)
    return [('narration', look(was), seen)]


# --- the prologue's narration (BoF2) --------------------------------------------------------------------------------------------------

PROLOGUE, PROLOGUE_ROOM, PROLOGUE_POINTER, TICKER, WIDE = 0x36A4E8, 0x2B5, 0x33154, (0x1361B0, 18), 28
TEN_YEARS = (0x38E20C, 0x38E60C)


def prologue(rom: bytearray, report, place) -> list:
    """Words that roll up over a black screen and a tower: two strings one after the other, FD a new row, FF the end, capitals only; `2` is a full stop, `[` a comma,
    `0` and `1` the quotation marks. The rows keep their number, since the scene is timed by them. The ticker of Japanese below them is left empty: message number 0 is a gap."""
    was = bytes(rom[PROLOGUE:PROLOGUE + PROLOGUE_ROOM])
    out = bytearray()
    for old, rows in zip(was.split(b'\xff'), WORDS['prologue']):
        parts = old.split(b'\xfd')
        tail = len(parts) - 1 - max(i for i, p in enumerate(parts) if p)
        if [bool(p) for p in parts[:len(parts) - tail]] != [bool(r) for r in rows]:
            report.fail('pictures', 'prologue', 'not the rows of the original')
        for r in rows:
            if len(r) > WIDE or set(r) - set('ABCDEFGHIJKLMNOPQRSTUVWXYZ .,"'):
                report.fail('pictures', 'prologue', f'too wide, or a letter that is not there: {r}')
        text = '\n'.join(rows).replace('.', '2').replace(',', '[').replace('"', '0', 1).replace('"', '1')
        out += text.encode('ascii').replace(b'\n', b'\xfd') + b'\xfd' * tail + b'\xff'
    place(bytes(out), (PROLOGUE_POINTER,), PROLOGUE)
    at, count = TICKER
    rom[at:at + 2 * count] = bytes(2 * count)
    for a in TEN_YEARS:                                     # 10年後 under the game's own "Ten Years Later": two rows of eight sprite tiles
        rom[a:a + 0x100] = bytes(0x100)
    return []


# --- the character cards (BoF2) ------------------------------------------------------------------------------------------------------

CARDS, CARD_ROOM, CARD_TILES, FIRST = 0x3B6E78, 0x345, 0x325634, 0x140
TALL = {**{c: (0xC8 + i, 0xD8 + i) for i, c in enumerate('ABCDEGHILMNOPRST')}, 'U': (0xE8, 0xE9), 'Y': (0xE8, 0xF0), 'W': (0xEA, 0xEB), 'F': (0xF1, 0xF2), ' ': (0, 0)}


def cards(rom: bytearray, report) -> list[tuple[str, Image.Image, Image.Image]]:
    """Strings of one byte a tile, FA palette, FC place, FD next row, FE two rows on, FF end. Headings use the game's own tall letters; names, clans and three
    labels get tiles of their own, where the Japanese ones were."""
    def look(r) -> Image.Image:
        out = Image.new('L', (8 * 31 * 4, 26 * 8 * 2))
        off = struct.unpack_from('<17H', r, CARDS)
        for n in range(8):
            for s in (off[n], off[8 + n], off[16]):
                p, home, pos = CARDS + s, 0, 0
                while r[p] != 0xFF:
                    c = r[p]
                    p += 1
                    if c == 0xFC:
                        home = pos = r[p] | r[p + 1] << 8
                        p += 2
                    elif c == 0xFA:
                        p += 1
                    elif c in (0xFD, 0xFE):
                        home += 0x40 if c == 0xFD else 0x80
                        pos = home
                    else:
                        if c:
                            t = CARD_TILES + (0x100 + c - FIRST) * 32
                            out.paste(dump.sheet(bytes(r[t:t + 32]), 1, 4), (n % 4 * 248 + pos // 2 % 32 * 8, n // 4 * 208 + pos // 64 * 8))
                        pos += 2
        return out.point(lambda v: {68: 255, 204: 0, 136: 150, 0: 90}.get(v, v)).convert('RGBA')
    before, end = look(rom), CARDS + CARD_ROOM
    off = list(struct.unpack_from('<17H', rom, CARDS))
    strings = [bytes(rom[CARDS + o:CARDS + n]) for o, n in zip(off, [*off[1:], CARD_ROOM])]
    # the letters no other string needs: everything the names used, and the three labels
    parts = [s.split(b'\xfc') for s in strings[8:16]]
    rows = strings[16][5:-1].split(b'\xfe')
    keep = {c for p in parts for q in p[2:] for c in q[2:]} | {c for s in strings[:8] for c in s} | {c for i in (0, 1, 3) for c in rows[i]} | {c for pair in TALL.values() for c in pair}
    freed = sorted(({c for p in parts for c in p[1][4:]} | {c for i in (2, 4, 5) for c in rows[i]}) - keep - {0, 0xFD, 0xFE, 0xFF})
    made: dict[bytes, int] = {}

    def small(words: str, cells: int, right: bool, stretch: bool = True) -> bytes:
        ink = dots(TINY, words)
        m = Image.new('L', (cells * 8, 8))
        if ink.width + 2 > m.width:
            report.fail('pictures', 'cards', f'too wide by {ink.width + 2 - m.width} dots: {words}')
        m.paste(ink, (m.width - ink.width - 3 if right else 1, 1))
        im = Image.new('L', m.size)
        im.paste(12, (0, 0), around(m, False))
        im.paste(4, (0, 0), m)
        out = bytearray()
        for x in range(0, m.width, 8):
            px = im.crop((x, 0, x + 8, 8)).tobytes()
            tile = bytes(px[k] | px[k + 1] << 4 for k in range(0, 64, 2))
            if not any(tile):
                out.append(0)
                continue
            if tile not in made:
                if not freed:
                    report.fail('pictures', 'cards', f'no tile left for: {words}')
                    return bytes(cells)
                made[tile] = freed.pop(0)
            out.append(made[tile])
        return bytes(out)
    for n, (head, name, clan) in enumerate(WORDS['cards']):
        at = 2 * 64 + 2 * (16 - len(head) // 2)
        strings[n] = b'\xfc' + at.to_bytes(2, 'little') + b'\xfa\x21' + bytes(TALL[c][0] for c in head) + b'\xfd' + bytes(TALL[c][1] for c in head) + b'\xff'
        first = small(name, 8, False).rstrip(b'\0')
        second = small(clan, 8, False).rstrip(b'\0') if clan else b''
        spot = (9 * 64 + 2 * 3).to_bytes(2, 'little')
        strings[8 + n] = b'\xfc'.join([b'', spot + b'\xfa\x21' + first + b'\xfd' + second, *parts[n][2:]])
    for i, words in zip((2, 4, 5), WORDS['card_labels']):
        rows[i] = small(words, 5, True) + rows[i][5:]
    strings[16] = strings[16][:5] + b'\xfe'.join(rows) + b'\xff'
    at = off[0]
    for n, s in enumerate(strings):
        struct.pack_into('<H', rom, CARDS + 2 * n, at)
        if CARDS + at + len(s) > end:
            report.fail('pictures', 'cards', 'the strings no longer fit')
            return []
        rom[CARDS + at:CARDS + at + len(s)] = s
        at += len(s)
    for tile, c in made.items():
        rom[CARD_TILES + (0x100 + c - FIRST) * 32:CARD_TILES + (0x101 + c - FIRST) * 32] = tile
    print(f'cards: {len(made)} tiles drawn, {len(freed)} left; strings {at} of {CARD_ROOM} bytes')
    return [('cards', before, look(rom))]


# --- the cast roll (BoF2) ------------------------------------------------------------------------------------------------------------

ROLL, PAGES, WIDEST = 0x173B44, 17, 31


def roll(rom: bytearray, report, place) -> list:
    """Plain letters, `;` for a full stop between names, `b` for one after a short form; the codes of the cards and FB for a new page."""
    with (game.REPO / 'src/gfx/cast.tsv').open() as f:
        ours = {r['original']: r['ours'] for r in csv.DictReader(f, delimiter='\t', quoting=csv.QUOTE_NONE)}
    unused = set(ours)
    for n in range(PAGES):
        p = struct.unpack_from('<I', rom, ROLL + 4 * n)[0] - BUS
        out, line, col = bytearray(), bytearray(), 0

        def flush() -> None:
            words = line.decode('latin-1').replace('\0', ' ')
            if words in ours:
                unused.discard(words)
                words = ours[words]
                if col + len(words) > WIDEST:
                    report.fail('pictures', 'cast roll', f'too wide: {words}')
            out.extend(words.replace(' ', '\0').encode('latin-1'))
            line.clear()
        while True:
            c = rom[p]
            size = {0xFC: 3, 0xFA: 2, 0xFB: 1, 0xFD: 1, 0xFE: 1, 0xFF: 1}.get(c)
            if size is None:
                line.append(c)
                p += 1
                continue
            flush()
            if c == 0xFC:
                col = (rom[p + 1] | rom[p + 2] << 8) % 64 // 2
            out += rom[p:p + size]
            p += size
            if c == 0xFF:
                break
        place(bytes(out), (ROLL + 4 * n,), None)
    for words in sorted(unused):
        report.fail('pictures', 'cast roll', f'not in the roll: {words!r}')
    return []


# --- the step ----------------------------------------------------------------------------------------------------------------------------

def draw(rom: bytearray, report) -> list[tuple[str, Image.Image, Image.Image]]:
    if game.BOF == 1:
        return logo_1(rom) + last_1(rom)
    spot, end = game.PICTURES['free']

    def place(data: bytes, pointers: tuple[int, ...], was: int | None) -> None:
        nonlocal spot
        if spot + len(data) > end:
            report.fail('pictures', 'room', 'the free range is full')
            return
        rom[spot:spot + len(data)] = data
        for p in pointers:
            if was is not None and struct.unpack_from('<I', rom, p)[0] != BUS + was:
                report.fail('pictures', f'{p:#x}', 'not the pointer expected there')
            struct.pack_into('<I', rom, p, BUS + spot)
        spot = -(-(spot + len(data)) // 4) * 4
    return logo_2(rom, place) + narration(rom, report, place) + prologue(rom, report, place) + cards(rom, report) + roll(rom, report, place)


def apply(rom: bytearray, _snes: bytes, report) -> None:
    draw(rom, report)


CLAIMS = [(*r, 'pictures', what) for r, what in game.PICTURES['claims']]


def main() -> None:
    import checks
    rom, report = bytearray(game.ROM.read_bytes().ljust(game.BUILT_SIZE, b'\0')), checks.Report()
    out = dump.OUT / 'redrawn'
    out.mkdir(parents=True, exist_ok=True)
    for name, before, after in draw(rom, report):
        sheet = Image.new('RGB', (before.width, before.height * 2 + 4), (90, 0, 120))
        sheet.paste(before, (0, 0), before)
        sheet.paste(after, (0, before.height + 4), after)
        sheet.save(out / f'{name}.png')
        print(name)
    report.finish()


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'text'))
    main()
