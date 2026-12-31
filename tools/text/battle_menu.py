"""Build step: the battle command menu in English, drawn by tools/engine/menu.c. Same file in bof1 and bof2; addresses in game.MENU.

The words are in src/text/battle-menu.tsv, the letters in src/font/menu-letters.txt (drawn for this project). The game's code still decides when the
menu is drawn and what a command does: the calls that draw the window, the name bar and the pop-ups come here, and so do the keys before the game
reads them. The menu's debug words (never shown) are not drawn any more."""

import csv
import struct
import subprocess
import tempfile
from pathlib import Path

import dialogue
import game

BUS = 0x08000000
M = game.MENU
ROOM = {4: 48, 5: 48}                   # pixels: the left menu; every other word has 32
BAR = 63 - 1                            # inside the bar, for the name and the level
# the cursor's numbers: the list, then Rush, Flee, Formation, Defend. Each is up to two 32x8 sprites: x, y
HIGHLIGHTS = [[(120, 64)], [(120, 76)], [(120, 88)], [(120, 100)], [(56, 54), (72, 54)], [(168, 66)], [(56, 66), (72, 66)], [(168, 54)]]


def letters() -> dict[str, list[str]]:
    """The font file: a line with the letter, then its eight rows ('#' ink, '.' none)."""
    lines = (game.REPO / 'src/font/menu-letters.txt').read_text().split('\n')
    lines = [ln for ln in lines if ln and not ln.startswith('//')]
    return {lines[i]: lines[i + 1:i + 9] for i in range(0, len(lines), 9)}


def small_letters() -> tuple[bytes, bytes]:
    """Widths and ink from 0x20 to 0x7E, eight rows a letter."""
    widths, ink = bytearray(0x5F), bytearray(8 * 0x5F)
    widths[0] = 3
    for ch, rows in letters().items():
        n = ord(ch) - 0x20
        widths[n] = len(rows[0]) + 1
        for y, row in enumerate(rows):
            ink[n * 8 + y] = sum(0x80 >> x for x, dot in enumerate(row) if dot == '#')
    return bytes(widths), bytes(ink)


def compile_code(at: int, words: list[str]) -> tuple[bytes, dict[str, int]]:
    """The code for file offset `at`, and the file offset of each of its routines."""
    widths, ink = small_letters()
    names = struct.unpack(f'<{len(dialogue.NAMES) // 4}I', dialogue.NAMES)
    with tempfile.TemporaryDirectory() as d:
        def run(*cmd):
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f'{cmd[0]}: {r.stderr}')
            return r.stdout
        Path(d, 'data.c').write_text(
            ''.join(f'const unsigned char {n}[] = {{{",".join(map(str, b))}}};\n' for n, b in (('LETTER_WIDTH', widths), ('LETTER_INK', ink)))
            + f'const unsigned int NAMES[] = {{{",".join(map(str, names))}}};\n'
            + f'const char *const WORDS[] = {{{",".join(chr(34) + w + chr(34) for w in words)}}};\n')
        for src in (str(game.REPO / 'tools/engine/menu.c'), 'data.c'):
            run('clang', '--target=armv4t-none-eabi', '-mthumb', '-Os', '-ffreestanding', '-fno-builtin', '-Wall', '-Wno-parentheses', '-Wno-trigraphs',
                f'-DBOF={game.BOF}', *(['-DTYPED_ENGLISH'] if hasattr(game, 'LABELS') else []), '-c', src)
        Path(d, 'e.ld').write_text(f'SECTIONS {{ . = {BUS + at:#x}; .text : {{ *(.text*) *(.rodata*) }} /DISCARD/ : {{ *(.ARM.exidx*) }} }}')
        run('ld.lld', '-e', 'menu_list', f'--defsym=GAME_LETTERS={M["small_font"]:#x}', 'menu.o', 'data.o', '-T', 'e.ld', '-o', 'e.elf')
        run('llvm-objcopy', '-O', 'binary', '--only-section=.text', 'e.elf', 'e.bin')
        found = {n: (int(a, 16) & ~1) - BUS for a, kind, n in (x.split() for x in run('llvm-nm', 'e.elf').splitlines() if len(x.split()) == 3) if kind == 'T'}
        return Path(d, 'e.bin').read_bytes(), found


def branch(at: int, to: int) -> bytes:
    return struct.pack('<H', 0xE000 | (to - at - 4) >> 1 & 0x7FF)


def apply(rom: bytearray, _snes, report) -> None:
    start, end = game.MENU_FREE
    if len(set(rom[start:end])) != 1:
        report.fail('bytes', 'menu', 'the free area is not empty')
    with open(game.REPO / 'src/text/battle-menu.tsv', encoding='utf-8') as f:
        english = {r['ja']: r['en'] for r in csv.DictReader(f, delimiter='\t')}
    widths = small_letters()[0]

    def width(text: str) -> int:
        missing = [c for c in text if not 0x20 <= ord(c) < 0x7F or not widths[ord(c) - 0x20]]
        if missing:
            report.fail('letter', text, f'not in the small letters: {"".join(missing)}')
            return 0
        return max(sum(widths[ord(c) - 0x20] for c in text) - 1, 0)

    words = [english[ja] if ja else '' for ja in M['words']]
    for i, w in enumerate(words):
        if width(w) > ROOM.get(i, 32):
            report.fail('width', w, f'{width(w)} px in {ROOM.get(i, 32)}')
    for i, en in dialogue.english_of('hero').items():
        if width(en) + 3 + width('Lv.99') > BAR:
            report.fail('width', f'hero:{i:03X}', f'{width(en)} px in the name bar, there are {BAR - 3 - width("Lv.99")}: {en}')

    code, routines = compile_code(start, words)
    if len(code) > end - start:
        report.fail('limit', 'menu', f'{len(code)} bytes of code')
    rom[start:start + len(code)] = code
    for name, places, was in M['calls']:
        for at in places:
            if rom[at:at + 4] != dialogue.call(at, was):
                report.fail('bytes', f'{at:#x}', f'not a call to {was:#x}')
            rom[at:at + 4] = dialogue.call(at, routines[name])
    for at, was, name, on in M['patches']:
        if rom[at:at + 4] != bytes.fromhex(was):
            report.fail('bytes', f'{at:#x}', f'not {was}')
        rom[at:at + 4] = dialogue.call(at, routines[name])
        if on:
            rom[at + 4:at + 6] = branch(at + 4, on)
    for at, was, on in M['skips']:
        if rom[at:at + 2] != bytes.fromhex(was):
            report.fail('bytes', f'{at:#x}', f'not {was}')
        rom[at:at + 2] = branch(at, on)
    for at, was, name in M.get('pointers', ()):
        if struct.unpack_from('<I', rom, at)[0] != was:
            report.fail('bytes', f'{at:#x}', f'not {was:#x}')
        struct.pack_into('<I', rom, at, BUS + routines[name])
    for at, was, now in M.get('bytes', ()):
        if rom[at] != was:
            report.fail('bytes', f'{at:#x}', f'not {was:#x}')
        rom[at] = now
    size = M['highlight_size']
    for i, sprites in enumerate(HIGHLIGHTS):
        row = b''.join(struct.pack('<4H', 0x4000 | x, 0x4000 | y, 1, 0) for x, y in sprites)
        at = M['highlights'] + (M['highlight_first'] + i) * size
        rom[at:at + size] = row.ljust(size, b'\0')
    print(f'battle menu: {len(code)} bytes of code and letters')
