"""The text code of both GBA games: one byte a character, control codes below 0x20, a zero at the end. Same file in bof1 and bof2.

Written form: characters as they are, a space for code 02, and {XX} or {XX YY} for every other code, so encode(decode(b)) == b.
Codes: 00 end; 01 k = kanji k; 02 space; 03 new row; 04 other colour on or off; 05 the leader's name; 06 n = character n's name; 07 n = number n;
08 n = sound n; 09 wait for a button, then the next page; 0A n, 0B n = place and item names; 0C n, 0D n = BoF1 only, name and skill;
0E n = mouth and voice, BoF2 only; 0F short pause, 10 long pause; 11 n, 12 n = BoF2 only, skipped by the printer.
"""

import re

HIRA = 'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん'
KATA = 'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン'
RUNS = {0x20: '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ/!?▶', 0x48: HIRA, 0x76: 'ゃゅょっぁぃぅぇぉゎ',
        0x80: 'がぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ', 0x99: KATA, 0xC7: 'ャュョッヮァィゥェォ',
        0xD1: 'ガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポヴ', 0xEB: '「」『』．ー‥、。♪♫', 0xF7: '・'}
CHARS = {start + i: c for start, run in RUNS.items() for i, c in enumerate(run)} | {0x02: ' '}
KANJI = ('々悪一運遠王屋音楽間願器帰気休供君軍形芸撃見賢言合国黒今根作殺山持時者邪若弱守手少上城場状信心森'
         '声西説戦前祖早草替隊大男知地中仲下何家会海界外学協強教近金苦具空後口向好攻校考行仕使子師思死私事'
         '種樹出所助女勝匠申神親身人世性生装足族村他体待態町調長鳥定敵度土塔東盗動同道特南怖父負武部物分聞'
         '魔味無名命明門夜力老話日入年能買売彼備兵変母宝方法防北勇遊様翼来頼竜良設位継承素断終了')
ARGS = dict.fromkeys((0x06, 0x07, 0x08, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x11, 0x12), 1)
BYTES = {c: bytes([b]) for b, c in CHARS.items()} | {c: bytes([1, i]) for i, c in enumerate(KANJI)}


def length(data, at: int) -> int:
    """Bytes in the string at `at`, its zero not counted."""
    end = at
    while data[end]:
        end += 1 + (1 if data[end] == 1 else ARGS.get(data[end], 0))
    return end - at


def decode(raw: bytes) -> str:
    out, i = [], 0
    while i < len(raw):
        c = raw[i]
        if c == 1 and i + 1 < len(raw) and raw[i + 1] < len(KANJI):
            out.append(KANJI[raw[i + 1]])
            i += 2
        elif c in CHARS:
            out.append(CHARS[c])
            i += 1
        else:
            n = 1 + (1 if c == 1 else ARGS.get(c, 0))
            out.append('{' + raw[i:i + n].hex(' ').upper() + '}')
            i += n
    return ''.join(out)


def encode(text: str) -> bytes:
    out = b''
    for part in re.findall(r'\{[0-9A-F ]+\}|.', text, re.S):
        out += bytes.fromhex(part[1:-1]) if len(part) > 1 else BYTES[part]
    return out
