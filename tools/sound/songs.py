#!/usr/bin/env python3
"""SNES songs (Capcom's SNES sound driver) as songs for the GBA's MP2K driver.

Build step `songs`: every one of the 54 SNES songs replaces its GBA arrangement (GBA song = SNES song + 16). The notes are read from the player's
SNES ROM at build time; nothing of them is stored here. The GBA's sampled voices 1 to 22 are the SNES instruments 1 to 22 already, so only
envelopes are added.

usage: songs.py record OUT.gba SONG     the built game with one GBA song number in the place of all music, for recording from the title on"""

import argparse
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import game  # noqa: E402

SONG_TABLE, VOICES, SOUND_MODE = 0xBC52C, 0xBBFE8, 0x9EBA0
FIRST, COUNT = 16, 54                                         # GBA number of SNES song 0; how many there are
GBA_ONLY = (70, 71, 72)
FREE = (0x330000, 0x3E0000)
MODE_WAS, RATE, CHANNELS = 0x95F800, 5, 10                    # driver settings; rate number 5 is 15,768 Hz, the game's own
ECHO = 50                                                     # MP2K reverb for the SNES echo (64 ms, feedback 3/8)
LOUDNESS = 0.8                                                # keeps music where the GBA has it beside the sound effects
CLAIMS = [(FREE[0], FREE[1], 'songs', 'SNES songs, voice table'),
          (SONG_TABLE + 8 * FIRST, SONG_TABLE + 8 * (FIRST + COUNT), 'songs', 'song table: music'),
          (SOUND_MODE, SOUND_MODE + 4, 'songs', 'sound driver settings')]

SNES_LIST = 0x88030                                           # three-byte pointers to the songs: length, address in sound memory, data
DRIVER = 0x880F3 - 0x2C0                                      # file offset of the SNES driver less its address in sound memory
LENGTHS, OCTAVES, CURVE, PAN, INSTRUMENTS = 0x7EF, 0x804, 0xBCD, 0xBDE, 0x285C
INSTRUMENT_FILE = 0x89D4F
SAMPLE_DIRECTORY, SAMPLE_FILE = 0x89CEF, 0x89DDD              # loaded at 0x2800 and 0x28E6 in sound memory
STEP = 0.016                                                  # the SNES driver's clock for tempo, glides and vibrato, in seconds
FRAME = 59.7275
WAITS = list(range(25)) + [28, 30, 32, 36, 40, 42, 44, 48, 52, 54, 56, 60, 64, 66, 68, 72, 76, 78, 80, 84, 88, 90, 92, 96]
# samples between two envelope steps, by rate number (SNES hardware)
RATES = [0, 2048, 1536, 1280, 1024, 768, 640, 512, 384, 320, 256, 192, 160, 128, 96, 80, 64, 48, 40, 32, 24, 20, 16, 12, 10, 8, 6, 5, 4, 3, 2, 1]


def signed(byte: int) -> int:
    return (byte ^ 128) - 128


def fall(rate: int) -> int:
    """An SNES exponential fall as an MP2K factor: what is left after one frame, out of 256."""
    return 255 if not RATES[rate] else round(256 * math.exp(-32000 / FRAME / (256 * RATES[rate])))


class Snes:
    def __init__(self, rom):
        self.rom = rom

    def table(self, address, count):
        return self.rom[DRIVER + address:DRIVER + address + count]

    def curve(self, volume: float) -> float:
        """The driver's loudness curve for a volume of 0 to 127."""
        table = self.table(CURVE, 17)
        i = min(int(volume / 8), 15)
        return table[i] + (table[i + 1] - table[i]) * (volume / 8 - i)

    def sides(self, pan: int) -> tuple[float, float]:
        table = self.table(PAN, 22)

        def side(x):
            i = min(int(x), 20)
            return table[i] + (table[i + 1] - table[i]) * (x - i)
        right = (pan + 128) * 20 / 256
        return side(20 - right), side(right)

    def sample(self, number: int) -> tuple[bytes, int]:
        """An instrument's samples in 8 bits, with one more after the end for the driver's smoothing, and where its loop starts."""
        start, loop = struct.unpack_from('<HH', self.rom, SAMPLE_DIRECTORY + 4 * number)
        at, out, old, older = SAMPLE_FILE + start - 0x28E6, [], 0, 0
        while True:
            head = self.rom[at]
            for i in range(16):
                nibble = self.rom[at + 1 + i // 2] >> (0 if i & 1 else 4) & 15
                value = ((nibble ^ 8) - 8 << (head >> 4)) >> 1
                value += (0, old * 15 >> 4, (old * 61 >> 5) - (older * 15 >> 4), (old * 115 >> 6) - (older * 13 >> 4))[head >> 2 & 3]
                older, old = old, max(-16384, min(16383, value))
                out.append(old >> 7)
            at += 9
            if head & 1:
                break
        first = (loop - start) // 9 * 16
        return struct.pack(f'{len(out) + 1}b', *out, out[first]), first

    def song(self, number: int) -> tuple[bytes, int]:
        low, high, bank = self.rom[SNES_LIST + 3 * number:SNES_LIST + 3 * number + 3]
        at = (bank & 0x7F) << 15 | (high & 0x7F) << 8 | low
        length, address = struct.unpack_from('<HH', self.rom, at)
        return self.rom[at + 4:at + 4 + length], address


def read_track(snes: Snes, data: bytes, base: int, voice: int, shared: dict) -> dict:
    """One track as notes, in ticks of 48 a beat, each with the settings of its moment. A loop is gone through once more if it is entered
    with other settings than it is left with."""
    lengths, octaves = snes.table(LENGTHS, 21), snes.table(OCTAVES, 16)
    byte = lambda a: data[a - base]
    a = byte(base + 2 * voice) << 8 | byte(base + 2 * voice + 1)
    now = dict(flags=0, gate=0, volume=0, program=0, pan=0, release=0x18, transpose=0, tune=0, glide=0, vibrato=0, tremolo=0, speed=0, reset=1, echo=0)
    counts, seen, notes, t, loop, passes = [0] * 4, {}, [], 0, None, 0
    for _ in range(200000):
        seen[a] = (t, dict(now), len(notes))
        c = byte(a)
        a += 1
        if c >= 32:
            row = {0: 7, 0x20: 0}.get(now['flags'] & 0x30, 14)
            now['flags'] &= ~0x10
            length = lengths[row + (c >> 5) - 1]
            if c & 31:
                slur = now['flags'] >> 6 & 1
                notes.append(dict(now, t=t, length=length, slur=slur, key=(c & 31) + octaves[now['flags'] & 15] + now['transpose'] - 1,
                                  sounds=length * now['gate'] / 256))
            t += length
            continue
        if c in (0, 1, 2, 3):
            now['flags'] = now['flags'] | 0x10 if c == 2 else now['flags'] ^ {0: 0x20, 1: 0x40, 3: 0x08}[c]
            continue
        if c == 23:
            break
        x = byte(a)
        a += 1
        if c == 4:
            now['flags'] = now['flags'] & 0x97 | x
        elif c == 5:
            shared['tempo'].append((t, x << 8 | byte(a)))
            a += 1
        elif c == 9:
            now['flags'] = now['flags'] & 0xF8 | x
        elif c == 10:
            shared['transpose'].append((t, signed(x)))
        elif c in (6, 7, 8, 11, 12, 13, 24, 29):
            name = {6: 'gate', 7: 'volume', 8: 'program', 11: 'transpose', 12: 'tune', 13: 'glide', 24: 'pan', 29: 'release'}[c]
            now[name] = signed(x) if c in (11, 12, 24) else x & 31 if c == 29 else x
        elif 14 <= c <= 21:
            target = byte(a + 1) | byte(a) << 8
            a += 2
            i = (c - 14) & 3
            if c < 18:                                        # play the part again x times
                counts[i] = counts[i] - 1 if counts[i] else x
                if counts[i]:
                    a = target
            elif counts[i] == 1:                              # leave the part on its last round
                counts[i] = 0
                now['flags'] = now['flags'] & 0x97 | x
                a = target
        elif c == 22:
            target = x << 8 | byte(a)
            if target in seen and seen[target][0] < t:
                start, then, first = seen[target]
                if passes or then == now:
                    loop = start
                    break
                passes += 1
                seen = {}
            elif target in seen:
                break                                         # a loop with no time in it: the track is over
            a = target
        elif c == 25:
            shared['master'].append((t, x))
        elif c == 26:
            y = byte(a)
            a += 1
            now[('vibrato', 'tremolo', 'speed', 'reset')[x & 3]] = y
        elif c == 27:
            shared['preset'].append((t, byte(a)))
            a += 1
        elif c == 28:
            now['echo'] = x & 1
    else:
        sys.exit(f'track {voice} never ends')
    return dict(notes=notes, end=t, loop=loop)


def at_time(changes, t, default):
    value = default
    for when, v in sorted(changes, key=lambda c: c[0]):
        if when <= t:
            value = v
    return value


def phrases(notes):
    """Runs of slurred notes: the SNES goes through them on one key press."""
    run = []
    for n in notes:
        if run and not (run[-1]['slur'] and run[-1]['program'] == n['program']):
            yield run
            run = []
        run.append(n)
    if run:
        yield run


def convert_track(snes, track, shared, voice_of, first: bool, at: int) -> bytes:
    """One MP2K track. `at` is where it will lie in the ROM, for the jump back."""
    ev = []                                                   # tick, order within the tick, bytes
    if first:
        for t, tempo in shared['tempo']:
            ev.append((t, 1, bytes([0xBB, max(1, min(255, round(tempo / 256 / STEP * 150 / 2 / FRAME)))])))
    ev.append((0, 1, bytes([0xBC, 0, 0xBE, 127])))
    last_key, runs, state, loop, entered = None, list(phrases(track['notes'])), {}, track['loop'], False
    for number, run in enumerate(runs):
        head, last = run[0], run[-1]
        start = head['t']
        if last['slur']:
            stop = runs[number + 1][0]['t'] if number + 1 < len(runs) else track['end']
        else:
            stop = last['t'] + max(1, round(last['sounds']))
        tempo = at_time(shared['tempo'], start, 384)
        keys = [min(95, n['key'] + at_time(shared['transpose'], n['t'], 0)) for n in run]
        path = []                                             # tick, pitch in half steps
        for i, (n, key) in enumerate(zip(run, keys)):
            pitch = key
            if n['glide'] and last_key is not None and last_key != key:
                pitch, t = last_key, n['t']
                until = run[i + 1]['t'] if i + 1 < len(run) else stop
                step = n['glide'] * 2 / 256
                while t < until and abs(key - pitch) > step:
                    path.append((round(t), pitch))
                    pitch += math.copysign(step, key - pitch)
                    t += tempo / 256
                path.append((round(min(t, until)), key))
            else:
                path.append((n['t'], key))
            last_key = key
        base = keys[-1]
        width = max([abs(p - base) for _, p in path])
        bend_range = next((r for r in (1, 2, 4, 8, 16, 32, 64) if width <= r * 63 / 64 or (r >= width and all(p <= base for _, p in path))), 64)
        bend = lambda p: max(0, min(127, 64 + round(64 * (p - base) / bend_range)))
        left, right = snes.sides(head['pan'])
        loud = snes.curve(head['volume']) / 256 * snes.curve(at_time(shared['master'], start, 127)) / snes.curve(127) * (left + right) / 162 * LOUDNESS
        lfo, kind, amount = 0, 0, 0
        if head['speed'] and head['vibrato']:
            amount = min(127, round(head['vibrato'] * 1.5))
        elif head['speed'] and head['tremolo']:
            low = snes.curve(max(0, 126.5 - head['tremolo'])) / snes.curve(126.5)
            kind, amount, loud = 1, round(128 * (1 - low) / (1 + low)), loud * (1 + low) / 2
        if amount:
            lfo = max(1, min(127, round(64 * head['speed'] / tempo)))
        pan = max(-64, min(63, round(64 * (right - left) / (right + left))))
        if loop is not None and start >= loop and not entered:
            state, entered = {}, True                         # the jump back comes here with the settings of the end
        bend_range = 1 if len(path) == 1 else bend_range
        settings = b''
        for command, value in ((0xBD, voice_of(head['program'], head['release'])), (0xBF, 64 + pan),
                               (0xC8, 64 + max(-64, min(63, round(head['tune'] / 4)))), (0xC1, bend_range), (0xC2, lfo),
                               (0xC3, 1 if head['reset'] and lfo else 0), (0xC5, kind), (0xC4, amount), (0xC0, bend(path[0][1]))):
            if state.get(command) != value:
                settings += bytes([command, value])
                state[command] = value
        ev.append((start, 2, settings + bytes([0xCF, base, max(1, min(127, round(127 * loud)))])))
        sent = bend(path[0][1])
        for t, p in path[1:]:
            if bend(p) != sent:
                sent = bend(p)
                ev.append((t, 3, bytes([0xC0, sent])))
        state[0xC0] = sent
        ev.append((min(stop, track['end']), 0, bytes([0xCE, base])))
    data, now, jump = bytearray(), 0, None

    def wait(until):
        nonlocal now
        while now < until:
            step = max(w for w in WAITS if w <= until - now)
            data.append(0x80 + WAITS.index(step))
            now += step
    for t, order, raw in sorted(ev, key=lambda e: (e[0], e[1])):
        if t >= track['end'] and order:
            continue
        if loop is not None and jump is None and (t, order) >= (loop, 1):
            wait(loop)
            jump = len(data)
        wait(t)
        data += raw
    wait(track['end'])
    if loop is not None:
        data += b'\xb2' + struct.pack('<I', 0x8000000 + at + jump)
    return bytes(data + b'\xb1')


def apply(rom: bytearray, snes_rom, report) -> None:
    snes = Snes(snes_rom)
    voices, songs = [], []
    if any(b not in (0, 0xFF) for b in rom[FREE[0]:FREE[1]]):
        report.fail('songs', f'{FREE[0]:#x}', 'the space for the songs is in use')
        return
    if struct.unpack_from('<I', rom, SOUND_MODE)[0] != MODE_WAS:
        report.fail('songs', f'{SOUND_MODE:#x}', 'the sound driver settings are not where they are expected')
        return

    def voice_of(program, release):
        if program > 22:
            report.fail('songs', f'song {number}', f'instrument {program} is not one the GBA has')
        if (program, release) not in voices:
            voices.append((program, release))
        return voices.index((program, release))
    at = FREE[0]
    for number in range(COUNT):
        data, base = snes.song(number)
        shared = dict(tempo=[], transpose=[], master=[], preset=[])
        tracks = [read_track(snes, data, base, v, shared) for v in range(8)]
        tracks = [t for t in tracks if t['notes']]
        starts = []
        for i, track in enumerate(tracks):
            raw = convert_track(snes, track, shared, voice_of, i == 0, at)
            if at + len(raw) + 0x1000 > FREE[1]:
                report.fail('songs', f'song {number}', 'no room left')
                return
            rom[at:at + len(raw)] = raw
            starts.append(at)
            at = at + len(raw) + 3 & ~3
        heard = [n['echo'] for t in tracks for n in t['notes']]
        echo = ECHO if heard and sum(heard) * 2 > len(heard) and at_time(shared['preset'], 0, 1) else 0
        songs.append((starts, echo))
    if len(voices) > 128:
        report.fail('songs', 'voices', f'{len(voices)} voices, 128 fit')
        return
    own = at                                                  # SNES instrument 0 is another sample on the GBA
    wave, looped = snes.sample(0)
    struct.pack_into('<4I', rom, at, 0x40000000, round(4205.4 * 2 * 1024), looped, len(wave) - 1)
    rom[at + 16:at + 16 + len(wave)] = wave
    at = at + 16 + len(wave) + 3 & ~3
    table = at
    for program, release in voices:
        kind, sample = struct.unpack_from('<4sI', rom, VOICES + 12 * program)
        if program == 0:
            sample = 0x8000000 + own
        entry = snes_rom[INSTRUMENT_FILE + 6 * program:INSTRUMENT_FILE + 6 * program + 6]
        if entry[0] != program or entry[2] >> 5 != 7:
            report.fail('songs', f'instrument {program}', 'is not where it is expected')
        held = fall(entry[2] & 31)
        rom[at:at + 12] = kind + struct.pack('<I4B', sample, 255, held, 0 if held < 255 else 255, fall(release))
        at += 12
    for number, (starts, echo) in enumerate(songs):
        if not starts:
            continue                                          # two SNES songs are silence; the GBA's stay
        struct.pack_into('<4BI', rom, at, len(starts), 0, 10, 0x80 | echo, 0x8000000 + table)
        for i, start in enumerate(starts):
            struct.pack_into('<I', rom, at + 8 + 4 * i, 0x8000000 + start)
        struct.pack_into('<I', rom, SONG_TABLE + 8 * (FIRST + number), 0x8000000 + at)
        at += 8 + 4 * len(starts)
    struct.pack_into('<I', rom, SOUND_MODE, 0x90F000 | RATE << 16 | CHANNELS << 8)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=['record'])
    ap.add_argument('out')
    ap.add_argument('song', type=int)
    a = ap.parse_args()
    rom = bytearray((game.REPO / 'build/bof1-en.gba').read_bytes())
    for s in range(FIRST, GBA_ONLY[-1] + 1):
        rom[SONG_TABLE + 8 * s:SONG_TABLE + 8 * s + 4] = rom[SONG_TABLE + 8 * a.song:SONG_TABLE + 8 * a.song + 4]
    Path(a.out).write_bytes(rom)


if __name__ == '__main__':
    main()
