/***************************************************************************
 *   GRIMYRE.H                                                             *
 *                                                                         *
 *   The Forbidden Lands: The Vale of Grimyre, a role-playing game module  *
 *   for The Major BBS.  The records its ten code objects share.           *
 *                                                                         *
 *   The game is the second of the Forbidden Lands engine, between The     *
 *   City of Falchon (CPTLANDS) and The Islands of Dawn (CPTDAWN).  Fields *
 *   that do what they do there keep the names used there (LANDS.H); the   *
 *   others are named from what the code does with them and from the       *
 *   message (CPTGTXT) it prints with them, given as the evidence.         *
 *   A field no instruction reads is called unused_<offset>.               *
 *                                                                         *
 *   Written by hand; gen/records.py reads the layouts from this file.     *
 *   Include it with byte alignment (the compiler's default).              *
 ***************************************************************************/
#ifndef GRIMYRE_H
#define GRIMYRE_H

/* The item record, 30 bytes, 114 of them in item_table.  Flag bits: 0x01
 * takes "an", 0x02 can be seen, 0x04 can be carried, 0x10 weapon, 0x20
 * armour, 0x40 rubbed, 0x80 drunk, 0x100 shield, 0x200 ring, 0x400 gloves,
 * 0x800 eaten, 0x2000 waved, 0x4000 magic. */
struct item {
    char name[20];          /* +0x00 the name                                 */
    int look_msg;           /* +0x14 message printed when it is examined      */
    int read_msg;           /* +0x16 message printed when it is read, or when */
                            /*     it cannot be taken; mostly look_msg      */
    int flags;              /* +0x18 flag bits, see above                     */
    void (*routine)();      /* +0x1A routine called when it is used           */
};

/* The monster record, 28 bytes, 129 of them in monster_table; the table is
 * changed in place as monsters are hit and restored. */
struct monster {
    char *name;             /* +0x00 the name                                 */
    int look_msg;           /* +0x04 message printed when it is examined      */
    int hp;                 /* +0x06 hit points left                          */
    int hp_max;             /* +0x08 hit points when unhurt                   */
    int defence;            /* +0x0A defence+level-blow must not beat the d20 */
    int level;              /* +0x0C level: scales experience, gold, damage   */
    long experience;        /* +0x0E experience the kill gives                */
    int unused_12;          /* +0x12 9 and up in the table; never read (skill */
                            /*     in CPTLANDS)                             */
    int damage_bonus;       /* +0x14 added to the damage throw                */
    int untouchable;        /* +0x16 1 for the 22 townsfolk and a dog: a blow */
                            /*     rebounds from them ("magically") and     */
                            /*     they do not strike                       */
    int number;             /* +0x18 its own index in the table; a player who */
                            /*     fights it has it in target_monster       */
    unsigned int flags;     /* +0x1A 1 takes "an", 2 can be seen, 0x600 casts */
                            /*     spells, 0x1000 joins no fight, 0x8000 a  */
                            /*     dragon: acid, fire and talons (BLKHIT,   */
                            /*     DRAHIT, CLAWHIT)                         */
};

/* The player record: 0x1A4 bytes, the record of CPTGPLYR.DAT and one per
 * channel behind player_array. */
struct player {
    char userid[30];        /* +0x000 account user-id, key 0                  */
    char name[16];          /* +0x01E the character's name; "abcdef" is new   */
    char shown_name[16];    /* +0x02E the name the others see                 */
    int channel;            /* +0x03E the channel (usrnum) it belongs to      */
    int strength;           /* +0x040 the six ability scores of STAT          */
    int dexterity;          /* +0x042                                         */
    int intelligence;       /* +0x044                                         */
    int wisdom;             /* +0x046                                         */
    int charisma;           /* +0x048                                         */
    int constitution;       /* +0x04A                                         */
    int level;              /* +0x04C level, 1 in a new record                */
    int race;               /* +0x04E index of race_names; 1 = none yet       */
    int unused_50;          /* +0x050 never touched                           */
    int class_num;          /* +0x052 index of class_names; 1 = spirit        */
    int alignment;          /* +0x054 index of alignment_names; 0 = none yet  */
    int room;               /* +0x056 room number, -1 when not in the game    */
    int saved_room;         /* +0x058 the room to come back to at logon       */
    int armour_class;       /* +0x05A 10 in a new record; armour lowers it    */
    int sex;                /* +0x05C index of sex_names                      */
    int age_group;          /* +0x05E index of age_names                      */
    int age;                /* +0x060 age counter, one up at each room change */
    int armour;             /* +0x062 index of armour_names                   */
    int weapon;             /* +0x064 index of weapon_names, 0 = unarmed      */
    int shield;             /* +0x066 index of shield_names                   */
    int gloves;             /* +0x068 index of glove_names                    */
    int damage_min;         /* +0x06A low and high value of the blow dice     */
    int damage_max;         /* +0x06C                                         */
    int combat_state;       /* +0x06E 0 no fight; 1 or 2 monsters are here;   */
                            /*      number+2 of the monster being fought    */
    long flags;             /* +0x070 bit 0 in the game (hang-up saves the    */
                            /*      record), bit 1 female                   */
    long experience;        /* +0x074 experience points                       */
    long gold;              /* +0x078 gold carried                            */
    long bank;              /* +0x07C gold in the bank                        */
    int nitems;             /* +0x080 number of items carried, 15 at most     */
    struct item *items[15]; /* +0x082 the items; item numbers in the file     */
    int item_extra[15];     /* +0x0BE one word per item, moved along with it  */
    int hit_points;         /* +0x0DC hit points                              */
    int hit_max;            /* +0x0DE hit point maximum                       */
    int hit_base;           /* +0x0E0 the maximum that restoring goes back to */
    int spell_points;       /* +0x0E2 spell points                            */
    int spell_max;          /* +0x0E4 spell point maximum                     */
    int create_state;       /* +0x0E6 step of the character generator: 10     */
                            /*      race chosen, 5 points spent             */
    int unused_e8;          /* +0x0E8 never touched                           */
    int unused_ea;          /* +0x0EA never touched                           */
    int warmed_spell;       /* +0x0EC number of the spell warmed up (WARMER), */
                            /*      0 = none; a hit in combat clears it     */
    long spells[3];         /* +0x0EE the spells known: one long per book     */
    int good_kills;         /* +0x0FA players of a better alignment killed;   */
                            /*      5 turn the killer chaotic evil          */
    int god;                /* +0x0FC 1 = a sysop made a god                  */
    int dead;               /* +0x0FE 1 = dead (URDED, RBORN)                 */
    int diseased;           /* +0x100 1 = diseased (INFECT, NOHLDE)           */
    int iron_rings;         /* +0x102 rings worn, one counter per kind        */
    int brass_rings;        /* +0x104                                         */
    int crystal_rings;      /* +0x106                                         */
    int platinum_rings;     /* +0x108                                         */
    int glass_rings;        /* +0x10A                                         */
    int jade_rings;         /* +0x10C                                         */
    int silver_rings;       /* +0x10E                                         */
    int gold_rings;         /* +0x110 one or more: a fall is slowed (WAFF)    */
    int ring_count;         /* +0x112 rings worn in all                       */
    int animal_timer;       /* +0x114 1 or more: an animal (ANISTA); 11 at    */
                            /*      the change, counted down                */
    int lycanthropy;        /* +0x116 1 wererat (WRAT), 2 werebear (WBEAR)    */
    int change_timer;       /* +0x118 60 or 70, counted down to the change    */
    int key_room;           /* +0x11A the room a rubbed key leads back to     */
    int protect_timer;      /* +0x11C protection left: 11 protect, 26 globe   */
    int strength_timer;     /* +0x11E strength spell left (STROFF)            */
    int web_timer;          /* +0x120 web left (WEBOFF)                       */
    int hide_state;         /* +0x122 2 or more: unseen (PAWNBSQ, CSEEU)      */
    int sleep_timer;        /* +0x124 sleep left (ZOFF)                       */
    int stun_timer;         /* +0x126 stun left (STUNOFF)                     */
    int stat_points;        /* +0x128 ability points left to spend (CREATE)   */
    int action_count;       /* +0x12A actions since the last clock tick; 1 or */
                            /*      more: "One moment please"               */
    int spellbook_shown;    /* +0x12C 1 once the spell book has been listed   */
    int familiar;           /* +0x12E index of familiar_names, 0 = none       */
    int deity;              /* +0x130 index of deity_names                    */
    int food;               /* +0x132 minutes to hunger, 180 in a new record  */
    int stone;              /* +0x134 1 = turned to a statue (TURN2S)         */
    int blind_timer;        /* +0x136 blindness left (GASSED, CANSEE)         */
    int unused_138;         /* +0x138 cleared at creation and death only      */
    int gate_state;         /* +0x13A 0 not worthy to pass (PASSAG), 1 after  */
                            /*      monster 91 is killed, 2 has passed      */
    int rod_charges;        /* +0x13C charges left of the magic items; one of */
    int baton_charges;      /* +0x13E each kind may be carried (ONEROD ...)   */
    int wand_charges;       /* +0x140                                         */
    int stick_charges;      /* +0x142                                         */
    int branch_charges;     /* +0x144                                         */
    int familiar_timer;     /* +0x146 120 when the familiar is killed; it     */
                            /*      comes back at the end (KILFAM, FAMBAC)  */
    int has_magic_weapon;   /* +0x148 1 = carries a magic weapon (ONEWEP)     */
    int magic_weapon_held;  /* +0x14A 1 = a magic weapon is in the hand       */
    int weapon_charges;     /* +0x14C 500 when a magic weapon is taken in     */
                            /*      hand for the first time                 */
    int weapon_item;        /* +0x14E item number of the magic weapon held    */
    int area;               /* +0x150 index of area_names; 11 = unknown       */
    int target_monster;     /* +0x152 number of the monster fought, -1 none   */
    int raised;             /* +0x154 1 = has been raised from the dead once  */
    int strength_bonus;     /* +0x156 the (+n) after the strength in STAT     */
    int dexterity_bonus;    /* +0x158 the (+n) after the dexterity            */
    int unused_15a[37];     /* +0x15A never touched                           */
};

/* The room record, 100 bytes, 505 of them behind room_array, read from
 * CPTGRIM.RMS. */
struct room {
    int exits[6];           /* +0x00 rooms to the north, south, east, west,   */
                            /*     up and down, -1 = none                   */
    int nitems;             /* +0x0C number of items lying here               */
    int nmons;              /* +0x0E number of monsters here                  */
    struct item *items[15]; /* +0x10 the items                                */
    struct monster *mons[6];/* +0x4C the monsters                             */
};

/* The spell record, 37 bytes: 32 spells in spell_table and an empty entry. */
struct spell {
    char words[10];         /* +0x00 the magic word ("restonata")             */
    char name[15];          /* +0x0A the spell's name ("heal")                */
    void (*routine)();      /* +0x19 the routine that casts it                */
    int book;               /* +0x1D 1, 2 or 3: which long of spells[]        */
    long mask;              /* +0x1F the bit of that long                     */
    int circle;             /* +0x23 1 to 10, rising down the table; no code  */
                            /*     reads it                                 */
};

/* The command record, 10 bytes, 67 of them in command_table in the order of
 * the words.  The first word, "?", points at the last byte of the constant
 * 0.01 (14:0D34) and the zero behind it: the compiler merged the two. */
struct command {
    char *word;             /* +0x00 the command word                         */
    void (*routine)();      /* +0x04 the routine that runs it                 */
    int is_action;          /* +0x08 1 for the 31 words that do something     */
                            /*     (attack, drink, take), 0 for moving and  */
                            /*     looking; no code reads it                */
};

/* A price list entry, 6 bytes. */
struct gtab {
    char *name;             /* +0x00 the item's name                          */
    int price;              /* +0x04 the price in gold                        */
};

/* The room table entry, 6 bytes, 505 of them in room_table. */
struct rtab {
    int msg;                /* +0x00 description message in CPTGRMS.MCV       */
    int (*routine)();       /* +0x02 routine run when a player enters a line  */
};

/* A monster that attacks unprovoked, 6 bytes, 129 of them. */
struct attacker {
    char *name;             /* +0x00 the monster's name                       */
    int unused_04;          /* +0x04 0 in every entry; never read             */
};

#endif
