#!/usr/bin/env python3
"""Put the Super Famicom's sound into a ROM made with the patch from the releases page, which has everything but the sound.

    python3 -I tools/add_sound.py PATCHED.gba SNES.sfc            # writes PATCHED (SNES sound).gba beside the first
    python3 -I tools/add_sound.py PATCHED.gba SNES.sfc OUT.gba

Needs Python 3 and nothing else. The result is the same, byte for byte, as what tools/build.py makes. Both ROMs are only read."""

import argparse
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'sound')]
import game  # noqa: E402
import songs  # noqa: E402


class Report:
    def fail(self, _kind, _where, what):
        sys.exit(f'No ROM written: {what}. Is this a ROM made with the patch, without the sound in it yet?')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('patched', type=Path, help='the Game Boy Advance ROM with the patch applied')
    ap.add_argument('snes', type=Path, help='your Super Famicom ROM')
    ap.add_argument('out', type=Path, nargs='?')
    a = ap.parse_args()
    for path in (a.patched, a.snes):
        if not path.is_file():
            sys.exit(f'There is no file {path}')
    rom, snes = bytearray(a.patched.read_bytes()), a.snes.read_bytes()
    if hashlib.md5(rom).hexdigest() == game.MD5:
        sys.exit(f'{a.patched.name} is the original game. Apply the patch to it first.')
    if len(rom) != game.BUILT_SIZE:
        sys.exit(f'{a.patched.name} is not a ROM made with the patch: it has {len(rom):,} bytes instead of {game.BUILT_SIZE:,}.')
    if hashlib.md5(snes).hexdigest() != game.SNES_MD5:
        sys.exit(f'{a.snes.name} is not the right Super Famicom ROM (md5 {game.SNES_MD5}).')
    out = a.out or a.patched.with_name(f'{a.patched.stem} (SNES sound).gba')
    if out.resolve() in (a.patched.resolve(), a.snes.resolve()):
        sys.exit('Give the new ROM a name of its own.')
    songs.apply(rom, snes, Report())
    out.write_bytes(rom)
    print(f'{out.name} is ready, with the Super Famicom sound in it.')


if __name__ == '__main__':
    main()
