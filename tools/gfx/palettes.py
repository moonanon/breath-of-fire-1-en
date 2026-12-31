"""Build step: SNES colours. Which bytes, and where their colours come from, is in src/gfx/palettes.tsv:

  snes   the same colours at `value` in the SNES ROM. Both games keep them in the same order; the GBA's are brighter copies.
         Words that are not colours (pointers, counts) are equal in the two ROMs, and a difference that is no brightening is a fault.
  curve  art only the GBA has: its brightening taken back, channel by channel, as measured on the palette bank
  navy   GBA-only art lying on a window: its light and dark kept, its hue that of the SNES window navy
  set    colours chosen by hand (hex, BGR555)      fill   one such colour for the whole range

No game colour is committed: they are read from the player's two ROMs."""

import csv
import struct
from collections import defaultdict
from statistics import median

import game

BANK = (0x78000, 0x19F160, 0x7DA00 - 0x78000)                 # SNES offset, GBA offset, length used to measure the curve
TOLERANCE = 13                                                # steps of 31 a colour may lie from the usual brightening

NAVY = (0.35, 0.55, 0.75)                                     # red, green, blue for a light of 1


def rows() -> list[dict]:
    with open(game.REPO / 'src/gfx/palettes.tsv', encoding='utf-8') as f:
        return [{**r, 'start': int(r['start'], 16), 'end': int(r['end'], 16)} for r in csv.DictReader(f, delimiter='\t')]


CLAIMS = [(r['start'], r['end'], 'palettes', r['what']) for r in rows()]


def word(data, at: int) -> int:
    return struct.unpack_from('<H', data, at)[0]


def channels(colour: int) -> tuple[int, int, int]:
    return colour & 31, colour >> 5 & 31, colour >> 10 & 31


def curves(rom, snes) -> tuple[list[int], list[int]]:
    """Middle values of the brightening: SNES channel -> GBA channel, and back."""
    up, down = defaultdict(list), defaultdict(list)
    for i in range(0, BANK[2], 2):
        for s, g in zip(channels(word(snes, BANK[0] + i)), channels(word(rom, BANK[1] + i))):
            up[s].append(g)
            down[g].append(s)

    def table(seen):
        out = [round(median(seen[v])) if seen[v] else None for v in range(32)]
        for v in range(32):                                   # a value never seen takes its neighbour's; never darker than the one before
            out[v] = max(out[v] if out[v] is not None else 0, out[v - 1] if v else 0)
        return out
    return table(up), table(down)


def apply(rom: bytearray, snes, report) -> None:
    up, down = curves(rom, snes)
    for r in rows():
        start, end, how, value = r['start'], r['end'], r['how'], r['value']
        if how == 'snes':
            source = int(value, 16)
            for i in range(0, end - start, 2):
                old, new = word(rom, start + i), word(snes, source + i)
                if old == new:
                    continue
                new &= 0x7FFF                                 # the top bit means nothing in a colour; the SNES data sets it here and there
                if old & 0x8000 or any(abs(g - up[s]) > TOLERANCE for s, g in zip(channels(new), channels(old))):
                    report.fail('palette', f'{start + i:#x}', f'{old:04x} is no brighter copy of the SNES {new:04x}')
                struct.pack_into('<H', rom, start + i, new)
        elif how == 'curve':
            for at in range(start, end, 2):
                old = word(rom, at)
                b, g, c = (down[v] for v in channels(old))
                struct.pack_into('<H', rom, at, old & 0x8000 | b | g << 5 | c << 10)
        elif how == 'navy':
            for at in range(start, end, 2):
                old = word(rom, at)
                b, g, c = channels(old)
                light = 0.3 * b + 0.6 * g + 0.1 * c
                b, g, c = (round(light * part) for part in NAVY)
                struct.pack_into('<H', rom, at, old & 0x8000 | b | g << 5 | c << 10)
        else:
            new = [int(v, 16) for v in value.split()]
            new = new * ((end - start) // 2) if how == 'fill' else new
            if len(new) * 2 != end - start:
                report.fail('palette', f'{start:#x}', f'{len(new)} colours for {(end - start) // 2}')
                continue
            struct.pack_into(f'<{len(new)}H', rom, start, *new)
