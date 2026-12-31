/* The English name of an item, skill, monster and so on. The game copies such names into fields of eight letters all over the program, so its
   tables point at three bytes instead, TOKEN and where the whole name lies past NAME_TEXT (no byte is zero). tools/text/dialogue.py writes
   them. A copy keeps them whole, and every printer of ours puts the name in their place. Same file in bof1 and bof2. */
#define TOKEN 0x16
#define FULL(s) ((const u8 *)NAME_TEXT + ((s)[1] - 1) + ((s)[2] - 1) * 255)
