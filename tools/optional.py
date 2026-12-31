"""Optional gameplay patches: build.py --patch NAME[,NAME...] or all. None is in the normal build.

A patch is an entry in PATCHES: the parts it switches on. A part is the smallest thing that changes the ROM: C or Thumb source in tools/engine/optional/, the
game's calls sent to its routines, and numbers changed in place. Two patches may share a part (the blow's formula); it goes in once. Every
source is compiled with -DWITH_<PATCH> for each chosen patch and with NUMBERS, the choices a person may want to change. Every changed
range is claimed, and the bytes there are checked first, so a clash between patches, or with the English, stops the build.
What each patch does for the player: src/patches/OPTIONAL.md."""

import subprocess
import tempfile
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

import game
from dialogue import call

BUS = 0x08000000
FREE, ROOM = (0x32B000, 0x330000), 0x800                    # each part with code has its own ROOM here, whatever else is chosen
GAME = {'random': 0x0030B0, 'divide': 0x0A15E0, 'gear': 0x05D624, 'weakness': 0x083F94, 'resistance': 0x084D88, 'spell': 0x097164,
        'hp_most': 0x06AC90, 'number': 0x05D530, 'small': 0x05ADB4, 'quotient': 0x0A1478, 'flag': 0x001740}


@dataclass
class Part:
    source: str = ''                                        # tools/engine/optional/<source>.c
    slot: int = -1                                          # which ROOM of FREE its code gets
    calls: dict = field(default_factory=dict)               # where: (the game's routine called there, ours)
    hooks: dict = field(default_factory=dict)               # where: (the bytes there, ours): a call put over other code
    bytes: dict = field(default_factory=dict)               # where: (the bytes there, the new ones)


def word(old: int, new: int) -> tuple[str, str]:
    return (old & 0xFFFFFFFF).to_bytes(4, 'little').hex(), (new & 0xFFFFFFFF).to_bytes(4, 'little').hex()


# The elements as the game's weakness table (0x150386) reads them: 40 fire, 20 ice, 80 holy, 10 lightning (creatures of the sea); 08, 02 and 01 are
# the living, the flying and the armoured, which until now only weapons were good against.
CRUSH, SHOCK, PROJECTILE, SHADOW = 0x01, 0x10, 0x02, 0x08
SPELL_ELEMENTS = {0x19: CRUSH, 0x20: CRUSH, 0x24: CRUSH,                       # Tremor, Stone Pillar, Quake
                  0x2C: PROJECTILE, 0x4F: PROJECTILE,                          # Blast
                  0x2D: SHADOW, 0x3A: SHADOW, 0x44: SHADOW}                    # Meteor Storm, Meteor 2, Meteor; the lightning spells keep SHOCK

# The warp list's fifteen places by number, in the order the script tells of them: ..., Gantz, Wandering City, Wind Village, Spring Village, Land of Music, Gramore, Cham.
WARP_ORDER = (0, 1, 2, 3, 4, 5, 6, 7, 8, 13, 9, 11, 12, 14, 10)
WARP_NAMES = bytes.fromhex('01060304080b0c0d1005120e0f1413')                   # which name each has (0x14A6A9)

# The breath of the dragons of one level: where its strength is, and what the game gives each (ice, fire, thunder).
BREATHS = (((0x0980F0, 100), (0x0980FC, 115), (0x098108, 130)), ((0x098114, 190), (0x098120, 210), (0x09812C, 225)))

# The spells of Nina and of Deis in the order they learn them (the count stands before each list), and the level of each. A spell taken out closes the gap in
# both; who knows a spell is worked out from the lists and the level each time, so a save loses it too.
SPELLS = {'Nina': (0x2B3F5B, 0x2B5181, bytes.fromhex('00010b03040506074808090a020c0d0e0f101112131415'), bytes.fromhex('0104050607090b0c0d0e0f11131517181a1c1e2225292e')),
          'Deis': (0x2B3F73, 0x2B5199, bytes.fromhex('4b161718191a461b481c1d1e1f204721222349244a2526274c28292b2a4d2d'),
                   bytes.fromhex('05060708090a0b0c0d0e0f101112131415161718191a1c1d1e1f2021232528'))}
REDUNDANT = {'Nina': (0x0E,), 'Deis': (0x24, 0x28)}                             # Hades; Quake, Blizzard


def without(who: str, spells: tuple[int, ...]) -> dict[int, tuple[str, str]]:
    known_at, level_at, known, levels = SPELLS[who]
    left = [n for n, spell in enumerate(known) if spell not in spells]
    short = lambda row: bytes(row[n] for n in left).ljust(len(row), row[-1:])  # what is left over lies past the count and is never read
    return {known_at - 1: (f'{len(known):02x}', f'{len(left):02x}'), known_at: (known.hex(), short(known).hex()), level_at: (levels.hex(), short(levels).hex())}


# What a person may want to change: every number of the patches that is a choice, not a fact.
HP_LIMIT, STAT_LIMIT, WINNINGS_LIMIT = 9999, 999, 15000                        # limits: HP, attack and defence, EXP and zenny from one battle; AP stays at 999
DRAGON_BREATH = 130, 225                                                       # dragons: the breath of the small and of the grown ones, the game's own for thunder
NUMBERS = {
    'INTELLECT_TO_DOUBLE': 256,                             # wisdom: the Intellect at which a spell does twice its damage
    'SPELL_ELEMENTS': ','.join(f'{{{spell},{element}}}' for spell, element in SPELL_ELEMENTS.items()),
    'MARKET_ANY': 128,                                      # market: of 256 customers who sell, how many offer something from any list so far
    'HP_LIMIT': HP_LIMIT,
    'WARP_ORDER': ','.join(map(str, WARP_ORDER)),
}


def numbers(chosen) -> dict:
    return NUMBERS | {'DAMAGE_LIMIT': 9999 if 'damage' in chosen else 999}


PARTS = {
    'blow': Part('physical', 0, calls={0x083B34: (0x083B48, 'physical')}),
    'damage': Part('damage', 1, hooks={0x08E1FC: ('401a1080', 'boss_left')},
                   bytes={0x0973B8: word(998, 9998), 0x0973BC: word(999, 9999)}),      # spells, dragons' breath and thrown items
    'wisdom': Part('wisdom', 2, calls={0x09714A: (0x097164, 'wise_spell')}),
    'elements': Part('elements', 3, calls={0x097266: (0x083F94, 'spell_weakness')}),
    'fire dragon': Part(bytes={0x2B4038 + 17 * 0x41 + 10: ('80', '40')}),
    'market': Part('market', 4, hooks={0x061028: ('40180588', 'market_offer')}),
    'limits': Part('limits', 5,
                   calls={0x0697AE: (0x06AC90, 'hp_in_list'), 0x0698C2: (0x06AC90, 'hp_in_status'),
                          0x069B3E: (0x06AC90, 'hp_in_status'), 0x069F9A: (0x06AC90, 'hp_in_lineup')},
                   hooks={0x082236: ('ae48834203d9ad495818a084ad4b', 'level_hp'), 0x083EAA: ('404500dd3248', 'joined_hp')},
                   bytes={0x0829F0: word(998, HP_LIMIT - 1),                             # no HP to be had from a level
                          0x083858: word(998, HP_LIMIT - 1), 0x08385C: word(999, HP_LIMIT),      # a merged fighter's
                          0x08474C: word(998, HP_LIMIT - 1), 0x084750: word(-999, -HP_LIMIT), 0x084754: word(999, HP_LIMIT),   # his own, in a level up
                          0x07000E: ('1a33', '1933'), 0x070018: ('0326', '0426'),        # the list of whom to use an item on: a digit and a cell more
                          **{at: word(511, STAT_LIMIT) for at in (0x05D438, 0x05DAC8, 0x05DB20, 0x05DB74, 0x05DBCC, 0x05DD9C)},
                          0x081F30: word(9998, WINNINGS_LIMIT - 1), 0x081F34: word(9999, WINNINGS_LIMIT)}),
    'dragons': Part(bytes={at: (f'{old:02x}', f'{new:02x}') for level, new in zip(BREATHS, DRAGON_BREATH) for at, old in level if old != new}),
    'holy': Part('holy', 7, hooks={0x0984B8: ('081cfc3000780728', 'can_be_hurt')}),
    'teachers': Part(bytes={0x027612: ('10', '11'), 0x02761A: ('11', '10'),                  # what the old man in Gantz and the one in Wind Village teach
                            0x220e6d: ('10', '11'), 0x220e83: ('11', '10')}),                # and by which flag each knows that he has
    'woods': Part(bytes={0x036FBE: ('10', '50')}),              # which fusions, by the bits of their number (10, 20, 30, 40), walk in woods: the last one too
    'spell lists': Part(bytes={at: change for who, spells in REDUNDANT.items() for at, change in without(who, spells).items()}),
    'warp order': Part('warp', 6, calls={0x065A68: (0x001740, 'been_there'), 0x0663B6: (0x001740, 'been_there')},
                       hooks={0x065A10: ('00880028', 'can_warp'), 0x0663AE: ('51300270', 'chosen')},
                       bytes={0x14A6A9: (WARP_NAMES.hex(), bytes(WARP_NAMES[n] for n in WARP_ORDER).hex())}),
}
# name: (what it does in a line, its parts, patches it needs)
PATCHES = {
    'damage': ('blows and spells can do up to 9,999', ('blow', 'damage'), ()),
    'wisdom': ("the party's spells grow with the caster's Intellect", ('wisdom',), ()),
    'elements': ('earthquakes, explosions and meteors have elements of their own', ('elements',), ()),
    'firedragon': ("the fire dragon's breath is fire, not holy", ('fire dragon',), ()),
    'market': ("the sea folk's flea market goes on offering what it had earlier", ('market',), ()),
    'limits': ('HP up to 9,999, attack and defence up to 999, 15,000 EXP and zenny a battle', ('blow', 'limits'), ()),
    'warp': ('the warp list follows the story, and the warp works on the sea floor', ('warp order',), ()),
    'dragons': ('dragons of one level breathe equally hard', ('dragons',), ()),
    'holy': ('holy spells hurt every enemy, not only the undead', ('holy',), ()),
    'woods': ("Dunk's fusion of all four walks in woods too", ('woods',), ()),
    'fusions': ("Dunk's first two fusions change places, so the underwater one comes in Gantz", ('teachers',), ()),
    'spells': ('Nina no longer learns Hades, nor Deis Quake and Blizzard', ('spell lists',), ()),
}

HINT = 'damage, limits and wisdom are meant to be used together (each builds alone): src/patches/OPTIONAL.md says why'


def choose(text: str) -> list[str]:
    names = list(PATCHES) if text == 'all' else [n for n in text.split(',') if n]
    for n in names:
        if n not in PATCHES:
            raise SystemExit(f'no patch {n!r}; there are: {", ".join(PATCHES)}')
        for other in PATCHES[n][2]:
            if other not in names:
                raise SystemExit(f'{n} needs {other} too')
    return [n for n in PATCHES if n in names]


def parts_of(chosen: list[str]) -> list[str]:
    return [p for p in PARTS if any(p in PATCHES[n][1] for n in chosen)]


def ranges(name: str) -> list[tuple[int, int]]:
    p = PARTS[name]
    out = [(at, at + 4) for at in p.calls] + [(at, at + len(old) // 2) for d in (p.hooks, p.bytes) for at, (old, _) in d.items()]
    return out + ([(FREE[0] + ROOM * p.slot, FREE[0] + ROOM * (p.slot + 1))] if p.source else [])


def claims(chosen: list[str]) -> list[tuple[int, int, str, str]]:
    return [(a, b, f'patch {name}', 'optional') for name in parts_of(chosen) for a, b in ranges(name)]


def compile_part(name: str, chosen: list[str]) -> tuple[bytes, dict[str, int]]:
    at = FREE[0] + ROOM * PARTS[name].slot
    defines = [f'-D{k}={v}' for k, v in numbers(chosen).items()] + [f'-DWITH_{n.upper()}' for n in chosen]
    with tempfile.TemporaryDirectory() as d:
        def run(*cmd):
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f'{cmd[0]}: {r.stderr}')
            return r.stdout
        run('clang', '--target=armv4t-none-eabi', '-mthumb', '-Os', '-ffreestanding', '-fno-builtin', '-Wall', '-Wno-parentheses', *defines,
            '-c', str(game.REPO / f'tools/engine/optional/{PARTS[name].source}.c'), '-o', 'p.o')
        Path(d, 'p.ld').write_text(f'SECTIONS {{ . = {BUS + at:#x}; .text : {{ *(.text*) *(.rodata*) }} /DISCARD/ : {{ *(.ARM.exidx*) }} }}')
        run('ld.lld', '--entry=0', *(f'--defsym=game_{n}={BUS + a + 1:#x}' for n, a in GAME.items()), 'p.o', '-T', 'p.ld', '-o', 'p.elf')
        if any(int(ln.split()[2], 16) for ln in run('llvm-size', '-A', '-x', 'p.elf').splitlines() if ln.startswith(('.data', '.bss'))):
            raise SystemExit(f'{name}: variables of its own, but its code lies in ROM')
        run('llvm-objcopy', '-O', 'binary', '--only-section=.text', 'p.elf', 'p.bin')
        found = {n: (int(a, 16) & ~1) - BUS for a, kind, n in (x.split() for x in run('llvm-nm', 'p.elf').splitlines() if len(x.split()) == 3) if kind == 'T'}
        return Path(d, 'p.bin').read_bytes(), found


def apply(name: str, chosen: list[str], rom: bytearray, _snes, report) -> None:
    p = PARTS[name]
    who = f'patch {name}'

    def put(at: int, old: bytes, new: bytes) -> None:
        if rom[at:at + len(old)] != old or len(new) != len(old):
            report.fail('bytes', f'{at:#x}', f'{who}: not {old.hex()} there')
        rom[at:at + len(new)] = new

    if p.source:
        start = FREE[0] + ROOM * p.slot
        code, routines = compile_part(name, chosen)
        if len(code) > ROOM:
            report.fail('limit', who, f'{len(code)} bytes of code in {ROOM}')
        put(start, bytes(len(code)), code)
        for at, (was, ours) in p.calls.items():
            put(at, call(at, was), call(at, routines[ours]))
        for at, (old, ours) in p.hooks.items():
            put(at, bytes.fromhex(old), call(at, routines[ours]) + b'\xc0\x46' * (len(old) // 4 - 2))   # then nops
    for at, (old, new) in p.bytes.items():
        put(at, bytes.fromhex(old), bytes.fromhex(new))


def steps(chosen: list[str]) -> list:
    return [(f'patch {name}', partial(apply, name, chosen)) for name in parts_of(chosen)]


def built(chosen: list[str]) -> Path:
    """Never the normal build's file name."""
    name = 'all' if len(chosen) > 1 and chosen == list(PATCHES) else '-'.join(chosen)
    return game.BUILT['en'].with_name(f'{game.BUILT["en"].stem}-patch-{name}.gba')
