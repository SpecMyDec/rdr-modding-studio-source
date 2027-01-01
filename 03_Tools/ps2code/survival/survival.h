/* Showdown Survival on the PS2: the table the Studio writes (rdrstudio/codemods_survival.py packs it at CONFIG).
 * Every field is a 32-bit word (or a char[24] name), so the Python side packs it with struct "<I"/"<i".
 * Keep the sizes in step with codemods_survival.py (the _Static_asserts in survival.c check them). */
#ifndef SURVIVAL_H
#define SURVIVAL_H

typedef unsigned int u32;
typedef int s32;
typedef unsigned short u16;
typedef unsigned char u8;

#define CONFIG_ADDR 0x000E0000u
#define CONFIG_MAGIC 0x46435653u   /* "SVCF" */

#define MAX_MODES 8
#define MAX_SURV 4
#define MAX_TIERS 12
#define MAX_GROUPS 14
#define ZSTUN_PLAYER (1u << 30)      /* Zomb.tiers: a zombie's hit staggers the player (2026-12-24) */
#define ZNO_STUN_ZOMBIE (1u << 31)   /* Zomb.tiers: a player's hit does not stagger a zombie */
#define BOXW_IDX(w) ((u32)(w) & 0xFFu)
#define BOXW_WT(w) (((u32)(w) >> 8) & 0x3FFu)
#define BOXW_FROM(w) (((u32)(w) >> 18) & 0x3Fu)
#define BOXW_CART(w) ((((u32)(w) >> 24) & 0xFFu) * 4u)
#define MAX_ROUNDS 16
#define MAX_PARTS 12
#define MAX_ITEMS 24
#define NAME_LEN 24
#define MAX_TYPES 14
#define TYPE_LEN 8

typedef struct {
    u32 reward;                 /* $ a kill pays every player */
    u32 ngroups;
    u32 groups[MAX_GROUPS];     /* its slots' group hashes (how many can be up at once) */
} Tier;                         /* 64 */

typedef struct {
    u32 gap_ms;                 /* between two call-ins */
    u32 picks;                  /* random picks from the pool */
    u32 nfixed, npool;
    u32 fixed[MAX_PARTS];       /* tier << 16 | count */
    u32 pool[MAX_PARTS];        /* tier << 16 | weight */
} Round;                        /* 112 */

typedef struct {
    char name[NAME_LEN];        /* the store row's item (invmasterlist name), lower case */
    s32 price;                  /* -1: the list's own */
    s32 rebuy;                  /* the price once the player has it; -1: the same */
    u32 round;                  /* on sale in the break after round (round - 1) */
} Item;                         /* 36 */

#define MAX_PERKS 6
#define MAX_MAPS 16
#define MAP_LEN 8
typedef struct {
    u32 kind;                   /* 0 Double Tap, 1 Juggernog, 2 Quick Revive, 3 Stamin-Up */
    u32 price, round;
    u32 at[MAX_MAPS][3];        /* its spot on each of More.maps (float bits; all 0: none there) */
} Perk;                         /* 12 + 192 = 204 */

typedef struct {
    u32 shop_open;              /* the command that opens the store (0: none) */
    s32 lives;                  /* a player's lives (0: no limit) */
    u32 regen_delay_ms;         /* health back after this long unhurt */
    u32 regen_rate;             /* float bits: health back a second (0: none) */
    s32 end_music;              /* the game-over screen's music: a code of the map's stream list, bank 98 (-1 none) */
    u32 end_ms;                 /* the game-over screen's length */
    u32 nperks, nmaps;
    char maps[MAX_MAPS][MAP_LEN];      /* the maps, lower case ("hng"): the level is lvl_<map>2 / 4 */
    Perk perks[MAX_PERKS];
    u32 looks[MAX_TIERS];       /* each kind's looks: bit n = look n (0 its own, 1-3 <model>02..04) */
    char look_model[MAX_TIERS][TYPE_LEN];   /* the model whose alternates it wears */
} More;                         /* 32 + 128 + 1224 + 48 + 96 = 1528 */

/* a Zombies map's windows (2026-12-21): zombies called in at a window's spawns walk to its outside and tear its boards
 * off (the keeper character puts a crack zone's state on its commands), then crawl through; Square inside puts one back */
#define MAX_ZWIN 8
#define MAX_BOARDS 8
typedef struct {
    u32 map;                    /* its map: an index of More.maps */
    u32 out[3], in[3];          /* where a zombie stands to tear, where the player stands to repair (float bits) */
    u32 boards;                 /* how many boards it has */
    u32 cue;                    /* the command that calls a zombie in at its spawns (it walks to the window) */
    u32 tear[MAX_BOARDS], fix[MAX_BOARDS];   /* the keeper's commands: board k torn off / put back */
    s32 door;                   /* behind this door (an index of Zomb.door): its zombies once that is open; -1 none */
} ZWin;                         /* 104 */
#define MAX_ZDOOR 4
#define MAX_ZWALL 8
#define MAX_ZBOX 4
#define MAX_BOXW 16
#define LABEL_LEN 16
typedef struct {                /* a door / debris bought open: the keeper clears it */
    u32 map, at[3], price;
    u32 open, shut;             /* the keeper's commands: cleared, put back (Restart Level) */
    u32 debris;                 /* 1: "to Clear", 0: "to Open" */
} ZDoor;                        /* 32 */
typedef struct {                /* a wall buy: its weapon, then its ammo */
    u32 map, at[3];
    s32 weapon;                 /* swat.guns' index */
    u32 price, ammo, cartridges;
    char label[LABEL_LEN];
} ZWall;                        /* 48 */
typedef struct { u32 map, at[3]; } ZBox;   /* the mystery box: 16 */
typedef struct {
    u32 keeper;                 /* the keeper's group (0: no windows) */
    u32 crawl;                  /* the command that sends a zombie through its bare window */
    u32 tiers;                  /* bit t: kind t goes for the windows (the zombie AIs) */
    u32 nwin;
    ZWin win[MAX_ZWIN];
    u32 ndoor, nwall, nbox, box_price, nboxw;
    ZDoor door[MAX_ZDOOR];
    ZWall wall[MAX_ZWALL];
    ZBox box[MAX_ZBOX];
    s32 boxw[MAX_BOXW];         /* the box's weapons: BOXW_* (2026-12-24: index, weight, from round, cartridges / 4) */
    char boxlabel[MAX_BOXW][LABEL_LEN];
} Zomb;                         /* 16 + 832 + 20 + 128 + 384 + 64 + 64 + 256 = 1764 */

/* Pack-a-Punch (2026-12-21): each weapon that has an upgraded one -> that one (made stronger in the map's swat.guns) */
#define MAX_PAP 16
typedef struct {
    u8 from, to, autofire;      /* swat.guns indices; 1: held fire keeps firing, 4: its shots dismember, 8: pierce */
    u8 special, melee;          /* its special / melee special move while in hand: Config.spnames[n - 1] (0: none) */
    u8 rate10;                  /* its fire rate in tenths (15: 1.5 times; 0 / 10: as it is) -- sv_fire_speed */
    u8 constant, chance;        /* 2026-12-23: its timed upgrade always on in hand (spnames[n - 1], 0: none; special is then
                                 * the Dead Eye button's move, the override); its limb-off chance + 1 (0: the weapon's) */
    u32 cartridges;             /* what the upgraded one is given with (low 24 bits); top byte: the player's move speed in
                                 * tenths while it is in hand (0 / 10: as it is -- 2026-12-23) */
    char label[16];             /* the weapon's name (the prompt's) */
} PapW;                         /* 28 */
typedef struct { u32 n; PapW w[MAX_PAP]; } Pap;   /* 4 + 448 = 452 */

typedef struct {
    u32 mode;                   /* its Game Modes index */
    u32 var;                    /* its roster: lvl_<map>_var_<var>.enm */
    u32 opening_ms, break_ms;
    u32 keep;                   /* Keep Inventory's default */
    u32 endless;                /* past the last round: its pattern with this many more picks a round */
    u32 shop_group, shop_leave; /* the shopkeeper's group and the command that sends him away (0: none) */
    u32 ntiers, nrounds, nitems;
    Tier tiers[MAX_TIERS];
    Round rounds[MAX_ROUNDS];
    Item items[MAX_ITEMS];
    u32 voice_set;              /* the one sound set (CreatureSoundSet) every horde type gets on the PS2 (0: the first's) */
    u32 ntypes;
    char types[MAX_TYPES][TYPE_LEN];   /* the horde's character types (and the shopkeeper's), lower case */
    More more;                  /* 2026-12-21: the store's X / Square, lives, health back, perks, game over, looks */
    Zomb zomb;                  /* 2026-12-21: the Zombies map's windows */
    Pap pap;                    /* 2026-12-21: Pack-a-Punch */
} SurvMode;                     /* 3588 + sizeof(More) + sizeof(Zomb) + sizeof(Pap) = 7332 */

typedef struct {
    u32 magic;
    u32 nmodes;
    u8 base[MAX_MODES];         /* each Game Modes index: 0 Bounty Hunter, 1 Sundown, 2 High Noon, 3 Survival */
    u32 first_survival;         /* the mode one player alone is put in */
    u32 nsurv;
    SurvMode surv[MAX_SURV];
    u32 reload[64];             /* each weapon's ReloadTime (float bits; Speed Cola finds the field by them), 0 none */
    char spnames[48][40];       /* the special moves Pack-a-Punch gives (PapW.special / melee - 1) */
    struct { u32 step, kind, cap, dt_rate, nocombo, kill_pay, head_pay, melee_pay, blast_pay, fire_pay;
             u32 sp_kinds; u8 sp_first[4]; u32 sp_every, sp_count; char sp_text[24];
             u32 ds_refill, ds_kill; } grow[MAX_SURV];   /* (+ 2026-12-23: Deadshot's Dead Eye tanks a second, a kill -- float bits) */   /* 2026-12-22: enemies' health a round (float step; kind
                                                                  * 0 %, 1 +); Double Tap's fire rate (float) */
    u8 wkind[64];               /* 2026-12-22: each weapon's kind for the kill pay: 1 explosive, 2 fire, 0 other (& 3); +4 a gun,
                                 * +8 thrown (2026-12-23, the weapon limit) */
    u32 nabil;                  /* 2026-12-23: the user's own abilities (Abilities tab, "When it is used, also") */
    struct { char code[8];      /* the character's code (its type +0x18, lower case) */
             u8 upgrade, pad[3];/* its timed upgrade: spnames[n - 1] (0: none) */
             u32 heal, speed, secs; /* health back, run speed times, for seconds (float bits) */
             s32 money; } abil[16];
    u32 lockmax;                /* Lock Blast's most marks (0: the gun's rounds) */
    u8 dismember[MAX_SURV];     /* each mode's limbs-off: an arm shot's chance in % (0xFF: none at all) */
    u8 crawler[MAX_SURV];       /* each mode's crawling kind (its tier; 0xFF: none) -- a blasted zombie left alive */
    u8 wx[64][4];               /* 2026-12-23 Weapons tab extras by swat.guns index: fire rate in tenths (0: its own), flags
                                 * (1: never dismembers, 2: pierce shot), limb-off chance + 1 (0: the mode's), spare --
                                 * rdrstudio/weaponx.py ps2_table */
    struct { s32 intro;         /* 2026-12-23 each mode's music: codes of the map's stream list (bank 98), -1 none -- the */
             u32 intro_ms;      /* intro song once at the start, its length; the level loop in place of the level's own */
             s32 loop, round;   /* music; a round change's; off: no level music at all */
             u32 off; } music[MAX_SURV];
    u8 wlimit[MAX_SURV][3];     /* 2026-12-23 each mode's weapon limit: guns (0: none), throwables, guns with Mule Kick --
                                 * wkind bit 4 a gun, bit 8 thrown */
    struct { s32 intro; u32 intro_ms; s32 loop, round;
             u32 flags; } mapmusic[MAX_SURV][MAX_MAPS];   /* 2026-12-24 a map's own music (flags 2), in place of the mode's
                                                           * there; flags 1: no level music */
    s32 amb_default[MAX_SURV];  /* 2026-12-24 each mode's ambience: a stream code (bank 98, ID 123, looped), -1 none */
    struct { char map[8]; u32 at[3], radius; s32 code; } amb[32];   /* ambience zones: its sound while player 1 is in */
} Config;                       /* 24 + 4 * 7332 + 256 + 1920 + 4 * 88 + 64 + 4 + 16 * 28 + 4 + 4 + 4 = 32408 */

#endif
