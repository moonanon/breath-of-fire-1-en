/* The sea folk's flea market. A customer with something to sell picks a row of one of three lists of 14, by the chapter of the story (1 to 5): 0x101C98 before chapter 4,
   0x101C7C in chapter 4, 0x101C60 in chapter 5. What only an earlier list has can't be had any more.
   Here some customers offer a thing from any of the lists the story has reached, each row as likely as another, so the rare ones turn up too.
   Taken over at 0x61028: r1 the list of this chapter, r4 the row, and the thing goes into r5. */
#include "battler.h"

#define CHAPTER U8(0x03004850, 0x31)
#define LISTS ((const u16 (*)[ROWS])0x08101C60)       /* the last chapter's first */
#define ROWS 14

u32 game_random(void);

__asm__(".thumb\n.global market_offer\n.thumb_func\nmarket_offer:\n push {lr}\n movs r0, r4\n bl offer\n movs r5, r0\n pop {pc}\n");

/* The game's random numbers are four bytes that each go up by 0x13 in turn, so two drawn after one another always stand the same way apart and most pairs
   never come up. All four together, scattered, do reach every row. 0 to 65535. */
static u32 scattered(void)
{
    u32 n;
    game_random();
    n = *(const u32 *)0x03000800 * 0x9E3779B1u;
    return (n ^ n >> 15) * 0x85EBCA77u >> 16;
}

static u32 in_list(u32 list, u32 thing)
{
    u32 row;
    for (row = 0; row < ROWS; row++)
        if (LISTS[list][row] == thing)
            return 1;
    return 0;
}

__attribute__((used)) u32 offer(u32 row, const u16 *list)
{
    u32 first = CHAPTER >= 5 ? 0 : CHAPTER == 4 ? 1 : 2, thing;
    if (first == 2 || (scattered() & 0xFF) >= MARKET_ANY)
        return list[row];
    do                                                /* what all three have (herbs, antidotes) is offered often enough */
        thing = LISTS[first][scattered() * (ROWS * (3 - first)) >> 16];      /* the lists follow one another */
    while (in_list(0, thing) && in_list(1, thing) && in_list(2, thing));
    return thing;
}
