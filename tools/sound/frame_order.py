"""Build step: the main loop's uploads run before the sound, so the longer SNES songs cannot push them into the visible picture.

The code is tools/engine/frame.c; the three calls it takes over are game.FRAME_CALLS."""

import struct
import subprocess
import tempfile
from pathlib import Path

import game

BUS = 0x08000000


def call(at: int, to: int) -> bytes:
    far = to - (at + 4)
    return struct.pack('<HH', 0xF000 | far >> 12 & 0x7FF, 0xF800 | far >> 1 & 0x7FF)


def compile_code(at: int) -> tuple[bytes, dict[str, int]]:
    """The code for file offset `at`, and the file offset of each of its routines."""
    with tempfile.TemporaryDirectory() as d:
        def run(*cmd):
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f'{cmd[0]}: {r.stderr}')
            return r.stdout
        target = ('--target=armv4t-none-eabi', '-mthumb')
        run('clang', *target, '-Os', '-ffreestanding', '-fno-inline', '-Wall', '-c', str(game.REPO / 'tools/engine/frame.c'), '-o', 'f.o')
        defs = [f'--defsym=game_{n}={BUS + was + 1:#x}' for n, (_, was) in game.FRAME_CALLS.items()]
        run('ld.lld', '-e', 'frame_sound', f'-Ttext={BUS + at:#x}', *defs, 'f.o', '-o', 'f.elf')
        run('llvm-objcopy', '-O', 'binary', '--only-section=.text', 'f.elf', 'f.bin')
        names = {n: (int(a, 16) & ~1) - BUS for a, kind, n in (ln.split() for ln in run('llvm-nm', 'f.elf').splitlines()) if kind == 'T'}
        return (Path(d) / 'f.bin').read_bytes(), names


def apply(rom: bytearray, _snes, report) -> None:
    start, end = game.FRAME_FREE
    if any(rom[start:end]):
        report.fail('bytes', 'frame order', 'the free area is not empty')
    code, routines = compile_code(start)
    if start + len(code) > end:
        report.fail('limit', 'frame order', f'{len(code)} bytes of code')
    rom[start:start + len(code)] = code
    for name, (where, was) in game.FRAME_CALLS.items():
        if rom[where:where + 4] != call(where, was):
            report.fail('bytes', f'{where:#x}', f'not a call to {was:#x}')
        rom[where:where + 4] = call(where, routines[f'frame_{name}'])
