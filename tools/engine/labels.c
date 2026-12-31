/* English in the menus: letters as wide as drawn. Built into free ROM by tools/text/labels.py, which names the game's routines and data.

   The game's menu printers put one ready-made font tile in each cell of a map. These stand in front of them. A string at ENGLISH or above
   is drawn letter by letter into spare tiles, and the map is pointed at those; everything else goes on to the game's own printer.

   No list of who owns which tile is kept: a spare tile is free when no text map mentions it, so whatever clears or redraws a menu
   gives its tiles back. The search goes round, so a tile just let go, which may still be on screen for a frame, is taken last. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#include "name.h"

#define ENGLISH 0x08500000u
#define ROM 0x08000000u
#define MAPS ((u16 *)MAP)                                 /* the game's copies of its text maps, 32x32 cells each */
#define CHANGED (*(volatile u32 *)DIRTY)                  /* bit 16 and up: copy that map to video memory */
#define TILES 0x06008000u
#define LAYER0 (*(volatile u16 *)0x04000008)
#define NEXT (*(volatile u16 *)0x03007FE8)
#define BLANK 0x140
#define SPARE 576
#define FIRST 320                                         /* tiles 0-319 are nobody's; after those, 0x2C0-0x3BF: big kana, which English menus do not use */

extern const u8 WIDTH[], INK[];                           /* the 16-row letters of the message window, from 0x20 on */
extern const u8 SMALL_WIDTH[], SMALL_INK[];               /* 8 rows a letter, from 0x20 on */

int game_tall(int at, u32 pal, const u8 *s);
int game_small(int at, u32 pal, const u8 *s);
extern const struct { u8 stored[4]; const u8 *full; } NAMES[];
extern const u8 *const PICTURED[];                        /* English for the game's picture labels */

extern const u8 *const *const NARROW[];                   /* where the game keeps the addresses of its narrow words */

int game_sprite(u32 one, u32 zero, u32 palette, u32 rank, u32 tile);
int game_name(int at, u32 pal, const u8 *s, int most);

/* The party's records: how many, how long, where in one: is it used, who is it, the name. */
#if BOF == 1
enum { MEMBERS = 8, RECORD = 0x124, IS_USED = 0x3A, WHO = 0x3C, NAME_AT = 0xE8 };
#else
enum { MEMBERS = 4, RECORD = 0xC4, IS_USED = 0, WHO = 2, NAME_AT = 0x8C };
#endif

struct pen { u32 used[SPARE / 32]; u32 ink[16]; int at, x, tall; u16 pal; u8 scene, narrow, last[16]; };

static int tile_of(int n) { return n < FIRST ? n : n - FIRST + 0x2C0; }

#ifdef SCENE
/* Text over a scene, the opening and the credits: tiles from 0x0600C000, an empty cell is tile 0, and the letters have a shadow.
   Spare there: tiles 1-0x3F, and 0xC0-0x1BF, kana. */
#define SCENE_LOW 63
#define SCENE_SPARE (SCENE_LOW + 0x100)
static int scene(void) { return (LAYER0 >> 2 & 3) == 3 && *(volatile u16 *)SCENE; }
#else
static int scene(void) { return 0; }
#endif

static void look(struct pen *p)
{
    p->scene = scene();
    for (int i = 0; i < 16; i++)
        p->last[i] = 0;
    for (int i = 0; i < SPARE / 32; i++)
        p->used[i] = 0;
    const u16 *m = MAPS;
    for (int i = 0; i < 0xC00; i++) {
        u32 t = m[i] & 0x3FF;
#ifdef SCENE
        if (p->scene) {
            if (i >> 10 && i >> 10 != p->at >> 10)        /* another layer: pictures, with tiles of their own */
                continue;
            if (t - 1 < SCENE_LOW)
                t--;
            else if (t - 0xC0 < 0x100)
                t -= 0xC0 - SCENE_LOW;
            else
                continue;
        } else
#endif
        if (t >= FIRST) {
            t -= 0x2C0 - FIRST;
            if (t < FIRST || t >= SPARE)
                continue;
        }
        p->used[t >> 5] |= 1u << (t & 31);
    }
}

static int take(struct pen *p)
{
    u32 n = NEXT, most = SPARE;
#ifdef SCENE
    if (p->scene)
        most = SCENE_SPARE;
#endif
    for (u32 i = 0; i < most; i++, n++) {
        if (n >= most)
            n = 0;
        if (!(p->used[n >> 5] >> (n & 31) & 1)) {
            p->used[n >> 5] |= 1u << (n & 31);
            NEXT = n + 1;
#ifdef SCENE
            if (p->scene)
                return n < SCENE_LOW ? n + 1 : n - SCENE_LOW + 0xC0;
#endif
            return tile_of(n);
        }
    }
    return p->scene ? 0 : BLANK;
}

/* One finished cell: the first eight pixels of the rows. */
static void put(struct pen *p)
{
    int blank = p->scene ? 0 : BLANK;
    u32 shade[16];
    for (int y = 0; y < 16; y++) {
        shade[y] = p->scene ? (p->ink[y] << 1 | p->last[y] | (y ? p->ink[y - 1] : 0)) & ~p->ink[y] & 0xFF : 0;
        p->last[y] = p->ink[y] >> 7 & 1;
    }
    for (int half = 0; half <= p->tall; half++) {
        const u32 *row = p->ink + half * 8;
        u32 any = 0;
        for (int y = 0; y < 8; y++)
            any |= row[y] & 0xFF | shade[half * 8 + y];
        int t = any ? take(p) : blank;
        if (t != blank) {
            volatile u32 *to = (volatile u32 *)(TILES + (p->scene ? 0x4000 : 0) + t * 32);
            for (int y = 0; y < 8; y++) {
                u32 four = 0;
                for (int x = 0; x < 8; x++)
                    four |= ((row[y] >> x & 1) | (shade[half * 8 + y] >> x & 1) * 3) << x * 4;
                to[y] = four;
            }
        }
        MAPS[p->at + half * 32] = p->pal | t;
    }
    CHANGED |= 1u << ((p->at >> 10 & 3) + 16);
    for (int y = 0; y < 16; y++)
        p->ink[y] >>= 8;
    p->at++;
    p->x -= 8;
}

static void letter(struct pen *p, u32 c)
{
    int big = p->tall && !p->narrow, down = p->narrow ? 5 : 0;
    const u8 *ink = big ? INK + (c - 0x20) * 16 : SMALL_INK + (c - 0x20) * 8;
    for (int y = 0; y < (big ? 16 : 8); y++)
        for (int x = 0; x < 8; x++)
            p->ink[y + down] |= (u32)(ink[y] >> (7 - x) & 1) << (p->x + x);
    p->x += (big ? WIDTH : SMALL_WIDTH)[c - 0x20];
    while (p->x >= 8)
        put(p);
}

static void flush(struct pen *p)
{
    if (p->x > 0)
        put(p);
    p->x = 0;
    for (int y = 0; y < 16; y++)
        p->ink[y] = 0;
}

/* A string the game puts together in RAM is in its own code. Typed names: digits, capitals, small letters in the place of あ to ふ. */
static u32 typed(u32 c)
{
    static const u8 rest[][2] = {{2, ' '}, {0x44, '/'}, {0x45, '!'}, {0x46, '?'}, {0xEF, '.'}, {0xF0, '-'}};
    if (c >= 0x20 && c < 0x44)
        return c < 0x2A ? c - 0x20 + '0' : c - 0x2A + 'A';
#ifdef TYPED_ENGLISH
    if (c >= 0x48 && c < 0x62)
        return c - 0x48 + 'a';
#endif
    for (int i = 0; i < 6; i++)
        if (rest[i][0] == c)
            return rest[i][1];
    return 0;
}

/* Words among it or a code that stands for a name, not only numbers: those stay in the game's own figures, one a cell. */
static int has_words(const u8 *s, int most)
{
    for (int i = 0; i < most && s[i]; i++)
        if (s[i] == TOKEN || s[i] >= 0x0A && s[i] <= 0x0D || s[i] >= 0x2A && s[i] < 0x44 || s[i] >= 0x48 && typed(s[i]) >= 'a')
            return 1;
    return 0;
}

static int ours(const u8 *s, int most) { return (u32)s >= ENGLISH || s[0] == TOKEN || (u32)s < ROM && has_words(s, most); }

static void japanese(struct pen *p, const u8 *s, int most)    /* the game's own tiles, from the next cell on */
{
    flush(p);
    p->at = game_name(p->at, p->pal >> 12, s, most);
}

static void name(struct pen *p, const u8 *s, int most)
{
    if (((u32)s < ROM || (u32)s >= ENGLISH) && s[0] == TOKEN)
        s = FULL(s);
    else if ((u32)s < ROM)
        for (int i = 0; NAMES[i].full; i++)
            if (s[0] == NAMES[i].stored[0] && s[1] == NAMES[i].stored[1] && s[2] == NAMES[i].stored[2] && s[3] == NAMES[i].stored[3])
                s = NAMES[i].full;
    if ((u32)s >= ENGLISH)
        while (*s >= 0x20)
            letter(p, *s++);
    else if ((u32)s < ROM && has_words(s, most))
        for (int i = 0; i < most && s[i]; i++)
            letter(p, typed(s[i]) ? typed(s[i]) : ' ');
    else
        japanese(p, s, most);
}

static const u8 *member(u32 who)
{
    const u8 *m = (const u8 *)PARTY;
    for (int i = 0; i < MEMBERS; i++, m += RECORD)
        if (m[IS_USED] && m[WHO] == who)
            return m + NAME_AT;
    return (const u8 *)PARTY + NAME_AT;
}

/* Words with little room in a tall row: small letters, half way down it. */
static int is_narrow(const u8 *s)
{
    for (int i = 0; NARROW[i]; i++)
        if (*NARROW[i] == s)
            return 1;
    return 0;
}

static int draw(int at, u32 pal, const u8 *s, int tall)
{
    struct pen p;
    int row = at, ram = (u32)s < ROM;
    p.at = at, p.x = 0, p.tall = tall, p.pal = pal << 12, p.narrow = tall && is_narrow(s);
    for (int y = 0; y < 16; y++)
        p.ink[y] = 0;
    look(&p);
    for (u32 c; (c = *s++);) {
        if (c >= 0x20) {
            if (!ram)
                letter(&p, c);
            else if (typed(c))
                letter(&p, typed(c));
            else
                japanese(&p, s - 1, 1);
            continue;
        }
        switch (c) {
        case 2:                                           /* an empty cell */
            p.x = (p.x + 7 & ~7) + 8;
            while (p.x >= 8)
                put(&p);
            break;
        case 3:
            flush(&p);
            p.at = row += tall ? 0x40 : 0x20;
            break;
        case 5: name(&p, member(((const u8 *)PARTY)[WHO]), 4); break;
        case 6: name(&p, member(*s++), 4); break;
        case 0x0A: name(&p, ((const u8 *const *)PLACE)[*s++], 8); break;
        case 0x0B: name(&p, ((const u8 *const *)ITEM)[*s++], 8); break;
        case 0x0C: name(&p, ((const u8 *const *)WEAPON)[*s++], 8); break;
        case 0x0D: name(&p, ((const u8 *const *)ARMOUR)[*s++], 8); break;
        case TOKEN: name(&p, FULL(s - 1), 32), s += 2; break;
        case 8: case 0x11: case 0x13: case 0x14: s++; break;       /* codes the menus pass over, as the game's printer does */
        case 0x0E: case 0x12: s += 2; break;
        }
    }
    flush(&p);
    return p.at;
}

static void draw_ascii(int at, const u8 *s)
{
    struct pen p;
    p.at = at, p.x = 0, p.tall = 0, p.pal = 0, p.narrow = 0;
    for (int y = 0; y < 16; y++)
        p.ink[y] = 0;
    look(&p);
    while (*s)
        letter(&p, *s++);
    flush(&p);
}

/* Only where the text layers take their tiles from TILES: the field menu, the title's menus. */
static int here(void) { return (LAYER0 >> 2 & 3) == 2; }

#ifdef CARET
/* The caret under a name being typed: five strings, one for each letter it can stand at. Ours stands where that letter is drawn. */
static void caret(int at, u32 n)
{
    struct pen p;
    p.at = at, p.x = 0, p.tall = 0, p.pal = 0, p.narrow = 0;
    for (int y = 0; y < 16; y++)
        p.ink[y] = 0;
    for (int i = 0; i < 5; i++)
        MAPS[at + i] = BLANK;
    look(&p);
    for (u32 i = 0; i < n; i++) {
        u32 c = typed(((const u8 *)TYPED)[i]);
        p.x += c ? WIDTH[c - 0x20] : 8;
    }
    p.at += p.x >> 3, p.x &= 7;
    p.ink[7] = 0x3Fu << p.x;
    p.x += 6;
    while (p.x >= 8)
        put(&p);
    flush(&p);
}
#endif

#ifdef NAME_CALL
#define STR_(x) #x
#define STR(x) STR_(x)
/* A price stands in eight cells right after eight of a name. Its first two are always empty: longer names have them. */
static int is_price(const u8 *s)
{
    if ((u32)s >= ROM || s[0] != 2 || s[1] != 2)
        return 0;
    while (*s == 2)
        s++;
    while (*s >= 0x20 && *s < 0x2A)
        s++;
    return *s == 0x43 && !s[1];
}

/* How many of an item, X and a figure: two cells further right than in the Japanese, for names of eight cells. */
__attribute__((naked)) void count(void)
{
    __asm__("adds r1, #2\n push {r0}\n ldr r0, 1f\n mov ip, r0\n pop {r0}\n bx ip\n .balign 4\n 1: .word " STR(NAME_CALL + 1));
}
#endif

int tall(int at, u32 pal, const u8 *s)
{
#ifdef NAME_CALL
    if (is_price(s) && here())
        return game_tall(at + 2, pal, s + 2);
#endif
    return ours(s, 32) && (here() || scene()) ? draw(at, pal, s, 1) : game_tall(at, pal, s);
}
int small(int at, u32 pal, const u8 *s)
{
#ifdef CARET
    if ((u32)s - CARET < 40 && here()) {
        caret(at, ((u32)s - CARET) >> 3);
        return at;
    }
#endif
    return ours(s, 32) && here() ? draw(at, pal, s, 0) : game_small(at, pal, s);
}

int part(int at, u32 pal, const u8 *s, int most)
{
    if (!here() || !ours(s, most))
        return game_name(at, pal, s, most);
    struct pen p;
    p.at = at, p.x = 0, p.tall = 1, p.pal = pal << 12, p.narrow = 0;
    for (int y = 0; y < 16; y++)
        p.ink[y] = 0;
    look(&p);
    name(&p, s, most);
    flush(&p);
#ifdef NAME_CALL
    if ((u32)s >= ENGLISH)                                /* the ten cells of a name and its count: a list that scrolls clears nothing itself */
        for (int i = p.at; i < at + 10; i++)
            MAPS[i] = MAPS[i + 32] = BLANK;
#endif
    return p.at;
}

/* Four labels of the field menu are pictures, 32x16 sprites. The sprite goes below the screen and the word is written where it stood.
   Returns the sprite's number, as the game does: callers move the sprite by it. */
int sprite(u32 one, u32 zero, u32 palette, u32 rank, u32 tile)
{
    const u8 *word = tile - PICTURE < 16 && !(tile & 3) && one >> 14 == 2 && zero >> 14 == 1 && here() ? PICTURED[(tile - PICTURE) >> 2] : 0;
    if (word) {
        draw((zero & 0xFF) / 8 * 32 + (one & 0x1FF) / 8, 0, word, 1);
        zero = zero & ~0xFF | 0xA0;
    }
    return game_sprite(one, zero, palette, rank, tile);
}

/* The letters to choose a name from, one to a place, and the four words beside them. */
void entry_page(u32 page)
{
    const u8 *codes = (const u8 *)GRID + (page ? 84 : 0);
    const u16 *at = (const u16 *)GRID_PLACES;
    u8 one[2] = {0, 0};
    for (int i = 0; i < 84; i++) {
        one[0] = typed(codes[i]);
        MAPS[at[i]] = BLANK;
        if (one[0] > ' ')
            draw_ascii(at[i], one);
    }
    for (int i = 0; i < 4; i++) {
        static const u16 place[] = {0x218, 0x258, 0x298, 0x2D8};
        const u8 *s = *(const u8 *const *)(i ? GRID_WORDS + i * 4 : page ? GRID_PAGE_1 : GRID_PAGE_0);
        for (int x = 0; x < 6; x++)
            MAPS[place[i] + x] = BLANK;
        small(place[i], 0, s);
    }
}
