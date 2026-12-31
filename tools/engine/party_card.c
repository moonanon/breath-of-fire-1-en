/* The party's cards at the foot of a battle (both games; -DBOF says which). Built into free ROM by tools/gfx/party_card.py, which also draws the tiles
   and the tables below. The portrait is a sprite behind the card, as it always was: the first two cells only frame it. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

struct map { u16 *cells; int stride; };
#define HALF(at) (*(const u16 *)(fighter + (at)))

#if BOF == 1
#define MAP (*(const struct map *)0x0814EFBC)
#define map_changed() ((void (*)(int))0x080738ED)(0)
#define quotient(a, b) ((u32 (*)(u32, u32))0x080A1479)(a, b)
#define MOST 9999                                         /* only the patch `limits` goes past 999 */
#else
#define MAP (*(const struct map *)0x08179268)
#define map_changed() (*(volatile u8 *)0x03001079 |= 1)
#define quotient(a, b) ((u32 (*)(u32, u32))0x080B94E1)(a, b)
#define SHOW_LIMITS (*(const u8 *)0x03005B18)             /* the numbers are then the highest HP and AP */
#define MOST 999
#endif

/* Map entries. A card is 7 cells by 5 rows; row 0 lies above the frame and holds the HP. */
extern const u16 CARD[5][7], HP_DIGIT[10], AP_UPPER[10], AP_LOWER[10], AP_LAST[10], HP_BAR[9], AP_BAR[9];

static void bar(u16 *to, const u16 *steps, int cells, int filled)
{
    for (; cells--; filled -= 8)
        *to++ = steps[filled < 0 ? 0 : filled > 8 ? 8 : filled];
}

static int share(u32 now, u32 most, u32 dots)
{
    if (!now || !most)
        return 0;
    return now >= most ? dots : quotient(now * dots, most);
}

void party_card(int x, int y, const u8 *fighter)
{
    int stride = MAP.stride;
    u16 *top = MAP.cells + (y - 1) * stride + x, *at = top;
    u32 hp, ap, ap_now, ap_most;
    int hp_dots;
#if BOF == 1
    u32 hp_most = HALF(0xF4);
    hp = HALF(0xF6), ap = ap_now = HALF(0xFA), ap_most = HALF(0xF8);
    hp_dots = fighter[0xF1] & 4 ? 1 : hp_most == 0xFFFF ? 32 : share(hp, hp_most, 32);
#else
    if (!fighter[0])
        return;
    ap_now = HALF(0x98), ap_most = HALF(0x9A);
    hp = SHOW_LIMITS ? HALF(0x96) : HALF(0x94);
    ap = SHOW_LIMITS ? ap_most : ap_now;
    hp_dots = fighter[0x6D];
#endif
    for (int row = 0; row < 5; row++, at += stride)
        for (int i = 0; i < 7; i++)
            at[i] = CARD[row][i];
    bar(top + stride + 2, HP_BAR, 4, hp_dots);
    bar(top + stride * 4 + 2, AP_BAR, 3, share(ap_now, ap_most, 24));

    if (hp > MOST)
        hp = MOST;
    at = top + (hp > 999 ? 6 : 5);
    do {
        u32 rest = quotient(hp, 10);
        *at-- = HP_DIGIT[hp - rest * 10];
        hp = rest;
    } while (hp);

    if (ap > 999)
        ap = 999;
    const u16 *lower = AP_LAST;
    at = top + stride * 2 + 5;
    do {
        u32 rest = quotient(ap, 10), digit = ap - rest * 10;
        at[0] = AP_UPPER[digit];
        at[stride] = lower[digit];
        at--, lower = AP_LOWER, ap = rest;
    } while (ap);
    map_changed();
}
