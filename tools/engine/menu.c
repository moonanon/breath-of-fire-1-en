/* Battle command menu (both games; -DBOF says which). Built into free ROM by tools/text/battle_menu.py.

   One list. L opens Rush and Formation over the portrait, R opens Defend and Flee beside the list. The portrait stands left of the list, under a
   slim bar with the name and the level. All of it is drawn here, in letters as wide as they are, into BG0 tiles no other battle window uses.

   Of the BG0 map the screen shows rows 0-8 whole, then only the first four lines of rows 9, 11, 13 and 15; the sheen on BG1 is not squeezed.
   A frame of 32 lines from row 6 therefore ends in the first halves of rows 9 and 10. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

struct map { u16 *cells; int stride; };

#define TILES 0x0600C000u
#if BOF == 1
#define MAPS ((const struct map *)0x0814EFBC)             /* the game's own record of its map buffers: BG0, BG1 */
#define maps_changed(layer) ((void (*)(int))0x080738ED)(layer)
#define add_sprite(attr1, attr0, pal, prio, tile) ((int (*)(int, int, int, int, int))0x0805B4AD)(attr1, attr0, pal, prio, tile)
#define CURSOR (*(volatile int *)0x03000F64)              /* 0-3 the list, then Rush, Flee, Formation, Defend */
#define FIRST 0
#define CHOICE(s) ((s)[4])                                /* the same number where the action is taken from */
#define SECOND_OFF (*(const u8 *)(0x03004F70 + 0x5E))     /* nobody to swap with, or not the first to act */
#define sound(n) ((void (*)(int))0x0803790D)(n)
#define redraw ((void (*)(void))0x08071EE5)
#define menu_opens ((void (*)(void))0x08073A9D)
#else
#define MAPS ((const struct map *)0x08179268)
#define maps_changed(layer) (*(volatile u8 *)0x03001079 |= 1 << (layer))
#define add_sprite(attr1, attr0, pal, prio, tile) ((int (*)(int, int, int, int, int))0x0807BA69)(attr1, attr0, pal, 1, (tile) & 0x3FF)
#define CURSOR (*(volatile u8 *)0x0300107C)               /* the drawing's copy; the choice itself is CHOICE */
#define FIRST 1
#define CHOICE (*(volatile int *)0x0300113C)
#define PAD ((const volatile u8 *)0x03004664)             /* keys just pressed, in the SNES's order */
#define SPECIAL (*(const u8 *const *)0x03005B04)          /* the character's own command: four letters in the table below */
#define SPECIALS ((const u8 *)0x08173ED9)
#define SPECIAL_COUNT 17
#define WITHDRAW (*(const int *)0x03005AEC)               /* the hidden code: Exit in place of Flee */
#define SECOND_OFF 0
#define menu_closes ((void (*)(void))0x0809AC45)          /* and is drawn again, sheen and all */
#endif
#define RUSH (FIRST + 4)
#define DEFEND (FIRST + 7)

extern const u8 LETTER_WIDTH[], LETTER_INK[];             /* 8 rows a letter, from 0x20 on */
extern const u8 GAME_LETTERS[];                           /* the game's own small font, for a name in Japanese */
extern const struct { u8 stored[4]; const u8 *full; } NAMES[];
extern const char *const WORDS[];                         /* the order of game.MENU['words'] */
enum { W_FIGHT, W_SECOND, W_SKILLS, W_ITEM, W_FORMATION, W_RUSH, W_DEFEND, W_FLEE, W_EXIT, W_SPECIAL };

/* tiles: what is drawn in them */
#define BAR 0x15E                                         /* the bar's two rows of eight cells */
#define HALVES 0x16E                                      /* lower halves of the bottom frame: edge, right corner */
#define LIST 0x190                                        /* four words of four cells */
#define HEADER 0x1B8                                      /* the arrows with L and R */
#define SIDE 0x1A0                                        /* the inside of the open side menu, up to six cells by four */
/* the game's frame tiles, palette 8, with their flips */
#define PAL 0x8000
#define H 0x400
#define V 0x800
#define BLANK 0x40
#define CORNER 0x4C                                       /* top right */
#define EDGE 0x4D                                         /* top */
#define SIDE_L 0x4E

#define LIST_X 14
#define FACE_X 10
#define TOP 6

static void cell(int x, int y, int entry) { MAPS[0].cells[y * MAPS[0].stride + x] = entry; }

/* One tile drawn from another, turned over or not. `rows` lines from line `from` on; the rest is empty. */
static void copy_tile(int to, int entry, int from)
{
    volatile u32 *t = (volatile u32 *)(TILES + to * 32);
    const volatile u32 *s = (const volatile u32 *)(TILES + (entry & 0x3FF) * 32);
    for (int y = 0; y < 8; y++) {
        int line = y + from;
        t[y] = line > 7 ? 0 : s[entry & V ? 7 - line : line];
    }
}

static int letter_width(int c) { return LETTER_WIDTH[c - 0x20]; }

static void dot(int tile, int across, int x, int y)
{
    volatile u32 *line = (volatile u32 *)(TILES + (tile + (y >> 3) * across + (x >> 3)) * 32) + (y & 7);
    *line = *line & ~(15u << (x & 7) * 4) | 1u << (x & 7) * 4;
}

/* Adds a letter to a block of tiles `across` cells wide; the ink is colour 1, as in the game's letters. */
static int draw(int tile, int across, int x, int y, int c)
{
    for (int row = 0; row < 8; row++)
        for (int k = 0; k < 8; k++)
            if (LETTER_INK[(c - 0x20) * 8 + row] & 0x80 >> k)
                dot(tile, across, x + k, y + row);
    return x + letter_width(c);
}

static void word(int tile, int across, int y, const char *s)
{
    int width = -1;
    for (const char *p = s; *p; p++)
        width += letter_width(*p);
    for (int x = (across * 8 - width) >> 1; *s; s++)
        x = draw(tile, across, x, y, *s);
}

/* The sheen behind a window: six tiles in turn, one step back a row, as the game lays them. */
static void sheen(int x, int y, int w, int h)
{
    for (int j = y; j < y + h; j++) {
        int n = x + 36 - j;
        while (n >= 6) {
            n -= 6;
            __asm__("" : "+r"(n));                        /* or the compiler makes it a division, which needs a library */
        }
        for (int i = x; i < x + w; i++) {
            MAPS[1].cells[j * MAPS[1].stride + i] = PAL | 0x41 + n;
            n = n == 5 ? 0 : n + 1;
        }
    }
}

/* A frame of 32 lines from row TOP on, `w` cells wide; its inside is left alone. */
static void small_frame(int x, int w)
{
    int right = x + w - 1, y = TOP;
    copy_tile(HALVES, V | EDGE, 4);
    copy_tile(HALVES + 1, V | CORNER, 4);
    for (int i = x; i <= right; i++) {
        cell(i, y, PAL | EDGE);
        cell(i, y + 3, PAL | V | EDGE);
        cell(i, y + 4, PAL | HALVES);
    }
    cell(x, y, PAL | H | CORNER), cell(right, y, PAL | CORNER);
    for (int j = y + 1; j < y + 3; j++)
        cell(x, j, PAL | SIDE_L), cell(right, j, PAL | H | SIDE_L);
    cell(x, y + 3, PAL | H | V | CORNER), cell(right, y + 3, PAL | V | CORNER);
    cell(x, y + 4, PAL | H | HALVES + 1), cell(right, y + 4, PAL | HALVES + 1);
}

/* A name typed by the player is in the game's own code: digits, capitals, small letters in the place of あ to ふ. */
static int typed(u32 c)
{
#ifndef TYPED_ENGLISH                                     /* until the name entry has letters, a name is in kana */
    return 0;
#endif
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

/* The bar with a name of up to four stored letters: its whole English form when it is one of the party's. */
void menu_name(const u8 *s)
{
    int x = 1, english = 1;
    for (int i = 0; i < 8; i++)
        copy_tile(BAR + i, EDGE, 0), copy_tile(BAR + 8 + i, BLANK, 0);
    for (int i = 0; NAMES[i].full; i++) {
        const u8 *n = NAMES[i].stored;
        if (s[0] == n[0] && s[1] == n[1] && s[2] == n[2] && s[3] == n[3]) {
            for (const u8 *p = NAMES[i].full; *p; p++)
                x = draw(BAR, 8, x, 6, *p);
            return;
        }
    }
    for (int i = 0; i < 4 && s[i]; i++)
        english &= typed(s[i]) != 0;
    for (int i = 0; i < 4 && s[i]; i++) {
        if (english) {
            x = draw(BAR, 8, x, 6, typed(s[i]));
            continue;
        }
        const u8 *g = GAME_LETTERS + (s[i] - 0x20) * 32;
        for (int k = 0; s[i] >= 0x20 && k < 64; k++)
            if (g[k >> 1] >> (k & 1) * 4 & 15)
                dot(BAR, 8, x + (k & 7), 6 + (k >> 3));
        x += 8;
    }
}

/* "Lv.12" at the right end of the bar. */
void menu_level(int level)
{
    char text[8];
    int n = 0, tens = 0, x = 63;
    text[n++] = 'L', text[n++] = 'v', text[n++] = '.';
    if (level >= 100)
        text[n++] = '1', level -= 100;                    /* no level is past 199 */
    while (level >= 10) {
        level -= 10, tens++;
        __asm__("" : "+r"(level));
    }
    if (tens || n > 3)
        text[n++] = '0' + tens;
    text[n++] = '0' + level;
    for (int i = 0; i < n; i++)
        x -= letter_width(text[i]);
    for (int i = 0; i < n; i++)
        x = draw(BAR, 8, x, 6, text[i]);
}

/* The bar and the portrait. The bar has no lower edge of its own: the frames under it close it. */
void menu_head(void)
{
    int x = FACE_X, y = TOP - 2;
    cell(x, y, PAL | H | CORNER), cell(x + 9, y, PAL | CORNER);
    cell(x, y + 1, PAL | SIDE_L), cell(x + 9, y + 1, PAL | H | SIDE_L);
    for (int i = 0; i < 16; i++)
        cell(x + 1 + (i & 7), y + (i >> 3), PAL | BAR + i);
    sheen(x, y, 10, 2);
    maps_changed(1);
    if (CURSOR < RUSH || (CURSOR - RUSH & 1)) {           /* the left menu covers it */
        small_frame(x, 4);
        add_sprite(0x8000 | x * 8, TOP * 8, 8, 0, 0x410);
    }
    maps_changed(0);
}

/* The open side menu: two words, 6 and 18 lines from its top. */
static void side(int x, int w, const char *first, const char *second)
{
    small_frame(x, w + 2);
    for (int j = 0; j < 4; j++)
        for (int i = 0; i < w; i++) {
            copy_tile(SIDE + j * w + i, j == 0 ? EDGE : j == 3 ? V | EDGE : BLANK, 0);
            cell(x + 1 + i, TOP + j, PAL | SIDE + j * w + i);
        }
    word(SIDE, w, 6, first);
    word(SIDE, w, 18, second);
    sheen(x, TOP, w + 2, 4);
}

static u32 mirrored(u32 row)
{
    u32 out = 0;
    for (int i = 0; i < 8; i++, row >>= 4)
        out = out << 4 | row & 15;
    return out;
}

/* The game's top edge with an arrow and L, R and an arrow: each pair two pixels nearer to its corner than the cells allow. */
static void header(void)
{
    const volatile u32 *game = (const volatile u32 *)(TILES + 0x47 * 32), *edge = (const volatile u32 *)(TILES + EDGE * 32);
    volatile u32 *to = (volatile u32 *)(TILES + HEADER * 32);
    for (int y = 0; y < 8; y++, game++, edge++, to++) {
        u32 arrow = game[0], l = game[8], r = game[16], none = *edge;
        to[0] = arrow >> 8 | l << 24;
        to[8] = l >> 8 | none << 24;
        to[16] = r << 8 | none >> 24;
        to[24] = mirrored(arrow) << 8 | r >> 24;
    }
}

void menu_list(void)
{
    const char *words[4] = {WORDS[W_FIGHT], WORDS[W_SECOND], WORDS[W_SKILLS], WORDS[W_ITEM]};
    const char *flee = WORDS[W_FLEE];
    int x = LIST_X, grey = SECOND_OFF;
#if BOF == 2
    unsigned own = (unsigned)(SPECIAL - SPECIALS) >> 2;
    words[1] = SPECIAL && own < SPECIAL_COUNT ? WORDS[W_SPECIAL + own] : 0;
    if (WITHDRAW)
        flee = WORDS[W_EXIT];
#endif
    header();
    cell(x, TOP, PAL | H | CORNER), cell(x + 5, TOP, PAL | CORNER);
    for (int i = 0; i < 6; i++) {
        if (i < 4)
            cell(x + 1 + i, TOP, PAL | HEADER + i);
        cell(x + i, TOP + 10, PAL | V | EDGE);
    }
    cell(x, TOP + 10, PAL | H | V | CORNER), cell(x + 5, TOP + 10, PAL | V | CORNER);
    for (int j = 1; j < 10; j++)
        cell(x, TOP + j, PAL | SIDE_L), cell(x + 5, TOP + j, PAL | H | SIDE_L);
    for (int i = 0; i < 16; i++)
        copy_tile(LIST + i, BLANK, 0);
    for (int n = 0; n < 4; n++) {
        if (words[n])
            word(LIST + n * 4, 4, 0, words[n]);
        for (int i = 0; i < 4; i++)
            cell(x + 1 + i, TOP + 2 + n * 2, (n == 1 && grey ? 0xA000 : PAL) | LIST + n * 4 + i);
    }
    sheen(x, TOP, 6, 9);
    if (CURSOR >= RUSH) {
        if (CURSOR - RUSH & 1)
            side(LIST_X + 6, 4, WORDS[W_DEFEND], flee);
        else
            side(LIST_X - 8, 6, WORDS[W_RUSH], WORDS[W_FORMATION]);
    }
    maps_changed(0);
    maps_changed(1);
}

#if BOF == 1
/* The keys pressed, before the game reads them. It knows how to open Rush (LEFT) and Defend (R), to close them from the higher number and to act on every number;
   this adds the way between the two words of each menu, two numbers apart. */
enum { A = 1, B = 2, RIGHT = 0x10, LEFT = 0x20, UP = 0x40, DOWN = 0x80, R = 0x100, L = 0x200 };
__attribute__((used)) static u32 keys(u32 key, u8 *s)
{
    int c = CURSOR;
    if (c < RUSH)
        return key == L ? LEFT : key == RIGHT ? R : key;
    int right = c - RUSH & 1;
    if (key == UP || key == DOWN) {
        CURSOR = CHOICE(s) = c ^ 2;
        sound(1);
        redraw();
        return 0;
    }
    if (key == B || key == L || key == R || key == (right ? LEFT : RIGHT)) {
        CURSOR = c | 2;
        return B;
    }
    return key == A ? A : 0;
}

/* Called where the game loads the cursor: r5 the keys, r6 the battle's record. It wants r7 = the cursor's address, r0 = the cursor. */
__attribute__((naked)) void menu_keys(void)
{
    __asm__("push {lr}\n adds r0, r5, #0\n adds r1, r6, #0\n bl keys\n adds r5, r0, #0\n ldr r7, =0x03000F64\n ldr r0, [r7]\n pop {pc}\n .pool");
}

/* The menu opens on the command last taken. Rush and Flee are not opened on: nobody should flee by pressing A again. */
void menu_open(void)
{
    if (CURSOR == RUSH || CURSOR == RUSH + 1)
        CURSOR = CHOICE((u8 *)0x03004F70) = 0;
    menu_opens();
}
#else
/* The keys while a side menu is open, in place of the game's four cases (numbers 5 to 8). It goes on where they do; A is read after that. */
enum { B = 8, R = 0x10, L = 0x20, RIGHT = 0x100, LEFT = 0x200, DOWN = 0x400, UP = 0x800 };
__attribute__((used)) static void side_keys(void)
{
    int c = CHOICE, key = PAD[0] | PAD[1] << 8;
    if (key & (B | L | R | (c - RUSH & 1 ? LEFT : RIGHT))) {
        menu_closes();
        CHOICE = FIRST;
    } else if (key & (UP | DOWN))
        CHOICE = c < RUSH + 2 ? c + 2 : c - 2;
}

__attribute__((naked)) void menu_side(void)
{
    __asm__("bl side_keys\n ldr r0, =0x080B46F6\n mov pc, r0\n .pool");
}
#endif
