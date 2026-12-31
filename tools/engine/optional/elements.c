/* The game has one element, 10, for every spell that is not fire, ice or holy. What a spell of the party does to an enemy's weakness is looked up here
   instead, in SPELL_ELEMENTS (tools/optional.py). Enemy spells keep theirs, so that armour goes on protecting against them.
   Called at 0x97266: r0 the target, r1 the element, r4 seventeen times the number of the spell. */
#include "battler.h"

void game_weakness(void *target, u32 element);

__asm__(".thumb\n.global spell_weakness\n.thumb_func\nspell_weakness:\n movs r2, r4\n ldr r3, 1f\n bx r3\n .align 2\n1: .word weakness_of\n");

__attribute__((used)) void weakness_of(void *target, u32 element, u32 record)
{
    static const u8 changed[][2] = {SPELL_ELEMENTS};
    u32 i;
    for (i = 0; i < sizeof changed / 2; i++)
        if (changed[i][0] * 17u == record)
            element = changed[i][1];
    game_weakness(target, element);
}
