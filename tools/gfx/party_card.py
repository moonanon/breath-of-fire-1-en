"""Build step: the party's cards in battle, in the manner of Breath of Fire IV: parchment, a green bar for HP, a purple one for AP. Same file in bof1 and
bof2; addresses in game.PARTY_CARD.

The card is drawn here dot by dot (all of it our own), cut into tiles and put where the game keeps its own 64 tiles for it. tools/engine/party_card.c
lays them out in place of the game's routine. The portrait is the game's sprite, untouched: it shows through the first two cells."""

import struct
import subprocess
import tempfile
from pathlib import Path

import dialogue
import game

C = game.PARTY_CARD
BUS, PALETTE, NOTHING, ROOM = 0x08000000, 0xC000, 0x8040, 64        # NOTHING: the entry the game clears its map with
COLOURS = {'edge': (56, 40, 56), 'frame': (112, 88, 88), 'parchment': (160, 152, 112), 'stripe': (192, 176, 144), 'ink': (56, 56, 48), 'well': (48, 32, 48),
           'hp': (104, 216, 128), 'hp shade': (64, 152, 88), 'ap': (184, 72, 192), 'ap shade': (120, 32, 136),
           'label': (248, 200, 120), 'label shade': (224, 152, 80), 'number': (200, 208, 216), 'number shade': (152, 160, 176)}
INK = {name: i for i, name in enumerate(COLOURS, 1)}
DIGITS = ('.####. ##..## ##..## ##..## ##..## ##..## .####.', '..##.. .###.. ..##.. ..##.. ..##.. ..##.. .####.', '.####. ##..## ....## ..###. .##... ##..## ######',
          '.####. ##..## ....## ..###. ....## ##..## .####.', '...##. ..###. .#.##. ##.##. ###### ...##. ...##.', '###### ##.... #####. ....## ....## ##..## .####.',
          '.####. ##..#. ##.... #####. ##..## ##..## .####.', '###### ##..## ....## ...##. ..##.. ..##.. ..##..', '.####. ##..## ##..## .####. ##..## ##..## .####.',
          '.####. ##..## ##..## .##### ....## .#..## .####.')
LETTERS = {'H': '#..# #..# #### #..# #..# #..#', 'A': '.##. #..# #..# #### #..# #..#', 'p': '###. #..# #..# ###. #... #...'}
WIDE, HIGH = 56, 40                                                  # a card with the row above it; y counts from the card's own top
STRIPES = (6, 7, 9, 11)


class Drawing:
    def __init__(self):
        self.dots: dict[tuple[int, int], int] = {}

    def box(self, x, y, w, h, colour):
        self.dots.update({(i, j): INK[colour] for i in range(x, x + w) for j in range(y, y + h)})

    def shape(self, x, y, rows, colour, outline=None):
        ink = {(x + i, y + j) for j, row in enumerate(rows.split()) for i, c in enumerate(row) if c == '#'}
        if outline:
            self.dots.update({(a + i, b + j): INK[outline] for a, b in ink for i in (-1, 0, 1) for j in (-1, 0, 1)})
        shaded = lambda b: colour + ' shade' if colour != 'ink' and b - y > 2 else colour   # noqa: E731
        self.dots.update({(a, b): INK[shaded(b)] for a, b in ink})

    def label(self, x, y, first, drop):
        for outline in ('edge', None):                               # both outlines first, then both letters
            self.shape(x, y, LETTERS[first], 'label', outline)
            self.shape(x + 5, y + drop, LETTERS['p'], 'label', outline)
        self.shape(x, y, LETTERS[first], 'label')

    def bar(self, x, y, dots, colour):
        self.box(x, y, dots, 1, colour)
        self.box(x, y + 1, dots, 1, colour + ' shade')

    def tile(self, column, row) -> bytes:
        """The cell `row` rows from the top of the card (-1: above it), as the console stores it."""
        px = [self.dots.get((column * 8 + i, row * 8 + j), 0) for j in range(8) for i in range(8)]
        return bytes(px[k] | px[k + 1] << 4 for k in range(0, 64, 2))


def card() -> Drawing:
    d = Drawing()
    d.box(0, 0, 52, 29, 'edge')
    for at in [(x, y) for x in range(1, 15) for y in range(1, 28)]:  # the window for the portrait: 14 by 27, as in the original
        del d.dots[at]
    d.box(15, 1, 36, 27, 'frame')
    d.box(16, 1, 35, 4, 'well')
    d.box(16, 6, 35, 16, 'parchment')
    for y in STRIPES:
        d.box(16, y, 35, 1, 'stripe')
    d.box(16, 23, 35, 5, 'well')
    d.label(12, -7, 'H', 1)
    d.label(41, 21, 'A', 2)
    return d


def flipped(tile: bytes, across: bool, down: bool) -> bytes:
    rows = [tile[k:k + 4] for k in range(0, 32, 4)]
    if across:
        rows = [bytes(b >> 4 | (b & 15) << 4 for b in reversed(r)) for r in rows]
    return b''.join(reversed(rows) if down else rows)


def pieces() -> tuple[list[bytes], dict[str, list[int]]]:
    """The tiles, and the tables of party_card.c in map entries."""
    tiles = [bytes(32)]

    def entry(tile: bytes) -> int:
        if not any(tile):
            return NOTHING
        for bits, (across, down) in ((0, (0, 0)), (0x400, (1, 0)), (0x800, (0, 1)), (0xC00, (1, 1))):
            if (turned := flipped(tile, across, down)) in tiles:
                return PALETTE | bits | tiles.index(turned)
        tiles.append(tile)
        return PALETTE | len(tiles) - 1

    def number(n: int, column: int) -> Drawing:
        d = card()
        d.shape(column * 8 + 1, 11, DIGITS[n], 'ink')
        d.label(41, 21, 'A', 2)
        return d

    def above(n: int) -> Drawing:
        d = Drawing()
        d.shape(1, 1, DIGITS[n], 'number', 'edge')
        return d

    def filled(n: int, x: int, y: int, colour: str) -> Drawing:
        d = card()
        d.bar(x, y, n, colour)
        return d

    tables = {'HP_DIGIT': [entry(above(n).tile(0, 0)) for n in range(10)],
              'AP_UPPER': [entry(number(n, 3).tile(3, 1)) for n in range(10)], 'AP_LOWER': [entry(number(n, 3).tile(3, 2)) for n in range(10)],
              'AP_LAST': [entry(number(n, 5).tile(5, 2)) for n in range(10)],
              'HP_BAR': [entry(filled(n, 16, 2, 'hp').tile(2, 0)) for n in range(9)],
              'AP_BAR': [entry(filled(n & ~1 if n != 1 else 2, 16, 25, 'ap').tile(2, 3)) for n in range(9)]}   # in steps of two dots, to save tiles; the last point still shows
    whole = card()
    # the two bars, and the last digit of the AP, always lie over these
    drawn = {(r, c) for r in (0,) for c in range(2, 6)} | {(3, c) for c in range(2, 5)} | {(1, 5), (2, 5)}
    tables['CARD'] = [NOTHING if (r, c) in drawn else entry(whole.tile(c, r)) for r in range(-1, 4) for c in range(7)]
    return tiles, tables


def compile_code(at: int, tables: dict[str, list[int]]) -> tuple[bytes, int]:
    """The code for file offset `at`, and the file offset of its routine."""
    with tempfile.TemporaryDirectory() as d:
        def run(*cmd):
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f'{cmd[0]}: {r.stderr}')
            return r.stdout
        Path(d, 'data.c').write_text(''.join(f'const unsigned short {n}[] = {{{",".join(map(str, v))}}};\n' for n, v in tables.items()))
        for src in (str(game.REPO / 'tools/engine/party_card.c'), 'data.c'):
            run('clang', '--target=armv4t-none-eabi', '-mthumb', '-Os', '-ffreestanding', '-fno-builtin', '-Wall', '-Wno-parentheses', f'-DBOF={game.BOF}', '-c', src)
        Path(d, 'e.ld').write_text(f'SECTIONS {{ . = {BUS + at:#x}; .text : {{ *(.text*) *(.rodata*) }} /DISCARD/ : {{ *(.ARM.exidx*) }} }}')
        run('ld.lld', '-e', 'party_card', 'party_card.o', 'data.o', '-T', 'e.ld', '-o', 'e.elf')
        run('llvm-objcopy', '-O', 'binary', '--only-section=.text', 'e.elf', 'e.bin')
        found = {x.split()[2]: int(x.split()[0], 16) for x in run('llvm-nm', 'e.elf').splitlines() if len(x.split()) == 3}
        return Path(d, 'e.bin').read_bytes(), (found['party_card'] & ~1) - BUS


def apply(rom: bytearray, _snes, report) -> None:
    tiles, tables = pieces()
    if len(tiles) > ROOM:
        report.fail('limit', 'party card', f'{len(tiles)} tiles, there is room for {ROOM}')
        return
    start, end = C['code']
    if len(set(rom[start:end])) != 1:
        report.fail('bytes', 'party card', 'the free area is not empty')
    code, routine = compile_code(start, tables)
    if len(code) > end - start:
        report.fail('limit', 'party card', f'{len(code)} bytes of code')
    rom[start:start + len(code)] = code
    at, was = C['call']
    if rom[at:at + 4] != dialogue.call(at, was):
        report.fail('bytes', f'{at:#x}', f'not a call to {was:#x}')
    rom[at:at + 4] = dialogue.call(at, routine)
    if 'count' in C:                                             # BoF2 loads fewer tiles than there is room for
        at, most = C['count']
        if rom[at] != most:
            report.fail('bytes', f'{at:#x}', f'not {most}')
        rom[at] = ROOM - 1
    rom[C['tiles']:C['tiles'] + ROOM * 32] = b''.join(tiles).ljust(ROOM * 32, b'\0')
    rom[C['palette']:C['palette'] + 32] = struct.pack('<16H', 0, *(r >> 3 | g >> 3 << 5 | b >> 3 << 10 for r, g, b in COLOURS.values()), 0)
    print(f'party cards: {len(tiles)} of {ROOM} tiles, {len(code)} bytes of code')
