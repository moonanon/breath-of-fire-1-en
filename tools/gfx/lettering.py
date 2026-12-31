"""Big letters for the title logos, drawn as polygons: heavy, with sharp spurs, like the katakana they stand in for. Same file in bof1 and bof2.

A letter is an outline and its holes on a field 100 high; `mask` sets a line of them between two curves."""
from PIL import Image, ImageDraw

LETTERS = {
    'B': (76, [(0, 4), (48, 0), (70, 14), (70, 36), (57, 49), (76, 62), (76, 86), (50, 100), (4, 100), (10, 92), (10, 12)],
          [(31, 20), (45, 19), (49, 24), (49, 34), (44, 40), (31, 40)], [(31, 58), (47, 58), (54, 65), (54, 75), (47, 81), (31, 81)]),
    'R': (80, [(0, 4), (50, 0), (70, 14), (70, 42), (57, 55), (82, 100), (54, 98), (36, 63), (31, 63), (31, 92), (37, 100), (4, 100), (10, 92), (10, 12)],
          [(31, 20), (45, 19), (49, 25), (49, 38), (44, 44), (31, 44)]),
    'E': (68, [(0, 4), (62, 0), (66, 28), (55, 20), (31, 20), (31, 39), (52, 37), (52, 60), (31, 58), (31, 80), (55, 80), (69, 69), (63, 100), (4, 100), (10, 92), (10, 12)]),
    'A': (86, [(28, 5), (56, 0), (80, 88), (90, 100), (56, 100), (60, 91), (57, 77), (32, 77), (28, 91), (33, 100), (-3, 100), (6, 88)], [(44, 26), (52, 59), (36, 59)]),
    'T': (76, [(4, 2), (74, 0), (78, 32), (64, 20), (50, 20), (50, 90), (58, 100), (20, 100), (28, 90), (28, 20), (13, 22), (-1, 34)]),
    'H': (82, [(0, 2), (34, 0), (30, 10), (30, 38), (52, 38), (52, 10), (47, 0), (82, 2), (73, 12), (73, 90), (82, 100), (46, 100), (52, 90), (52, 59), (30, 59), (30, 90), (35, 100), (-1, 100),
               (8, 90), (8, 12)]),
    'O': (80, [(24, 0), (58, 0), (80, 24), (80, 74), (55, 100), (22, 100), (0, 76), (0, 24)], [(31, 20), (49, 20), (58, 32), (58, 68), (49, 80), (31, 80), (22, 68), (22, 32)]),
    'F': (66, [(0, 4), (62, 0), (67, 30), (55, 20), (31, 20), (31, 41), (52, 39), (52, 62), (31, 60), (31, 90), (39, 100), (3, 100), (10, 92), (10, 12)]),
    'I': (38, [(0, 2), (38, 0), (30, 12), (30, 90), (38, 100), (-1, 100), (7, 90), (7, 12)]),
}
SCALE = 8


def curve(points: list[tuple[float, float]]):
    """A smooth line through three points: x -> y."""
    (a, p), (b, q), (c, r) = points

    def y(x: float) -> float:
        return p * (x - b) * (x - c) / ((a - b) * (a - c)) + q * (x - a) * (x - c) / ((b - a) * (b - c)) + r * (x - a) * (x - b) / ((c - a) * (c - b))
    return y


def mask(size: tuple[int, int], text: str, left: tuple[float, float], right: tuple[float, float], top, bottom, gap: float = 7, small: dict[int, float] | None = None, only: int | None = None) -> Image.Image:
    """The letters as an 8-bit mask. `left` and `right`: x at the top and at the foot of the line; `small`: words set lower and smaller, by number;
    `only`: draw just this word, where it stands in the line."""
    words, spots, at = text.split(' '), [], 0.0
    for n, word in enumerate(words):
        k = (small or {}).get(n, 1.0)
        for ch in word:
            spots.append((ch, at, k, n))
            at += (LETTERS[ch][0] + gap) * k
        at += 22 * k
    wide = at - 22 - gap
    im = Image.new('L', (size[0] * SCALE, size[1] * SCALE))
    pen = ImageDraw.Draw(im)

    def put(ox: float, k: float, x: float, y: float) -> tuple[float, float]:
        u, v = (ox + x * k) / wide, (100 - (100 - y) * k - (1 - k) * 12 * (k < 1)) / 100
        px = left[0] + (right[0] - left[0]) * u
        py = top(px) + (bottom(px) - top(px)) * v
        px += ((left[1] - left[0]) * (1 - u) + (right[1] - right[0]) * u) * v
        return px * SCALE, py * SCALE
    for ch, ox, k, n in spots:
        if only not in (None, n):
            continue
        for i, shape in enumerate(LETTERS[ch][1:]):
            fine = [(a[0] + (b[0] - a[0]) * s / 8, a[1] + (b[1] - a[1]) * s / 8) for a, b in zip(shape, shape[1:] + shape[:1]) for s in range(8)]
            pen.polygon([put(ox, k, *p) for p in fine], fill=0 if i else 255)
    return im
