#!/usr/bin/env python3
"""Dump the pictures of the GBA ROM to build/gfx/, to find every one with Japanese in it. Same file in bof1 and bof2.

    /usr/bin/python3 -I tools/gfx/dump.py                 # packed/ADDRESS.png, raw/ADDRESS.png (16 tiles a row) and list.tsv
    /usr/bin/python3 -I tools/gfx/dump.py --trace RUN     # where the tiles in build/drive/RUN/vram.bin (drive.py --dump vram) come from
    /usr/bin/python3 -I tools/gfx/dump.py --selftest

Shades of grey: colours come from elsewhere. Packed data is the BIOS's LZ77 (0x10), Huffman (0x24, 0x28) and run length (0x30), found
through every pointer in the ROM. The raw sheets hold every other tile of the ROM; code, sound and text show up as noise."""
import argparse
import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import game  # noqa: E402

OUT = game.REPO / 'build' / 'gfx'
BUS = 0x08000000
TWO = [bytes(((b & 15) * 17, (b >> 4) * 17)) for b in range(256)]


def lz77(r: bytes, a: int, size: int) -> tuple[bytes, int]:
    out, p = bytearray(), a + 4
    while len(out) < size:
        flags = r[p]
        p += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & 0x80 >> bit:
                back = ((r[p] & 15) << 8 | r[p + 1]) + 1
                if back > len(out):
                    raise ValueError
                for _ in range((r[p] >> 4) + 3):
                    out.append(out[-back])
                p += 2
            else:
                out.append(r[p])
                p += 1
    return bytes(out[:size]), p


def runs(r: bytes, a: int, size: int) -> tuple[bytes, int]:
    out, p = bytearray(), a + 4
    while len(out) < size:
        n = r[p] & 0x7F
        if r[p] & 0x80:
            out += r[p + 1:p + 2] * (n + 3)
            p += 2
        else:
            out += r[p + 1:p + 2 + n]
            p += n + 2
    if len(out) != size:
        raise ValueError
    return bytes(out), p


def huffman(r: bytes, a: int, size: int) -> tuple[bytes, int]:
    bits, tree = r[a] & 15, a + 5
    p = a + 4 + (r[a + 4] + 1) * 2
    if p % 4:
        raise ValueError
    units, want, node = [], size * 8 // bits, tree
    while len(units) < want:
        word = struct.unpack_from('<I', r, p)[0]
        p += 4
        for i in range(31, -1, -1):
            right = word >> i & 1
            at = (node & ~1) + (r[node] & 63) * 2 + 2 + right
            if r[node] & (0x40 if right else 0x80):
                units.append(r[at])
                node = tree
                if len(units) == want:
                    break
            else:
                node = at
    if bits == 4:
        if any(u > 15 for u in units):
            raise ValueError
        units = [lo | hi << 4 for lo, hi in zip(units[::2], units[1::2])]
    return bytes(units), p


KINDS = {0x10: ('lz77', lz77), 0x24: ('huffman4', huffman), 0x28: ('huffman8', huffman), 0x30: ('runs', runs)}


def packed(r: bytes) -> dict[int, tuple[str, bytes, int]]:
    """address: kind, unpacked bytes, end of the packed ones."""
    out = {}
    for a in sorted({w - BUS for w in struct.unpack(f'<{len(r) // 4}I', r[:len(r) & ~3]) if BUS <= w < BUS + len(r) - 8}):
        size = int.from_bytes(r[a + 1:a + 4], 'little')
        if a % 4 or r[a] not in KINDS or not 128 <= size <= 0x20000 or size % 4:
            continue
        name, unpack = KINDS[r[a]]
        try:
            data, end = unpack(r, a, size)
        except (ValueError, IndexError, struct.error):
            continue
        if end - a > 32 and end - a < size * 1.2 and len(set(data)) > 2:
            out[a] = name, data, end
    return out


def areas(r: bytes, block: int = 0x800) -> list[tuple[int, int]]:
    """(start, end) of the stretches of the ROM whose tiles begin at the same place modulo 32. Pictures lie at any multiple of 4; two rows of pixels
    differ most from one tile to the next, and that is where a tile begins."""
    found = []
    for at in range(0, len(r) - block + 1, block):
        score = [0] * 8
        words = struct.unpack(f'<{block // 4}I', r[at:at + block])
        for i in range(1, len(words)):
            d = words[i] ^ words[i - 1]
            d = (d | d >> 1 | d >> 2 | d >> 3) & 0x11111111
            score[i & 7] += d.bit_count()
        best = max(range(8), key=score.__getitem__)
        rest = (sum(score) - score[best]) / 7
        found.append(best * 4 if score[best] > rest * 1.25 else None)
    out, start, now = [], 0, 0
    for i, phase in enumerate(found):
        if phase is None or phase == now:
            continue
        if phase in found[i + 1:i + 3] or i + 1 == len(found):       # one block alone proves nothing
            if i * block > start:
                out.append((start, i * block + phase))
            start, now = i * block + phase, phase
    return out + [(start, len(r))]


def sheet(data: bytes, wide: int = 32, deep: int = 4, start: int | None = None) -> Image.Image:
    """Tiles of `deep` bits a pixel, `wide` a row; with `start` each row of tiles has its address beside it."""
    each = deep * 8
    n = -(-(len(data) // each) // wide)
    data = data[:len(data) // each * each].ljust(n * wide * each, b'\0')
    if deep == 4:
        data = b''.join(TWO[b] for b in data)                        # one byte a pixel
    # eight pixels a line of a tile; the lines of one row of tiles, tile by tile
    px = b''.join(data[(row * wide + x) * 64 + y * 8:(row * wide + x) * 64 + y * 8 + 8] for row in range(n) for y in range(8) for x in range(wide))
    im = Image.frombytes('L', (wide * 8, n * 8), px)
    if start is None:
        return im
    out = Image.new('L', (im.width + 44, im.height))
    out.paste(im, (44, 0))
    pen = ImageDraw.Draw(out)
    for row in range(0, n, 2):
        pen.text((0, row * 8), f'{start + row * wide * each:06X}', fill=255)
    return out


def trace(rom: bytes, vram: bytes) -> None:
    """Runs of tiles in video memory, and the ROM address or packed block they were copied from."""
    places = [('rom', rom), *((f'packed {a:06X}', d) for a, (_, d, _) in packed(rom).items())]
    i, lost = 0, []
    while i + 32 <= len(vram):
        t = vram[i:i + 32]
        if len(set(t)) < 6:
            i += 32
            continue
        for name, d in places:
            if (a := d.find(t)) >= 0:
                n = 32
                while i + n < len(vram) and a + n < len(d) and vram[i + n] == d[a + n]:
                    n += 1
                print(f'{0x06000000 + i:08X} {n:6} bytes  {name} +{a:06X}')
                i += max(32, n & ~31)
                break
        else:
            lost.append(i)
            i += 32
    if lost:
        spans, first = [], lost[0]
        for a, b in zip(lost, [*lost[1:], None]):
            if b is None or b - a > 256:
                spans.append(f'{0x06000000 + first:08X}-{0x06000000 + a + 32:08X}')
                first = b
        print(f'{len(lost)} tiles from nowhere: {" ".join(spans)}')


def selftest() -> None:
    assert lz77(bytes([0x10, 6, 0, 0, 0x20, 1, 2, 0x10, 1]), 0, 6)[0] == bytes([1, 2, 1, 2, 1, 2])
    assert runs(bytes([0x30, 6, 0, 0, 0x81, 7, 1, 8, 9]), 0, 6)[0] == bytes([7, 7, 7, 7, 8, 9])
    # a tree of two leaves, 3 (left) and 5 (right); bits 0101 0101
    assert huffman(bytes([0x24, 4, 0, 0, 1, 0xC0, 3, 5]) + struct.pack('<I', 0x55000000), 0, 4)[0] == bytes([0x53] * 4)
    print('ok')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--trace', metavar='RUN')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--wide', type=int, default=16, help='tiles a row in the raw sheets (default 16, as sprites lie in video memory)')
    a = ap.parse_args()
    wide = a.wide
    if a.selftest:
        return selftest()
    rom = game.ROM.read_bytes()
    if a.trace:
        return trace(rom, (game.REPO / 'build/drive' / a.trace / 'vram.bin').read_bytes())
    for d in ('packed', 'raw'):
        (OUT / d).mkdir(parents=True, exist_ok=True)
        for old in (OUT / d).glob('*.png'):
            old.unlink()
    found, rows, inside = packed(rom), ['address\tkind\tunpacked\tpacked'], bytearray(len(rom))
    for at, (kind, data, end) in found.items():
        rows.append(f'{at:06X}\t{kind}\t{len(data)}\t{end - at}')
        inside[at:end] = b'\1' * (end - at)
        sheet(data).save(OUT / 'packed' / f'{at:06X}.png')
    n = 0
    for start, stop in areas(rom):
        for at in range(start, stop, 0x8000):
            part = rom[at:min(at + 0x8000, stop)]
            if len(part) < 512 or all(inside[at:at + len(part)]) or len(set(part)) < 3:
                continue
            sheet(part, wide, start=at).save(OUT / 'raw' / f'{at:06X}.png')
            n += 1
    (OUT / 'list.tsv').write_text('\n'.join(rows) + '\n')
    print(f'{len(found)} packed blocks, {sum(len(d) for _, d, _ in found.values())} bytes unpacked; {n} raw sheets -> {OUT.relative_to(game.REPO)}')


if __name__ == '__main__':
    main()
