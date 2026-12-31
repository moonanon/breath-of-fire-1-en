/* Damage limit removed: one boss (fighter 43) counts the blows it has taken by subtracting them from a number of its own (0x8E1F8), and changes at
   half of it. A blow bigger than what is left would make that number wrap round, and the boss would never change; it stops at 0 here.
   In: r0 what is left, r1 the damage, r2 where to put it. The game goes on using every other register. */
__asm__(".thumb\n.global boss_left\n.thumb_func\nboss_left:\n"
        "subs r0, r0, r1\n bcs 1f\n movs r0, #0\n1: strh r0, [r2]\n bx lr\n");
