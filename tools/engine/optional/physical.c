/* The damage of a blow. Replaces the game's routine at 0x83B48 step by step, but reckons in 32 bits: there a result over 65,535 lost its top
   and became a small number, which the limit of 999 mostly hid. DAMAGE_LIMIT is 999 or 9,999, by the patches chosen (tools/optional.py). */
#include "battler.h"

u32 game_random(void);
u32 game_divide(u32 number, u32 by);
u8 *game_gear(u32 item);
void game_weakness(void *target, u32 element);
void game_resistance(void *attacker, void *target);

#define SPREAD ((const u16 *)0x081502F8)
#define PLACES ((const u8 *)0x08150370)
#define MERGED_ATTACK ((const u16 *)0x08150376)
#define MERGED_DEFENCE ((const u16 *)0x0815037E)
#define PLACE U8(0x03004850, 0x31)
#define SAFE 40000                        /* over any limit even after every reduction, and half as much again still fits 16 bits */

static u32 part(u32 damage, u32 of_256)   /* never less than 1 */
{
    damage = damage * of_256 >> 8;
    return damage ? damage : 1;
}

static u32 through(u32 damage)            /* what the game's own routines are given */
{
    return damage > SAFE ? SAFE : damage;
}

void physical(void *attacker, void *target)
{
    static const u8 steps[] = {7, 0x13, 0x2B, 0x37};
    u32 roll = game_random() & 0x3F, spread = 0, damage, place;
    void *defender;

    while (spread < 4 && roll > steps[spread])
        spread++;
    damage = game_divide(U16(attacker, ATTACK) * 100, U16(target, DEFENCE));
    place = PLACE;
    if (place != 5)
        damage = game_divide(damage, PLACES[place < 5 ? place : 0]);
    damage *= SPREAD[spread];
    if (U8(attacker, STATE) & 1)
        damage = (damage >> 8) * 336;
    if (damage & 0xFF)
        damage += 0x100;
    damage >>= 8;
    if (!damage)
        damage = 1;
    if (U8(target, ACTION) + (U8(target, ACTION + 1) << 8) == 4)
        damage = part(damage, U8(target, FLAGS) & 1 ? 0xB4 : 0xC8);
    if (U8(attacker, FOCUS) & 0x10) {
        u8 left = FOCUS_LEFT - 1;
        if (!left || left & 0x80)
            U8(attacker, FOCUS) &= 0xEF;
        U8(attacker, HIT) = U8(target, HIT) |= 0x40;
        damage *= 2;
    }

    defender = *(void **)((char *)attacker + TARGET);
    if (U8(attacker, SIDE) & 0xF) {                         /* an enemy strikes */
        u8 special = U8(defender, SPECIAL);
        if (U8(defender, FLAGS) & 0x20)
            damage = part(damage, MERGED_DEFENCE[U8(defender, FORM) >> 4]);
        if ((u8)(special - 0x71) <= 1 || special == 0x7F)
            damage *= 2;
        DAMAGE = through(damage);
        game_resistance(attacker, defender);
        damage = DAMAGE;
        if (U8(defender, FLAGS) & 1)
            damage = part(damage, FOCUS_LEFT ? 0xF6 : 0xD8);
    } else {
        u8 weapon = U8(attacker, WEAPON);
        if (U8(attacker, FLAGS) & 0x20)
            damage = part(damage, MERGED_ATTACK[U8(attacker, FORM) >> 4]);
        if (weapon == 0x1C || weapon == 0x2B) {
            u16 ap = U16(attacker, AP) + 3;
            U16(attacker, AP) = ap < U16(attacker, AP_MOST) ? ap : U16(attacker, AP_MOST);
        }
        DAMAGE = through(damage);
        game_weakness(defender, game_gear(U16(attacker, WEAPON))[0xD]);
        damage = DAMAGE;
        if (U8(defender, FLAGS) & 1)
            damage = part(damage, 0xCD);
    }
    if (damage > DAMAGE_LIMIT)
        damage = DAMAGE_LIMIT;
    DAMAGE = DAMAGE_COPY = damage;
    DAMAGE_KIND = 0;
}
