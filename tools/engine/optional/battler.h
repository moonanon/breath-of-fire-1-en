/* A fighter in battle, party or enemy: 0x124 bytes each, the party from 0x03002AD0, the enemies from 0x03003440. Offsets read from the game's
   own routines. Routines and numbers written game_... or in capitals come from tools/optional.py. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define S(x) S_(x)                        /* a number from the build, inside assembly */
#define S_(x) #x

#define U8(p, at) (*(u8 *)((char *)(p) + (at)))
#define U16(p, at) (*(u16 *)((char *)(p) + (at)))

enum {
    TARGET = 0x78, SIDE = 0x7D, FOCUS = 0xDD, ACTION = 0xE0, FORM = 0xE2, HIT = 0xE3, FLAGS = 0xF0, STATE = 0xF1, LEVEL = 0xF2,
    HP_MOST = 0xF4, HP = 0xF6, AP_MOST = 0xF8, AP = 0xFA, KIND = 0xFC, MAGIC_DEFENCE = 0x104,
    ATTACK = 0x106, DEFENCE = 0x108, INTELLECT = 0x10A, WEAPON = 0x112, SPECIAL = 0x118
};

#define PARTY 0x03002AD0
#define ENEMIES 0x03003440
#define ENEMIES_END (ENEMIES + 0xB68)
#define IS_ENEMY(p) ((u32)(p) >= ENEMIES && (u32)(p) < ENEMIES_END)

#define RESULT 0x03004F70                /* the working record of a battle: +40 the damage, +48 its kind, +4A focus, +74 the damage again */
#define DAMAGE U16(RESULT, 0x40)
#define DAMAGE_COPY U16(RESULT, 0x74)
#define DAMAGE_KIND U8(RESULT, 0x48)
#define FOCUS_LEFT U8(RESULT, 0x4A)
