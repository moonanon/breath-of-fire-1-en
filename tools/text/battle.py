"""Build step: English in the battle windows (tools/engine/battle.c). Addresses in game.BATTLE.

Calls to the game's battle printers go to ours, which pass Japanese on. Three groups have no pointer of their own and are read here:
src/text/en/shout.tsv (what is cried with a spell), cancel.tsv, and taunt.tsv, where {self} in front stands for the name before the line.
Widths are measured in the small letters, against the windows as the game draws them."""

import struct
import subprocess
import tempfile
from pathlib import Path

import dialogue
import english
import game
import labels

BUS = 0x08000000
B = game.BATTLE
SELF = '{self}'


def calls(to: int) -> list[int]:
    """Every call of a routine that no other step has taken."""
    rom, taken = dialogue.game_rom(), [(a, b) for a, b, _, _ in game.CLAIMS]
    lo, hi = B['calls_in']
    return [a for a in range(lo, hi, 2) if rom[a + 1] >> 3 == 0x1E and rom[a:a + 4] == dialogue.call(a, to) and not any(x <= a < y for x, y in taken)]


HOOKS = {name: (at, calls(at)) for name, at in B['hooks'].items()}
CLAIMS = [(*B['code'], 'battle', 'engine and letters'), (*B['text'], 'battle', 'words'),
          *((a, a + 4, 'battle', f'call: {n}') for n, (_, where) in HOOKS.items() for a in where),
          (B['box'], B['box'] + 8, 'battle', 'the name box'), (B['window'], B['window'] + 8, 'battle', 'a letter of a message'), (B['row_code'], B['row_code'] + 4, 'battle', 'case: new row'), (B['cancel'], B['cancel'] + 4, 'battle', 'name token'),
          *((int(r, 16), int(r, 16) + 4, 'battle', 'string address') for k, v in dialogue.dumped().items() if k.startswith('taunt:') for r in v['refs'])]


def small_width(text: str) -> int:
    widths = labels.small_letters()[0]
    bare = english.TAG.sub('', text)
    missing = [c for c in bare if not 0x20 <= ord(c) < 0x7F or not widths[ord(c) - 0x20]]
    if missing:
        raise KeyError(''.join(missing))
    return sum(widths[ord(c) - 0x20] for c in bare)


def help_lines() -> set[int]:
    """The messages the item window prints as help: each item's record names one."""
    rom, (table, size, count) = dialogue.game_rom(), B['records']
    return {0x605} | {0x600 | rom[table + i * size + 11] for i in range(count)}


def limits() -> dict[str, int]:
    """Key of a string -> pixels its battle window has."""
    out = {}
    for key in dialogue.dumped():
        group = key.partition(':')[0]
        if key in B['room']:
            out[key] = B['room'][key]
        elif group in B['room']:
            out[key] = B['room'][group]
    return out | {f'script:{i:03X}': 28 * 8 for i in help_lines()}


def compile_engine(at: int, stubs: dict[str, int], lists: dict[str, list[int]]) -> tuple[bytes, dict[str, int]]:
    arrays = zip(('WIDTH', 'INK', 'SMALL_WIDTH', 'SMALL_INK'), dialogue.letters() + labels.small_letters())
    with tempfile.TemporaryDirectory() as d:
        def run(*cmd):
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f'{cmd[0]}: {r.stderr}')
            return r.stdout
        Path(d, 'data.c').write_text(''.join(f'const unsigned char {n}[] = {{{",".join(map(str, b))}}};\n' for n, b in arrays)
                                     + ''.join(f'const unsigned int {n}[] = {{{",".join(map(str, v))}}};\n' for n, v in lists.items()))
        for src in (str(game.REPO / 'tools/engine/battle.c'), 'data.c'):
            run('clang', '--target=armv4t-none-eabi', '-mthumb', '-O2', '-ffreestanding', '-fno-builtin', '-Wall', '-Wno-parentheses',
                *(f'-D{n}={a:#x}' for n, a in B['data'].items()), f'-DNAME_TEXT={BUS + dialogue.D["names"][0]:#x}', '-c', src)
        run('ld.lld', '-e', 'print', f'-Ttext={BUS + at:#x}', '-z', 'norelro', '--section-start=.rodata=' + hex(BUS + at + B['rodata']),
            *(f'--defsym={n}={BUS + a + 1:#x}' for n, a in stubs.items()), 'battle.o', 'data.o', '-o', 'e.elf')
        run('llvm-objcopy', '-O', 'binary', '--only-section=.text', '--only-section=.rodata', 'e.elf', 'e.bin')
        found = {n: (int(a, 16) & ~1) - BUS for a, kind, n in (x.split() for x in run('llvm-nm', 'e.elf').splitlines() if len(x.split()) == 3) if kind == 'T'}
        return Path(d, 'e.bin').read_bytes(), found


def expect(rom, at: int, raw: bytes, report, what: str) -> None:
    if bytes(rom[at:at + len(raw)]) != raw:
        report.fail('bytes', f'{at:#x}', f'not {what}')


def apply(rom: bytearray, _snes, report, stressed: bool = False) -> None:
    start, end = B['code']
    text, last = B['text']
    if any(rom[start:end]) or any(rom[text:last]):
        report.fail('bytes', 'battle', 'the free area is not empty')
    japanese = dialogue.dumped()

    def put(raw: bytes) -> int:
        nonlocal text
        if text + len(raw) > last:
            raise SystemExit('battle: the words do not fit in their area')
        rom[text:text + len(raw)] = raw
        text += len(raw)
        return BUS + text - len(raw)

    def wide(key: str) -> str:
        out = key[-2:]
        while small_width(out + 'W') <= B['room'][key.partition(':')[0]]:
            out += 'Wm'[len(out) & 1]
        return out

    def words(group: str) -> dict[int, str]:
        keys = {int(k.split(':')[1], 16): k for k in japanese if k.startswith(group + ':')}
        return {i: wide(k) for i, k in keys.items()} if stressed else dialogue.english_of(group)

    if not stressed:
        for key, room in limits().items():
            group, _, i = key.partition(':')
            en = dialogue.english_of(group).get(int(i, 16))
            if not en:
                continue
            try:
                if small_width(en) > room:
                    report.fail('width', key, f'{small_width(en)} px in battle, there are {room}: {en}')
            except KeyError as e:
                report.fail('letter', key, f'not in the small letters: {e}')

    shouts = [0] * B['shouts']
    for i, en in words('shout').items():
        shouts[i] = put(english.encode(en) + b'\0')
    for i, en in words('taunt').items():
        named = japanese[f'taunt:{i:03X}']['jp'][0] in B['self'] if stressed else en.startswith(SELF)
        line = english.encode(en.removeprefix(SELF).lstrip())
        raw = (b'\x01 ' if named else b'') + line
        to = put(bytes([len(raw) - 1]) + raw + b'\0')
        for ref in japanese[f'taunt:{i:03X}']['refs']:
            struct.pack_into('<I', rom, int(ref, 16), to)
    cancel = words('cancel').get(0)
    if cancel:
        rom[B['cancel']:B['cancel'] + 4] = dialogue.token(put(english.encode(cancel) + b'\0') - BUS) + b'\0'

    where = B['box']
    expect(rom, where, bytes.fromhex('0022 4946 0878 5146'), report, 'the letters of a name being counted')

    names = list(struct.unpack(f'<{len(dialogue.NAMES) // 4}I', dialogue.NAMES))
    stubs = {f'game_{n}': at for n, (at, _) in HOOKS.items()} | {f'game_{n}': at for n, at in B['routines'].items()} | {'resolve': dialogue.ROUTINES['resolve']}
    code, routines = compile_engine(start, stubs, {'NAMES': names, 'SHOUTS': shouts})
    if start + len(code) > end:
        report.fail('limit', 'battle', f'{len(code)} bytes of code')
    rom[start:start + len(code)] = code
    for name, (was, places) in HOOKS.items():
        if len(places) != B['count'][name]:
            report.fail('bytes', name, f'{len(places)} calls, there were {B["count"][name]}')
        for a in places:
            rom[a:a + 4] = dialogue.call(a, routines[name])
    skip = (B['box_end'] - (where + 6) - 4) >> 1                    # mov r0, r9; bl box; b to the end
    rom[where:where + 8] = bytes.fromhex('4846') + dialogue.call(where + 2, routines['box']) + struct.pack('<H', 0xE000 | skip)
    where, row_code = B['row_code'], struct.unpack_from('<I', rom, B['row_code'])[0]
    if row_code != B['data']['ROW_CODE']:
        report.fail('bytes', f'{where:#x}', 'not the case of a new row')
    struct.pack_into('<I', rom, where, BUS + routines['next_row'])
    where = B['window']                                             # adds r0, r5, #0; bl window_letter; b to where both ways meet
    expect(rom, where, bytes.fromhex('203d 2d06 2d0e 9269'), report, 'the letter of a message in a battle')
    rom[where:where + 8] = bytes.fromhex('281c') + dialogue.call(where + 2, routines['window_letter']) + struct.pack('<H', 0xE000 | (B['window_end'] - (where + 6) - 4) >> 1)
    print(f'battle: {len(code)} bytes of code and letters, {sum(len(p) for _, p in HOOKS.values())} calls')
