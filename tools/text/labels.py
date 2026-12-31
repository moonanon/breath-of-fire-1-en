"""Build step: English in the menus (tools/engine/labels.c). Addresses in game.LABELS; the strings themselves are put in by dialogue.py.

The game's two menu printers begin with a jump to ours. Ours calls the game's for Japanese through a stub: the instructions the jump
replaced, then the rest of the printer."""

import struct
import subprocess
import tempfile
from pathlib import Path

import battle_menu
import dialogue
import english
import game
import gba

BUS = 0x08000000
L = game.LABELS
STUB = 16
PICTURE_ROOM = 37                                                    # pixels from the word's first cell to the frame


def sprite_calls() -> list[int]:
    """Every call that adds a sprite: the hook itself knows which of them are words."""
    rom, there = game.ROM.read_bytes(), L['sprite']
    return [a for a in range(0x20000, 0xA0000, 2) if rom[a + 1] >> 3 == 0x1E and rom[a:a + 4] == dialogue.call(a, there)]


PICTURES = sprite_calls()
FILL = 0x17                                                          # fills the rest of a copied field; the printers pass over it
# The two pages of the name entry, by place: 40 on the left (five a row), 40 on the right, four at the side. A page puts one case on each side.
UPPER, LOWER, SIDE = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ    0123456789', 'abcdefghijklmnopqrstuvwxyz              ', ' ?!-.'
CLAIMS = [(*L['code'], 'labels', 'code and small letters'), (*L['text'], 'labels', 'words'),
          *((int(k.split(':')[1], 16), int(k.split(':')[1], 16) + n, 'labels', 'marker in a copied string') for k, n in L['copied'].items()), *((a, a + 8, 'labels', f'entry: {n}') for n, a in L['entries'].items()),
          (L['part'][0], L['part'][0] + 4, 'labels', 'call: a name by itself'), *((a, a + 4, 'labels', 'call: a word that was a picture') for a in PICTURES),
          *((a, a + 4, 'labels', 'call: how many of an item') for a in L.get('count', ())),
          (L['entry_page'], L['entry_page'] + 8, 'labels', 'entry: letters of the name entry'), (L['grid'], L['grid'] + 168, 'labels', 'letters of the name entry'),
          *((a, a + 1, 'labels', what) for a, (_, _, what) in L.get('bytes', {}).items())]


small_letters = battle_menu.small_letters


def compile_engine(at: int, stubs: dict[str, int], lists: dict[str, list[int]]) -> tuple[bytes, dict[str, int]]:
    arrays = zip(('WIDTH', 'INK', 'SMALL_WIDTH', 'SMALL_INK'), dialogue.letters() + small_letters())
    with tempfile.TemporaryDirectory() as d:
        def run(*cmd):
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f'{cmd[0]}: {r.stderr}')
            return r.stdout
        Path(d, 'data.c').write_text(''.join(f'const unsigned char {n}[] = {{{",".join(map(str, b))}}};\n' for n, b in arrays))
        with open(Path(d, 'data.c'), 'a') as f:
            f.writelines(f'const unsigned int {n}[] = {{{",".join(map(str, v))}}};\n' for n, v in lists.items())
        for src in (str(game.REPO / 'tools/engine/labels.c'), 'data.c'):
            run('clang', '--target=armv4t-none-eabi', '-mthumb', '-O2', '-ffreestanding', '-fno-builtin', '-Wall', '-Wno-parentheses', '-DTYPED_ENGLISH', f'-DBOF={game.BOF}', f'-DNAME_TEXT={BUS + dialogue.D["names"][0]:#x}',
                f'-DPICTURE={min(L["pictured"]):#x}', *(f'-D{n}={a:#x}' for n, a in L['data'].items()), '-c', src)
        run('ld.lld', '-e', 'tall', f'-Ttext={BUS + at:#x}', '-z', 'norelro', '--section-start=.rodata=' + hex(BUS + at + 0x1400),
            *(f'--defsym={n}={BUS + a + 1:#x}' for n, a in stubs.items()), 'labels.o', 'data.o', '-o', 'e.elf')
        run('llvm-objcopy', '-O', 'binary', '--only-section=.text', '--only-section=.rodata', 'e.elf', 'e.bin')
        found = {n: (int(a, 16) & ~1) - BUS for a, kind, n in (x.split() for x in run('llvm-nm', 'e.elf').splitlines() if len(x.split()) == 3) if kind == 'T'}
        return Path(d, 'e.bin').read_bytes(), found


def in_game_code(ch: str) -> int:
    return gba.BYTES[gba.HIRA[ord(ch) - 97] if 'a' <= ch <= 'z' else '．' if ch == '.' else 'ー' if ch == '-' else ch][0]


def words(rom: bytearray, put, stressed: bool, report) -> list[int]:
    """English for the copied strings, put in as name tokens, and for the pictures: where each lies, 0 if there is none yet."""
    japanese, pictured = dialogue.dumped(), []
    for key, size in L['copied'].items():
        en = dialogue.wide_label(key[-3:], japanese[key]['jp']) if stressed else dialogue.english_of(key.split(':')[0]).get(int(key.split(':')[1], 16))
        at = int(japanese[key]['at'], 16)
        if en:                                                          # the copy takes `size` bytes from where the original lies
            new = dialogue.token(put(en) - BUS).ljust(size, bytes([FILL]))
            rom[at:at + size] = new
    for tile, jp in L['pictured'].items():
        en = f'{tile:03X}mWi' if stressed else dialogue.english_of('picture').get(tile)
        if en and english.width(en) > PICTURE_ROOM:
            report.fail('width', f'picture:{tile:X}', f'{english.width(en)} px in {PICTURE_ROOM}: {en}')
        pictured.append(put(en) if en else 0)
    return pictured


def patches(rom: bytearray, report) -> None:
    """Single bytes of the menus' own data, such as the width of a cursor."""
    for at, (was, new, _) in L.get('bytes', {}).items():
        if rom[at] != was:
            report.fail('bytes', f'{at:#x}', f'not {was}')
        rom[at] = new


def jump(to: int) -> bytes:
    return struct.pack('<HHI', 0x4B00, 0x4718, BUS + to + 1)          # ldr r3, [pc]; bx r3; the address


def back(to: int) -> bytes:
    return struct.pack('<HHI', 0x4F00, 0x4738, BUS + to + 1)          # the same by r7: both printers have saved it by then, and r3 may hold the cell


def apply(rom: bytearray, _snes, report, stressed: bool = False) -> None:
    start, end = L['code']
    if any(rom[start:end]):
        report.fail('bytes', 'labels', 'the free area is not empty')
    stubs, at = {}, start
    for name, entry in L['entries'].items():
        if entry % 4 or struct.unpack_from('<H', rom, entry)[0] != 0xB5F0:
            report.fail('bytes', f'{entry:#x}', 'not the start of a printer')
        rom[at:at + STUB] = bytes(rom[entry:entry + 8]) + back(entry + 8)
        stubs[f'game_{name}'] = at
        at += STUB
    where, printer = L['part']
    text, last = L['text']
    if any(rom[text:last]):
        report.fail('bytes', 'labels', 'the text area is not empty')

    def put(en: str) -> int:
        nonlocal text
        raw = english.encode(en) + b'\0'
        if text + len(raw) > last:
            report.fail('limit', 'labels', 'the words do not fit')
        rom[text:text + len(raw)] = raw
        text += len(raw)
        return BUS + text - len(raw)

    pictured = words(rom, put, stressed, report)
    patches(rom, report)
    pages = (UPPER + LOWER + SIDE[1:], LOWER + UPPER + SIDE[1:])
    # the places run: 40 on the left, 39 on the right, the 40th of the right (alone at the side), four at the side
    if any(len(p) != 84 for p in pages):
        raise SystemExit('labels: a page of the name entry has 84 places')
    rom[L['grid']:L['grid'] + 168] = bytes(in_game_code(c) for p in pages for c in p)
    names = list(struct.unpack(f'<{len(dialogue.NAMES) // 4}I', dialogue.NAMES))
    code, routines = compile_engine(at, {**stubs, 'game_name': printer, 'game_sprite': L['sprite']},
                                    {'NAMES': names, 'PICTURED': pictured, 'NARROW': [BUS + int(r, 16) for k in L.get('narrow', ()) for r in dialogue.dumped()[k]['refs']] + [0]})
    if at + len(code) > end:
        report.fail('limit', 'labels', f'{len(code)} bytes of code')
    rom[at:at + len(code)] = code
    for name, entry in L['entries'].items():
        rom[entry:entry + 8] = jump(routines[name])
    if bytes(rom[where:where + 4]) != dialogue.call(where, printer):
        report.fail('bytes', f'{where:#x}', f'not a call to {printer:#x}')
    rom[where:where + 4] = dialogue.call(where, routines['part'])
    for where in L.get('count', ()):
        if bytes(rom[where:where + 4]) != dialogue.call(where, L['data']['NAME_CALL'] - BUS):
            report.fail('bytes', f'{where:#x}', 'not a call that prints the count of an item')
        rom[where:where + 4] = dialogue.call(where, routines['count'])
    for where in PICTURES:
        if bytes(rom[where:where + 4]) != dialogue.call(where, L['sprite']):
            report.fail('bytes', f'{where:#x}', 'not a call that adds a sprite')
        rom[where:where + 4] = dialogue.call(where, routines['sprite'])
    rom[L['entry_page']:L['entry_page'] + 8] = jump(routines['entry_page'])
    print(f'labels: {len(code)} bytes of code and letters')
