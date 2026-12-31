/* English in the battle windows: letters as wide as drawn. Built into free ROM by tools/text/battle.py, which names the game's routines and data.

   The battle writes one ready-made 8x8 font tile per letter into the map of BG0. These stand in front of its printers: a string at ENGLISH
   or above, a typed name, or the token of a name is drawn into spare tiles; everything else goes on to the game's own printer.
   A spare tile is free when the map does not mention it, so whatever clears a window gives its tiles back. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#include "name.h"

#define ENGLISH 0x08500000u
#define ROM 0x08000000u
struct map { u16 *cells; int stride; };
#define BG0 ((const struct map *)MAP_RECORD)
#define TILES 0x0600C000u
#define NEXT ((volatile u8 *)0x03007FEA)                  /* where the search for a free tile goes on, one for each range */
#define BLANK 0x40

extern const u8 WIDTH[], INK[];                           /* the 16-row letters of the message window, from 0x20 on */
extern const u8 SMALL_WIDTH[], SMALL_INK[];               /* 8 rows a letter, from 0x20 on */
extern const struct { u8 stored[4]; const u8 *full; } NAMES[];
extern const u8 *const SHOUTS[];

int game_print(int pal, int x, int y, const u8 *s);
int game_fixed(int pal, int x, int y, const u8 *s, int cells);
int game_upto(int pal, int x, int y, const u8 *s, int cells);
void game_name4(int pal, int x, int y, const u8 *s);
void game_skill(int x, int y, int grey, int icon, const u8 *s, int cost);
void game_shout(u32 id);
void game_popup(int x, int y, int cells, int rows, const u8 *s);
const u8 *game_record(u32 item);
void game_changed(int layer);
int resolve(u32 c);                                       /* dialogue.c */

/* Two ranges: tiles no battle screen writes to, then the kana of the small font, which an English battle does not show. */
static const struct { u16 from, count; } SPARE[2] = {{0x1C0, 28}, {0x172, 30}}, KANA = {0xA5, 0x15E - 0xA5};
#define WORDS_USED 16

struct pen { u32 used[WORDS_USED]; u32 ink[8]; u16 *cell; int x, left, last; u16 pal; };

static void look(struct pen *p)
{
    for (int i = 0; i < WORDS_USED; i++)
        p->used[i] = 0;
    for (int i = 0; i < 0x400; i++) {
        u32 t = BG0->cells[i] & 0x3FF;
        if (t < WORDS_USED * 32)
            p->used[t >> 5] |= 1u << (t & 31);
    }
}

static int free_in(struct pen *p, int from, int count, volatile u8 *next)
{
    int n = *next;
    for (int i = 0; i < count; i++, n++) {
        if (n >= count)
            n = 0;
        int t = from + n;
        if (!(p->used[t >> 5] >> (t & 31) & 1)) {
            p->used[t >> 5] |= 1u << (t & 31);
            *next = n + 1;
            return t;
        }
    }
    return 0;
}

static int take(struct pen *p)
{
    int t = free_in(p, SPARE[0].from, SPARE[0].count, NEXT);
    if (!t)
        t = free_in(p, SPARE[1].from, SPARE[1].count, NEXT + 1);
    if (!t)
        t = free_in(p, KANA.from, KANA.count, NEXT + 2);
    return t ? t : BLANK;
}

/* A box on screen is drawn anew every other frame, while its letters are still shown. A free tile that holds the same picture is taken
   again, so nothing is written then; the one after the last is tried first. */
static int same(struct pen *p, const u32 *rows)
{
    for (int i = -1; i < SPARE[0].count + SPARE[1].count; i++) {
        int t = i < 0 ? p->last + 1 : i < SPARE[0].count ? SPARE[0].from + i : SPARE[1].from + i - SPARE[0].count;
        if (t <= KANA.from || t >= WORDS_USED * 32 || p->used[t >> 5] >> (t & 31) & 1)
            continue;
        const volatile u32 *has = (const volatile u32 *)(TILES + t * 32);
        int y = 0;
        while (y < 8 && has[y] == rows[y])
            y++;
        if (y == 8) {
            p->used[t >> 5] |= 1u << (t & 31);
            return p->last = t;
        }
    }
    return 0;
}

/* One finished cell: the first eight pixels of the rows. */
static void put(struct pen *p)
{
    u32 any = 0;
    if (!p->left)
        return;
    for (int y = 0; y < 8; y++)
        any |= p->ink[y] & 0xFF;
    u32 rows[8];
    for (int y = 0; y < 8; y++) {
        rows[y] = 0;
        for (int x = 0; x < 8; x++)
            rows[y] |= (p->ink[y] >> x & 1) << x * 4;
    }
    int t = any ? same(p, rows) : BLANK;
    if (!t && (t = take(p)) != BLANK) {
        p->last = t;
        volatile u32 *to = (volatile u32 *)(TILES + t * 32);
        for (int y = 0; y < 8; y++)
            to[y] = rows[y];
    }
    *p->cell++ = p->pal | t;
    p->left--;
    for (int y = 0; y < 8; y++)
        p->ink[y] >>= 8;
    p->x -= 8;
}

/* A name typed by the player and numbers are in the game's own code: digits, capitals, small letters in the place of あ to ふ. */
static u32 typed(u32 c)
{
    static const u8 rest[][2] = {{2, ' '}, {0x44, '/'}, {0x45, '!'}, {0x46, '?'}, {0xEF, '.'}, {0xF0, '-'}};
    if (c >= 0x20 && c < 0x44)
        return c < 0x2A ? c - 0x20 + '0' : c - 0x2A + 'A';
    if (c >= 0x48 && c < 0x62)
        return c - 0x48 + 'a';
    for (int i = 0; i < 6; i++)
        if (rest[i][0] == c)
            return rest[i][1];
    return 0;
}

/* The English to draw for a string, or 0: it is the game's to print. A name of letters only stays where it is and is read with typed(). */
static const u8 *english(const u8 *s)
{
    if (s[0] == TOKEN)                                    /* the game's own strings never begin with it */
        return FULL(s);
    if ((u32)s >= ENGLISH)
        return s;
    if ((u32)s >= ROM)
        return 0;
    for (int i = 0; NAMES[i].full; i++)
        if (s[0] == NAMES[i].stored[0] && s[1] == NAMES[i].stored[1] && s[2] == NAMES[i].stored[2] && s[3] == NAMES[i].stored[3])
            return NAMES[i].full;
    for (int i = 0; i < 4 && s[i]; i++)
        if (!typed(s[i]))
            return 0;
    return s[0] ? s : 0;
}

/* Letters of a name stored in the game's code: the field holds four. */
static u32 next(const u8 **s, const u8 *from)
{
    if ((u32)from < ROM) {
        if (*s >= from + 4 || !**s)
            return 0;
        return typed(*(*s)++);
    }
    for (u32 c; (c = *(*s)++);) {
        if (c >= 0x20)
            return c;
        if (c == 2 || c == 3)                             /* an indent, a new row: windows here have one row */
            return ' ';
        if (c >= 5 && c <= 8 || c >= 0x0A && c <= 0x0E)
            (*s)++;
    }
    return 0;
}

static int width(const u8 *from)
{
    int w = 0;
    const u8 *s = from;
    for (u32 c; (c = next(&s, from));)
        w += SMALL_WIDTH[c - 0x20];
    return w;
}

/* Cells used. `cells` is the most there may be; `start` pixels are left free before the first letter. */
static int draw(int pal, int x, int y, const u8 *from, int cells, int start)
{
    struct pen p;
    const u8 *s = from;
    if (cells > BG0->stride - x)
        cells = BG0->stride - x;
    p.cell = BG0->cells + y * BG0->stride + x, p.x = start, p.left = cells, p.last = 0, p.pal = (pal + 8) << 12;
    for (int i = 0; i < 8; i++)
        p.ink[i] = 0;
    look(&p);
    if (*s == 2)                                          /* the indent of a message: the window has its own */
        s++;
    while (p.x >= 8)
        put(&p);
    for (u32 c; p.left && (c = next(&s, from));) {
        for (int i = 0; i < 8; i++)
            for (int k = 0; k < 8; k++)
                p.ink[i] |= (u32)(SMALL_INK[(c - 0x20) * 8 + i] >> (7 - k) & 1) << (p.x + k);
        p.x += SMALL_WIDTH[c - 0x20];
        while (p.x >= 8 && p.left)
            put(&p);
    }
    if (p.x > 0)
        put(&p);
    game_changed(0);
    return cells - p.left;
}

int print(int pal, int x, int y, const u8 *s)
{
    const u8 *en = english(s);
    return en ? draw(pal, x, y, en, 32, 0) : game_print(pal, x, y, s);
}

int upto(int pal, int x, int y, const u8 *s, int cells)
{
    const u8 *en = english(s);
    return en ? draw(pal, x, y, en, cells, 0) : game_upto(pal, x, y, s, cells);
}

int fixed(int pal, int x, int y, const u8 *s, int cells)
{
    const u8 *en = english(s);
    if (!en)
        return game_fixed(pal, x, y, s, cells);
    u16 *cell = BG0->cells + y * BG0->stride + x;
    for (int i = draw(pal, x, y, en, cells, 0); i < cells; i++)
        cell[i] = (pal + 8) << 12 | BLANK;
    return cells;
}

/* A party name beside its HP: four letters, and an empty cell before the number. */
void name4(int pal, int x, int y, const u8 *s)
{
    if (english(s))
        fixed(pal, x, y, s, 5);
    else
        game_name4(pal, x, y, s);
}

void skill(int x, int y, int grey, int icon, const u8 *s, int cost)
{
    static const u8 nothing[1] = {0};
    const u8 *en = english(s);
    game_skill(x, y, grey, icon, en ? nothing : s, cost);
    if (en)
        draw(grey ? 2 : 0, x + (icon >= 0), y, en, 8, 0);
}

/* The help line of the item window. */
void help(int slot)
{
    u32 item = ((const u16 *)ITEMS)[slot];
    if (!(item >> 8 & 15))
        return;
    const u8 *record = game_record(item);
    const u8 *const *script = (const u8 *const *)SCRIPT;
    const u8 *s = !record ? script[0x605] : item & 0xF000 ? *(const u8 *const *)HELP_OTHER : script[0x600 | record[11]];
    upto(0, 1, 2, s, 28);
}

/* The name in the box at the top right, in the middle of its eight cells. */
void box(const u8 *s)
{
    const u8 *en = english(s);
    if (en) {
        int start = (64 - width(en)) / 2;
        draw(0, 0x14, 2, en, 8, start > 0 ? start : 0);
        return;
    }
    int n = 0;
    while (n < 8 && s[n])
        n++;
    game_upto(0, 0x14 + (8 - n) / 2, 2, s, 8);
}

void shout(u32 id)
{
    id &= 0xFFFF;
    const u8 *en = SHOUTS[((const u8 *)SPELLS)[id * 17 + 0x1C]];
    if (!en) {
        game_shout(id);
        return;
    }
    int cells = (width(en) + 7) >> 3;
    game_popup(1, 1, cells < 8 ? 8 : cells, 1, en);
}

/* A letter of a message in a battle's window. The game writes one font tile a letter as it types; this keeps a pen in pixels beside the
   count of cells, as dialogue.c does, and goes on in the tile the last letter ended in. */
#define EXPECTED (*(volatile u16 *)0x03007FE4)
#define PEN (*(volatile u16 *)0x03007FE6)
void window_letter(u32 code)
{
    volatile u8 *count = (volatile u8 *)CELL;
    int c = resolve(code), columns = *(const int *)COLUMNS, row = 0, column = *count;
    if (!c)
        return;
    while (column >= columns)
        column -= columns, row++;
    u16 *line = BG0->cells + 0x201 + row * 64, attribute = *(const u8 *)HIGHLIGHT << 13;
    game_changed(0);
    *(volatile u32 *)DIRTY |= 0x40000;
    int opening = c == 0xEB && !column;                    /* hangs in the margin, as in the message window */
    if (c == 0xEB || c == 0xEC)
        c = '"';
    if (c == 0x80)                                        /* the small letters have no accent */
        c = 'e';
    if (c == 0x82)
        c = 'u';
    if (c < 0 || c >= 0x7F) {
        line[column] = attribute | (code + 0x5E);
        ++*count;
        EXPECTED = 0xFFFF;
        return;
    }
    int pen = *count == EXPECTED && column ? PEN : column * 8, wide = SMALL_WIDTH[c - 0x20];
    if (opening)
        pen = 8 - wide;
    else if (!*count)                                     /* a page begun by next_row: its first row is indented like the others */
        pen = 8;
    struct pen p;
    look(&p);
    for (int at = pen >> 3; at <= (pen + wide - 1) >> 3 && at < columns; at++) {
        int t = line[at] & 0x3FF, fresh = at * 8 >= pen;
        volatile u32 *to;
        u32 rows[8], any = 0;
        for (int y = 0; y < 8; y++) {
            u32 bits = SMALL_INK[(c - 0x20) * 8 + y], four = 0;
            for (int k = 0; k < 8; k++)
                if (bits >> (7 - k) & 1 && (pen + k) >> 3 == at)
                    four |= 1u << ((pen + k) & 7) * 4;
            any |= rows[y] = four;
        }
        if (fresh)
            line[at] = attribute | BLANK;
        if (!any)
            continue;
        if (fresh || t == BLANK) {
            t = take(&p);
            to = (volatile u32 *)(TILES + t * 32);
            line[at] = attribute | t;
            if (t != BLANK)
                for (int y = 0; y < 8; y++)
                    to[y] = 0;
        }
        if (t == BLANK)
            continue;
        to = (volatile u32 *)(TILES + t * 32);
        for (int y = 0; y < 8; y++)
            to[y] |= rows[y];
    }
    pen += wide;
    column = (pen + 7) >> 3;
    if (column >= columns)
        column = columns - 1;
    PEN = pen;
    *count = EXPECTED = row * columns + column;
}

/* The battle's message window has two rows. A break that would start a third waits for a button and starts a page instead, as code 09 does.
   Which messages a battle shows is up to its events, so no list of them could be checked when building. */
__attribute__((used)) static int page_is_full(void) { return *(const int *)(COLUMNS + 4) && *(const volatile u8 *)CELL >= *(const int *)COLUMNS; }

#define DIGITS(x) DIGITS_(x)
#define DIGITS_(x) #x
__attribute__((naked)) void next_row(void)
{
    __asm__("bl page_is_full\n cmp r0, #0\n ldr r0, =" DIGITS(ROW_CODE) "\n beq 1f\n ldr r0, =" DIGITS(PAGE_CODE) "\n1: mov pc, r0\n .pool");
}
