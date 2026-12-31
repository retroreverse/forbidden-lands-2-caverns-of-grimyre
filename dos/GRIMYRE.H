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

#ifdef GCWINNT
typedef short grim_i16;
typedef unsigned short grim_u16;
#pragma pack(push, 1)
#else
typedef int grim_i16;
typedef unsigned int grim_u16;
#endif

/* The item record, 30 bytes, 114 of them in item_table.  Flag bits: 0x01
 * takes "an", 0x02 can be seen, 0x04 can be carried, 0x10 weapon, 0x20
 * armour, 0x40 rubbed, 0x80 drunk, 0x100 shield, 0x200 ring, 0x400 gloves,
 * 0x800 eaten, 0x2000 waved, 0x4000 magic. */
struct item {
    char name[20];          /* +0x00 the name                                 */
    grim_i16 look_msg;      /* +0x14 message printed when it is examined      */
    grim_i16 read_msg;      /* +0x16 message printed when it is read, or when */
                            /*     it cannot be taken; mostly look_msg      */
    grim_i16 flags;         /* +0x18 flag bits, see above                     */
    void (*routine)();      /* +0x1A routine called when it is used           */
};

/* The monster record, 28 bytes, 129 of them in monster_table; the table is
 * changed in place as monsters are hit and restored. */
struct monster {
    char *name;             /* +0x00 the name                                 */
    grim_i16 look_msg;      /* +0x04 message printed when it is examined      */
    grim_i16 hp;            /* +0x06 hit points left                          */
    grim_i16 hp_max;        /* +0x08 hit points when unhurt                   */
    grim_i16 defence;       /* +0x0A defence+level-blow must not beat the d20 */
    grim_i16 level;         /* +0x0C level: scales experience, gold, damage   */
    long experience;        /* +0x0E experience the kill gives                */
    grim_i16 unused_12;     /* +0x12 9 and up in the table; never read (skill */
                            /*     in CPTLANDS)                             */
    grim_i16 damage_bonus;  /* +0x14 added to the damage throw                */
    grim_i16 untouchable;   /* +0x16 1 for the 22 townsfolk and a dog: a blow */
                            /*     rebounds from them ("magically") and     */
                            /*     they do not strike                       */
    grim_i16 number;        /* +0x18 its own index in the table; a player who */
                            /*     fights it has it in target_monster       */
    grim_u16 flags;         /* +0x1A 1 takes "an", 2 can be seen, 0x600 casts */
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
    grim_i16 channel;       /* +0x03E the channel (usrnum) it belongs to      */
    grim_i16 strength;      /* +0x040 the six ability scores of STAT          */
    grim_i16 dexterity;     /* +0x042                                         */
    grim_i16 intelligence;  /* +0x044                                         */
    grim_i16 wisdom;        /* +0x046                                         */
    grim_i16 charisma;      /* +0x048                                         */
    grim_i16 constitution;  /* +0x04A                                         */
    grim_i16 level;         /* +0x04C level, 1 in a new record                */
    grim_i16 race;          /* +0x04E index of race_names; 1 = none yet       */
    grim_i16 unused_50;     /* +0x050 never touched                           */
    grim_i16 class_num;     /* +0x052 index of class_names; 1 = spirit        */
    grim_i16 alignment;     /* +0x054 index of alignment_names; 0 = none yet  */
    grim_i16 room;          /* +0x056 room number, -1 when not in the game    */
    grim_i16 saved_room;    /* +0x058 the room to come back to at logon       */
    grim_i16 armour_class;  /* +0x05A 10 in a new record; armour lowers it    */
    grim_i16 sex;           /* +0x05C index of sex_names                      */
    grim_i16 age_group;     /* +0x05E index of age_names                      */
    grim_i16 age;           /* +0x060 age counter, one up at each room change */
    grim_i16 armour;        /* +0x062 index of armour_names                   */
    grim_i16 weapon;        /* +0x064 index of weapon_names, 0 = unarmed      */
    grim_i16 shield;        /* +0x066 index of shield_names                   */
    grim_i16 gloves;        /* +0x068 index of glove_names                    */
    grim_i16 damage_min;    /* +0x06A low and high value of the blow dice     */
    grim_i16 damage_max;    /* +0x06C                                         */
    grim_i16 combat_state;  /* +0x06E 0 no fight; 1 or 2 monsters are here;   */
                            /*      number+2 of the monster being fought    */
    long flags;             /* +0x070 bit 0 in the game (hang-up saves the    */
                            /*      record), bit 1 female                   */
    long experience;        /* +0x074 experience points                       */
    long gold;              /* +0x078 gold carried                            */
    long bank;              /* +0x07C gold in the bank                        */
    grim_i16 nitems;        /* +0x080 number of items carried, 15 at most     */
    struct item *items[15]; /* +0x082 the items; item numbers in the file     */
    grim_i16 item_extra[15];/* +0x0BE one word per item, moved along with it  */
    grim_i16 hit_points;    /* +0x0DC hit points                              */
    grim_i16 hit_max;       /* +0x0DE hit point maximum                       */
    grim_i16 hit_base;      /* +0x0E0 the maximum that restoring goes back to */
    grim_i16 spell_points;  /* +0x0E2 spell points                            */
    grim_i16 spell_max;     /* +0x0E4 spell point maximum                     */
    grim_i16 create_state;  /* +0x0E6 step of the character generator: 10     */
                            /*      race chosen, 5 points spent             */
    grim_i16 unused_e8;     /* +0x0E8 never touched                           */
    grim_i16 unused_ea;     /* +0x0EA never touched                           */
    grim_i16 warmed_spell;  /* +0x0EC number of the spell warmed up (WARMER), */
                            /*      0 = none; a hit in combat clears it     */
    long spells[3];         /* +0x0EE the spells known: one long per book     */
    grim_i16 good_kills;    /* +0x0FA players of a better alignment killed;   */
                            /*      5 turn the killer chaotic evil          */
    grim_i16 god;           /* +0x0FC 1 = a sysop made a god                  */
    grim_i16 dead;          /* +0x0FE 1 = dead (URDED, RBORN)                 */
    grim_i16 diseased;      /* +0x100 1 = diseased (INFECT, NOHLDE)           */
    grim_i16 iron_rings;    /* +0x102 rings worn, one counter per kind        */
    grim_i16 brass_rings;   /* +0x104                                         */
    grim_i16 crystal_rings; /* +0x106                                         */
    grim_i16 platinum_rings;/* +0x108                                         */
    grim_i16 glass_rings;   /* +0x10A                                         */
    grim_i16 jade_rings;    /* +0x10C                                         */
    grim_i16 silver_rings;  /* +0x10E                                         */
    grim_i16 gold_rings;    /* +0x110 one or more: a fall is slowed (WAFF)    */
    grim_i16 ring_count;    /* +0x112 rings worn in all                       */
    grim_i16 animal_timer;  /* +0x114 1 or more: an animal (ANISTA); 11 at    */
                            /*      the change, counted down                */
    grim_i16 lycanthropy;   /* +0x116 1 wererat (WRAT), 2 werebear (WBEAR)    */
    grim_i16 change_timer;  /* +0x118 60 or 70, counted down to the change    */
    grim_i16 key_room;      /* +0x11A the room a rubbed key leads back to     */
    grim_i16 protect_timer; /* +0x11C protection left: 11 protect, 26 globe   */
    grim_i16 strength_timer;/* +0x11E strength spell left (STROFF)            */
    grim_i16 web_timer;     /* +0x120 web left (WEBOFF)                       */
    grim_i16 hide_state;    /* +0x122 2 or more: unseen (PAWNBSQ, CSEEU)      */
    grim_i16 sleep_timer;   /* +0x124 sleep left (ZOFF)                       */
    grim_i16 stun_timer;    /* +0x126 stun left (STUNOFF)                     */
    grim_i16 stat_points;   /* +0x128 ability points left to spend (CREATE)   */
    grim_i16 action_count;  /* +0x12A actions since the last clock tick; 1 or */
                            /*      more: "One moment please"               */
    grim_i16 spellbook_shown;/* +0x12C 1 once the spell book has been listed  */
    grim_i16 familiar;      /* +0x12E index of familiar_names, 0 = none       */
    grim_i16 deity;         /* +0x130 index of deity_names                    */
    grim_i16 food;          /* +0x132 minutes to hunger, 180 in a new record  */
    grim_i16 stone;         /* +0x134 1 = turned to a statue (TURN2S)         */
    grim_i16 blind_timer;   /* +0x136 blindness left (GASSED, CANSEE)         */
    grim_i16 unused_138;    /* +0x138 cleared at creation and death only      */
    grim_i16 gate_state;    /* +0x13A 0 not worthy to pass (PASSAG), 1 after  */
                            /*      monster 91 is killed, 2 has passed      */
    grim_i16 rod_charges;   /* +0x13C charges left of the magic items; one of */
    grim_i16 baton_charges; /* +0x13E each kind may be carried (ONEROD ...)   */
    grim_i16 wand_charges;  /* +0x140                                         */
    grim_i16 stick_charges; /* +0x142                                         */
    grim_i16 branch_charges;/* +0x144                                         */
    grim_i16 familiar_timer;/* +0x146 120 when the familiar is killed; it     */
                            /*      comes back at the end (KILFAM, FAMBAC)  */
    grim_i16 has_magic_weapon;/* +0x148 1 = carries a magic weapon (ONEWEP)   */
    grim_i16 magic_weapon_held;/* +0x14A 1 = a magic weapon is in the hand    */
    grim_i16 weapon_charges;/* +0x14C 500 when a magic weapon is taken in     */
                            /*      hand for the first time                 */
    grim_i16 weapon_item;   /* +0x14E item number of the magic weapon held    */
    grim_i16 area;          /* +0x150 index of area_names; 11 = unknown       */
    grim_i16 target_monster;/* +0x152 number of the monster fought, -1 none   */
    grim_i16 raised;        /* +0x154 1 = has been raised from the dead once  */
    grim_i16 strength_bonus;/* +0x156 the (+n) after the strength in STAT     */
    grim_i16 dexterity_bonus;/* +0x158 the (+n) after the dexterity           */
    grim_i16 unused_15a[37];/* +0x15A never touched                           */
};

/* The room record, 100 bytes, 505 of them behind room_array, read from
 * CPTGRIM.RMS. */
struct room {
    grim_i16 exits[6];      /* +0x00 rooms to the north, south, east, west,   */
                            /*     up and down, -1 = none                   */
    grim_i16 nitems;        /* +0x0C number of items lying here               */
    grim_i16 nmons;         /* +0x0E number of monsters here                  */
    struct item *items[15]; /* +0x10 the items                                */
    struct monster *mons[6];/* +0x4C the monsters                             */
};

/* The spell record, 37 bytes: 32 spells in spell_table and an empty entry. */
struct spell {
    char words[10];         /* +0x00 the magic word ("restonata")             */
    char name[15];          /* +0x0A the spell's name ("heal")                */
    void (*routine)();      /* +0x19 the routine that casts it                */
    grim_i16 book;          /* +0x1D 1, 2 or 3: which long of spells[]        */
    long mask;              /* +0x1F the bit of that long                     */
    grim_i16 circle;        /* +0x23 1 to 10, rising down the table; no code  */
                            /*     reads it                                 */
};

/* The command record, 10 bytes, 67 of them in command_table in the order of
 * the words.  The first word, "?", points at the last byte of the constant
 * 0.01 (14:0D34) and the zero behind it: the compiler merged the two. */
struct command {
    char *word;             /* +0x00 the command word                         */
    void (*routine)();      /* +0x04 the routine that runs it                 */
    grim_i16 is_action;     /* +0x08 1 for the 31 words that do something     */
                            /*     (attack, drink, take), 0 for moving and  */
                            /*     looking; no code reads it                */
};

/* A price list entry, 6 bytes. */
struct gtab {
    char *name;             /* +0x00 the item's name                          */
    grim_i16 price;         /* +0x04 the price in gold                        */
};

/* The room table entry, 6 bytes, 505 of them in room_table. */
struct rtab {
    grim_i16 msg;           /* +0x00 description message in CPTGRMS.MCV       */
    int (*routine)();       /* +0x02 routine run when a player enters a line  */
};

/* A monster that attacks unprovoked, 6 bytes, 129 of them. */
struct attacker {
    char *name;             /* +0x00 the monster's name                       */
    grim_i16 unused_04;     /* +0x04 0 in every entry; never read             */
};

#ifdef GCWINNT
#pragma pack(pop)
#endif

#endif
