/* Higher limits: HP up to HP_LIMIT, and room for its fourth digit on every screen that prints it. AP stays at 999, so where the game holds
   both with one number, only the HP's half is taken over here. The other limits are numbers changed in place (tools/optional.py). */
#include "battler.h"

/* Level up, 0x82236: r3 the new HP, r4 the message's record, whose +0x24 the game leaves at what is over the limit. */
__asm__(".thumb\n.global level_hp\n.thumb_func\nlevel_hp:\n"
        "ldr r0, 1f\n cmp r3, r0\n bls 2f\n subs r1, r3, r0\n strh r1, [r4, #0x24]\n movs r3, r0\n2: bx lr\n .align 2\n1: .word " S(HP_LIMIT) "\n");
/* A fighter brought up to a level, 0x83EAA: r0 the new HP. */
__asm__(".thumb\n.global joined_hp\n.thumb_func\njoined_hp:\n"
        "ldr r1, 1f\n cmp r0, r1\n ble 2f\n movs r0, r1\n2: bx lr\n .align 2\n1: .word " S(HP_LIMIT) "\n");

void game_hp_most(void *fighter, u32 offset);
void game_number(u32 value, u8 *out, u32 digits);
void game_small(u32 cell, u32 palette, const u8 *text);
u32 game_quotient(u32 a, u32 b);

/* The field menus print HP, a slash and the highest HP in three calls; ours stands in for the last one, and goes over the first two when four
   digits are needed. `offset` is two bytes a cell of the menus' map, and the palette is where the game keeps it. */
#define PALETTE (*(u16 *)0x030045C0 >> 8)
#define SLASH 0x44
#define ROW 0x40

static void hp_line(void *fighter, u32 offset, u32 first)
{
    u8 text[10];
    if (U16(fighter, HP_MOST) <= 999) {
        game_hp_most(fighter, offset);
        return;
    }
    game_number(U16(fighter, HP), text, 4);
    text[4] = SLASH;
    game_number(U16(fighter, HP_MOST), text + 5, 4);
    text[9] = 0;
    game_small(first / 2, PALETTE, text);
}

void hp_in_list(void *fighter, u32 offset) { hp_line(fighter, offset, offset - 8); }       /* grows to the right */
void hp_in_status(void *fighter, u32 offset) { hp_line(fighter, offset, offset - 10); }    /* the frame is on the right: from a cell further left */

/* The lineup has one over the other; the slash gives its place to the first digit. */
void hp_in_lineup(void *fighter, u32 offset)
{
    u8 text[5];
    if (U16(fighter, HP_MOST) <= 999) {
        game_hp_most(fighter, offset);
        return;
    }
    text[4] = 0;
    game_number(U16(fighter, HP), text, 4);
    game_small((offset - ROW - 2) / 2, PALETTE, text);
    game_number(U16(fighter, HP_MOST), text, 4);
    game_small((offset - 2) / 2, PALETTE, text);
}
