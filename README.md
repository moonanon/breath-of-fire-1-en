# Breath of Fire: The Dragon Warrior

An English translation of the first *Breath of Fire* (ブレス オブ ファイア 竜の戦士), built on the Japanese Game Boy Advance version with the colors and music of the Super Famicom original put back in.

This repository holds the source: the English script, the patch code, the lettering for the redrawn pictures and the tools that build an English ROM from **your own copies** of the game. It does not contain the game.

The script is translated from the Japanese, not from the English release, though naming conventions from the later English localizations have been adhered to when appropriate (Myria over the literal "Miria", for example). The item and spell names are spelled out in full, with no crazy abbreviations anymore. The dialogue is in a font with letters of different widths, and everyone sounds like themselves: haughty Deis, precocious waif Nina, worn Gilliam, seedy merchant Manillo.

**Status: this is still a work in progress, so there's no release yet.** The whole script, the menus and the title are in English, but there are bugs left to fix, and nobody has played it from start to finish.

# About the Game

You play a boy of the Dragon Clan. His village goes up in flames on the first night, his sister Sela stands up to the black dragons who did it, and he sets out with a sword and very little idea of what's coming. It's the first of what would become a really great JRPG series, but it's also little more than a *Dragon Quest* clone, so don't come in expecting a hidden gem from the revised translation (*Breath of Fire II*'s reputation was highly improved with Ryusui's patch).

The game would get a Game Boy Advance port in July 2001. It has new portraits, a UI that's reminiscent of BoF4, a dash button and a quick save, and it's the nicer one to play. It unfortunately also comes with the usual GBA cons: washed-out colors and downgraded music (the GBA version of Culvert is the stuff of nightmares).

This project tries to keep the good half of that trade and take back the rest. Hilariously enough, this project started off the *other way around*, but it proved too difficult.

## What is different from the original GBA version

- The Super Famicom's colors.
- The songs play with the Super Famicom's instruments.
- The battle UI has been condensed and made to more closely match BoF4's with its colors, layout and font. L opens Rush and Lineup, R opens Defend and Flee.

## Screenshots

| | |
| --- | --- |
| ![Title screen](docs/screenshots/title.png) | ![The dragon in the dream](docs/screenshots/dream.png) |
| ![The first night](docs/screenshots/fire.png) | ![A full party against the frog](docs/screenshots/battle.png) |
| ![The world map](docs/screenshots/world.png) | ![The field menu](docs/screenshots/menu.png) |

### A few lines

> **Manillo:** The gunpowder's stored right below us. Go and light it, quick! By the way, I've got some medicine here. Can I interest you?

> **Judas:** When I tell you to behave, you don't move so much as a finger!

> **Cura:** Phew. No, no, mustn't lose my head. Not over riffraff like this.

> **A composer:** I've got the feel of my new song! It's Blub-a-squish!

## Building

There's no patch to download while this is a work in progress, but you can build the current version from your own copies. You need:

- Your own dumps of both Japanese versions, placed in `roms/`:
  - `roms/bof1-gba.gba` (Game Boy Advance), md5 `15de8e3ed041332e0529c0b884d42d42`
  - `roms/bof1-snes.sfc` (Super Famicom, for the colors and sound), md5 `a8421d749da1510df9a37fed5909e129`
- Python 3 with the packages in [`requirements.txt`](requirements.txt), and clang with its lld linker

Then run:

    python3 -I tools/build.py

That writes `build/bof1-en.gba`. If anything in the script or the code doesn't fit, the build stops and says where. The Super Famicom's sound is already in it.

## Optional patches

The game plays like the original GBA release, though there are a number of optional patches. A lot of the ideas come from ThegreatBen's "Definitive Edition" hack for [the Super Nintendo game](https://www.romhacking.net/hacks/7597/), and `elements` comes from FlamePurge's [*Breath of Fire: Elemental Resurgence*](https://www.romhacking.net/hacks/7728/). Everything was written again for the Japanese Game Boy Advance version, so if something breaks, that's on me.

| Patch | What it does |
| --- | --- |
| `damage` | One hit can do up to 9,999 instead of 999. That goes for spells, dragon breath and thrown items too, and for the enemies. |
| `limits` | HP can go up to 9,999, attack and defense up to 999, and one battle can pay up to 15,000 EXP and zenny. AP still stops at 999, and so does the HP of the full fusion. |
| `wisdom` | Your party's attack spells get stronger with Intellect: half as strong again at 128, nearly double at 255. Normally a spell does the same damage no matter who casts it. |
| `elements` | Earthquakes, explosions and meteors stop counting as lightning. Earthquakes are good against armored enemies, explosions against flying ones and meteors against living ones. |
| `firedragon` | The strongest fire dragon's breath is fire. In the original it counts as holy, which looks like a mistake. |
| `market` | The sea folk's flea market changes its stock twice during the story, and some of the best gear is gone for good after that. With this, about half of the sellers offer something from any stock so far, so you can't miss it. |
| `warp` | The warp list follows the order you reach the towns in, and warping also works on the sea floor. |
| `dragons` | Dragons of the same level breathe equally hard. In the original thunder is always the strongest: 100, 115 and 130 for the small dragons, 190, 210 and 225 for the grown ones. Now it's 130 and 225 for all three. The AP costs stay the same, so ice is the cheapest. |
| `holy` | Doom, Hades, Great Hades and the Holy Dragon's breath hurt every enemy. Normally they do nothing at all unless the enemy is undead. The undead still take half as much again. |
| `woods` | Dunk's fusion of all four can walk through woods, like two of his other fusions. |
| `fusions` | Dunk learns his underwater fusion in Gantz and the first one in Wind Village, instead of the other way round. The catch is that he has no fusion for dry land until Wind Village. |
| `spells` | Nina no longer learns Hades, and Deis no longer learns Quake and Blizzard. Each has a cheaper spell that does the same job as well or better. |

**`damage`, `limits` and `wisdom` are meant to go together.** They're modular for simplicity's sake, and you can build with just one or two of them, but if you mismatch them, there will be some unintended consequences:

- `damage` without `wisdom`: weapons can go far past 999 while spells still do their fixed damage, so Deis becomes a liability in battle.
- `limits` without `damage`: attack goes up to 999, but a hit still stops at 999 damage, so a lot of that attack is wasted.
- `wisdom` without `damage`: spells grow, but they stop at 999 too.

Pick the ones you want when you build, or take them all:

    python3 -I tools/build.py --patch damage,limits,wisdom
    python3 -I tools/build.py --patch all

A patched game gets its own file name, so it won't replace the normal one.

## Known issues

- The game can freeze in the intro, when Gilliam defeats an enemy.
- Untested on real hardware.
- There may be some finickiness with the optional patches.

## AI disclosure

AI was used to make this translation. It translated the script from the Japanese, with direction and corrections by a human editor. It also helped with the reverse engineering: the patch code, the redrawn lettering, the
build tools, and additional tooling.

## Credits

*Breath of Fire* © Capcom. This is an unofficial fan translation, not affiliated with or endorsed by the rights holders. Never distribute the ROM, original or patched.

The fonts in `src/font`, Crimson Pro and Cinzel, are under the SIL Open Font License (texts alongside).
