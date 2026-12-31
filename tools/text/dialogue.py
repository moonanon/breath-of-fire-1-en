"""Build step: English messages, and the engine that prints them (tools/engine/dialogue.c). Same file in bof1 and bof2; addresses in game.DIALOGUE.

English is read from src/text/en/<group>.tsv (key, English), for the groups script, place, item, weapon, armour, hero. A line without English
stays Japanese. `stress` fills every line with made-up English of the most rows and pixels it may have (tools/build.py --stress)."""

import re
import struct
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import dump_gba
import english
import game
import gba
from PIL import Image

BUS = 0x08000000
D = game.DIALOGUE
FONT = game.REPO / 'src/font/en-vwf.png'
CLAIMS = [(*D['code'], 'dialogue', 'engine and letters'), (*D['text'], 'dialogue', 'English strings'), (*D['names'], 'dialogue', 'names behind tokens'),
          *((a, a + 4, 'dialogue', 'call') for a in (*D['calls'], *D.get('codes', ()))), *((a, a + 2, 'dialogue', 'letters of an inserted name') for a in D['room']),
          (game.TEXT['tables']['script'][0], game.TEXT['tables']['script'][0] + 4 * game.TEXT['tables']['script'][1], 'dialogue', 'message pointers')]


def call(at: int, to: int) -> bytes:
    far = to - (at + 4)
    return struct.pack('<HH', 0xF000 | far >> 12 & 0x7FF, 0xF800 | far >> 1 & 0x7FF)


def letters() -> tuple[bytes, bytes]:
    """Widths and ink from 0x20 to 0xEC."""
    sheet, first, (w, h) = Image.open(FONT).convert('L'), english.FONT['first'], english.FONT['cell']
    codes = {i: chr(i) for i in range(0x20, 0x7F)} | {v: k for k, v in english.EXTRA.items()}
    widths, ink = bytearray(0xED - 0x20), bytearray(16 * (0xED - 0x20))
    order = english.FONT.get('order')
    for code, ch in codes.items():
        ch = english.glyph(ch)
        if ch not in english.FONT['widths']:
            continue
        n = order.index(ch) if order else ord(ch) - first
        x0, y0 = n % (sheet.width // w) * w, n // (sheet.width // w) * h
        widths[code - 0x20] = english.FONT['widths'][ch]
        for y in range(h):
            ink[(code - 0x20) * 16 + y] = sum(0x80 >> x for x in range(w) if sheet.getpixel((x0 + x, y0 + y)) < 128)
    return bytes(widths), bytes(ink)


def small_letters() -> tuple[bytes, bytes]:
    import battle_menu                                               # which imports this file
    return battle_menu.small_letters()


def shaped(en: str, widths: tuple[int, ...], small: bool) -> list[str]:
    """Rows of a text whose rows have widths of their own. One row more than there are widths means it does not fit."""
    sizes = small_letters()[0] if small else None
    size = lambda s: sum(sizes[ord(c) - 0x20] for c in s) if small else english.width(s)
    if small and (bad := {c for c in en if not ' ' <= c <= '~' or not sizes[ord(c) - 0x20]}):
        raise KeyError(''.join(sorted(bad)))
    out = ['']
    for word in en.split(' '):
        more = f'{out[-1]} {word}' if out[-1] else word
        if size(more) <= widths[min(len(out), len(widths)) - 1]:
            out[-1] = more
        elif out[-1]:
            out.append(word)
        else:
            raise KeyError(f'{word}, too long for a row')
    return out


def wide_shape(key: int, widths: tuple[int, ...], small: bool) -> str:
    text, k = f'{key:03X}', 0
    while len(shaped(f'{text} {WORDS[k % len(WORDS)]}', widths, small)) <= len(widths):
        text, k = f'{text} {WORDS[k % len(WORDS)]}', k + 1
    return text


def compile_engine(at: int, names: bytes, composed: bool) -> tuple[bytes, dict[str, int]]:
    widths, ink = letters()
    with tempfile.TemporaryDirectory() as d:
        def run(*cmd):
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f'{cmd[0]}: {r.stderr}')
            return r.stdout
        arrays = ''.join(f'const unsigned char {n}[] = {{{",".join(map(str, b))}}};\n' for n, b in (('WIDTH', widths), ('INK', ink), *(zip(('SMALL_WIDTH', 'SMALL_INK'), small_letters()) if SHAPES else ())))
        Path(d, 'data.c').write_text(arrays + f'const unsigned int NAMES[] = {{{",".join(map(str, struct.unpack(f"<{len(names) // 4}I", names)))}}};\n')
        for src in (str(game.REPO / 'tools/engine/dialogue.c'), 'data.c'):
            run('clang', '--target=armv4t-none-eabi', '-mthumb', '-Os', '-ffreestanding', '-fno-builtin', '-Wall', '-Wno-parentheses', '-Wno-unused-function', f'-DBOF={game.BOF}',
                *(['-DTYPED_ENGLISH'] if hasattr(game, 'LABELS') else []), *(['-DCOMPOSED_ENGLISH'] if composed else []),
                f'-DNAME_TEXT={BUS + D["names"][0]:#x}', '-c', src)
        defs = [f'--defsym={n}={BUS + a + 1:#x}' for n, a in D['routines'].items()]
        run('ld.lld', '-e', 'letter', f'-Ttext={BUS + at:#x}', '-z', 'norelro', '--section-start=.rodata=' + hex(BUS + at + 0x600), *defs,
            'dialogue.o', 'data.o', '-o', 'e.elf')
        run('llvm-objcopy', '-O', 'binary', '--only-section=.text', '--only-section=.rodata', 'e.elf', 'e.bin')
        found = {n: (int(a, 16) & ~1) - BUS for a, kind, n in (x.split() for x in run('llvm-nm', 'e.elf').splitlines() if len(x.split()) == 3) if kind == 'T'}
        return Path(d, 'e.bin').read_bytes(), found


def load(group: str) -> dict[int, str]:
    """<group>.tsv, and <group>.<batch>.tsv from the lanes (lanes.py)."""
    folder, out = game.REPO / 'src/text/en', {}
    for f in (folder / f'{group}.tsv', *sorted(folder.glob(f'{group}.*.tsv'))):
        for ln in f.read_text().splitlines() if f.exists() else ():
            if ln and not ln.startswith('#'):
                k, en = ln.split('\t')
                if int(k, 16) in out:
                    raise SystemExit(f'{f.name}: {k} has English in another file already')
                if en:
                    out[int(k, 16)] = en.replace('\\n', '\n')
    return out


ROUTINES: dict[str, int] = {}                                        # where the engine's routines are: set by apply, used by battle.py
NAMES = bytes(8)                                                     # the party's names, stored and in full: set by apply, used by labels.py too
COPIED = getattr(game, 'LABELS', {}).get('copied', {})               # labels.py puts these in
LEAVE = D.get('leave', ())
SHAPES = {i: s for ids, *s in D.get('shapes', ()) for i in ids}          # message: pixels of each row, small letters?, cells before the first letter
TOKEN = 0x16                                                         # tools/engine/name.h
WORDS = 'Wow, my mammoth wardrobe must make women swoon with wonder every warm summer morning, Wim.'.split()


@lru_cache(maxsize=None)
def game_rom() -> bytes:
    return game.ROM.read_bytes()


@lru_cache(maxsize=None)
def dumped() -> dict:
    return dump_gba.dump(game_rom())[0]


@lru_cache(maxsize=None)
def english_of(group: str) -> dict[int, str]:
    return load(group)


def token(at: int) -> bytes:
    """Three bytes that stand for the name at this ROM address."""
    high, low = divmod(at - D['names'][0], 255)
    if not 0 <= high < 255:
        raise SystemExit(f'dialogue: {at:#x} is out of reach of a name token')
    return bytes([TOKEN, low + 1, high + 1])


def held_names(group: str) -> list[tuple[int, int]]:
    """Address and room of each name that lies inside a record, with no pointer to it."""
    at, step, n, room = game.TEXT['fields'][group]
    return [(at + step * i, room) for i in range(n)]


def claims() -> list[tuple[int, int, str, str]]:
    """CLAIMS and every address of a string outside the script (the script's own table is in CLAIMS)."""
    script = CLAIMS[-1]
    refs = {int(r, 16) for k, v in dumped().items() if not k.startswith('script') and k not in COPIED and k.partition(':')[0] not in LEAVE for r in v.get('refs') or ()}
    named = [(a, a + 4, 'dialogue', 'default name') for places in D.get('stored_names', {}).values() for a in places]
    held = [(at, at + room, 'dialogue', f'{group} name') for group in D.get('held_names', ()) for at, room in held_names(group)]
    return CLAIMS + named + held + [(r, r + 4, 'dialogue', 'string address') for r in sorted(refs) if not script[0] <= r < script[1] and not drawn(r)]


@lru_cache(maxsize=None)
def help_lines() -> set[int]:
    """The messages shown in a help window of one row: the records of spells and items name them (D['help']). A few names are of longer messages: not help."""
    rom = game_rom()
    ids = {struct.unpack_from('<H', rom, at + step * i + field)[0] & 0xFFF for at, step, n, field in D.get('help', ()) for i in range(n)}
    return {i for i in ids if (r := dumped().get(f'script:{i:03X}')) and not re.search(r'\{0[39]\}', r['jp'])}


def drawn(ref: int) -> bool:
    """The battle menu step draws this label itself."""
    return any(a <= ref < b for a, b, who, _ in game.CLAIMS if who == 'battle menu')


def room(jp: str) -> int:
    """Pixels the original takes: 8 a letter, 16 a kanji."""
    return 8 * sum(t[0] != '{' or t in ('{FC}', '{FD}') for t in re.findall(r'\{[^}]*\}|.', jp)) + 8 * len(re.findall(r'[一-鿿]', jp))


def wide_label(key: str, jp: str) -> str:
    """As wide as the original, its number in front, its codes kept."""
    out = ''.join(english.from_japanese(jp)) + key[-3:]
    while english.width(out + 'W') - sum(english.ROOM.get(m[1], 0) for m in english.TAG.finditer(out)) <= room(jp):
        out += 'Wm'[len(out) & 1]
    return out


def columns(key: str, jp: str) -> tuple[int, ...]:
    """A menu of words side by side, written `Items|Zenny`: the cell where each begins, as the cursor stands there. Empty for any other string."""
    if key in D.get('side_cells', {}):
        return D['side_cells'][key]
    at = tuple(m.start() for m in re.finditer(r'(?<=  )(?! )', jp)) if key.partition(':')[0] in D.get('side_by_side', ()) else ()
    return (0, *at) if at else ()


def block(group: str, refs: list[str]) -> tuple[int, int] | None:
    """Text laid over a scene: its pixels a row and its rows, down to the foot of the screen from the cell the game starts it at."""
    if group not in D.get('blocks', {}):
        return None
    addresses, places, px = D['blocks'][group]
    place = struct.unpack_from('<H', game_rom(), places + (int(refs[0], 16) - addresses) // 4 * 2)[0]
    return px, (23 - (place >> 5)) // 2


BLOCK_CELLS = 159                                                    # half of the 319 tiles free over a scene: labels.c, SCENE_SPARE


def block_cells(text: str, px: int) -> int:
    """Cells a text over a scene takes, two tiles each, its shadow one pixel wide."""
    return sum(-(-(english.width(row) + 1) // 8) for row in english.rows(text, px))


def wide_block(key: str, jp: str, px: int, most: int) -> str:
    """Full rows, as many as there is room for."""
    text, k = ' '.join([key[-3:], *english.from_japanese(jp)]), 0
    while len(english.rows(more := f'{text} {WORDS[k % len(WORDS)]}', px)) <= most and block_cells(more, px) <= BLOCK_CELLS:
        text, k = f'{text} {WORDS[k % len(WORDS)]}', k + 1
    return text


def wide_prompt(key: str, jp: str, cells: tuple[int, int]) -> str:
    """A prompt that fills its row up to the answers."""
    ask = '|Yes|No' if re.search(r'はい +いいえ$', jp) else ''
    out = lead(jp) + key[-3:] + ''.join(english.from_japanese(jp))
    while english.prompt_fits(out + 'Wm'[len(out) & 1] + ask, cells):
        out += 'Wm'[len(out) & 1]
    return out + ask


def lead(jp: str) -> str:
    """A script message shown as a prompt starts one cell in."""
    return ' ' if jp.startswith(' ') and not jp.endswith('いいえ') else ''


def stress(key: int, jp: str) -> str:
    """As many full rows as the original has pages, its id in front, every code kept."""
    px, most = D['row'], 1 if key in help_lines() else D['rows']
    out, asks = [], re.search(r'\{0[39]\}([^{}]*\S {3,}[^{}]*)\{07 (\w\w)\}$', jp)
    if asks:                                                         # a question: its answers go on the last row
        jp = jp[:asks.start()]
    for n, page in enumerate(jp.split('{09}')):
        tags = ' '.join(t for t in english.from_japanese(page))
        text, k = f'{key:03X}.{n}' + (f' {tags}' if tags else ''), 0
        while True:
            more = f'{text} {WORDS[k % len(WORDS)]}'
            if len(english.rows(more, px)) > most - (asks is not None and n == jp.count('{09}')):
                break
            text, k = more, k + 1
        out.append(text)
    return '{p}'.join(out) + (f'\nWimmin|Mommies{{num:{asks[2]}}}' if asks else '')


RISE = re.compile(r'\{07 3[7-9A-D]\}.*$')


def piece(jp: str) -> str:
    """A part of the battle's closing message as the game copies it: up to its first rise of a stat. The original's run on into the next part."""
    return RISE.sub(lambda m: m[0][:7], jp)


def stress_piece(key: int, jp: str) -> str:
    """Short, as all the parts share D['composed_room'] bytes."""
    pages = [' '.join([f'{key:03X}', *english.from_japanese(page)]) for page in jp.split('{09}')]
    return '{p}'.join(pages) + ('' if RISE.search(jp) else ' Wow!')


CODES = r'(?:\{\w+(?::[0-9A-F ]+)?\}|\s)*'
QUOTED = re.compile(CODES + r'["“][^"“”]*(?:["”]' + CODES + ')?')      # opened and never closed, or closed only at the end


def check(key: str, jp: str, en: str, report) -> None:
    want, have = sorted(english.from_japanese(jp)), sorted(m[0] for m in english.TAG.finditer(en))
    loose = {'{p}', '{w}', '{W}'}                                    # pages and pauses may move, join or go
    if [t for t in want if t not in loose] != [t for t in have if t not in loose]:
        report.fail('codes', key, f'has {" ".join(have)}, the original {" ".join(want)}')
    for bad, why in ((r'[ぁ-ヺ一-鿿]', 'Japanese in the English'), (r'\.{4,}', 'more than three dots'), (r'\.\.\.!', '"...!"'),
                     (r'[~*]', 'a tilde or asterisk'), (r'  ', 'two spaces')):
        if re.search(bad, en):
            report.fail('style', key, why)
    if any(QUOTED.fullmatch(row) for row in re.split(r'\{p\}|\n', en)):
        report.fail('style', key, 'quotation marks round what is said')


def apply(rom: bytearray, _snes, report, stressed: bool = False) -> None:
    start, end = D['text']
    if len(rom) < end:
        rom.extend(b'\0' * (end - len(rom)))
    if any(rom[start:end]) or any(b not in (0, 0xFF) for b in rom[slice(*D['code'])]):
        report.fail('bytes', 'dialogue', 'the free area is not empty')
    at = start

    def put(raw: bytes) -> int:
        nonlocal at
        here = at
        if here + len(raw) > end:
            raise SystemExit('dialogue: the English does not fit in its area')
        rom[here:here + len(raw)] = raw
        at += len(raw)
        return BUS + here

    names_at, names_end = D['names']
    if any(rom[names_at:names_end]):
        report.fail('bytes', 'dialogue', 'the area for names is not empty')

    def put_name(raw: bytes) -> int:
        nonlocal names_at
        if names_at + len(raw) > names_end:
            raise SystemExit('dialogue: the names do not fit in their area')
        rom[names_at:names_at + len(raw)] = raw
        names_at += len(raw)
        return put(token(names_at - len(raw)) + b'\0')

    japanese = dumped()
    parts, one_row = D.get('composed', ()), D.get('prompts', ())
    cells = lambda i: D['prompt_answers'][i >= 0xA00]
    for i in parts:
        japanese[f'script:{i:03X}']['jp'] = piece(japanese[f'script:{i:03X}']['jp'])
    base, n = game.TEXT['tables']['script']
    lines = load('script')
    if stressed:
        lines = {i: wide_shape(i, *SHAPES[i][:2]) if i in SHAPES else wide_prompt(f'{i:03X}', japanese[f'script:{i:03X}']['jp'], cells(i)) if i in one_row else (stress_piece if i in parts else stress)(i, japanese[f'script:{i:03X}']['jp']) for i in range(n) if dump_gba.plain(japanese[f'script:{i:03X}']['jp'])}
    size = 0
    for i, en in lines.items():
        key = f'script:{i:03X}'
        check(key, japanese[key]['jp'], en, report)
        if i in parts and en.endswith('}') and not RISE.search(japanese[key]['jp']):
            report.fail('ending', key, 'ends in a number or name: the battle waits for the last letter before it goes on, and would hang')
        try:
            if i in SHAPES:
                widths, small, first = SHAPES[i]
                laid = shaped(en, widths, small)
                if len(laid) > len(widths):
                    report.fail('width', key, f'{len(laid)} rows, there is room for {len(widths)}: {en}')
                struct.pack_into('<I', rom, base + 4 * i, put(b'\x02' * first + b'\x03'.join(english.encode(r) for r in laid) + b'\0'))
                continue
            if i in one_row:
                en = lead(japanese[key]['jp']) + en.lstrip(' ')
                if not english.prompt_fits(en, cells(i)):
                    report.fail('width', key, f'does not fit its row: {en}')
                struct.pack_into('<I', rom, base + 4 * i, put(english.prompt(en, cells(i)) + b'\0'))
                continue
            pages = english.pages(en, D['row'], D['rows'])
            if i in help_lines() and (len(pages) > 1 or len(pages[0]) > 1):
                report.fail('width', key, f'a help line has one row of {D["row"]} px: {en}')
            for page in pages:
                for r in page:
                    if '|' in r:
                        if not english.answers_fit(r):
                            report.fail('width', key, f'the answers do not fit: {r}')
                    elif english.width(r) > D['row']:
                        report.fail('width', key, f'{english.width(r)} px, a row has {D["row"]}: {r}')
            raw = english.message(en, D['row'], D['rows'])
            size += len(raw) + 2 if i in parts else 0                # with the page break the game puts before it
            struct.pack_into('<I', rom, base + 4 * i, put(raw))
        except (KeyError, UnicodeEncodeError) as e:
            report.fail('letter', key, f'not in the font: {e}')
    if parts and size > D['composed_room']:
        report.fail('room', 'composed', f'the parts of a battle\'s closing message take {size} bytes together, the game has {D["composed_room"]}')
    labels = 0
    for key, r in japanese.items():
        group, _, at_ = key.partition(':')
        if group in ('script', 'hero', *LEAVE) or key in COPIED or not r.get('refs'):
            continue
        answers = cells(int(at_, 16)) if group == 'system' else ()
        side, over = columns(key, r['jp']), block(group, r['refs'])
        en = wide_block(at_, r['jp'], *over) if stressed and over else wide_prompt(at_, r['jp'], answers) if stressed and group == 'system' else '|'.join(english.widest(at_[-2:], (b - a) * 8 - 8) for a, b in zip(side, (*side[1:], len(r['jp']) + 1.5))) if stressed and side else wide_label(at_, r['jp']) if stressed else english_of(group).get(int(at_, 16))
        if not en or stressed and not dump_gba.plain(r['jp']) or stressed and any(t[1:-1].partition(':')[0] not in english.TAGS for t in english.from_japanese(r['jp'])):
            continue                                                 # (codes no text has: a table of numbers)
        if not stressed:
            check(key, r['jp'], en, report)
        try:
            if over:
                laid = english.rows(en, over[0])
                if len(laid) > over[1] or any(english.width(x) > over[0] for x in laid):
                    report.fail('width', key, f'{len(laid)} rows, there is room for {over[1]} of {over[0]} px')
                if (n := block_cells(en, over[0])) > BLOCK_CELLS:
                    report.fail('tiles', key, f'{n} cells, there are tiles for {BLOCK_CELLS}: the end would be missing')
                en = '\n'.join(laid)
            raw = (english.prompt(en, answers) if group == 'system' else english.side_by_side(en, side) if side else b'\x03'.join(english.encode(x) for x in en.split('\n'))) + b'\0'
            if group == 'system':
                if not english.prompt_fits(en, answers):
                    report.fail('width', key, f'does not fit its row: {en}')
            elif side:
                if not english.side_fits(en, side, len(r['jp'])):
                    report.fail('width', key, f'{len(side)} words, each in its place: {en}')
            elif not over and english.width(en.replace('\n', '')) > room(r['jp']):
                report.note(key, f'{english.width(en)} px, the original has {room(r["jp"])}: {en}')
        except (KeyError, UnicodeEncodeError) as e:
            report.fail('letter', key, f'not in the font: {e}')
            continue
        if group in game.TEXT.get('sized', {}) and game_rom()[int(r['at'], 16) - 1] & 0x80:
            to = put(bytes([0x80 | len(raw) - 1]) + raw)            # bit 7: read where it lies
        elif group in game.TEXT.get('sized', {}):
            here = put_name(raw) - BUS
            to = put(bytes([3]) + bytes(rom[here:here + 4]))         # copied by the game, so a token
        else:
            to = put_name(raw) if group in D['named'] or key in D.get('copied', ()) else put(raw)
        for ref in (x for x in r['refs'] if not drawn(int(x, 16))):
            struct.pack_into('<I', rom, int(ref, 16), to)
        labels += 1
        whole = int(r['at'], 16)
        if whole % 4 == 0 and all(0x08000000 <= v < 0x08400000 for v in struct.unpack_from('<2I', game_rom(), whole)):
            report.fail('table', key, 'the original is a table of addresses, not text')
    for where in D['room']:
        if rom[where] != 8 or rom[where + 1] >> 3 != 4:
            report.fail('bytes', f'{where:#x}', 'not the limit of eight letters')
        rom[where] = 32
    for group in D.get('held_names', ()):
        for i, en in load(group).items():
            where, size_of = held_names(group)[i]
            put_name(english.encode(en) + b'\0')                     # and the record gets its token: the game copies the whole room, zeros too
            rom[where:where + size_of] = token(names_at - len(english.encode(en)) - 1).ljust(size_of, b'\0')
    heroes = load('hero')
    for i, en in heroes.items():                                    # where the game takes a name from: four letters, `in_full` prints the rest
        for where in D.get('stored_names', {}).get(i, ()):
            if bytes(rom[where:where + 4]) not in {gba.encode(jp).ljust(4, b'\0')[:4] for jp in (japanese[f'hero:{i:03X}']['jp'], 'リュウ')}:
                report.fail('bytes', f'hero:{i:03X}', f'{where:#x} does not hold this name')
            rom[where:where + 4] = gba.encode(stored(en)).ljust(4, b'\0')[:4]
    names = b''.join(gba.encode(stored(en)).ljust(4, b'\0')[:4] + struct.pack('<I', put(english.encode(en) + b'\0')) for en in heroes.values())
    global NAMES
    NAMES = names + bytes(8)
    composed = [i for i in D.get('composed', ()) if i not in lines]
    if D.get('composed') and len(composed) < len(D['composed']) and composed:
        report.note('composed', 'the closing message of a battle is English only when all its parts are: ' + ' '.join(f'{i:03X}' for i in composed))
    code, routines = compile_engine(D['code'][0], NAMES, bool(D.get('composed')) and not composed)
    ROUTINES.update(routines)
    if len(code) > D['code'][1] - D['code'][0]:
        report.fail('limit', 'dialogue', f'{len(code)} bytes of code')
    rom[D['code'][0]:D['code'][0] + len(code)] = code
    for where, (name, was) in D['calls'].items():
        if bytes(rom[where:where + 4]) != call(where, was):
            report.fail('bytes', f'{where:#x}', f'not a call to {was:#x}')
        rom[where:where + 4] = call(where, routines[name])
    for where, (name, was) in D.get('codes', {}).items():               # the reader's table of code routines
        if struct.unpack_from('<I', rom, where)[0] != BUS + was:
            report.fail('bytes', f'{where:#x}', f'not the address of {was:#x}')
        struct.pack_into('<I', rom, where, BUS + routines[name])
    print(f'dialogue: {len(lines)} of {n} messages and {labels} other strings in English, {at - start} bytes of text, {len(code)} of code and letters')


def stored(name: str) -> str:
    """A name as the game stores it: four letters, small ones in the place of あ to ふ."""
    return ''.join(gba.HIRA[ord(c) - 97] if 'a' <= c <= 'z' else c for c in name[:4])
