# Optional patches

These change how the game plays. None of them is in the normal build. You pick the ones you want when you build:

    python3 tools/build.py --patch damage,market
    python3 tools/build.py --patch all
    python3 tools/build.py --list-patches

A patched game gets its own file name, so it never replaces the normal one.

Any of them builds alone, but `damage`, `limits` and `wisdom` are meant to be used together. One without the others can leave some characters behind:

- `damage` without `wisdom`: weapons go past 999 while spells keep their fixed damage, so your casters fall back.
- `limits` without `damage`: attack goes up to 999, but a hit still stops at 999 damage.
- `wisdom` without `damage`: spells grow, but they stop at 999 too.

**damage**: One hit normally stops at 999. With this it can go up to 9,999, for blows, spells, dragon breath and thrown items, and that goes for enemies too.

**limits**: HP can go up to 9,999 instead of 999, and attack and defense up to 999 instead of 511. One battle can pay up to 15,000 EXP and zenny, where it used to stop at 9,999. AP still stops at 999, and the last dragon still has 999 HP. Dunk's fusions multiply his HP, so they are the ones who notice this most.

**wisdom**: In the original a spell does the same damage however clever the caster is. With this, your party's attack spells get stronger with Intellect: half as strong again at 128, and nearly double at 255 (before the enemy's magic defense is taken off). Healing, items, dragon breath and enemy spells stay as they were. Intellect already raises magic defense, so that didn't need a patch.

**elements**: The game treats earthquakes, explosions and meteors as lightning. With this they each get their own element, and the enemies that are weak to certain weapons are weak to the matching spells: earthquakes hurt armored enemies, explosions hurt flying ones, and meteors hurt living ones. They lose the bonus against sea creatures, which lightning keeps.

**firedragon**: The strongest fire dragon's breath counts as holy, which looks like a mistake. This makes it fire.

**market**: The sellers at the sea folk's flea market change what they sell twice during the story, and some of the best gear is gone for good after that. With this, about half of the sellers offer something from any of the stocks so far, so everything can still be bought at the end. It costs what it always did.

**warp**: The list of towns for the Shift spell follows the order you reach them in the story, and the spell also works while you walk on the sea floor.

**dragons**: In dragon form, Fight is a breath attack with a fixed strength, and thunder is always the strongest of the three: 100, 115 and 130 for the small dragons, 190, 210 and 225 for the grown ones. This gives ice and fire the same strength as thunder, so you can pick by weakness. The AP costs are the same as before, which makes ice the cheapest. They can't simply be made equal: the game also reads a dragon's defense from its AP cost.

**holy**: Doom, Hades and Great Hades only work on the undead. With this they hurt every enemy, for 80, 120 and 200, and the undead still take half as much again. The Holy Dragon's breath has the same limit and the same cure: 250 to anyone, 375 to the undead, where it used to do nothing to the rest. Add `wisdom` and they grow with Intellect like the other spells.

**woods**: Two of Dunk's fusions with Gilliam in them can already walk through woods. The fusion of all four can't. Now it can.

**fusions**: Dunk's second fusion only works underwater, and you get it late. With this he learns that one in Gantz and the first one in Wind Village. The price is that he has no fusion for dry land until Wind Village. You can use it with a save you already have: the old man who still has something to teach will teach it.

**spells**: Takes out three spells that aren't worth their AP, so the lists are shorter. Nina no longer learns Hades (three times the AP of Doom for half as much damage again), and Deis no longer learns Quake (Thunder is stronger and cheaper) or Blizzard (Flame Wall is stronger and cheaper). They disappear from a save you already have, too. Enemies can still use them.
