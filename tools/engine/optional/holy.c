/* The game's holy spells (Doom, Hades, Great Hades) do nothing to an enemy that is not undead, kind 7. Here every enemy is hurt; the weakness that gives the
   undead half as much again is looked up later, as for any spell. Put over the test at 0x984B8: r1 the target, r2 the damage and r3 the caster are still needed;
   the game goes on with "not equal: nothing happens". Against the party the game's own test stays. */
#include "battler.h"

__asm__(".thumb\n.global can_be_hurt\n.thumb_func\ncan_be_hurt:\n"
        "ldr r0, 1f\n cmp r1, r0\n blo 3f\n ldr r0, 2f\n cmp r1, r0\n bhs 3f\n"
        "cmp r0, r0\n bx lr\n"
        "3: movs r0, r1\n adds r0, #0xFC\n ldrb r0, [r0]\n cmp r0, #7\n bx lr\n"
        ".align 2\n1: .word " S(ENEMIES) "\n2: .word " S(ENEMIES_END) "\n");
