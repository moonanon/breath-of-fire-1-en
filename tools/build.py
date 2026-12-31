#!/usr/bin/env python3
"""Build the English game from the player's own Japanese GBA ROM (the base) and SNES ROM (colours and sound), both in roms/.

    /usr/bin/python3 -I tools/build.py                    # stops, and leaves no ROM, on any problem not listed as known
    /usr/bin/python3 -I tools/build.py --accept REASON    # record the current problems and counts as the baseline
    /usr/bin/python3 -I tools/build.py --stress           # every message at its longest, to look at on screen; written as another file
    /usr/bin/python3 -I tools/build.py --patch damage     # with optional gameplay patches (names separated by commas, or all); written as another file
    /usr/bin/python3 -I tools/build.py --list-patches
    /usr/bin/python3 -I tools/build.py --no-sound         # with the GBA's own sound, as in the patches on the releases page (tools/add_sound.py adds the rest)
    /usr/bin/python3 -I tools/build.py --selftest         # plant faults and check that each one stops the build

Each step in STEPS changes the ROM in place and may touch only the ranges it owns in game.CLAIMS. Every fault goes to one report
(tools/text/checks.py). Every changed range is listed in build/changes.txt. With no steps the output is the original ROM.
"""

import argparse
import hashlib
import os
import sys
from functools import partial
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'text'), str(HERE / 'gfx'), str(HERE / 'sound')]
import battle  # noqa: E402
import battle_menu  # noqa: E402
import checks  # noqa: E402
import dialogue  # noqa: E402
import frame_order  # noqa: E402
import game  # noqa: E402
import labels  # noqa: E402
import optional  # noqa: E402
import palettes  # noqa: E402
import party_card  # noqa: E402
import pictures  # noqa: E402
import songs  # noqa: E402

BUILD = game.REPO / 'build'
STEPS: list = [('palettes', palettes.apply), ('songs', songs.apply), ('pictures', pictures.apply),
               ('frame order', frame_order.apply), ('dialogue', dialogue.apply), ('battle menu', battle_menu.apply), ('party card', party_card.apply), ('labels', labels.apply), ('battle', battle.apply)]  # (name, function(rom, snes, report)), in order


def source(path: Path, size: int, md5: str) -> bytes:
    if not path.exists():
        raise SystemExit(f'put the original ROM in roms/: missing {path.name}')
    data = path.read_bytes()
    if len(data) != size or hashlib.md5(data).hexdigest() != md5:
        raise SystemExit(f'{path.name}: not the original dump (want {size} bytes, md5 {md5})')
    return data


def check_claims(claims, report) -> None:
    rows = sorted(claims)
    for (a, b, who, _), (c, d, other, _) in zip(rows, rows[1:]):
        if c < b:
            report.fail('claims', f'{c:#x}', f'{other} claims bytes that {who} owns ({a:#x}-{b:#x})')


def check_changes(ledger, claims, report) -> None:
    owned: dict[str, list[tuple[int, int]]] = {}
    for a, b, who, _ in claims:
        owned.setdefault(who, []).append((a, b))
    for at, who in ledger.owner.items():
        if not any(a <= at < b for a, b in owned.get(who, ())):
            report.fail('unclaimed', f'{who}:{at:#x}', 'changed a byte outside its ranges in game.CLAIMS')


def build(steps, claims, out: Path, accept: str = '', original: bytes = b'', snes: bytes = b'') -> bool:
    out.unlink(missing_ok=True)                             # a failed build leaves no ROM
    rom, report = bytearray(original.ljust(game.BUILT_SIZE, b'\0')), checks.Report()
    ledger = checks.Ledger('rom', rom)
    check_claims(claims, report)
    for name, step in steps:
        step(rom, snes, report)
        ledger.step(name, rom, report)
    check_changes(ledger, claims, report)
    ledger.write(BUILD / 'changes.txt')
    if accept:
        report.accept(accept)
    if not report.finish():
        print('no ROM written')
        return False
    part = out.with_suffix('.part')                         # written whole, then renamed: the drive never sees half a ROM
    part.write_bytes(rom)
    os.replace(part, out)
    print(f'OK  {out.name}, md5 {hashlib.md5(rom).hexdigest()} ({"the original" if rom == original else "changed"})')
    return True


def selftest(original: bytes) -> bool:
    def poke(at):
        def step(rom, _snes, _report):
            rom[at] ^= 0xFF
        return step

    a, b = (0x100, 0x200, 'one', ''), (0x200, 0x300, 'two', '')
    cases = {
        'a claimed change passes': ([('one', poke(0x100))], [a, b], True),
        'a change outside its range stops': ([('one', poke(0x250))], [a, b], False),
        'a change nobody claimed stops': ([('one', poke(0x400))], [], False),
        'two steps on one byte stop': ([('one', poke(0x180)), ('two', poke(0x180))], [a, b], False),
        'overlapping claims stop': ([], [a, (0x1FF, 0x300, 'two', '')], False),
        'a reported fault stops': ([('one', lambda _r, _s, rep: rep.fail('test', 'x', 'planted'))], [a], False),
    }
    out, good = BUILD / 'selftest.gba', True
    for what, (steps, claims, passes) in cases.items():
        out.write_bytes(b'stale')
        ok = build(steps, claims, out, original=original) == passes and out.exists() == passes
        good &= ok
        print(f'{"ok  " if ok else "FAIL"} {what}\n')
    out.unlink(missing_ok=True)
    return good


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--accept', metavar='REASON', default='')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--stress', action='store_true')
    ap.add_argument('--patch', metavar='NAME,...', default='')
    ap.add_argument('--list-patches', action='store_true')
    ap.add_argument('--no-sound', action='store_true')
    a = ap.parse_args()
    if a.list_patches:
        for name, (what, _, needs) in optional.PATCHES.items():
            print(f'{name:10} {what}' + (f' (needs {", ".join(needs)})' if needs else ''))
        print(optional.HINT)
        return 0
    chosen = optional.choose(a.patch)
    if a.no_sound and (a.stress or a.accept):
        ap.error('--no-sound goes with neither --stress nor --accept')
    if chosen and (a.stress or a.accept):
        ap.error('--patch goes with neither --stress nor --accept')
    BUILD.mkdir(exist_ok=True)
    original = source(game.ROM, game.SIZE, game.MD5)
    if a.selftest:
        return 0 if selftest(original) else 1
    snes = source(game.SNES, game.SNES_SIZE, game.SNES_MD5)
    steps = [(n, partial(f, stressed=True)) if a.stress and n in ('dialogue', 'labels', 'battle') else (n, f) for n, f in STEPS]
    claims = game.CLAIMS + palettes.CLAIMS + pictures.CLAIMS + songs.CLAIMS + dialogue.claims() + labels.CLAIMS + battle.CLAIMS + optional.claims(chosen)
    out = optional.built(chosen) if chosen else game.BUILT['stress' if a.stress else 'en']
    if a.no_sound:
        steps = [(n, f) for n, f in steps if n != 'songs']
        out = out.with_stem(out.stem + '-no-sound')
    return 0 if build(steps + optional.steps(chosen), claims, out, a.accept, original, snes) else 1


if __name__ == '__main__':
    sys.exit(main())
