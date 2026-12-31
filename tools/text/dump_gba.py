#!/usr/bin/env python3
"""Dump the GBA script to src/text/gba.json (git-ignored) and prove that every string goes back to the same bytes. Same file in bof1 and bof2.

    /usr/bin/python3 -I tools/text/dump_gba.py            # dump, check, compare with the SNES script, write
    /usr/bin/python3 -I tools/text/dump_gba.py --check    # the same without writing

Where the strings are is in game.TEXT:
  tables  name -> (address, count): four-byte pointers to zero-ended strings
  fields  name -> (address, bytes from one to the next, count, room for the name)
  counted name -> (address of the pointers, count, end of the last one): a length byte, then text with no zero
  sized   name -> addresses of the pointers: a length byte, then a zero-ended string
  direct  name -> (from, to): zero-ended strings one after another (menus, prompts, credits), with the pointers found to each
Each record: at, refs (where its pointers are), jp; script lines also get speaker and, where the SNES says something else, snes.
"""

import argparse
import collections
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import gba  # noqa: E402
import game  # noqa: E402

OUT = game.REPO / 'src' / 'text' / 'gba.json'
BASE = 0x08000000


def pointer(rom, at):
    v = struct.unpack_from('<I', rom, at)[0] - BASE
    return v if 0 < v < len(rom) else None


def plain(text: str) -> str:
    """Only what is read aloud: no codes, spaces or dots, which the two versions write differently."""
    return re.sub(r'\{[^}]*\}|[ 　・‥．.♪♫♬「」『』]', '', text)


def dump(rom: bytes) -> tuple[dict, list[str]]:
    out, problems, where = {}, [], collections.defaultdict(list)
    in_table = {}
    for name, (at, n) in game.TEXT['tables'].items():
        for i in range(n):
            in_table[at + 4 * i] = f'{name}:{i:03X}'
    lo, hi = game.TEXT.get('no_pointers', (0, 0))
    for o in range(0, game.TEXT['pointers_end'], 4):
        p = pointer(rom, o)
        if p and not lo <= o < hi:
            where[p].append(o)
    spans = []

    def add(key, at, raw, refs):
        text = gba.decode(raw)
        if gba.encode(text) != raw:
            problems.append(f'{key}: does not go back to the same bytes')
        out[key] = {'at': f'{at:06X}', 'refs': [f'{r:06X}' for r in refs], 'jp': text}

    for o, key in in_table.items():
        p = pointer(rom, o)
        if p is None:
            problems.append(f'{key}: no pointer at {o:#x}')
            continue
        raw = rom[p:p + gba.length(rom, p)]
        spans.append((p, p + len(raw) + 1))
        add(key, p, raw, [o])
    for name, (at, ids) in game.TEXT.get('picked', {}).items():
        for i in ids:                                                  # a few messages of a table that is otherwise not used
            p = pointer(rom, at + 4 * i)
            add(f'{name}:{i:03X}', p, rom[p:p + gba.length(rom, p)], [at + 4 * i])
    for name, (at, step, n, room) in game.TEXT['fields'].items():
        for i in range(n):
            a = at + step * i
            raw = rom[a:a + room].split(b'\0')[0]
            add(f'{name}:{i:03X}', a, raw, [])
    for name, (at, ids, head) in game.TEXT.get('headed', {}).items():   # a few bytes before the text, the last its length; no refs, as the address is not the text's
        for i in ids:
            p = pointer(rom, at + 4 * i) + head
            add(f'{name}:{i:03X}', p, rom[p:p + rom[p - 1]], [])
    for name, refs in game.TEXT.get('sized', {}).items():
        for o in refs:
            p = pointer(rom, o) + 1
            add(f'{name}:{p:06X}', p, rom[p:p + gba.length(rom, p)], [o])
    taken = {s for s, _ in spans}
    for name, (lo, hi) in game.TEXT['direct'].items():
        p = lo
        while p < hi:                                                 # every string in the range; no refs = no pointer to its first byte was found
            raw = rom[p:p + gba.length(rom, p)]
            if raw and p not in taken:
                add(f'{name}:{p:06X}', p, raw, [r for r in where[p] if r not in in_table])
            p += len(raw) + 1
    for name, (at, n, end) in game.TEXT.get('counted', {}).items():
        starts = [pointer(rom, at + 4 * i) for i in range(n)]
        for i, (p, q) in enumerate(zip(starts, starts[1:] + [end])):
            add(f'{name}:{i:03X}', p + 1, rom[p + 1:q], [at + 4 * i])
    for name, (at, n) in game.TEXT['tables'].items():                  # text that lies between the table's strings but that nothing points to
        mine = sorted({s for s in spans if in_span(rom, s, at, n)})
        for (_, end), (start, _) in zip(mine, mine[1:]):
            while end < start < end + 0x200:
                size = gba.length(rom, end)
                if size and end + size < start:
                    add(f'{name}-unused:{end:06X}', end, rom[end:end + size], [])
                end += size + 1
    return out, problems


def in_span(rom, span, at, n, _cache={}):
    if (at, n) not in _cache:
        _cache[at, n] = {pointer(rom, at + 4 * i) for i in range(n)}
    return span[0] in _cache[at, n]


def annotate(rows: dict) -> collections.Counter:
    """Speaker and SNES comparison for the script."""
    count = collections.Counter()
    snes_file = game.REPO / 'src' / 'text' / 'script.json'
    snes = json.loads(snes_file.read_text()) if snes_file.exists() else {}
    first = {}
    for key, row in rows.items():
        if not key.startswith('script:'):
            continue
        m = re.match(r'(?:\{1[12] ..\})* ?([^「{]{1,12}|\{06 ..\}|\{05\})\{03\}「', row['jp'])
        if m:
            row['speaker'] = m[1].strip()
        if first.setdefault(row['at'], key) != key:
            row['same_as'] = first[row['at']]
            count['another id of the same string'] += 1
            continue
        old = snes.get(key[7:])
        if old is None or not plain(old['jp']):
            count['only on the GBA' if plain(row['jp']) else 'empty'] += 1
            row['snes'] = ''
        elif plain(old['jp']) == plain(row['jp']):
            count['same as the SNES'] += 1
        else:
            count['differs from the SNES'] += 1
            row['snes'] = old['jp']
    return count


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--check', action='store_true', help='write nothing')
    a = ap.parse_args()
    rom = game.ROM.read_bytes()
    rows, problems = dump(rom)
    count = annotate(rows)
    kinds = collections.Counter(k.split(':')[0] for k in rows)
    print(', '.join(f'{k} {n}' for k, n in kinds.items()))
    print('script: ' + ', '.join(f'{n} {k}' for k, n in count.most_common()))
    letters = sum(len(plain(r['jp'])) for k, r in rows.items() if k.startswith('script:') and 'same_as' not in r)
    print(f'script characters to translate: {letters}')
    odd = collections.Counter(c for r in rows.values() for c in re.findall(r'\{(..)', r['jp']))
    print('codes used: ' + ' '.join(f'{c}:{n}' for c, n in sorted(odd.items())))
    for p in problems:
        print('PROBLEM', p)
    if not a.check and not problems:
        OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + '\n')
        print(f'wrote {OUT.relative_to(game.REPO)}')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
