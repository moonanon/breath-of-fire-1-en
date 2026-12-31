# tools/

`build.py` makes the game: `python3 -I tools/build.py`, or with `--patch NAME,...` or `--patch all` for the optional patches (`--list-patches` lists them).
Each file's first comment says what it does.

- `game.py`: addresses and names, and which step may change which bytes. `optional.py`: the optional patches; the numbers a person may change are in `NUMBERS`.
- `text/`: the script, the menus and the checks. `engine/`: the C code that draws the English, compiled with clang.
- `gfx/`: the Super Famicom's colors and the redrawn lettering. `sound/`: the Super Famicom's instruments.
