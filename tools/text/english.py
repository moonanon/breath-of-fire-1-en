"""English text for the game: how it is written in src/text/en/*.tsv, its width, its rows, its bytes. Same file in bof1 and bof2.

Written: plain text. Rows are broken by the build; write \\n only where a break must stay (choices, lists). Codes:
  {p} wait for a button, next page   {c} other colour on/off   {who} the leader   {name:06} party name   {place:05} {item:3C} {weapon:01} {armour:01}
  Yes|No{num:12} the last row of a question: each answer starts beside its place for the cursor (game.DIALOGUE['answers'])
  {num:00} a number   {sound:39}   {w} short pause   {W} long pause   {voice:F0} {x11:01} {x12:10} BoF2's mouth and portrait codes, kept as they are
"""

import json
import re
from functools import lru_cache

import game

FONT = json.loads((game.REPO / 'src/font/en-vwf.json').read_text())
EXTRA = {'“': 0xEB, '”': 0xEC, 'é': 0x80, '♪': 0x81, 'ü': 0x82}                # everything else is plain ASCII
TAGS = {'p': 0x09, 'c': 0x04, 'who': 0x05, 'w': 0x0F, 'W': 0x10, 'name': 0x06, 'num': 0x07, 'sound': 0x08, 'place': 0x0A, 'item': 0x0B,
        'weapon': 0x0C, 'armour': 0x0D, 'voice': 0x0E, 'x11': 0x11, 'x12': 0x12, 'x13': 0x13, 'x14': 0x14, 'x15': 0x15, 'xFB': 0xFB}
if game.BOF == 2:
    TAGS.update(item=0x0B, place=0x0A)
ROOM = {'who': 8 * 6, 'name': 8 * 6, 'num': 84, 'place': 84, 'item': 84, 'weapon': 84, 'armour': 84, 'x13': 8, 'x14': 8, 'xFB': 8}   # pixels kept free
TAG = re.compile(r'\{(\w+)(?::([0-9A-F ]+))?\}')
INDENT = 8                                                          # a row starts one cell in; an opening quotation mark hangs


def glyph(ch: str) -> str:
    return {'“': '"', '”': '"'}.get(ch, ch)


def width(text: str) -> int:
    """Pixels, the codes that print something counted at their widest. KeyError for a letter the font does not have."""
    tags = sum(ROOM.get(m[1], 0) for m in TAG.finditer(text))
    return tags + sum(FONT['widths'][glyph(c)] for c in TAG.sub('', text))


@lru_cache(maxsize=None)
def rows(text: str, px: int) -> tuple[str, ...]:
    """Break at spaces. A break written by hand stays. A last row of one short word takes the word before it along."""
    out = []
    for para in text.split('\n'):
        if '|' in para:                                             # answers: one row as it is
            out.append(para)
            continue
        words, lines = para.split(' '), ['']
        for word in words:
            more = f'{lines[-1]} {word}' if lines[-1] else word
            if lines[-1] and width(more) > px:
                lines.append(word)
            else:
                lines[-1] = more
        if len(lines) > 1 and ' ' not in lines[-1] and ' ' in lines[-2].strip():
            head, tail = lines[-2].rsplit(' ', 1)
            if width(f'{tail} {lines[-1]}') <= px and width(head) > px // 2:
                lines[-2:] = [head, f'{tail} {lines[-1]}']
        out += lines
    return tuple(out)


def pages(text: str, px: int, most: int) -> list[tuple[str, ...]]:
    """Rows of each page. A page with too many rows is cut in two after the last sentence that still fits, else after a full page."""
    out = []
    for page in text.split('{p}'):
        lines = rows(page.strip(' '), px)
        while len(lines) > most:
            cut = next((i for i in range(most, 0, -1) if re.search(r'[.!?”]"?(\{\w+(:\w+)?\})*$', lines[i - 1])), most)
            out.append(lines[:cut])
            lines = lines[cut:]
        out.append(lines)
    return out


def answers(row: str) -> bytes:
    """`Yes|No`: the game's own spaces, each one cell, take the pen to where the cursor points. The row has its first cell already."""
    first, second = game.DIALOGUE['answers']
    left, right = row.split('|')
    end = first + -(-width(left) // 8)
    return b'\x02' * (first - 1) + encode(left) + b'\x02' * (second - end) + encode(right)


def prompt(row: str, cells: tuple[int, int]) -> bytes:
    """`Throw it away?|Yes|No`: a prompt of one row, its answers at the cells the cursor has there."""
    head, *said = row.split('|')
    out, cell = encode(head), -(-width(head) // 8)
    for word, at in zip(said, cells):
        out += b'\x02' * (at - cell) + encode(word)
        cell = at + -(-width(word) // 8)
    return out


def prompt_fits(row: str, cells: tuple[int, int]) -> bool:
    head, *said = row.replace('{num:01}', '00').replace('{num:02}', '000000').split('|')     # {num:00} may be a name, these are a count and a price
    starts = [0, *(cells if said else ())]
    ends = [at * 8 - 8 for at in starts[1:]] + [game.DIALOGUE['prompt_row']]     # a space before each answer: it takes the pen to the cell
    return len(said) in (0, 2) and all(start * 8 + width(word) <= end for word, start, end in zip([head, *said], starts, ends))


def side_by_side(row: str, cells: tuple[int, ...]) -> bytes:
    """`Items|Zenny`: the words of a menu, each at its cell."""
    out, cell = b'', 0
    for word, at in zip(row.split('|'), cells):
        out += b'\x02' * (at - cell) + encode(word)
        cell = at + -(-width(word) // 8)
    return out


def side_fits(row: str, cells: tuple[int, ...], end: int) -> bool:
    words = row.split('|')
    ends = [at * 8 - 8 for at in cells[1:]] + [end * 8 + 4]             # a space between two words: it takes the pen to the cell
    return len(words) == len(cells) and all(a * 8 + width(w) <= e for w, a, e in zip(words, cells, ends))


def widest(start: str, px: int) -> str:
    while width(start + 'W') <= px:
        start += 'Wm'[len(start) & 1]
    return start


def answers_fit(row: str) -> bool:
    first, second = game.DIALOGUE['answers']
    left, right = row.split('|')
    right = re.sub(r'\{num:\w\w\}$', '', right)                    # the question's number prints nothing
    return width(left) <= (second - 1 - first) * 8 and width(right) <= game.DIALOGUE['row'] - (second - 1) * 8


def encode(text: str) -> bytes:
    out, at = b'', 0
    for m in TAG.finditer(text):
        out += _plain(text[at:m.start()]) + bytes([TAGS[m[1]]]) + bytes.fromhex(m[2] or '')
        at = m.end()
    return out + _plain(text[at:])


def _plain(text: str) -> bytes:
    return bytes(EXTRA.get(c) or c.encode('ascii')[0] for c in text)


def message(text: str, px: int, most: int) -> bytes:
    """A whole message as the game reads it."""
    out = []
    for page in pages(text, px, most):
        body = b'\x03'.join(answers(r) if '|' in r else encode(r) for r in page)
        lead = re.match(r'(?:\{(?:x11|x12|voice|sound|c|w|W)(?::\w+)?\})*', page[0])[0]
        codes = encode(lead)
        rest = body[len(codes):]
        out.append(codes + (b'' if rest[:1] == b'\xEB' else b'\x02') + rest)        # the first row's indent; the game indents the others
    return b'\x09'.join(out) + b'\0'


def from_japanese(text: str) -> list[str]:
    """The codes of a dumped line, in this file's writing: what the English must keep."""
    names = {v: k for k, v in TAGS.items()}
    out = []
    for m in re.finditer(r'\{(\w\w)(?: (\w\w))?\}', text):
        c = int(m[1], 16)
        if c not in (0x03, 0xFC, 0xFD):                             # a new row; two tiles with よう drawn small
            out.append('{' + names.get(c, f'x{m[1]}') + (f':{m[2]}' if m[2] else '') + '}')
    return out
