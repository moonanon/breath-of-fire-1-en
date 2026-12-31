/* A spell cast by one of the party gets a boost from the caster's Intellect (かしこさ), which does nothing for spells in the game itself.
   Taken over at 0x9714A, the end of the routine that every damaging spell goes through (0x970A4); dragons' breath has its own way and healing too.
   The game then takes off the target's magic defence and adds its weakness, as always. */
#include "battler.h"

#define CASTER (*(void **)(RESULT + 0x4C))
#define SPELL_KIND 0x3C                   /* in the spell's own record: 10 an item that casts one */
#define ITEM 10

void game_spell(void *spell, void *target, u32 damage);

void wise_spell(void *spell, void *target, u32 damage)
{
    if (!IS_ENEMY(CASTER) && U8(spell, SPELL_KIND) != ITEM)
        damage += damage * U8(CASTER, INTELLECT) / INTELLECT_TO_DOUBLE;
    game_spell(spell, target, damage);
}
