/* English letters in the message window: each as wide as it is drawn. Same file for both games (-DBOF=1 or 2); built into free ROM by
   tools/text/dialogue.py, which names the game's routines and data.

   The game puts one 8x16 letter in each cell of the window and counts cells. This keeps a pen in pixels beside that count and moves the
   count to the first cell the pen has not touched, so new rows, pages, pauses and the arrow go on working. English strings lie at
   ENGLISH and above; everything from below goes to the game's own routine, so untranslated lines still print. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef short s16;
#include "name.h"

#define ENGLISH 0x08500000u
#define IN_RAM(p) ((u32)(p) < 0x08000000u)
#define TILES (*(u8 *const *const *)(WINDOW + 4))         /* where each column of cells begins in video memory */
#define COLUMNS (*(const int *)(WINDOW + 0x18))
#define EXPECTED (*(volatile u16 *)0x03007FE4)            /* the cell count this routine left behind */
#define PEN (*(volatile u16 *)0x03007FE6)                 /* pixels from the left edge */

#if BOF == 1
#define WINDOW 0x03000AE0
#define CELL (*(volatile u8 *)0x03000B08)
#define MESSAGE 0x03004570
#define HIGHLIGHT (*(const u8 *)(MESSAGE + 0x1C))
#define FLAGS (*(u8 *)(MESSAGE + 0x1D))
#define INSERTED (*(const u8 **)(MESSAGE + 0x0C))
#define ROOM (*(u8 *)(MESSAGE + 0x21))
static const u8 *source(void) { return FLAGS & 2 ? INSERTED : FLAGS & 1 ? *(const u8 **)(MESSAGE + 4) : *(const u8 **)MESSAGE; }
/* The battle puts its closing message together here, out of the script: with COMPOSED_ENGLISH that is plain English, not the game's code. */
static int composed(const u8 *from) { return !(FLAGS & 3) && (u32)from - 0x0202CFC0 < 0xA00; }
static void insert(const u8 *text)
{
    if (!(FLAGS & 2)) {                                   /* the token stands in the message itself: step over the rest of it */
        const u8 **at = FLAGS & 1 ? (const u8 **)(MESSAGE + 4) : (const u8 **)MESSAGE;
        *at += 2;
        FLAGS |= 2;
    }
    INSERTED = text;
    ROOM = 64;
}
#else
#define WINDOW 0x03000C00
#define CELL (*(volatile s16 *)0x03000C24)
#define MESSAGE 0x03004680
#define HIGHLIGHT (*(const u8 *)(MESSAGE + 0x16))
#define INSERTED (*(const u8 **)MESSAGE)
#define ROOM (*(u8 *)(MESSAGE + 0x1A))
#define SHOWN ((u8 *)0x02031C70)                          /* cells with a letter in them */
static const u8 *source(void) { return *(const u8 **)MESSAGE; }
static int composed(const u8 *from) { return 0; }
#define FLAGS (*(u8 *)(MESSAGE + 0x17))
#define AFTER (*(const u8 **)(MESSAGE + 4))               /* where to go on when an inserted name ends */

/* The game's reader comes here for the code TOKEN, which no text of its own uses, with the source still at that byte. */
void token(void)
{
    const u8 *at = INSERTED;
    if (!(FLAGS & 1)) {                                   /* the token stands in the message itself, not in a name put into it */
        AFTER = at + 3;
        FLAGS |= 1;
    }
    INSERTED = FULL(at);
    ROOM = 64;
}

/* The reader jumps to its code routines, r4 and r5 saved, and they end by handing back 0. */
__attribute__((naked)) void token_code(void)
{
    __asm__("bl token\n movs r0, #0\n pop {r4, r5}\n pop {r1}\n bx r1");
}
#endif

extern const u8 WIDTH[];                                  /* from 0x20 on */
extern const u8 INK[];                                    /* 16 bytes a letter, leftmost pixel in the top bit */
extern const struct { u8 stored[4]; const u8 *full; } NAMES[];
#if BOF == 2
extern const u8 SMALL_WIDTH[], SMALL_INK[];               /* the same, 8 rows a letter */
void game_card(u32 code);
#endif

void game_letter(u32 code);
void game_name(void);
void game_leader(void);

/* A name the player typed and numbers are stored in the game's own code: digits, then capitals; small letters take the place of あ to ふ. */
static u32 ascii(u32 c)
{
    if (c < 0x2A)
        return c - 0x20 + '0';
    if (c < 0x44)
        return c - 0x2A + 'A';
    if (c == 0x45)
        return '!';
    if (c == 0x46)
        return '?';
#ifdef TYPED_ENGLISH
    if (c >= 0x48 && c < 0x62)
        return c - 0x48 + 'a';
#endif
    return 0;
}

#if BOF == 1
/* A party name of more than four letters, cut to four: the whole of it. */
static int cut_name(const u8 *p)
{
    if (source() != INSERTED)
        return 0;
    for (int i = 0; NAMES[i].full; i++)
        if (NAMES[i].stored[3] && p[0] == NAMES[i].stored[0] && p[1] == NAMES[i].stored[1] && p[2] == NAMES[i].stored[2] && p[3] == NAMES[i].stored[3]) {
            INSERTED = NAMES[i].full;
            ROOM = 32;
            return 1;
        }
    return 0;
}
#endif

/* What a byte of a message stands for: the letter to draw; 0, nothing to draw; -1, Japanese, for the game's own routine. battle.c asks too. */
int resolve(u32 c)
{
    const u8 *from = source();
#if BOF == 1
    if (c == TOKEN) {                                     /* the source has moved past the byte in hand */
        insert(FULL(from - 1));
        return 0;
    }
    if (IN_RAM(from) && cut_name(from - 1))
        return 0;
#endif
    if (composed(from)) {
#ifndef COMPOSED_ENGLISH
        return -1;
#endif
    } else if (IN_RAM(from))
        c = ascii(c);
    else if ((u32)from < ENGLISH)
        c = 0;
    return c ? (int)c : -1;
}

/* One letter at the pen: 16 rows of pixels in the message window, 8 on a character card. */
static void draw(int c, const u8 *ink, int high, int wide)
{
    int cell = CELL, columns = COLUMNS, row = 0, column = cell;
    while (column >= columns)
        column -= columns, row++;
    int pen = cell == EXPECTED && column ? PEN : column * 8;
    if (c == 0xEB)                                        /* an opening quotation mark hangs in the margin, beside the first letter */
        pen += 4;
    int colour = HIGHLIGHT ? 4 : 1;
    for (int y = 0; y < high; y++) {
        u32 bits = ink[y];
        for (int x = pen; bits & 0xFF; bits <<= 1, x++) {
            if (!(bits & 0x80) || x >= columns * 8)
                continue;
            u32 at = (u32)TILES[x >> 3] + row * 0x800 + (y & 8 ? 0x400 : 0) + (y & 7) * 4 + (x >> 1 & 2);
            int shift = (x & 3) * 4;
            *(volatile u16 *)at = (*(volatile u16 *)at & ~(15 << shift)) | colour << shift;   /* video memory takes no single bytes */
        }
    }
#if BOF == 2
    for (int i = pen >> 3; high == 16 && i <= (pen + wide - 1) >> 3 && i < columns; i++)
        SHOWN[row * columns + i] = 1;
#endif
    pen += wide;
    if (c == 0xEB)
        pen = 8;
    column = (pen + 7) >> 3;
    if (column >= columns)
        column = columns - 1;
    PEN = pen;
    CELL = EXPECTED = row * columns + column;
}

void letter(u32 code)                                     /* the game passes the code less 0x20 */
{
    int c = resolve((code + 0x20) & 0xFF);
    if (c > 0)
        draw(c, INK + (c - 0x20) * 16, 16, WIDTH[c - 0x20]);
    else if (c < 0) {
        game_letter(code);
        EXPECTED = 0xFFFF;
    }
}

#if BOF == 2
/* The character cards of the title's idle loop: a grid of small letters in sprite memory, 16 cells a row. */
void card(u32 code)
{
    int c = resolve((code + 0x20) & 0xFF);
    if (c > 0)
        draw(c, SMALL_INK + (c - 0x20) * 8, 8, SMALL_WIDTH[c - 0x20]);
    else if (c < 0) {
        game_card(code);
        EXPECTED = 0xFFFF;
    }
}
#endif

/* Party names are kept in four letters. While one is still the original, print it in full. */
static void in_full(void)
{
    const u8 *p = INSERTED;
    for (int i = 0; NAMES[i].full; i++)
        if (p[0] == NAMES[i].stored[0] && p[1] == NAMES[i].stored[1] && p[2] == NAMES[i].stored[2] && p[3] == NAMES[i].stored[3]) {
            INSERTED = NAMES[i].full;
            ROOM = 32;
            return;
        }
}

#if BOF == 1
void name(void) { game_name(); in_full(); }
void leader(void) { game_leader(); in_full(); }
#else
int name(void) { game_name(); in_full(); return 0; }
#endif
