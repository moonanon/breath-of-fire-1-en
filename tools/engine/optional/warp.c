/* The warp list in the order of the story. A place keeps its number (story flag 0xF0 + number says whether the party has been there, and the warp itself goes by it),
   so saves stay good; only the row it is listed in changes. ORDER (tools/optional.py) has the place's number for each row, and the names' table is
   put in the same order. */
#include "battler.h"

#define FIRST_FLAG 0xF0

static const u8 order[] = {WARP_ORDER};

u32 game_flag(u32 flag);

u32 been_there(u32 flag) { return game_flag(FIRST_FLAG + order[flag - FIRST_FLAG]); }

/* At 0x663AE: r0 the caster, r2 the row chosen; the caster's +0x51 takes the place. */
__asm__(".thumb\n.global chosen\n.thumb_func\nchosen:\n"
        "ldr r1, 1f\n ldrb r1, [r1, r2]\n adds r0, #0x51\n strb r1, [r0]\n bx lr\n .align 2\n1: .word order\n");

/* The warp asks for the world map, 0. Called at 0x65A10 (r0 where the map's number is): the sea floor counts as that too. The game looks at the flags next. */
#define SEA_FLOOR 0x11F
__asm__(".thumb\n.global can_warp\n.thumb_func\ncan_warp:\n"
        "ldrh r0, [r0]\n ldr r1, 1f\n cmp r0, r1\n beq 2f\n cmp r0, #0\n2: bx lr\n .align 2\n1: .word " S(SEA_FLOOR) "\n");
