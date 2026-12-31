"""What the tools need to know about this game. Every address and name that is only true of BoF1 goes here."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BOF = 1                                                     # which game: the tools shared by both repos ask
ROM = REPO / 'roms' / 'bof1-gba.gba'                        # the base
MD5, SIZE = '15de8e3ed041332e0529c0b884d42d42', 0x400000
SNES = REPO / 'roms' / 'bof1-snes.sfc'                      # colours and sound
SNES_MD5, SNES_SIZE = 'a8421d749da1510df9a37fed5909e129', 0x180000
BUILT_SIZE = 0x800000                                       # the English lies past the original 4 MiB
BUILT = {'en': REPO / 'build' / 'bof1-en.gba', 'stress': REPO / 'build' / 'bof1-en-stress.gba'}

# Who may change which bytes of the ROM (file offsets, end exclusive): (start, end, step, what for). A build step may change only
# its own ranges; tools/build.py fails on an overlap here and on any change outside them. Prove a range free before claiming it.
MENU_FREE = (0x329000, 0x32B000)
# The battle command menu (tools/text/battle_menu.py, tools/engine/menu.c)
MENU = {
    'words': ('たたかう', 'いれかえ', 'とくのう', 'アイテム', 'たいれつ', 'とつげき', 'ぼうぎょ', 'てったい'),   # the order of the enum in menu.c
    'calls': (('menu_name', (0x071E2E,), 0x06C808), ('menu_level', (0x071E36,), 0x06C8C4), ('menu_open', (0x06D5F4,), 0x073A9C)),
    # in the game's drawing and input code: where, the bytes there, what is called instead and the address to go on at (0: right after the call)
    'patches': ((0x071F68, '00200721', 'menu_head', 0x071FCC), (0x071FD4, '00200a21', 'menu_list', 0x071FEA), (0x06D644, '064f3868', 'menu_keys', 0)),
    'skips': ((0x071FF6, '1948', 0x0720B6),),              # past the game's own pop-ups
    'highlights': 0x14F550, 'highlight_size': 16, 'highlight_first': 0,
    'small_font': 0x0822DB4C,                               # the game's 8x8 letters, from code 0x20 on
}
# The party's cards in battle (tools/gfx/party_card.py): the free room for the code; where the game draws one card, and with which routine
PARTY_CARD = {'code': (0x320900, 0x320F00), 'call': (0x06C75C, 0x06C48C), 'tiles': 0x2B6608, 'palette': 0x2B65E8}
FRAME_FREE = (0x320800, 0x320900)
FRAME_CALLS = {'sound': (0x000EFE, 0x09EBB0), 'wait': (0x000F52, 0x0A0044), 'upload': (0x000F56, 0x00045C)}   # where it is called, the game's routine
CLAIMS: list[tuple[int, int, str, str]] = [
    *((at, at + 4, 'battle menu', f'call: {name}') for name, places, _ in MENU['calls'] for at in places),
    *((at, at + (6 if on else 4), 'battle menu', f'call: {name}') for at, _, name, on in MENU['patches']),
    *((at, at + 2, 'battle menu', 'branch') for at, _, _ in MENU['skips']),
    (MENU['highlights'], MENU['highlights'] + 8 * MENU['highlight_size'], 'battle menu', 'highlights'),
    (*MENU_FREE, 'battle menu', 'code and label pictures'),
    (*PARTY_CARD['code'], 'party card', 'code'),
    (PARTY_CARD['call'][0], PARTY_CARD['call'][0] + 4, 'party card', 'call'),
    (PARTY_CARD['tiles'], PARTY_CARD['tiles'] + 64 * 32, 'party card', 'tiles'),
    (PARTY_CARD['palette'], PARTY_CARD['palette'] + 32, 'party card', 'palette'),
    (*FRAME_FREE, 'frame order', 'code'),
    *((at, at + 4, 'frame order', f'call: {name}') for name, (at, _) in FRAME_CALLS.items()),
]

# --- sound (MP2K driver) ---
SONG_TABLE, SONGS = 0x0BC52C, 421                           # 8 bytes each: header pointer, player, player
VOICES = 0x0BBFE8                                           # the one voice table, 12 bytes an instrument

# drive.py words: name -> (presses separated by commas, verified on screen?, what it shows)
ROUTES: dict[str, tuple[str, bool, str]] = {}
# drive.py --cheat: name -> (ADDR=VAL,... for --set, what it does). ADDR:h=VAL / ADDR:w=VAL for 16 / 32 bits.
CHEATS: dict[str, tuple[str, str]] = {}
# playall.py: name -> drive.py arguments. Each run starts from power-on.
RUNS: dict[str, str] = {}

# --- text (see tools/text/dump_gba.py). The ROM also holds BoF2's whole script and tables, read only when the byte at 0x030016BC is 1: not dumped.
TEXT = {
    'pointers_end': 0x160000, 'no_pointers': (0x0B0000, 0x0FC000),   # songs and sound tables: words there only look like pointers
    'tables': {'script': (0x1162F0, 1792), 'place': (0x14CACC, 29), 'weapon': (0x14CB40, 96), 'armour': (0x14CCC0, 142), 'item': (0x14CEF8, 128),
               'fighter': (0x14DB58, 208), 'help': (0x14E4C0, 88), 'area': (0x14E808, 64)},
    # messages of BoF2's script that BoF1's shops and field menu print, all through 0x5B1F8 with r1 = 1
    'picked': {'system': (0x145EC4, (0x905, 0x906, 0x9D7, 0x9D9, 0x9DA, 0x9DB, 0x9DF, 0x9E0, 0x9E1, 0x9E3, 0x9E5, 0x9E6, 0x9E8, 0xAA1, 0xAA2, 0xAA3, 0xAA4, 0xAA5))},
    'fields': {'hero': (0x100A30, 8, 13, 8), 'shout': (0x151014, 8, 32, 8), 'cancel': (0x0A75CC, 8, 1, 8),
               'dragon': (0x14ED84, 16, 9, 8), 'fusion': (0x14EE44, 16, 4, 8)},   # shout: cried with a spell, eight letters, no zero after a full one
    'sized': {'kind': (0x0696D4, 0x0696D8, 0x067BA4, 0x067BB4, 0x067BC4, 0x067C08, 0x067C0C),   # one-handed, two-handed, helmet and so on, in the help line of a shop
              'shop': (0x101560, 0x101568, 0x10156C)},      # what a shop calls itself, by its kind: 2 has no name, 5 changes names and has none either
    'counted': {'taunt': (0x151264, 8, 0x151262)},          # pointers to: letters less one, then the text with no zero
    'direct': {'save': (0xFCB30, 0xFCC3B), 'credits': (0xFEA2C, 0xFEBD2), 'trade': (0x1019C8, 0x101A5A), 'trade2': (0x101A70, 0x101A80),
               'menu': (0x14A176, 0x14A35C), 'entry': (0x14B138, 0x14B14E), 'opening': (0x14D638, 0x14DAE0), 'status': (0x14EA8A, 0x14EB22),
               'fight': (0x14F0E0, 0x14F124), 'fight2': (0x14F25A, 0x14F272), 'fight3': (0x14F2DA, 0x14F2EA), 'fight4': (0x14F4DC, 0x14F4FE),
               'fight5': (0x150320, 0x15033A), 'link': (0x1512F4, 0x151458)},
}

def _helps() -> list[int]:
    rom = ROM.read_bytes() if ROM.exists() else bytes(0x400000)
    return sorted({rom[at + step * i + 0xB] for at, step, n in ((0x21E160, 14, 128), (0x21EBE0, 16, 96), (0x21D760, 16, 142)) for i in range(n)})


# --- English messages (tools/text/dialogue.py, tools/engine/dialogue.c) ---
DIALOGUE = {
    'stored_names': {i: tuple(0x100A30 + 8 * n for n in (i, *{2: (11,), 7: (12,)}.get(i, ()))) for i in range(11)},   # default names; Nina and Deis are there twice
    'code': (0x321000, 0x323000), 'text': (0x500000, 0x6F8000), 'names': (0x6F8000, 0x700000),
    'named': ('item', 'weapon', 'armour', 'fighter', 'place'),  # tables whose names the game copies about: see tools/engine/name.h
    'held_names': ('dragon', 'fusion'),                      # the hero's dragons and Dunk's fusions: eight letters at the head of each record
    'composed': (0x629, *range(0x62B, 0x635), 0x60C, 0x681),    # the closing message of a battle is put together from these
    'composed_room': 0x100,                                 # in RAM at 0x0202CFC0; what the game sends to the screen every frame lies right behind
    'row': 25 * 8, 'rows': 3,                               # pixels and rows of the message window, the first cell left free
    # script messages shown in the one row above a menu: what the item records name at +0xB, and what the menus' code asks for by number
    'prompts': (*(0x600 + i for i in _helps()), 0x605, 0x606, 0x621, 0x622, 0x653, 0x67F, 0x68D, 0x68E, 0x693),
    'answers': (9, 16),                                    # the columns of the two answers to a question, right of the cursor
    'prompt_row': 27 * 8, 'prompt_answers': ((20, 24), (21, 25)),   # a prompt of one row (group system); its answers in shops, in the field menu
    'routines': {'game_letter': 0x0599D4, 'game_name': 0x059E2C, 'game_leader': 0x059EA8},
    'calls': {0x05A3F0: ('letter', 0x0599D4), 0x05A1F6: ('name', 0x059E2C), 0x05A1F0: ('leader', 0x059EA8)},
    'blocks': {'opening': (0x14DAE0, 0x14DB30, 200)},         # narration over a scene: its table of addresses, of cells, pixels a row
    'copied': ('trade:1019E5', 'trade:1019EE', 'trade:1019FD', 'link:1512F4', 'link:151380'),   # put behind an item's name, in RAM: tokens like the names
    'side_by_side': ('trade', 'link'),                        # groups with menus of two words in one string
    'leave': ('taunt',),                              # begin with their length: not to be pointed elsewhere like the others
    'room': (0x05A25A, 0x05A29C),                           # movs r0, #8: letters taken from an inserted name
}
# --- English in the menus (tools/text/labels.py, tools/engine/labels.c) ---
LABELS = {
    'code': (0x323000, 0x326000), 'text': (0x700000, 0x701000),
    'entries': {'tall': 0x05AB38, 'small': 0x05ADB4},       # the game's menu printers: 16 and 8 rows a letter
    'part': (0x05B28E, 0x05AA40),                           # the call that prints a name by itself, and the printer it calls
    'sprite': 0x05B4AC,                                     # adds a sprite; the calls below add a picture of a word
    'pictured': {0x1C0: 'ステイタス', 0x1C4: 'オプション', 0x1C8: 'ちゅうだん', 0x1CC: 'とっておき'},
    'copied': {'save:0FCBEB': 3, 'save:0FCBEF': 7},         # strings the game copies letter by letter into a longer one: this many bytes
    'bytes': {0x101758: (5, 0, 'cursor on Items, wider'), 0x101760: (5, 0, 'cursor on Zenny, wider'),
              **{0x1013F8 + i: (a, b, 'highlight of an item or skill, 86 px') for i, (a, b) in enumerate(zip(b'\x00\x80\x40\x00', b'\x00\x40\x36\x80')) if a != b},
              **{x: (0x7C, 0x5C, 'the arrow up of a list, a row higher: a count stands there now') for x in (0x062370, 0x0626DC, 0x062750, 0x063AD8, 0x068B86, 0x068CD6, 0x068F26)},
              **{x: (0xFA, 0xDA, 'the arrow up of a shop list, a row higher') for x in (0x061A30, 0x061D54, 0x09D7DE, 0x09D80E)},
              **{x: (0x97, 0x9F, 'the arrow down of a list, a row lower') for x in (0x06236C, 0x0626D8, 0x06274C, 0x063AD4, 0x068B82, 0x068CD2, 0x068F22)},
              **{x: (0x5A, 0x7A, 'the arrow down of a shop list, a row lower') for x in (0x061A48, 0x061D6C, 0x09D7F4, 0x09D824)},
              0x064A54: (0xBE, 0xCE, 'the arrow down of the equipment to choose from, a row lower'), 0x064A58: (0xDC, 0xBC, 'its arrow up, a row higher'),
              **{x: (1, 2, 'Trade in line with Buy, Sell and Leave') for x in (0x05EF58, 0x05F220, 0x0616E0)},
              0x05F3FE: (0x61, 2, 'no は between a name and its price')},
    'count': (0x05D0EE, 0x05D10A, 0x05D120),                # print X, the figure, or two empty cells behind an item's name
    'narrow': ('status:14EABB', 'status:14EABE', 'status:14EAC1', 'status:14EAC5', 'status:14EAC9'),   # small letters: an icon stands close behind
    'entry_page': 0x041240,                                 # draws the letters of the name entry
    'grid': 0x14B090,                                       # its two pages of 84 letters
    'data': {'NAME_CALL': 0x0805B26C, 'SCENE': 0x03002528, 'CARET': 0x080FCC3B, 'TYPED': 0x03004444, 'GRID': 0x0814B090, 'GRID_PLACES': 0x0814B14E, 'GRID_PAGE_0': 0x08041318, 'GRID_PAGE_1': 0x080412A4,
             'GRID_WORDS': 0x080412AC, 'MAP': 0x02019DC0, 'DIRTY': 0x030016B4, 'PARTY': 0x03002AD0, 'PLACE': 0x0814CACC, 'ITEM': 0x0814CEF8, 'WEAPON': 0x0814CB40, 'ARMOUR': 0x0814CCC0},
}
# --- English in the battle windows (tools/text/battle.py, tools/engine/battle.c) ---
BATTLE = {
    'code': (0x326000, 0x329000), 'text': (0x701000, 0x702000), 'rodata': 0x1400,
    'calls_in': (0x5D000, 0x86000),
    'hooks': {'print': 0x06BCC8, 'fixed': 0x06BBFC, 'upto': 0x06BD50, 'name4': 0x06BE94, 'skill': 0x0707DC, 'help': 0x06FC7C, 'shout': 0x05D9EC},
    'count': {'print': 31,                                  # 15 of them in the old command menu, which nothing calls now
               'fixed': 3, 'upto': 3, 'name4': 2, 'skill': 7, 'help': 1, 'shout': 2},
    'routines': {'popup': 0x073778, 'record': 0x05D8D0, 'changed': 0x0738EC},
    'box': 0x06EF98, 'box_end': 0x06F046,                   # the name at the top right: from the count of its letters to after it is drawn
    'window': 0x05A384, 'window_end': 0x05A3F4,             # a letter of a message in a battle: one font tile each
    'row_code': 0x05A0FC,                                    # the case of code 03 in the message loop
    'cancel': 0x0A75CC,                                     # a word copied to the stack, five bytes
    'shouts': 32, 'self': '樹種',                            # a taunt that begins with code 01 has the name before it; the dump shows 01 and the next byte as a kanji
    'records': (0x21e160, 14, 128),                                 # item records: address, bytes each, how many
    'room': {'item': 64, 'weapon': 64, 'armour': 64, 'fighter': 64, 'hero': 40, 'fight2': 32, 'fight3': 224, 'fight5': 64, 'cancel': 64, 'shout': 200, 'taunt': 176,
             'help': 224, 'fight4:14F4E5': 224, 'fight4:14F4E1': 32},
    'data': {'ROW_CODE': 0x0805A18C, 'PAGE_CODE': 0x0805A1C4, 'MAP_RECORD': 0x0814EFBC, 'ITEMS': 0x0202DBD4, 'SCRIPT': 0x081162F0, 'HELP_OTHER': 0x0806FCDC, 'SPELLS': 0x082B402C,
             'CELL': 0x03000B08, 'COLUMNS': 0x03000AF8, 'HIGHLIGHT': 0x0300458C, 'DIRTY': 0x030016B4},
}
# tools/emu/shop.py: unused RAM for the shopkeeper it makes up, and what he says ("welcome, what can I do for you?")
SHOP = {'free': 0x0203F000, 'talked_to': 0x03002B64, 'menu': 0x030023F0, 'zenny': 0x0202D9F0, 'message': 0x618}
SAY = ('talk', 0x1C9)                                    # tools/emu/say.py: a state just before a message, and which message it is

# --- pictures ---
PORTRAITS = {'art': 0x23F34C, 'palettes': 0x14E908, 'count': 12, 'across': True}      # 32x32, 16 colours; smaller ones at 0x23DB4C (16x16) and 0x23E34C (16x32)

# --- lettering drawn anew (tools/gfx/pictures.py) ---
PICTURES = {'claims': (((0x27B84C, 0x28384C), 'title logo'), ((0x283A4C, 0x28424C), 'small title under it'), ((0x30EB6A, 0x316B6A), 'the hero after the end'))}

# --- translation lanes (tools/text/lanes.py) ---
LANES = {'skip': ('hero', 'script-unused', 'credits', 'fight', 'cancel', 'dragon', 'fusion'),
         'groups': {'opening': 'I'},
         'script': {'I': (range(0x000, 0x007), range(0x008, 0x015), (0x016, 0x018), range(0x01B, 0x021), (0x0C1,), range(0x0F3, 0x0FE), range(0x1A0, 0x1B7),   # the opening, to the morning after the fire
                          range(0x1BD, 0x1CC), range(0x1D3, 0x1D6)),
                    'A': (range(0x000, 0x200),), 'B': (range(0x200, 0x400),), 'C': (range(0x400, 0x600),), 'T': (range(0x600, 0x700),)}}
