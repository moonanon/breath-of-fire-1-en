/* Order of work in one frame: uploads first, sound second. Built into free ROM by tools/sound/frame_order.py, which names the game's routines.

   The game runs its sound inside the vertical blank interrupt, and the main loop uploads colours, sprites and maps once that returns. The
   SNES songs take longer to mix than the blank lasts, so those uploads would land in the visible picture. When the main loop is already
   waiting, the interrupt does its uploads for it before the sound. A frame that overran keeps the game's own order. */
#define WAITING (*(volatile unsigned char *)0x03007FE0)   /* above the stacks, below the BIOS and driver words; the game never uses it */
#define UPLOADED (*(volatile unsigned char *)0x03007FE1)

void game_sound(void);
void game_wait(void);
void game_upload(void);

void frame_sound(void)
{
    if (WAITING) {
        WAITING = 0;
        game_upload();
        UPLOADED = 1;
    }
    game_sound();
}

void frame_wait(void)
{
    UPLOADED = 0;
    WAITING = 1;
    game_wait();
    WAITING = 0;
}

void frame_upload(void)
{
    if (!UPLOADED)
        game_upload();
    UPLOADED = 0;
}
