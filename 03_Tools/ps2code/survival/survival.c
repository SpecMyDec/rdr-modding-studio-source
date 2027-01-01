/* Showdown Survival on the PS2 (SLUS_205.00), 2026-12-18: the Xbox recomp's src/game/survival.cpp, in C for the EE.
 *
 * Built by build.py (zig cc, MIPS III n32: 16-byte stack frames and a0-a7 arguments, as the game's own code) into
 * rdrstudio/codemods_survival_blob.py. Linked at 0x000C0000; the Studio's table (survival.h) at 0x000E0000. The
 * hooks (codemods_survival.py) save every register, call one of the sv_* functions below and carry its answer back.
 *
 * Addresses, read from the game 2026-12-18 (the Xbox's in brackets):
 *   0x79E224 game type, 1 Showdown [0x652E30]      0x79E220 roster on (byte) [0x652E50]
 *   0x742120 Showdown options, +8 the mode [0x6585C0]
 *   0x4F7CF0 the level's characters: +0x24 the first, +0x1D0 the next [0x65A998, +0x24, +0x1B8]
 *   character +0x0C body, +0x18 health (+0x10 float), +0xCC group [+0xB8], +0x94 inventory [+0x80],
 *             +0x8A8 HUD [+0x890], +0x5F0 Showdown money record (+0xC) [+0x5D8], +0x5E8 player record [+0x5D0]
 *   vtable: +0x118 brain [+0x114], brain +0x40 deliver (&command, sender) [+0x38], +0x10C give weapon [+0x104],
 *           +0x16C money (0) [+0x164], +0x170 money set [+0x168], +0x14C owns weapon [+0x144]
 *   0x79E240 players, 0x79E23C how many [0x675930 / 0x67592C]; 0x79EFF0 the store's player [0x652E38]
 *   0x7607EC teams: 4 x 0x148, +0 count, +0x104 members [0x67597C]
 *   0x3813A8 weapon index by name [0x14D7C0]; 0x39DAC0 a weapon's cartridges [0x15C3A0]
 *   HUD +0x587C money [+0x53F8]; 0x4F7378 the HUD's font; 0x179378 text options; 0x17A078 text draw;
 *   text options: +0 flags (0x701 centred on x), +0x18 an x offset in pixels (the HUD's way; 0 here), +0x38 colour
 *   creature type +0x23C CreatureSoundSet (<code>.swt), its bank asked for at 0x27AA78 (0x2803E8)
 *   options page: 0x104E88 find a combo by name; widget vt+0x54 show; combo +0x128C count, +0x1290 chosen
 */
#include "survival.h"

_Static_assert(sizeof(Tier) == 64, "Tier");
_Static_assert(sizeof(Round) == 112, "Round");
_Static_assert(sizeof(Item) == 36, "Item");
_Static_assert(sizeof(Perk) == 204, "Perk");
_Static_assert(sizeof(More) == 1528, "More");
_Static_assert(sizeof(ZWin) == 104, "ZWin");
_Static_assert(sizeof(ZDoor) == 32, "ZDoor");
_Static_assert(sizeof(ZWall) == 48, "ZWall");
_Static_assert(sizeof(Zomb) == 1764, "Zomb");
_Static_assert(sizeof(PapW) == 28, "PapW");
_Static_assert(sizeof(Pap) == 452, "Pap");
_Static_assert(sizeof(SurvMode) == 7332, "SurvMode");
_Static_assert(sizeof(Config) == 32756 + 4 * 16 * 20 + 16 + 32 * 28, "Config");

#define R32(a) (*(volatile u32 *)(u32)(a))
#define W32(a, v) (*(volatile u32 *)(u32)(a) = (u32)(v))
#define R8(a) (*(volatile u8 *)(u32)(a))
#define W8(a, v) (*(volatile u8 *)(u32)(a) = (u8)(v))
#define ALIGN_TABLE 0x4F7E50u   /* who is whose enemy: [this alignment * 6 + other alignment] */

#define GAME_MODE 0x0079E224u
#define ROSTER_ON 0x0079E220u
#define PROFILE 0x00742120u
#define CHAR_MGR 0x004F7CF0u
#define PLAYERS 0x0079E240u
#define NPLAYERS 0x0079E23Cu
#define STORE_PLAYER 0x0079EFF0u
#define TEAMS 0x007607ECu
#define FRAME_TIME 0x004F7DF0u
#define HUD_FONT 0x004F7378u
#define SCREEN_W 0x0079DEE4u
#define CALL_IN 0xF60D52E4u
#define STORE_PAID 0x003FF430u          /* the store's purchase: its money set returns here */
#define MATCH_RESET 0x00354634u         /* the match's reset: each player's money set to 0 returns here */
#define PAGE_OPENED 0x001277E4u         /* the options page's open: its row call returns here */

#define PAD1_HELD 0x0073B8FCu           /* controller 1's buttons held, as the game sees them (0x73B780 + 0x17C) */
#define PAD_SQUARE 0x0080u
#define QUIT_MATCH 0x004F7C58u          /* bit 0: the state machine's MultiToFrontEnd (its check 0x22E7C8), the pause Quit */
#define LEVEL_NAME 0x0079DEA0u          /* the level's name ("lvl_hng2"; found in a match 2026-12-21, beside the game type) */
#define DEFAULT_TEX 0x00762088u         /* *: the blank texture a lookup gives for a missing name */
#define F_KILL_STATS 0x003582C8u
#define F_PLAY_SOUND 0x00280130u        /* (sound manager [0x4F7E8C], bank, code, 0): op1343's play */
#define SOUND_MGR 0x004F7E8Cu
#define F_TEX_POOL 0x003BE660u
#define F_TEX_FIND 0x003B0728u
#define F_FIND_COMBO 0x00104E88u
#define F_WEAPON_INDEX 0x003813A8u
#define F_CARTRIDGES 0x0039DAC0u
#define F_TEXT_OPTIONS 0x00179378u

typedef u32 (*fn1)(u32);
typedef u32 (*fn2)(u32, u32);
typedef u32 (*fn3)(u32, u32, u32);
typedef u32 (*fn4)(u32, u32, u32, u32);
typedef u32 (*fn5)(u32, u32, u32, u32, u32);

/* shims.S: the text drawer takes its place and size as floats (f12..f15) */
extern void sv_text(u32 font, u32 text, u32 options, u32 x_bits, u32 y_bits, u32 scale_bits);
extern u32 sv_fadd(u32 a, u32 b);
extern u32 sv_fsub(u32 a, u32 b);
extern u32 sv_fmul(u32 a, u32 b);
extern u32 sv_fdiv(u32 a, u32 b);
extern u32 sv_fsqrt(u32 a);
extern u32 sv_itof(s32 a);

static Config *const cfg = (Config *)CONFIG_ADDR;

/* ---- a log the tests read over PINE: sv_log[n & 63] = {code, a, b, c}, sv_log_n the count */
u32 sv_log[64][4];
u32 sv_log_n;
static void say(u32 code, u32 a, u32 b, u32 c) {
    u32 *e = sv_log[sv_log_n & 63];
    e[0] = code;
    e[1] = a;
    e[2] = b;
    e[3] = c;
    sv_log_n++;
}

static int mapped(u32 a) { return a >= 0x00100000u && a < 0x02000000u && !(a & 3); }
static u32 vt(u32 obj, u32 slot) { return R32(R32(obj) + slot); }
static int code_at(u32 f) { return f >= 0x00100000u && f < 0x00600000u && !(f & 3); }

static u32 lower(u32 c) { return (c >= 'A' && c <= 'Z') ? c + 32 : c; }
static int same_name(const char *a, u32 b) {   /* a (lower case) against the game's string at b */
    for (int i = 0; i < NAME_LEN; i++) {
        u32 x = (u8)a[i], y = lower(R8(b + i));
        if (x != y) return 0;
        if (!x) return 1;
    }
    return 1;
}

/* ---- numbers: no floating point here (the shims and the game do it) */
static u32 float_bits(u32 n) {   /* a small whole number as a float */
    if (!n) return 0;
    int e = 31;
    while (!(n & (1u << e))) e--;
    u32 m = e > 23 ? n >> (e - 23) : n << (23 - e);
    return ((u32)(e + 127) << 23) | (m & 0x7FFFFF);
}
static u32 ms_of_seconds(u32 bits) {   /* a positive float of seconds as milliseconds (0 for <= 0) */
    if ((s32)bits <= 0) return 0;
    int e = (int)((bits >> 23) & 0xFF) - 127;
    u32 m = ((bits & 0x7FFFFF) | 0x800000) >> 7;   /* 17 bits */
    u32 v = m * 1000u;                              /* < 2^27 */
    int sh = 16 - e;
    if (sh >= 32) return 0;
    if (sh <= 0) return 100000;
    return v >> sh;
}
static u32 g_rng = 0x12345678u;
static u32 rnd(void) {
    if (g_rng == 0x12345678u) {
        u32 c;
        __asm__ volatile("mfc0 %0, $9" : "=r"(c));
        g_rng ^= c;
    }
    g_rng = g_rng * 1103515245u + 12345u;
    return g_rng >> 8;
}
static u32 umod(u32 a, u32 b) { return b ? a % b : 0; }

/* ---- the modes */
static int g_keep = -1;        /* the player's Keep Inventory choice (-1: the mode's default) */
static int g_real_mode = -1;   /* a mode on a built-in one's rules: its own index, put back on the front end */

static int base_of(u32 mode) {
    if (mode <= 2) return (int)mode;
    if (cfg->magic != CONFIG_MAGIC || mode >= MAX_MODES || mode >= cfg->nmodes) return -1;
    return cfg->base[mode] <= 3 ? cfg->base[mode] : -1;
}
static u32 cur_mode(void) {
    u32 p = R32(PROFILE);
    return mapped(p) ? R32(p + 8) : 0;
}
static int survival_mode(u32 m) { return base_of(m) == 3; }
static int in_survival(void) { return R32(GAME_MODE) == 1 && survival_mode(cur_mode()); }
static const SurvMode *surv_of(u32 mode) {
    if (cfg->magic != CONFIG_MAGIC) return 0;
    for (u32 i = 0; i < cfg->nsurv && i < MAX_SURV; i++)
        if (cfg->surv[i].mode == mode) return &cfg->surv[i];
    return 0;
}
static void put_back_mode(void) {
    if (g_real_mode < 0) return;
    u32 p = R32(PROFILE);
    if (mapped(p)) W32(p + 8, g_real_mode);
    g_real_mode = -1;
}

/* ---- players, characters */
static u32 players(u32 out[4]) {
    u32 n = R32(NPLAYERS), k = 0;
    for (u32 i = 0; i < n && i < 4; i++) {
        u32 p = R32(PLAYERS + 4 * i);
        if (mapped(p)) out[k++] = p;
    }
    return k;
}
static int is_player(u32 c) {
    u32 p[4], n = players(p);
    for (u32 i = 0; i < n; i++)
        if (p[i] == c) return 1;
    return 0;
}
static u32 first_char(void) {
    u32 m = R32(CHAR_MGR);
    return mapped(m) ? R32(m + 0x24) : 0;
}
#define NEXT_CHAR(c) R32((c) + 0x1D0)
static int has_body(u32 c) { return mapped(R32(c + 0x0C)); }
static int alive(u32 c) {
    u32 hp = R32(c + 0x18);
    return has_body(c) && mapped(hp) && (s32)R32(hp + 0x10) > 0;   /* a float above 0 */
}

static u32 g_command;
static void deliver(u32 c, u32 command) {   /* as op1061 does: the character's brain, then its deliver */
    u32 f = vt(c, 0x118);
    if (!code_at(f)) return;
    u32 brain = ((fn1)f)(c);
    if (!mapped(brain) || !code_at(vt(brain, 0x40))) return;
    g_command = command;
    ((fn3)vt(brain, 0x40))(brain, (u32)&g_command, c);
}
static void deliver_group(u32 group, u32 command) {
    u32 n = 0;
    for (u32 c = first_char(); mapped(c) && n < 512; c = NEXT_CHAR(c), n++)
        if (R32(c + 0xCC) == group) deliver(c, command);
}
static int group_has_body(u32 group) {
    u32 n = 0;
    for (u32 c = first_char(); mapped(c) && n < 512; c = NEXT_CHAR(c), n++)
        if (R32(c + 0xCC) == group && has_body(c)) return 1;
    return 0;
}

static void add_money(u32 p, s32 amount) {
    if (!mapped(p) || !code_at(vt(p, 0x16C)) || !code_at(vt(p, 0x170))) return;
    s32 have = (s32)((fn2)vt(p, 0x16C))(p, 0);
    ((fn2)vt(p, 0x170))(p, (u32)(have + amount));
}

static void merge_teams(void) {   /* every player on team 0; each keeps the look its team colour gave it (sv_look) */
    u32 all[4], n = 0;
    for (u32 t = 0; t < 4; t++) {
        u32 team = TEAMS + t * 0x148;
        for (u32 i = 0, k = R32(team); i < k && i < 4; i++) {
            if (n >= 4) { say(0x7EA0, n, 0, 0); return; }
            all[n++] = R32(team + 0x104 + 4 * i);
        }
    }
    if (!n) return;
    for (u32 t = 0; t < 4; t++) W32(TEAMS + t * 0x148, 0);
    for (u32 i = 0; i < n; i++) W32(TEAMS + 0x104 + 4 * i, all[i]);
    W32(TEAMS, n);
    say(0x7EA1, n, 0, 0);
}

/* ---- a player's weapons: inventory +0x94, items +0, owned bytes +8; given with vt+0x10C(index, cartridges, 0, 0) */
#define MAX_WEAPONS 55
typedef struct { s32 idx, ammo; } Held;
typedef struct {
    u32 player;
    Held items[MAX_WEAPONS];
    u32 n;
    u8 dead, restore;
    u32 at;
} Keep;
static Keep g_inv[4];

static u32 weapons(u32 p, Held *out) {
    u32 inv = R32(p + 0x94);
    if (!mapped(inv)) return 0;
    u32 owned = R32(inv + 8), items = R32(inv + 0), n = 0;
    if (!mapped(owned & ~3u) || !mapped(items)) return 0;
    for (u32 i = 0; i < MAX_WEAPONS; i++) {
        if (!R8(owned + i)) continue;
        u32 item = R32(items + 4 * i);
        s32 ammo = mapped(item) ? (s32)((fn1)F_CARTRIDGES)(item) : 0;
        out[n].idx = (s32)i;
        out[n].ammo = ammo;
        n++;
    }
    return n;
}
static u32 g_wl_clock;                 /* (the weapon limit's clock: D.played, kept here for give) */
static s32 g_gave_idx = -1;
static u32 g_gave_at;
static void give(u32 p, s32 idx, s32 cartridges) {
    g_gave_idx = idx;   /* (our own give -- a buy, the box: past the limit it takes the other gun's place) */
    g_gave_at = g_wl_clock;
    if (!code_at(vt(p, 0x10C))) return;
    ((fn5)vt(p, 0x10C))(p, (u32)idx, (u32)(cartridges < 0 ? 0 : cartridges), 0, 0);
}

/* ---- each player's match (2026-12-21): lives, health back, perks, what the game-over screen shows */
enum { DOUBLE_TAP, JUGGERNOG, QUICK_REVIVE, STAMIN_UP, PACK_A_PUNCH, SPEED_COLA, PHD_FLOPPER, DEADSHOT, MULE_KICK,
       PERK_KINDS };   /* (Mule Kick: the weapon limit is the Xbox's -- bought, it does nothing more on the PS2) */
/* Deadshot (2026-12-23 on the PS2): the Dead Eye meter is [[character +0x36C] +0x4CC] -- the Xbox's [[+0x354] +0x4CC]: the
 * game sets its most at 0x35BD28 (0x184628 on [c +0x36C] +0x4C8, MaxNotoriety) and adds at 0x184520; +0 the tanks, +4 the most */
static const char *const PERK_NAME[PERK_KINDS] = {"Double Tap", "Juggernog", "Quick Revive", "Stamina Up", "Pack-a-Punch",
                                                  "Speed Cola", "PHD Flopper", "Deadshot", "Mule Kick"};
typedef struct {
    u32 player;
    s32 deaths;
    u8 out, down, perk[PERK_KINDS];
    u32 last_hp, hurt_at, max_base;
    u32 kills, heads;
    u32 fast_at, fast_was[3];      /* Stamina Up: the run speeds raised (their block) and what they were */
    u32 fast_pct;                  /* (by how much, %: Stamina Up's and the Pack-a-Punched weapon in hand's; 0 none) */
} Run;
#define NO_HP 0xFFFFFFFFu
static Run g_runs[4];
/* a character's run speeds (its .cr's RunSpeed +0, SideRunSpeed +0x24, ReverseRunSpeed +0x34) in its movement data
 * [[[c +0x0C] +0x10] +0x1E8] +0x84 -- the Xbox's [[body +0x14] +0x1EC] +0x84 (PCSX2 2026-12-21: Red's 4.75 / 4.75 /
 * 4.75 block, the enemies' own blocks the same way) */
static const u32 RUN_SPEEDS[3] = {0x0, 0x24, 0x34};
static u32 speed_block(u32 c) {
    u32 body = R32(c + 0x0C), m = mapped(body) ? R32(body + 0x10) : 0, o = mapped(m) ? R32(m + 0x1E8) : 0;
    return mapped(o) ? o + 0x84 : 0;
}
/* a perk's strength in percent (the machine's settings; the table's kind | percent << 16), its own default when unset */
static const u32 PERK_DEF[PERK_KINDS] = {200, 200, 200, 150, 100, 200, 100, 100, 100};
static u32 perk_pct(u32 kind);
/* percent of a float's bits: v * pct / 100 */
static u32 pct_of(u32 v, u32 pct) { return sv_fdiv(sv_fmul(v, sv_itof((s32)pct)), 0x42C80000u); }
static s32 equipped_weapon(u32 p);
static void slow_down(Run *r) {   /* Stamina Up lost: the run speeds as they were */
    r->fast_pct = 0;
    if (!r->fast_at) return;
    for (int k = 0; k < 3; k++) W32(r->fast_at + RUN_SPEEDS[k], r->fast_was[k]);
    r->fast_at = 0;
}
static Run *run_of(u32 p) {
    for (u32 i = 0; i < 4; i++)
        if (g_runs[i].player == p) return &g_runs[i];
    for (u32 i = 0; i < 4; i++)
        if (!g_runs[i].player) { g_runs[i].player = p; g_runs[i].last_hp = NO_HP; return &g_runs[i]; }
    return 0;
}
/* the zone a player's last hit struck each horde enemy (the .dam's: 0 body, 1 head ...) */
#define ZONES 16
static u32 g_zone_c[ZONES], g_zone_v[ZONES], g_zone_n;
static void zone_put(u32 c, u32 z) {
    for (u32 i = 0; i < ZONES; i++) if (g_zone_c[i] == c) { g_zone_v[i] = z; return; }
    g_zone_c[g_zone_n % ZONES] = c; g_zone_v[g_zone_n % ZONES] = z; g_zone_n++;
}
static int zone_of(u32 c) {
    for (u32 i = 0; i < ZONES; i++) if (g_zone_c[i] == c) return (int)g_zone_v[i];
    return -1;
}


/* floats as bits: horizontal distance squared between two positions (3 floats each) */
static u32 dist2(u32 a, u32 b) {
    u32 dx = sv_fsub(R32(a), R32(b)), dz = sv_fsub(R32(a + 8), R32(b + 8));
    return sv_fadd(sv_fmul(dx, dx), sv_fmul(dz, dz));
}
static u32 fabs_bits(u32 f) { return f & 0x7FFFFFFFu; }
#define F_SHOP_NEAR 0x409AE148u   /* 2.2 m squared */
#define F_PERK_NEAR 0x4023D70Au   /* 1.6 m squared */
#define F_HIGH 0x40200000u        /* 2.5 m up or down */
#define POS(c) ((c) + 0x54)       /* a character's position */

/* ---- the director */
#define ZGROUPS 32
enum { OPENING, ROUND, BREAK };
#define MAX_QUEUE 255
#define MAX_CALLED 16
static struct {
    u32 world;
    int on;
    const SurvMode *c;
    int phase, round;
    u8 queue[MAX_QUEUE];
    u32 qlen, total;
    u32 since;                     /* the phase's or the last call-in's start */
    u32 round_at;                  /* when the round being played began (its big "Round N") */
    u32 called[MAX_CALLED], called_at[MAX_CALLED], ncalled;
    s32 wallet;
    u32 played;                    /* game time while the match runs, ms */
    int map;                       /* the level's map in the mode's list (perk spots), -1 none */
    u32 shop_sent;                 /* when Square sent the shopkeeper his open command (0: none) */
    int over, left;                /* the game over: every player out of lives */
    u32 over_at;
    /* the Zombies map's windows (2026-12-21) */
    u8 zset, keeper_in;            /* this level's windows found; the keeper called in */
    u8 keeper_ok, keeper_tries;    /* it is in (seen 2 s on); times called again */
    u32 keeper_at;                 /* when it was called in (0: seen to)*/
    u32 sp_next;                   /* the next special round (0: not picked yet) */
    u8 special;                    /* the round being played is one */
    u8 zidx[MAX_ZWIN];             /* this level's windows: their entries of the table */
    u8 zup[MAX_ZWIN];              /* boards up at each */
    u32 nz;
    u32 ztorn[MAX_ZWIN];           /* when its last board came off */
    u32 zgap[MAX_ZWIN];            /* its wait before the next (1-2 s) */
    u32 kq[32], kq_n, kq_at;       /* the keeper's commands, one at a time; kq_at: when one was sent (0: none out) */
    u32 zfix_at;                   /* the last board put back */
    u32 zg[ZGROUPS];               /* a zombie's group -> its window (an index of zidx) and whether it went through */
    u8 zw[ZGROUPS], zthru[ZGROUPS];
    u32 nzg;
    u8 zdopen[MAX_ZDOOR];          /* each door / debris bought open */
    u32 nzd;                       /* this level's doors, walls, boxes (any: the buys run) */
    u32 zbuy_at, zgot_at;          /* the last purchase (one a second); when the box gave */
    u32 zgot;                      /* what it gave: its list's slot */
    u32 zbox_on, zbox_sq, zbox_i, zbox_hold;          /* the box's spun weapon offered (2026-12-23); Square held last frame */
    u32 mus_stage, mus_at, mus_hush;   /* the mode's music: 0 not begun, 1 the intro, 2 the loop on; when; the last hush */
} D;

/* a zombie's double swing's second hits waiting (second_hits, below) */
#define MAX_SECOND 8
static struct { u32 args[8]; u32 due, by, victim; } g_second[MAX_SECOND];
static u32 g_nsecond, g_in_second;
static u32 g_swing_by[MAX_SECOND], g_swing_at[MAX_SECOND];
static void reload_set(int fast);
static void rate_set(int fast);
static void push_off(int on);
static void second_hits(u32 now);
static void special_off(void);
static void perm_forget(void);
static void cut_forget(void);
static int zombie_kind(u32 c);
static void crawl_forget(void);
#define HPB_N 48
static u32 g_hpb_c[HPB_N], g_hpb_v[HPB_N];   /* each horde character's own health (cleared with the match) */
static s32 g_amb_now;
static void reset(void) {
    g_amb_now = -2;   /* (the ambience started again in the next match) */
    for (u32 i = 0; i < HPB_N; i++) g_hpb_c[i] = 0;
    reload_set(0);   /* Speed Cola's reload times back (the match is over) */
    rate_set(0);
    push_off(0);
    special_off();   /* the character's own special moves back */
    perm_forget();
    cut_forget();
    crawl_forget();
    u8 *p = (u8 *)&D;
    for (u32 i = 0; i < sizeof D; i++) p[i] = 0;
    p = (u8 *)g_inv;
    for (u32 i = 0; i < sizeof g_inv; i++) p[i] = 0;
    p = (u8 *)g_runs;
    for (u32 i = 0; i < sizeof g_runs; i++) p[i] = 0;
    g_zone_n = 0;
    for (u32 i = 0; i < ZONES; i++) g_zone_c[i] = 0;
    g_nsecond = 0;
    for (u32 i = 0; i < MAX_SECOND; i++) g_swing_by[i] = 0;
    D.map = -1;
}

static int tier_of(u32 group) {
    if (!D.c) return -1;
    for (u32 t = 0; t < D.c->ntiers && t < MAX_TIERS; t++)
        for (u32 g = 0; g < D.c->tiers[t].ngroups && g < MAX_GROUPS; g++)
            if (D.c->tiers[t].groups[g] == group) return (int)t;
    return -1;
}
static int is_called(u32 group) {
    for (u32 i = 0; i < D.ncalled; i++)
        if (D.called[i] == group) return 1;
    return 0;
}
static int group_busy(u32 group) { return is_called(group) || group_has_body(group); }

static void push(u32 tier) {
    if (D.qlen < MAX_QUEUE) D.queue[D.qlen++] = (u8)tier;
}
static int special_kind(u32 t) {   /* the mode's special round has this kind (horde type t)? */
    u32 m = D.c ? (u32)(D.c - cfg->surv) : MAX_SURV;
    return m < MAX_SURV && t < 32 && (cfg->grow[m].sp_kinds >> t & 1);
}
static void build_round(int n);
static int special_round(int n) {   /* round n is a special round: one of its first rounds picked at the match's start, then
                                     * every n after (2026-12-22, the user) */
    u32 m = D.c ? (u32)(D.c - cfg->surv) : MAX_SURV;
    if (m >= MAX_SURV || !cfg->grow[m].sp_kinds) return 0;
    if (!D.sp_next) {
        u32 nf = 0;
        while (nf < 4 && cfg->grow[m].sp_first[nf]) nf++;
        D.sp_next = nf ? cfg->grow[m].sp_first[umod(rnd(), nf)] : 5;
    }
    if (n < (int)D.sp_next) return 0;
    if (n == (int)D.sp_next) { D.sp_next += cfg->grow[m].sp_every ? cfg->grow[m].sp_every : 5; return 1; }
    return 0;
}
static void build_round(int n) {   /* its fixed enemies, its random picks (more past the last round), shuffled */
    D.qlen = 0;
    if (n > 0 && special_round(n)) {   /* only the picked kinds: as many as the round would have (or the set count) */
        u32 m = (u32)(D.c - cfg->surv), want = cfg->grow[m].sp_count, kinds[32], nk = 0;
        if (!want) { build_round(-n); want = D.qlen; D.qlen = 0; }
        for (u32 t = 0; t < D.c->ntiers && t < MAX_TIERS && t < 32; t++) if (special_kind(t)) kinds[nk++] = t;
        for (u32 i = 0; nk && i < want && i < MAX_QUEUE; i++) push(kinds[umod(rnd(), nk)]);
        D.special = 1;
        return;
    }
    if (n < 0) n = -n;
    else D.special = 0;
    u32 nr = D.c->nrounds < MAX_ROUNDS ? D.c->nrounds : MAX_ROUNDS;
    if (!nr) return;
    u32 at = (u32)(n - 1) < nr - 1 ? (u32)(n - 1) : nr - 1;
    const Round *r = &D.c->rounds[at];
    for (u32 i = 0; i < r->nfixed && i < MAX_PARTS; i++)
        for (u32 k = 0; k < (r->fixed[i] & 0xFFFF); k++) push(r->fixed[i] >> 16);
    u32 picks = r->picks + ((u32)n > nr ? ((u32)n - nr) * D.c->endless : 0), total = 0;
    for (u32 i = 0; i < r->npool && i < MAX_PARTS; i++) total += r->pool[i] & 0xFFFF;
    for (u32 p = 0; total && p < picks; p++) {
        u32 x = umod(rnd(), total);
        for (u32 i = 0; i < r->npool && i < MAX_PARTS; i++) {
            u32 w = r->pool[i] & 0xFFFF;
            if (x < w) { push(r->pool[i] >> 16); break; }
            x -= w;
        }
    }
    for (u32 i = D.qlen; i > 1; i--) {
        u32 j = umod(rnd(), i);
        u8 t = D.queue[i - 1];
        D.queue[i - 1] = D.queue[j];
        D.queue[j] = t;
    }
}

static int keep_inventory(void) { return g_keep >= 0 ? g_keep == 1 : (D.c && D.c->keep); }

static Keep *keep_of(u32 p) {
    for (u32 i = 0; i < 4; i++)
        if (g_inv[i].player == p) return &g_inv[i];
    for (u32 i = 0; i < 4; i++)
        if (!g_inv[i].player) { g_inv[i].player = p; return &g_inv[i]; }
    return 0;
}

static void keep_tick(u32 now) {   /* each player's weapons kept, given back after a respawn */
    static Held have[MAX_WEAPONS];
    u32 ps[4], np = players(ps);
    for (u32 k = 0; k < np; k++) {
        u32 p = ps[k], hp = R32(p + 0x18);
        Keep *inv = keep_of(p);
        if (!inv || !mapped(hp)) continue;
        int up = (s32)R32(hp + 0x10) > 0;   /* the game's own "down" test (its respawn prompt, 0x22EB24) */
        if (!up) {
            if (!inv->dead) say(0xDEAD, p, inv->n, 0);
            inv->dead = 1;
            inv->restore = 0;
            continue;
        }
        if (inv->dead) { inv->dead = 0; inv->restore = 1; inv->at = now; continue; }
        if (inv->restore) {
            if (now - inv->at < 500) continue;
            u32 nh = weapons(p, have), given = 0;
            for (u32 i = 0; i < inv->n; i++) {
                s32 more = inv->items[i].ammo;
                int found = 0;
                for (u32 j = 0; j < nh; j++)
                    if (have[j].idx == inv->items[i].idx) { found = 1; more = inv->items[i].ammo - have[j].ammo; }
                if (!found || more > 0) { give(p, inv->items[i].idx, more); given++; }
            }
            say(0x6157, p, given, inv->n);
            inv->restore = 0;
            inv->at = now;
        } else if (now - inv->at > 500) {
            u32 n = weapons(p, have);
            if (n) {
                for (u32 i = 0; i < n; i++) inv->items[i] = have[i];
                inv->n = n;
            }
            inv->at = now;
        }
    }
}

/* ---- the round panel, drawn with the HUD's font at the top centre */
static char g_top[48], g_sub[64];
static u8 g_options[0x100] __attribute__((aligned(16)));
static u16 g_wide[64] __attribute__((aligned(16)));

static char *put_s(char *o, const char *s) { while (*s) *o++ = *s++; *o = 0; return o; }
static char *put_n(char *o, s32 v) {
    char t[12];
    int n = 0;
    if (v < 0) { *o++ = '-'; v = -v; }
    do { t[n++] = (char)('0' + (u32)v % 10u); v = (s32)((u32)v / 10u); } while (v && n < 11);
    while (n) *o++ = t[--n];
    *o = 0;
    return o;
}
/* colours as the Xbox's (2026-12-21, the user: the PS2's text to look like the Xbox's): A B G R, PS2 alpha 0x80 */
#define C_WHITE 0x80FFFFFFu
#define C_GOLD 0x80A0D7E8u               /* the Xbox panel's 0xE8D7A0 */
#define C_RED 0x801218C8u                /* GAME OVER */
#define C_CREAM 0x80C8E1EBu
/* text in the HUD's font centred on x (x_pct: % of the screen width) */
static void draw_text(const char *s, u32 x_pct, u32 y, u32 scale_bits, u32 colour) {
    u32 font = R32(HUD_FONT);
    if (!mapped(font)) return;
    u32 n = 0;
    while (s[n] && n < 63) { g_wide[n] = (u8)s[n]; n++; }
    g_wide[n] = 0;
    ((fn1)F_TEXT_OPTIONS)((u32)g_options);
    W32(g_options, (R32(g_options) & ~6u) | 1u);   /* centred, as the loading screen's "Loading..." */
    W32(g_options + 0x18, 0);                       /* the x offset (pixels; the init puts 9999 there: off screen) */
    W32(g_options + 0x38, colour);
    u32 w = R32(SCREEN_W);
    if (w < 64 || w > 2048) w = 640;
    sv_text(font, (u32)g_wide, (u32)g_options, float_bits(w * x_pct / 100), float_bits(y), scale_bits);
}
static void draw_line(const char *s, u32 y, u32 scale_bits) { draw_text(s, 50, y, scale_bits, C_WHITE); }

/* the round as tally marks above the money, bottom right: 1-5 as strokes (the fifth across the four), past 5 its
 * number; the small line above them (Black Ops zombies' way, 2026-12-21) */
#define TALLY_X 92   /* % of the width: over the money (88 before; the user, 2026-12-21: "more right") */
static char g_mark[8];
static void tally(int round, const char *info) {
    if (info && info[0]) draw_text(info, 50, 398, 0x3F000000u, C_WHITE);   /* 0.5, bottom middle (the user, 2026-12-21) */
    if (round > 5) { put_n(g_mark, round); draw_text(g_mark, TALLY_X, 334, 0x3FA00000u, C_WHITE); return; }   /* 1.25 */
    if (round <= 0) return;
    u32 strokes = round == 5 ? 4 : (u32)round;
    for (u32 k = 0; k < strokes; k++) {   /* 3% of the width apart, centred on TALLY_X */
        g_mark[0] = 'I'; g_mark[1] = 0;
        draw_text(g_mark, TALLY_X + 3 * k - (3 * strokes - 3) / 2, 334, 0x3F800000u, C_WHITE);
    }
    if (round == 5) { g_mark[0] = '/'; g_mark[1] = 0; draw_text(g_mark, TALLY_X, 334, 0x3F866666u, C_WHITE); }   /* 1.05: their height, across all four */
}
static char g_info[48];
static void panel(u32 alive_n) {
    char *o;
    o = put_s(g_info, "Enemies ");
    o = put_n(o, (s32)(D.qlen + D.ncalled + alive_n));
    u32 p1 = R32(PLAYERS);
    Run *r = mapped(p1) ? run_of(p1) : 0;
    if (D.c->more.lives > 0 && r) {
        o = put_s(o, "   Lives ");
        put_n(o, D.c->more.lives - r->deaths > 0 ? D.c->more.lives - r->deaths : 0);
    }
    if (D.phase == ROUND) {   /* its "Round N" big and white as it starts (the PS2's own look), then the tally */
        if (D.played - D.round_at < 4000) {
            o = put_s(g_top, "Round ");
            o = put_n(o, D.round);
            if (D.special && cfg->grow[D.c - cfg->surv].sp_text[0]) { o = put_s(o, " - "); put_s(o, cfg->grow[D.c - cfg->surv].sp_text); }
            draw_text(g_top, 50, 26, 0x3F800000u, C_WHITE);
        }
        tally(D.round, g_info);
        return;
    } else {
        u32 wait = D.phase == OPENING ? D.c->opening_ms : D.c->break_ms;
        u32 gone = D.played - D.since;
        u32 left = gone >= wait ? 0 : (wait - gone + 999) / 1000;
        if (D.phase == OPENING) put_s(g_top, "Survival");
        else { o = put_s(g_top, "Round "); o = put_n(o, D.round - 1); put_s(o, " cleared"); }
        o = put_s(g_sub, "Round ");
        o = put_n(o, D.round);
        o = put_s(o, " in ");
        put_n(o, (s32)left);
    }
    draw_text(g_top, 50, 24, 0x3F400000u, C_GOLD);    /* 0.75, as the Xbox's panel */
    draw_text(g_sub, 50, 46, 0x3F0CCCCDu, C_WHITE);   /* 0.55 */
    if (D.phase == BREAK) {   /* between rounds: the lives alone */
        g_info[0] = 0;
        if (D.c->more.lives > 0 && r) { o = put_s(g_info, "Lives "); put_n(o, D.c->more.lives - r->deaths > 0 ? D.c->more.lives - r->deaths : 0); }
        tally(D.round - 1, g_info);
    }
}

/* the level's map in the mode's list: lvl_<map>2 / lvl_<map>4 (perk machines' spots) */
static int map_of(const SurvMode *c) {   /* the level's map in a mode's list, -1 none */
    if (!LEVEL_NAME || !c) return -1;
    for (u32 m = 0; m < c->more.nmaps && m < MAX_MAPS; m++) {
        const char *n = c->more.maps[m];
        u32 k = 0;
        if (R8(LEVEL_NAME) != 'l' || R8(LEVEL_NAME + 3) != '_') continue;
        while (k < MAP_LEN && n[k] && lower(R8(LEVEL_NAME + 4 + k)) == (u8)n[k]) k++;
        if ((k == MAP_LEN || !n[k]) && (R8(LEVEL_NAME + 4 + k) == '2' || R8(LEVEL_NAME + 4 + k) == '4')) return (int)m;
    }
    return -1;
}
static int level_map(void) { return map_of(D.c); }

static u32 perk_pct(u32 kind) {
    if (D.c && kind < PERK_KINDS)
        for (u32 i = 0; i < D.c->more.nperks && i < MAX_PERKS; i++)
            if ((D.c->more.perks[i].kind & 0xFFFF) == kind) {
                u32 p = D.c->more.perks[i].kind >> 16;
                if (p >= 100 && p <= 1000) return p;
            }
    return kind < PERK_KINDS ? PERK_DEF[kind] : 100;
}

/* an enemy come in: its health grown with the rounds (2026-12-22): kind 0 step % of its own more each round after the
 * first, kind 1 step more; up to round cap (0 no end) */
static void grow_health(u32 c) {
    u32 m = D.c ? (u32)(D.c - cfg->surv) : MAX_SURV, hp = R32(c + 0x18);
    if (m >= MAX_SURV || !mapped(hp)) return;
    u32 step = cfg->grow[m].step, cap = cfg->grow[m].cap;
    if (cfg->grow[m].kind == 2) {   /* Black Ops' zombie health (2026-12-23): 150 + 100 (n - 1) to round 9, then x1.1 */
        u32 n = D.round < 1 ? 1 : (u32)D.round, v;
        if (n <= 9) v = sv_itof((s32)(150 + 100 * (n - 1)));
        else { v = sv_itof(950); for (u32 i = 9; i < n && i < 200; i++) v = sv_fmul(v, 0x3F8CCCCDu); }
        if ((s32)step > 0x3F800000) v = sv_fdiv(sv_fmul(v, step), 0x42C80000u);   /* step: its strength, % (over 1) */
        u32 now_max = R32(hp + 0x14);
        W32(hp + 0x14, v);
        W32(hp + 0x10, sv_fadd(R32(hp + 0x10), sv_fsub(v, now_max)));
        return;
    }
    if ((s32)step <= 0 || D.round <= 1) return;
    u32 r = (u32)D.round;
    if (cap && r > cap) r = cap;
    u32 more = sv_fmul(step, sv_itof((s32)(r - 1)));   /* % or health */
    u32 now_max = R32(hp + 0x14), cur = R32(hp + 0x10), max = now_max, k;
    /* from its own health, the first time it came in (a slot called in again kept the last round's and grew on that,
     * 2026-12-22) */
    for (k = 0; k < HPB_N && g_hpb_c[k] && g_hpb_c[k] != c; k++) {}
    if (k < HPB_N) { if (!g_hpb_c[k]) { g_hpb_c[k] = c; g_hpb_v[k] = now_max; } max = g_hpb_v[k]; }
    u32 nmax = cfg->grow[m].kind ? sv_fadd(max, more) : sv_fadd(max, sv_fdiv(sv_fmul(max, more), 0x42C80000u));
    W32(hp + 0x14, nmax);
    W32(hp + 0x10, sv_fadd(cur, sv_fsub(nmax, now_max)));
}

/* the game over: the level's music off (2026-12-22, the user: "it doesn't stop the in game music causing both tracks to
 * overlap"): every playing stream with the music ID (124) faded in 0.3 s -- the stream manager [[0x4F7E8C]+4], its 4
 * slots from +4 every 0x2C (playing: 0x27C9A0; its sound [+8], ID byte +0x37), as the game's own 0x27D830 */
extern void sv_fade_slot(u32 slot, u32 secs);
static void hush_id(int id) {   /* every playing stream with this music ID faded in 0.3 s */
    u32 sm = R32(SOUND_MGR), st = mapped(sm) ? R32(sm + 4) : 0;
    if (!mapped(st)) return;
    for (u32 k = 0; k < 4; k++) {
        u32 slot = st + 4 + k * 0x2C, e;
        if (!((fn1)0x0027C9A0u)(slot)) continue;
        e = R32(slot + 8);
        if (!mapped(e) || (signed char)R8(e + 0x37) != id || !R32(slot + 0x1C)) continue;
        sv_fade_slot(slot, 0x3E99999Au);
    }
}
static void play_stream(s32 code) {   /* a stream of the map's list (bank 98) for no one, nowhere */
    if (code >= 0 && mapped(R32(SOUND_MGR)))
        say(0x05E, (u32)code, ((fn4)F_PLAY_SOUND)(R32(SOUND_MGR), 98, (u32)code, 0), 0);
}
/* the mode's music (2026-12-23, the user: "change or remove the looping music in game, and add round change tracks ...
 * an intro song play for the beginning of the level (not looped)"): the intro once, then the loop; the level's own music
 * (ID 124) faded every 2 s while it is replaced or off */
/* the music here: this map's own when it has some (Config.mapmusic, 2026-12-24), else the mode's */
typedef struct { s32 intro; u32 intro_ms; s32 loop, round; u32 off; } Music;
static Music mus_here(u32 m) {
    Music r = { -1, 0, -1, -1, 0 };
    if (m >= MAX_SURV) return r;
    if (D.map >= 0 && D.map < MAX_MAPS && (cfg->mapmusic[m][D.map].flags & 2)) {
        r.intro = cfg->mapmusic[m][D.map].intro; r.intro_ms = cfg->mapmusic[m][D.map].intro_ms;
        r.loop = cfg->mapmusic[m][D.map].loop; r.round = cfg->mapmusic[m][D.map].round;
        r.off = cfg->mapmusic[m][D.map].flags & 1;
        return r;
    }
    r.intro = cfg->music[m].intro; r.intro_ms = cfg->music[m].intro_ms; r.loop = cfg->music[m].loop;
    r.round = cfg->music[m].round; r.off = cfg->music[m].off;
    return r;
}
/* ambience (2026-12-24, the user: "add an ambiance option ... zone based ... when you enter areas you hear different
 * sounds"): the zone player 1 is in (the smallest), else the mode's own -- looped streams of ID 123; changed: the old one
 * faded, the new one started */
static u32 g_amb_at;
static void amb_tick(u32 now, u32 m) {
    if (g_amb_at && now - g_amb_at < 500) return;
    g_amb_at = now | 1;
    s32 want = cfg->amb_default[m];
    u32 p1 = R32(PLAYERS);
    if (mapped(p1) && D.map >= 0 && D.map < MAX_MAPS) {
        const char *mn = D.c->more.maps[D.map];
        u32 best = 0x7F7FFFFFu;
        for (u32 k = 0; k < 32; k++) {
            if (cfg->amb[k].code < 0 || !cfg->amb[k].map[0]) continue;
            int same = 1;
            for (u32 j = 0; j < 8; j++) { if (cfg->amb[k].map[j] != mn[j]) { same = 0; break; } if (!mn[j]) break; }
            if (!same) continue;
            u32 r2 = sv_fmul(cfg->amb[k].radius, cfg->amb[k].radius);
            if ((s32)sv_fsub(dist2(POS(p1), (u32)cfg->amb[k].at), r2) < 0 && (s32)cfg->amb[k].radius < (s32)best) {
                best = cfg->amb[k].radius;
                want = cfg->amb[k].code;
            }
        }
    }
    if (want == g_amb_now) return;
    if (g_amb_now >= 0) hush_id(123);
    g_amb_now = want;
    if (want >= 0) play_stream(want);
}
static void music_tick(u32 now) {
    u32 m = (u32)(D.c - cfg->surv);
    if (m >= MAX_SURV) return;
    amb_tick(now, m);
    const Music mu = mus_here(m);
    const s32 intro = mu.intro, loop = mu.loop;
    if (mu.off || loop >= 0) {   /* (a faded level music does not come back: kept under an intro alone) */
        if (!D.mus_hush || now - D.mus_hush >= 2000) { hush_id(124); D.mus_hush = now ? now : 1; }
    }
    if (D.mus_stage == 0 && now >= 600) {
        D.mus_stage = 1;
        D.mus_at = now;
        play_stream(intro);
    }
    if (D.mus_stage == 1 && now - D.mus_at >= (intro >= 0 ? mu.intro_ms + 300 : 0)) {
        D.mus_stage = 2;
        if (!mu.off) play_stream(loop);
    }
}
static void hush_music(void) {
    u32 sm = R32(SOUND_MGR), st = mapped(sm) ? R32(sm + 4) : 0;
    if (!mapped(st)) return;
    for (u32 k = 0; k < 4; k++) {
        u32 slot = st + 4 + k * 0x2C, e;
        if (!((fn1)0x0027C9A0u)(slot)) continue;
        e = R32(slot + 8);
        if (!mapped(e) || (signed char)R8(e + 0x37) != 124 || !R32(slot + 0x1C)) continue;
        sv_fade_slot(slot, 0x3E99999Au);
        say(0x0E1F, k, 0, 0);
    }
}

static int deadeye_add(u32 p, u32 tanks) {   /* Dead Eye tanks (float bits) added, kept within 0 .. its most */
    u32 rec = R32(p + 0x36C), m = mapped(rec) ? R32(rec + 0x4CC) : 0;
    if (!mapped(m)) return 0;
    u32 v = R32(m), mx = R32(m + 4);
    if ((s32)mx <= 0 || mx > 0x42C80000u) mx = 0x40400000u;   /* (3 tanks when it reads oddly) */
    u32 nv = sv_fadd(v, tanks);
    if ((s32)nv < 0) nv = 0;
    if ((s32)nv > (s32)mx) nv = mx;   /* positive floats order as their bits */
    W32(m, nv);
    return nv != v;
}

/* each player: lives, health back after a while unhurt, Juggernog */
static void players_tick(u32 now) {
    u32 ps[4], np = players(ps);
    const More *mo = &D.c->more;
    for (u32 k = 0; k < np; k++) {
        u32 p = ps[k], hp = R32(p + 0x18);
        Run *r = run_of(p);
        if (!r || !mapped(hp)) continue;
        u32 cur = R32(hp + 0x10), max = R32(hp + 0x14);
        if ((s32)cur <= 0) {
            if (!r->down) {
                r->down = 1;
                r->deaths++;
                for (u32 i = 0; i < PERK_KINDS; i++) r->perk[i] = 0;   /* perks are lost with a life */
                slow_down(r);
                r->max_base = 0;
                if (mo->lives > 0 && r->deaths >= mo->lives) r->out = 1;
                say(0xD1E0, p, (u32)r->deaths, r->out);
            }
            r->last_hp = NO_HP;
            continue;
        }
        r->down = 0;
        if (r->perk[JUGGERNOG]) {   /* its health times the perk's strength (twice) */
            if (!r->max_base) r->max_base = max;
            u32 more = pct_of(r->max_base, perk_pct(JUGGERNOG));
            if (max < more) {
                W32(hp + 0x14, more);
                cur = sv_fadd(cur, sv_fsub(more, max));
                W32(hp + 0x10, cur);
                max = more;
            }
        }
        {   /* Stamina Up: 1.5 times the run speeds; a Pack-a-Punched weapon in hand: its move speed (2026-12-23) */
            u32 want = r->perk[STAMIN_UP] ? perk_pct(STAMIN_UP) : 100;
            if (D.c->pap.n) {
                s32 held = equipped_weapon(p);
                for (u32 i = 0; i < D.c->pap.n && i < MAX_PAP; i++) {
                    u32 sp10 = D.c->pap.w[i].cartridges >> 24;
                    if (held >= 0 && D.c->pap.w[i].to == (u32)held && sp10 && sp10 != 10) { want = want * sp10 / 10; break; }
                }
            }
            if (want == 100) want = 0;
            if (want != r->fast_pct) {
                slow_down(r);
                u32 b = want ? speed_block(p) : 0;
                if (b) {
                    for (int k = 0; k < 3; k++) {
                        r->fast_was[k] = R32(b + RUN_SPEEDS[k]);
                        W32(b + RUN_SPEEDS[k], pct_of(r->fast_was[k], want));
                    }
                    r->fast_at = b;
                    r->fast_pct = want;
                    say(0x5BED, p, b, want);
                }
            }
        }
        if (r->perk[DEADSHOT]) {   /* Deadshot: Dead Eye comes back slowly (its tanks a second) */
            u32 m = (u32)(D.c - cfg->surv);
            if (m < MAX_SURV && (s32)cfg->grow[m].ds_refill > 0) deadeye_add(p, sv_fmul(cfg->grow[m].ds_refill, R32(FRAME_TIME)));
        }
        if (r->last_hp != NO_HP && cur < r->last_hp) r->hurt_at = now;   /* positive floats order as their bits */
        u32 delay = mo->regen_delay_ms, rate = mo->regen_rate;
        if (r->perk[QUICK_REVIVE]) { u32 q = perk_pct(QUICK_REVIVE); delay = delay * 100 / q; rate = pct_of(rate, q); }
        if (rate && cur < max && now - r->hurt_at >= delay) {
            cur = sv_fadd(cur, sv_fmul(rate, R32(FRAME_TIME)));
            if (cur > max) cur = max;
            W32(hp + 0x10, cur);
        }
        r->last_hp = cur;
    }
}

static char g_prompt[64];

/* ---- the Zombies map's windows (the Xbox's ZombieWindows): the keeper in once, its commands one at a time; a zombie
 * at its window's outside tears a board off every 2 s, and the window bare, crawls through; player 1 inside holds Square
 * to put one back ($10 a board, one a second) */
#define F_TEAR_NEAR 0x4023D70Au   /* 1.6 m squared */
#define HAMMER_BANK 3             /* a board put back: the weapons' bank (every match), "knife twang in WOOD" */
#define HAMMER_CODE 274
#define F_FIX_NEAR 0x404F5C29u    /* 1.8 m squared */
#define F_FIX_HIGH 0x40000000u    /* 2 m up or down */
static u32 g_zfix[32], g_zfix_n;   /* Restart Level: the boards to put back (the match's state is wiped twice) */
static int g_buying;   /* a purchase being paid for: the money may go down */
static void kq_push(u32 cmd) { if (cmd && D.kq_n < 32) D.kq[D.kq_n++] = cmd; }
static void zset(void) {   /* this level's windows (the mode's table has every map's) */
    const Zomb *z = &D.c->zomb;
    D.zset = 1;
    D.nz = 0;
    for (u32 i = 0; i < g_zfix_n; i++) kq_push(g_zfix[i]);
    g_zfix_n = 0;
    if (!z->keeper || D.map < 0) return;
    for (u32 i = 0; i < z->nwin && i < MAX_ZWIN; i++)
        if (z->win[i].map == (u32)D.map) {
            D.zidx[D.nz] = (u8)i;
            D.zup[D.nz] = (u8)(z->win[i].boards > MAX_BOARDS ? MAX_BOARDS : z->win[i].boards);
            D.nz++;
        }
    D.nzd = 0;
    for (u32 i = 0; i < z->ndoor && i < MAX_ZDOOR; i++) if (z->door[i].map == (u32)D.map) D.nzd++;
    for (u32 i = 0; i < z->nwall && i < MAX_ZWALL; i++) if (z->wall[i].map == (u32)D.map) D.nzd++;
    for (u32 i = 0; i < z->nbox && i < MAX_ZBOX; i++) if (z->box[i].map == (u32)D.map) D.nzd++;
    say(0x2B00, (u32)D.map, D.nz, D.nzd);
}
/* a window's zombies can come: it is behind no door, or its door is open */
static int zwin_open(u32 w) {
    s32 dr = D.c->zomb.win[D.zidx[w]].door;
    return dr < 0 || dr >= MAX_ZDOOR || D.zdopen[dr];
}

static int zg_slot(u32 g) {   /* its entry (a new one if none) */
    for (u32 i = 0; i < D.nzg; i++) if (D.zg[i] == g) return (int)i;
    if (D.nzg >= ZGROUPS) return -1;
    D.zg[D.nzg] = g;
    return (int)D.nzg++;
}
/* a zombie kind's slot called in: at one of this level's windows' spawns (0: not one of them) */
static int zombie_call(u32 g, u32 t) {
    const Zomb *z = &D.c->zomb;
    if (!D.zset) zset();
    if (!D.nz || t >= 32 || !(z->tiers & (1u << t))) return 0;
    u32 open = 0, w = 0;
    for (u32 i = 0; i < D.nz; i++) open += zwin_open(i) ? 1 : 0;
    if (open) {   /* one of the open ones (a window behind a closed door gets none) */
        u32 pick = umod(rnd(), open);
        for (u32 i = 0; i < D.nz; i++) if (zwin_open(i)) { if (!pick) { w = i; break; } pick--; }
    } else {
        w = umod(rnd(), D.nz);
    }
    int e = zg_slot(g);
    if (e < 0) return 0;
    deliver_group(g, z->win[D.zidx[w]].cue);
    D.zw[e] = (u8)w;
    D.zthru[e] = 0;
    say(0x2B01, g, w, 0);
    return 1;
}
static void zbuy_tick(u32 now, int up, u32 p1);
static void zwin_tick(u32 now, int up, u32 p1) {
    const Zomb *z = &D.c->zomb;
    if (!D.zset) zset();
    if (!D.nz && !D.nzd) return;
    zbuy_tick(now, up, p1);
    if (!D.keeper_in) { deliver_group(z->keeper, CALL_IN); D.keeper_in = 1; D.keeper_at = now | 1; say(0x2B02, D.nz, 0, 0); }
    /* is it in, 2 s on? called again if not (Restart Level puts everyone back a moment after the director starts over:
     * its first call went nowhere and no board came down, 2026-12-22); its commands held until it is */
    if (D.keeper_at && now - D.keeper_at > 2000) {
        D.keeper_at = 0;
        D.keeper_ok = group_has_body(z->keeper);
        if (!D.keeper_ok && D.keeper_tries < 6) { D.keeper_in = 0; D.keeper_tries++; }
    }
    if (D.kq_at && now - D.kq_at > 300) { deliver_group(z->keeper, 0); D.kq_at = 0; }   /* one, then nothing 0.3 s on */
    else if (!D.kq_at && D.kq_n && D.keeper_ok) {
        deliver_group(z->keeper, D.kq[0]);
        for (u32 i = 1; i < D.kq_n; i++) D.kq[i - 1] = D.kq[i];
        D.kq_n--;
        D.kq_at = now | 1;
    }
    for (u32 e = 0; e < D.nzg; e++) {   /* the zombies at their windows */
        if (D.zthru[e] || D.zw[e] >= D.nz) continue;
        u32 w = D.zw[e], n = 0;
        const ZWin *win = &z->win[D.zidx[w]];
        for (u32 c = first_char(); mapped(c) && n < 512; c = NEXT_CHAR(c), n++) {
            if (R32(c + 0xCC) != D.zg[e] || !alive(c) || dist2(POS(c), (u32)win->out) > F_TEAR_NEAR) continue;
            if (D.zup[w]) {
                if (!D.ztorn[w] || now - D.ztorn[w] >= D.zgap[w]) {   /* a board every 1-2 s, each wait at random */
                    D.zgap[w] = 1000 + umod(rnd(), 1000);
                    D.zup[w]--;
                    kq_push(win->tear[D.zup[w]]);
                    D.ztorn[w] = now | 1;
                    say(0x2B03, w, D.zup[w], 0);
                }
            } else {
                deliver_group(D.zg[e], z->crawl);
                D.zthru[e] = 1;
                say(0x2B04, w, D.zg[e], 0);
            }
            break;
        }
    }
    if (!up) return;
    int held = (R32(PAD1_HELD) & PAD_SQUARE) != 0;
    for (u32 w = 0; w < D.nz; w++) {   /* player 1 inside a window with a board down */
        const ZWin *win = &z->win[D.zidx[w]];
        if (D.zup[w] >= win->boards || D.zup[w] >= MAX_BOARDS) continue;
        if (dist2(POS(p1), (u32)win->in) > F_FIX_NEAR || fabs_bits(sv_fsub(R32(POS(p1) + 4), win->in[1])) > F_FIX_HIGH) continue;
        put_s(g_prompt, "Hold \xBD to Repair");   /* the font's Square button icon (the game's own shop prompts') */
        if (held && (!D.zfix_at || now - D.zfix_at >= 1000)) {
            kq_push(win->fix[D.zup[w]]);
            D.zup[w]++;
            D.zfix_at = now | 1;
            add_money(p1, 10);
            if (mapped(R32(SOUND_MGR))) ((fn4)F_PLAY_SOUND)(R32(SOUND_MGR), HAMMER_BANK, HAMMER_CODE, 0);   /* a hammer on wood */
            say(0x2B05, w, D.zup[w], 0);
        }
        break;
    }
}

/* a Zombies map's buys for player 1 (the Xbox's ZombieBuys): a door / debris bought open (its keeper clears it), a wall
 * buy's weapon (then its ammo), the mystery box's random weapon -- hold Square beside it */
#define F_DOOR_NEAR 0x409AE148u   /* 2.2 m squared */
#define F_WALL_NEAR 0x4023D70Au   /* 1.6 m squared */
#define F_BOX_NEAR 0x404F5C29u    /* 1.8 m squared */
static int pay(u32 p, u32 price) {
    s32 have = code_at(vt(p, 0x16C)) ? (s32)((fn2)vt(p, 0x16C))(p, 0) : 0;
    if (have < (s32)price) { say(0x2B10, price, (u32)have, 0); return 0; }
    g_buying = 1;
    add_money(p, -(s32)price);
    g_buying = 0;
    return 1;
}
static int near_at(u32 p, const u32 *at, u32 near) {
    return dist2(POS(p), (u32)at) <= near && fabs_bits(sv_fsub(R32(POS(p) + 4), at[1])) <= F_HIGH;
}
/* the gun shown over the Mystery Box (2026-12-24, as the Xbox's BoxShow): a real pickup of that gun -- 0x393488, the drop a
 * dying character makes (a0 3x4 matrix, a1 type 8 = a weapon by name, a2 the name; f12 / f13 0: sv_pickup). Its matrix is
 * at +0x20 (place +0x44) and the one its tick copies back over it at +0x50; +0x0C in use, +0x10 type, +0xF0 the name; put
 * out by clearing +0x0C and +0x14: the pickups' tick (0x393A4C) frees it. Weapons: 0x410 bytes each from [0x79FD84]
 * ([0x79FD80] of them), the name first. Moved each frame: turning, rising in the spin, sinking back in the offer. */
extern u32 sv_pickup(u32 m, u32 type, u32 name);
static void take_weapon(u32 p, s32 idx);
#define BOXW_WT_NOW(w) ((u32)D.round < BOXW_FROM(w) ? 0u : BOXW_WT(w))   /* (none before its "from round") */
static u32 sin_turn(u32 a);
static u32 g_bshow, g_bshow_w = 0xFFFFFFFFu, g_bshow_m[12];
u32 sv_test_box;                    /* (tests over PINE: 1 = the box spun; 2 = spun with its gun 2 m beside player 1) */
static u32 g_test_at[3];
static u32 wname(u32 w) { u32 base = R32(0x79FD84); return mapped(base) && w < R32(0x79FD80) ? base + w * 0x410 : 0; }
static int bshow_ok(void) {
    u32 o = g_bshow, n = wname(g_bshow_w);
    if (!mapped(o) || !R8(o + 0xC) || R32(o + 0x10) != 8 || !n) return 0;
    for (u32 i = 0; i < 31; i++) {
        if (R8(o + 0xF0 + i) != R8(n + i)) return 0;
        if (!R8(n + i)) break;
    }
    return 1;
}
static void bshow_out(void) {
    if (bshow_ok()) { R8(g_bshow + 0xC) = 0; W32(g_bshow + 0x14, 0); }
    g_bshow = 0;
    g_bshow_w = 0xFFFFFFFFu;
}
static int owns_w(u32 p, u32 w) { return code_at(vt(p, 0x14C)) && ((((fn2)vt(p, 0x14C))(p, w)) & 0xFF); }
static u32 g_bshow_had;   /* (the player owned the shown gun before it was shown) */
static void bshow(u32 w, const u32 *at, u32 up, u32 now) {
    u32 p1 = R32(PLAYERS);
    if (g_bshow && !bshow_ok() && mapped(p1)) {
        /* walked into and collected (2026-12-24, the user: "get rid of the walking into the weapon to pick it up ... you
         * must hold square"): taken back -- shown again below */
        if (!g_bshow_had && owns_w(p1, g_bshow_w)) { take_weapon(p1, (s32)g_bshow_w); g_gave_idx = -1; say(0x2B16, g_bshow_w, 0, 0); }
        g_bshow = 0;
    }
    u32 n = wname(w);
    if (!n) { bshow_out(); return; }
    u32 turn = (now * 21) & 0xFFFF;   /* (about 2 radians a second) */
    u32 sn = sin_turn(turn), c = sin_turn((turn + 0x4000) & 0xFFFF);
    u32 *m = g_bshow_m;
    m[0] = c; m[1] = 0; m[2] = sn ^ 0x80000000u;
    m[3] = 0; m[4] = 0x3F800000u; m[5] = 0;
    m[6] = sn; m[7] = 0; m[8] = c;
    m[9] = at[0]; m[10] = sv_fadd(at[1], up); m[11] = at[2];
    if (g_bshow_w != w || !bshow_ok()) {
        bshow_out();
        g_bshow_had = mapped(p1) && owns_w(p1, w);
        u32 o = sv_pickup((u32)m, 8, n);
        if (!mapped(o)) return;
        g_bshow = o;
        g_bshow_w = w;
        say(0x2B15, w, o, 0);
    }
    for (u32 i = 0; i < 12; i++) { W32(g_bshow + 0x20 + i * 4, m[i]); W32(g_bshow + 0x50 + i * 4, m[i]); }
}
static void zbuy_tick(u32 now, int up, u32 p1) {
    const Zomb *z = &D.c->zomb;
    if (!D.nzd || !up) return;
    int go = (R32(PAD1_HELD) & PAD_SQUARE) && (!D.zbuy_at || now - D.zbuy_at >= 1000);
    char *o;
    /* the box's spin, then its offer (2026-12-23, the user: "after spun ... on a timer for you to choose if you want it"):
     * 3 s of names, then "Press Square to take <weapon> (n)" for 9 s beside the box; not taken, it is gone */
    {
        u32 sq = (R32(PAD1_HELD) & PAD_SQUARE) != 0;
        D.zbox_sq = sq;
        if (sv_test_box && z->nbox && z->nboxw) {
            u32 nw = z->nboxw < MAX_BOXW ? z->nboxw : MAX_BOXW;
            D.zgot = umod(rnd(), nw);
            D.zbox_on = 1;
            D.zgot_at = now | 1;
            D.zbox_i = 0;
            if (sv_test_box == 2) { g_test_at[0] = sv_fadd(R32(POS(p1)), 0x40000000u); g_test_at[1] = R32(POS(p1) + 4); g_test_at[2] = R32(POS(p1) + 8); }
            else g_test_at[0] = g_test_at[1] = g_test_at[2] = 0;
            sv_test_box = 0;
            say(0x2B13, D.zgot, BOXW_IDX(z->boxw[D.zgot]), 9);
            return;   /* (looked at from the next frame: now - (now | 1) would be -1 here) */
        }
        if (D.zbox_on && D.zgot < MAX_BOXW) {
            u32 t = now - D.zgot_at, nw = z->nboxw < MAX_BOXW ? z->nboxw : MAX_BOXW;
            const u32 *bat = (g_test_at[0] || g_test_at[2]) ? g_test_at : z->box[D.zbox_i < MAX_ZBOX ? D.zbox_i : 0].at;
            if (t < 3000) {
                u32 show = t > 2600 || !nw ? D.zgot : umod((t / 150) * 7, nw);
                u32 gun = t > 2600 || !nw ? D.zgot : umod((t / 300) * 7, nw);   /* (the gun turns over slower) */
                o = put_s(g_prompt, "Mystery Box: ");
                put_s(o, z->boxlabel[show]);
                bshow(BOXW_IDX(z->boxw[gun]), bat, sv_fadd(0x3F19999Au, sv_fmul(sv_itof((s32)t), 0x3951B717u)), now);
                return;
            }
            if (t >= 12000) { D.zbox_on = 0; bshow_out(); g_test_at[0] = g_test_at[2] = 0; say(0x2B14, D.zgot, 0, 0); }
            else {
                bshow(BOXW_IDX(z->boxw[D.zgot]), bat, sv_fsub(0x3F99999Au, sv_fmul(sv_itof((s32)(t - 3000)), 0x38A31CA0u)), now);
                int near = 0;
                for (u32 i = 0; i < z->nbox && i < MAX_ZBOX; i++)
                    if (z->box[i].map == (u32)D.map && near_at(p1, z->box[i].at, F_BOX_NEAR)) near = 1;
                if (near) {
                    o = put_s(g_prompt, "Hold \xBD to take ");
                    o = put_s(o, z->boxlabel[D.zgot]);
                    o = put_s(o, " (");
                    o = put_n(o, (s32)((12000 - t) / 1000 + 1));
                    put_s(o, ")");
                    if (sq && !D.zbox_hold) D.zbox_hold = now | 1;
                    if (!sq) D.zbox_hold = 0;
                    if (sq && D.zbox_hold && now - D.zbox_hold >= 500 && t > 3300) {   /* held half a second */
                        D.zbox_hold = 0;
                        bshow_out();
                        give(p1, (s32)BOXW_IDX(z->boxw[D.zgot]), (s32)BOXW_CART(z->boxw[D.zgot]));
                        D.zbox_on = 0;
                        D.zbuy_at = now | 1;
                        say(0x2B13, D.zgot, BOXW_IDX(z->boxw[D.zgot]), 1);
                    }
                    return;
                }
            }
        }
    }
    for (u32 i = 0; i < z->ndoor && i < MAX_ZDOOR; i++) {
        const ZDoor *dr = &z->door[i];
        if (dr->map != (u32)D.map || D.zdopen[i] || !dr->open || !near_at(p1, dr->at, F_DOOR_NEAR)) continue;
        o = put_s(g_prompt, dr->debris ? "Hold \xBD to Clear ($" : "Hold \xBD to Open ($");
        o = put_n(o, (s32)dr->price);
        put_s(o, ")");
        if (go && pay(p1, dr->price)) {
            D.zdopen[i] = 1;
            kq_push(dr->open);
            D.zbuy_at = now | 1;
            say(0x2B11, i, dr->price, 0);
        }
        return;
    }
    for (u32 i = 0; i < z->nwall && i < MAX_ZWALL; i++) {
        const ZWall *wb = &z->wall[i];
        if (wb->map != (u32)D.map || !near_at(p1, wb->at, F_WALL_NEAR)) continue;
        int owned = code_at(vt(p1, 0x14C)) && wb->weapon >= 0 && ((((fn2)vt(p1, 0x14C))(p1, (u32)wb->weapon)) & 0xFF);
        o = put_s(g_prompt, "Hold \xBD for ");
        o = put_s(o, wb->label);
        o = put_s(o, owned ? " ammo ($" : " ($");
        o = put_n(o, (s32)(owned ? wb->ammo : wb->price));
        put_s(o, ")");
        if (go && pay(p1, owned ? wb->ammo : wb->price)) {
            give(p1, wb->weapon, (s32)wb->cartridges);
            D.zbuy_at = now | 1;
            say(0x2B12, i, (u32)wb->weapon, (u32)owned);
        }
        return;
    }
    for (u32 i = 0; i < z->nbox && i < MAX_ZBOX; i++) {
        const ZBox *bx = &z->box[i];
        if (bx->map != (u32)D.map || !z->nboxw || !near_at(p1, bx->at, F_BOX_NEAR)) continue;
        o = put_s(g_prompt, "Hold \xBD for the Mystery Box ($");
        o = put_n(o, (s32)z->box_price);
        put_s(o, ")");
        if (go && pay(p1, z->box_price)) {
            u32 nw = z->nboxw < MAX_BOXW ? z->nboxw : MAX_BOXW, all = 0, k = 0;   /* by weight: boxw = index | weight << 16 */
            for (u32 j = 0; j < nw; j++) all += BOXW_WT_NOW(z->boxw[j]);
            if (all) {
                u32 roll = umod(rnd(), all);
                for (u32 j = 0; j < nw; j++) {
                    u32 wt = BOXW_WT_NOW(z->boxw[j]);
                    if (roll < wt) { k = j; break; }
                    roll -= wt;
                }
            } else {
                k = umod(rnd(), nw);
            }
            D.zgot = k;   /* (offered after the spin, above) */
            D.zbox_i = i;
            D.zbox_on = 1;
            D.zgot_at = now | 1;
            D.zbuy_at = now | 1;
            say(0x2B13, k, BOXW_IDX(z->boxw[k]), 0);
        }
        return;
    }
}

/* the weapon in player 1's hand (2026-12-23, the user: "make it look for the currently equipped weapon"): as the game's
 * own 0x1AC9F8 (the Xbox's 0x232520) -- the holder [[character +0xC] +0x80], its slot +0x4C (-1: +0x48), owned while
 * [[holder +0x20] +8] + slot is not 0; a slot is the weapon's place in the rack. Not known: the one last fired. */
static s32 g_ammo_was[MAX_WEAPONS];
static s32 g_inhand = -1;
static Held g_held[MAX_WEAPONS];
static s32 equipped_weapon(u32 p) {
    u32 body = R32(p + 0x0C), h = mapped(body) ? R32(body + 0x80) : 0;
    if (!mapped(h)) return -1;
    s32 slot = (s32)R32(h + 0x4C);
    if (slot == -1) slot = (s32)R32(h + 0x48);
    u32 inv = R32(h + 0x20), n = R32(0x0079FD80u), own = mapped(inv) ? R32(inv + 8) : 0;   /* (GUN_COUNT) */
    if (slot < 0 || (u32)slot >= n || n > 96 || !mapped(own)) return -1;
    return *(volatile u8 *)(own + (u32)slot) ? slot : -1;
}
static void inhand_tick(u32 p1) {
    static s32 now_ammo[MAX_WEAPONS];
    for (u32 i = 0; i < MAX_WEAPONS; i++) now_ammo[i] = -1;
    u32 n = weapons(p1, g_held);
    for (u32 i = 0; i < n; i++)
        if (g_held[i].idx >= 0 && g_held[i].idx < MAX_WEAPONS) now_ammo[g_held[i].idx] = g_held[i].ammo;
    s32 fired = -1;
    for (u32 i = 0; i < MAX_WEAPONS; i++) {
        if (now_ammo[i] >= 0 && g_ammo_was[i] > now_ammo[i]) fired = (s32)i;
        g_ammo_was[i] = now_ammo[i];
    }
    s32 eq = equipped_weapon(p1);
    static s32 was_eq = -2;
    if (eq != was_eq) { say(0x1A4D, (u32)eq, (u32)fired, 0); was_eq = eq; }
    if (eq >= 0) g_inhand = eq;
    else if (fired >= 0) g_inhand = fired;
}
static int owns(u32 p, u32 idx) {
    return code_at(vt(p, 0x14C)) && ((((fn2)vt(p, 0x14C))(p, idx)) & 0xFF) != 0;
}
/* at the Pack-a-Punch machine: its prompt; Square buys -> 1 when the press was used */
static int pay(u32 p, u32 price);
static int pap_at(u32 p1, u32 price, int pressed) {
    const Pap *pp = &D.c->pap;
    const PapW *pick = 0;
    /* the weapon in hand only (the one last fired), 2026-12-22, the user: "Pack a punch should only try to upgrade the
     * weapon held in hand" -- it picked another one it could */
    for (u32 i = 0; i < pp->n && i < MAX_PAP; i++) {
        const PapW *w = &pp->w[i];
        if ((s32)w->from == g_inhand && owns(p1, w->from) && !owns(p1, w->to)) pick = w;
    }
    char *o;
    if (!pick) {
        put_s(g_prompt, g_inhand < 0 ? "Pack-a-Punch: hold the weapon to upgrade" : "Pack-a-Punch: this weapon can't be upgraded");
        return 0;
    }
    o = put_s(g_prompt, "Press \xBD to Pack-a-Punch ");
    o = put_s(o, pick->label);
    o = put_s(o, " ($");
    o = put_n(o, (s32)price);
    put_s(o, ")");
    if (!pressed) return 0;
    if (pay(p1, price)) {
        give(p1, pick->to, (s32)(pick->cartridges & 0xFFFFFFu));   /* (the old one is kept: taking it away is not proven on the PS2) */
        say(0x9A90, pick->from, pick->to, pick->cartridges & 0xFFFFFFu);
    }
    return 1;
}
/* fully automatic: fire held with a Pack-a-Punched weapon set so in hand -- the game sees it let go every other frame */
#define PAD_FIRE 0x0008u   /* R1 */
static void autofire_tick(void) {
    static u32 frame;
    frame++;
    if (g_inhand < 0) return;
    const Pap *pp = &D.c->pap;
    for (u32 i = 0; i < pp->n && i < MAX_PAP; i++)
        if ((s32)pp->w[i].to == g_inhand && (pp->w[i].autofire & 1)) {
            u32 held = R32(PAD1_HELD);
            if ((held & PAD_FIRE) && (frame & 2)) W32(PAD1_HELD, held & ~PAD_FIRE);
            return;
        }
}
/* Speed Cola: every weapon's reload time divided by its strength while player 1 has it (the weapon table is the
 * game's, so the horde's too). The ReloadTime field is found by the Studio's values (Config.reload): one offset in the
 * 1040-byte records where every listed weapon has its own -- none found, nothing is changed */
#define GUN_COUNT 0x0079FD80u
#define GUN_RACK 0x0079FD84u
#define GUN_SIZE 1040u
static s32 g_reload_off = -2;    /* -2 not looked for, -1 not found */
static u32 g_reload_was[64];
static u8 g_reload_fast;
static void reload_find(void) {
    u32 n = R32(GUN_COUNT), rack = R32(GUN_RACK), checks = 0;
    g_reload_off = -1;
    if (!mapped(rack) || n == 0 || n > 64) return;
    for (u32 i = 0; i < n; i++) if (cfg->reload[i]) checks++;
    if (checks < 5) return;
    s32 found = -1;
    for (u32 o = 32; o + 4 <= GUN_SIZE; o += 4) {
        u32 ok = 1;
        for (u32 i = 0; i < n && ok; i++) if (cfg->reload[i] && R32(rack + i * GUN_SIZE + o) != cfg->reload[i]) ok = 0;
        if (!ok) continue;
        if (found >= 0) { say(0x5C01, (u32)found, o, 0); return; }   /* two fit: not sure, nothing changed */
        found = (s32)o;
    }
    g_reload_off = found;
    say(0x5C00, (u32)found, n, checks);
}
static void reload_set(int fast) {
    if (fast == g_reload_fast) return;
    if (g_reload_off == -2) reload_find();
    if (g_reload_off < 0) return;
    u32 n = R32(GUN_COUNT), rack = R32(GUN_RACK);
    if (!mapped(rack) || n > 64) return;
    for (u32 i = 0; i < n; i++) {
        u32 a = rack + i * GUN_SIZE + (u32)g_reload_off;
        if (fast) { g_reload_was[i] = R32(a); W32(a, sv_fdiv(sv_fmul(g_reload_was[i], 0x42C80000u), sv_itof((s32)perk_pct(SPEED_COLA)))); }
        else W32(a, g_reload_was[i]);
    }
    g_reload_fast = (u8)fast;
    say(0x5C02, (u32)fast, n, 0);
}

/* Double Tap's fire rate (2026-12-22): while player 1 has it every weapon's CyclicRate times the rate, PullDelay /
 * FireDelay that much shorter -- as on the Xbox (its parser: CyclicRate +0x4C, ReloadTime +0x80, PullDelay +0x88,
 * FireDelay +0x98), found here from the ReloadTime field's place */
static u32 g_rate_was[64][4];
static u8 g_rate_fast;
static void rate_set(int fast) {
    if (fast == g_rate_fast) return;
    if (g_reload_off == -2) reload_find();
    if (g_reload_off < 0) return;
    u32 n = R32(GUN_COUNT), rack = R32(GUN_RACK), m = D.c ? (u32)(D.c - cfg->surv) : MAX_SURV;
    if (!mapped(rack) || n > 64 || m >= MAX_SURV) return;
    u32 rate = cfg->grow[m].dt_rate;
    if (fast && (s32)rate <= 0x3F800000) return;   /* x1 or less: nothing */
    /* (+0x50: the time between shots, 1 / CyclicRate worked out as the weapon is read -- what firing goes by) */
    static const s32 rel[4] = {0x4C - 0x80, 0x50 - 0x80, 0x88 - 0x80, 0x98 - 0x80};
    for (u32 i = 0; i < n; i++)
        for (u32 k = 0; k < 4; k++) {
            u32 a = rack + i * GUN_SIZE + (u32)(g_reload_off + rel[k]);
            if (fast) { g_rate_was[i][k] = R32(a); W32(a, k == 0 ? sv_fmul(g_rate_was[i][k], rate) : sv_fdiv(g_rate_was[i][k], rate)); }
            else W32(a, g_rate_was[i][k]);
        }
    g_rate_fast = (u8)fast;
    say(0x5C03, (u32)fast, rate, 0);
}

/* zombies can't be shoved aside (2026-12-22): the players' type's MoverData CollisionAttenuation (+0x2C: how hard it
 * pushes others, Xbox rig) 0 on a Zombies map, put back after. The MoverData: the type's pointer (the Xbox's +0xB4)
 * found by its values -- PushDecay (+0x30) above 0, BumpAngle (+0x34) 40, CollisionAttenuation 0 or 1 */
#define MAX_PUSH 4
static u32 g_push_md[MAX_PUSH], g_push_was[MAX_PUSH], g_push_n;
static u32 mover_data(u32 type) {
    for (u32 o = 0; o < 0x400; o += 4) {
        u32 q = R32(type + o);
        if (!mapped(q) || (q & 3)) continue;
        u32 ca = R32(q + 0x2C), pd = R32(q + 0x30);
        if (R32(q + 0x34) == 0x42200000u && (ca == 0 || ca == 0x3F800000u) && (s32)pd > 0 && pd <= 0x447A0000u) return q;
    }
    return 0;
}
static void push_off(int on) {
    if (!on) {
        for (u32 i = 0; i < g_push_n; i++) W32(g_push_md[i] + 0x2C, g_push_was[i]);
        if (g_push_n) say(0x9050, g_push_n, 0, 0);
        g_push_n = 0;
        return;
    }
    u32 ps[4], np = players(ps);
    for (u32 k = 0; k < np && g_push_n < MAX_PUSH; k++) {
        u32 ty = R32(ps[k] + 0x20), md = mapped(ty) ? mover_data(ty) : 0, dup = 0;
        if (!md) continue;
        for (u32 i = 0; i < g_push_n; i++) if (g_push_md[i] == md) dup = 1;
        if (dup) continue;
        g_push_md[g_push_n] = md;
        g_push_was[g_push_n++] = R32(md + 0x2C);
        W32(md + 0x2C, 0);
        say(0x9051, ps[k], md, 0);
    }
}

/* a Pack-a-Punched weapon's special moves: while it is in hand player 1's character type has them as its own
 * NormalSpecialMove (+0x2B4) / MeleeSpecialMove (+0x274), 64-byte names the game looks the move up by when it is used
 * (the character's type at +0x20, as the Xbox's); its own put back otherwise */
static u32 g_sp_type;
static char g_sp_was[2][64];
static u8 g_sp_on;
static void sp_write(u32 at, const char *name) {
    u32 i = 0;
    for (; name[i] && i < 63; i++) W8(at + i, (u8)name[i]);
    W8(at + i, 0);
}
/* the real fire rate (2026-12-23): the next shot waits for the character's FIRE CLIP, played at its .msd AimData
 * FireMultiplier[weapon class] (+0x93C; 0x41DF40 reads it) -- 0x1F18F8 hands it to the clip player 0x1F4FE8 (f12 the
 * speed, a0 the aim controller, [[a0 +0x18] +0x174] its character; Xbox 0x26286A, [[this +0x1C] +0x168]). The hook's
 * three calls come here first: a player's speed times Double Tap's rate and the in-hand Pack-a-Punched weapon's. */
u32 sv_fire_speed(u32 ctrl) {
    u32 x = 0x3F800000u;
    if (!mapped(ctrl)) return x;
    u32 h = R32(ctrl + 0x18), c = mapped(h) ? R32(h + 0x174) : 0, p[4];
    if (!mapped(c)) return x;
    {   /* the weapon's own fire rate (Weapons tab, 2026-12-23): whoever holds it, any mode */
        s32 eq = equipped_weapon(c);
        if (eq >= 0 && eq < 64 && cfg->wx[eq][0] && cfg->wx[eq][0] != 10)
            x = sv_fdiv(float_bits(cfg->wx[eq][0]), float_bits(10));
    }
    if (!D.on || !D.c || !is_player(c)) return x;
    Run *r = run_of(c);
    u32 m = (u32)(D.c - cfg->surv);
    if (r && r->perk[DOUBLE_TAP] && !r->out && m < MAX_SURV && (s32)cfg->grow[m].dt_rate > 0x3F800000)
        x = sv_fmul(x, cfg->grow[m].dt_rate);
    if (players(p) && p[0] == c && g_inhand >= 0) {
        const Pap *pp = &D.c->pap;
        for (u32 i = 0; i < pp->n && i < MAX_PAP; i++)
            if ((s32)pp->w[i].to == g_inhand && pp->w[i].rate10 > 10)
                x = sv_fmul(x, sv_fdiv(float_bits(pp->w[i].rate10), float_bits(10)));
    }
    return x;
}
static void special_tick(u32 p1) {
    u32 type = R32(p1 + 0x20);
    if (!mapped(type)) return;
    const PapW *w = 0;
    const Pap *pp = &D.c->pap;
    for (u32 i = 0; i < pp->n && i < MAX_PAP; i++)
        if ((s32)pp->w[i].to == g_inhand && (pp->w[i].special || pp->w[i].melee)) w = &pp->w[i];
    if (g_sp_on && (g_sp_type != type || !w)) {   /* put the character's own back */
        if (mapped(g_sp_type)) { sp_write(g_sp_type + 0x2B4, g_sp_was[0]); sp_write(g_sp_type + 0x274, g_sp_was[1]); }
        g_sp_on = 0;
        say(0x5D01, g_sp_type, 0, 0);
    }
    if (!w || g_sp_on) return;
    for (u32 k = 0; k < 63; k++) { g_sp_was[0][k] = (char)R8(type + 0x2B4 + k); g_sp_was[1][k] = (char)R8(type + 0x274 + k); }
    g_sp_was[0][63] = g_sp_was[1][63] = 0;
    if (w->special && w->special <= 48) sp_write(type + 0x2B4, cfg->spnames[w->special - 1]);
    if (w->melee && w->melee <= 48) sp_write(type + 0x274, cfg->spnames[w->melee - 1]);
    g_sp_type = type;
    g_sp_on = 1;
    say(0x5D00, type, w->special, w->melee);
}
static void special_off(void) {
    if (g_sp_on && mapped(g_sp_type)) { sp_write(g_sp_type + 0x2B4, g_sp_was[0]); sp_write(g_sp_type + 0x274, g_sp_was[1]); }
    g_sp_on = 0;
}

/* Permanent deadeye (2026-12-23 on the PS2; PapW.autofire bit 2): the weapon's timed upgrade always on while in hand.
 * 0x35A400(character, move name) starts one (the Xbox's 0x139010): [[c +0xC] +0x278] the running one, c +0x33D set while
 * it runs; started again whenever it is not running, the Dead Eye meter put back as it was; ended as the game ends one
 * (0x35A434): 0x3A0608([0x4FA664], it), then its [[it +0x10] +0x2C](it) */
static u32 g_perm_obj, g_perm_char, g_perm_at;
static u8 g_perm_sp;
static char g_perm_name[40];
static void perm_off(void) {
    u32 p = g_perm_char, body = mapped(p) ? R32(p + 0x0C) : 0;
    if (mapped(body) && g_perm_obj && R32(body + 0x278) == g_perm_obj && R8(p + 0x33D)) {
        ((fn2)0x003A0608u)(R32(0x004FA664u), g_perm_obj);
        u32 vt = R32(g_perm_obj + 0x10);
        if (mapped(vt) && code_at(R32(vt + 0x2C))) ((fn1)R32(vt + 0x2C))(g_perm_obj);
        W32(body + 0x278, 0);
        W8(p + 0x33D, 0);
    }
    if (g_perm_sp) say(0x9E10, g_perm_sp, 0, 0);
    g_perm_obj = g_perm_char = 0;
    g_perm_sp = 0;
}
static void perm_forget(void) { g_perm_obj = g_perm_char = 0; g_perm_sp = 0; }   /* (the match over: nothing called) */
static void perm_tick(u32 p1) {
    const PapW *w = 0;
    const Pap *pp = &D.c->pap;
    for (u32 i = 0; i < pp->n && i < MAX_PAP; i++)   /* (flag 16: its ability always ready -- the meter kept full in hand) */
        if ((s32)pp->w[i].to == g_inhand && (pp->w[i].autofire & 16)) {
            u32 rf = R32(p1 + 0x36C), mf = mapped(rf) ? R32(rf + 0x4CC) : 0;
            if (mapped(mf) && (s32)R32(mf + 4) > 0 && R32(mf + 4) < 0x42C80000u) W32(mf, R32(mf + 4));
        }
    for (u32 i = 0; i < pp->n && i < MAX_PAP; i++)
        if ((s32)pp->w[i].to == g_inhand && pp->w[i].constant && pp->w[i].constant <= 48) w = &pp->w[i];
    if (g_perm_sp && (!w || g_perm_char != p1 || w->constant != g_perm_sp)) perm_off();
    u32 body = mapped(p1) ? R32(p1 + 0x0C) : 0;
    if (!w || !mapped(body)) return;
    if (R8(p1 + 0x33D) && R32(body + 0x278)) return;   /* running: the flag and the upgrade's object (the flag can outlive it) */
    {   /* (the Dead Eye button's move in use -- its meter going down -- is not cut off by starting this one) */
        static u32 meter_last = 0xFFFFFFFFu, drop_at = 0;
        u32 r0 = R32(p1 + 0x36C), m0 = mapped(r0) ? R32(r0 + 0x4CC) : 0;
        if (mapped(m0)) {
            u32 cur = R32(m0);
            /* (the meter never below 0: a float's bits go up with it -- lower by more than a hair = dropped) */
            if (meter_last != 0xFFFFFFFFu && cur < 0x80000000u && cur + 0x1000u < meter_last) drop_at = D.played;
            meter_last = cur;
        }
        if (D.played - drop_at < 1000) return;
    }
    if (D.played - g_perm_at < 500) return;
    g_perm_at = D.played;
    const char *nm = cfg->spnames[w->constant - 1];
    u32 k = 0;
    for (; k < 39 && nm[k]; k++) g_perm_name[k] = nm[k];
    g_perm_name[k] = 0;
    u32 rec = R32(p1 + 0x36C), m = mapped(rec) ? R32(rec + 0x4CC) : 0, was = mapped(m) ? R32(m) : 0;
    ((fn2)0x0035A400u)(p1, (u32)g_perm_name);
    if (mapped(m)) W32(m, was);   /* (it took no Dead Eye) */
    g_perm_obj = R32(body + 0x278);
    g_perm_char = p1;
    if (g_perm_sp != w->constant) say(0x9E11, w->constant, g_perm_obj, 0);
    g_perm_sp = w->constant;
}

/* the ammo display's rounds (2026-12-23, the Xbox's HudRoundsStep): 0x16D7D0 draws a round's picture per round in the
 * clip, x (its matrix's [sp +0x44]) on by f25 each -- past 12 a round goes back to the first's x, a row higher, so a big
 * clip stacks in rows of 12 instead of running across the screen. n: the rounds drawn so far; sp the loop's. */
void sv_rounds_step(u32 n, u32 sp, u32 step) {
    static u32 x0, y0;
    if (n == 1) { x0 = R32(sp + 0x44); y0 = R32(sp + 0x48); }
    if (!n || n % 12) return;
    W32(sp + 0x44, sv_fsub(x0, step));   /* (the loop adds the step next) */
    W32(sp + 0x48, sv_fsub(y0, sv_fmul(sv_fmul(step, 0x40200000u), sv_itof((s32)(n / 12)))));   /* 2.5 steps a row up (PCSX2: 1.8 overlapped) */
}

/* Lock Blast's most marks (Abilities tab, 2026-12-23 on the PS2): the gun's rounds 0x366B90 gave, raised to the setting
 * (12 at most: the game's mark slots) -- its five calls come here */
u32 sv_lockmax(u32 rounds) {
    s32 n = (s32)cfg->lockmax, r = (s32)rounds;
    if (n <= 0 || r <= 0) return rounds;
    if (r < n) r = n;
    if (r > 12) r = 12;
    return (u32)r;
}

/* dismemberment (2026-12-23 on the PS2; the Xbox's SurvivalCutBones): a character's skeleton [[c +0xC] +8] -- +0 its
 * definition (byte 0 the bone count, [+8] its bones' records, 0xB0 each, the name first: a bone's number is its
 * record's), +4 the local records (0x50 each: a 3x3, then the place), +8 the world ones (0x30). 0x140E80 solves it (its
 * one call 0x1CEAB4 comes to sv_cut_bones first): a lost bone's 3x3 shrunk to nothing, and with it all below it */
#define MAX_CUT 24
static u32 g_cut_skel[MAX_CUT], g_cut_lo[MAX_CUT], g_cut_hi[MAX_CUT], g_ncut;
static u32 g_cut_at[MAX_CUT];   /* (when it was cut, D.played) */
#define MAX_UP 64
static u32 g_up_c[MAX_UP], g_nup, g_up_at;   /* (uncut_risen: the horde's characters, up or not last time) */
static u8 g_up_v[MAX_UP];
static u32 skel_of(u32 c) {
    u32 body = mapped(c) ? R32(c + 0x0C) : 0;
    return mapped(body) ? R32(body + 8) : 0;
}
static u32 g_nfire;
static u32 g_wl_seq, g_wl_at;
static u8 g_wl_seeded;
static s32 g_wl_offer = -1;
static void cut_forget(void) { g_ncut = 0; g_nup = 0; g_up_at = 0; g_nfire = 0; g_wl_seeded = 0; g_wl_seq = 0; g_wl_at = 0; g_wl_offer = -1; }   /* (with the crawlers' lists: crawl_forget) */
static s32 bone_of(u32 skel, const char *name) {
    u32 def = mapped(skel) ? R32(skel) : 0, recs = mapped(def) ? R32(def + 8) : 0;
    if (!mapped(recs)) return -1;
    u32 n = R8(def);
    for (u32 k = 0; k < n && k < 64; k++) {
        u32 r = recs + 0xB0 * k, j = 0;
        while (j < 20 && name[j] && R8(r + j) == (u8)name[j]) j++;
        if (!name[j] && !R8(r + j)) return (s32)k;
    }
    return -1;
}
static void cut_bone(u32 c, const char *name) {
    {   /* (a kind whose "Dismemberment" box is unticked: whole -- Tier.reward bit 30) */
        int t = D.c ? tier_of(R32(c + 0xCC)) : -1;
        if (t >= 0 && (D.c->tiers[t].reward & 0x40000000u)) return;
    }
    u32 sk = skel_of(c);
    s32 b = bone_of(sk, name);
    if (b < 0) return;
    u32 i = 0;
    for (; i < g_ncut; i++) if (g_cut_skel[i] == sk) break;
    if (i == g_ncut) {
        if (g_ncut >= MAX_CUT) return;
        g_cut_skel[i] = sk; g_cut_lo[i] = g_cut_hi[i] = 0; g_ncut++;
    }
    if (b < 32) g_cut_lo[i] |= 1u << b; else g_cut_hi[i] |= 1u << (b - 32);
    g_cut_at[i] = D.played;
    say(0xC077, c, (u32)b, 0);
}
static void uncut(u32 c) {   /* a zombie called in again: whole */
    u32 sk = skel_of(c);
    for (u32 i = 0; i < g_ncut; i++)
        if (g_cut_skel[i] == sk) { g_ncut--; g_cut_skel[i] = g_cut_skel[g_ncut]; g_cut_lo[i] = g_cut_lo[g_ncut]; g_cut_hi[i] = g_cut_hi[g_ncut]; g_cut_at[i] = g_cut_at[g_ncut]; return; }
}
/* a horde character just come up (no body / dead -> alive): cuts on its skeleton older than 0.3 s go (2026-12-23, the user:
 * "Zombies still seem able to spawn in with no heads" -- its body came after the call-in's uncut, on a beheaded one's
 * skeleton) -- ten times a second */
static void uncut_risen(u32 now) {
    if (!g_ncut || (g_up_at && now - g_up_at < 100)) return;
    g_up_at = now | 1;
    for (u32 c = first_char(), n = 0; mapped(c) && n < 512; c = NEXT_CHAR(c), n++) {
        if (tier_of(R32(c + 0xCC)) < 0) continue;
        u32 k = 0;
        for (; k < g_nup; k++) if (g_up_c[k] == c) break;
        if (k == g_nup) { if (g_nup >= MAX_UP) continue; g_up_c[k] = c; g_up_v[k] = 0; g_nup++; }
        u8 up = mapped(R32(c + 0x0C)) && alive(c);
        if (up && !g_up_v[k]) {
            u32 sk = skel_of(c);
            for (u32 i = 0; i < g_ncut; i++)
                if (g_cut_skel[i] == sk && D.played - g_cut_at[i] > 300) {
                    g_ncut--; g_cut_skel[i] = g_cut_skel[g_ncut]; g_cut_lo[i] = g_cut_lo[g_ncut];
                    g_cut_hi[i] = g_cut_hi[g_ncut]; g_cut_at[i] = g_cut_at[g_ncut];
                    say(0xC078, c, 0, 0);
                    break;
                }
        }
        g_up_v[k] = up;
    }
}
static int dismember_pct(void) {   /* this mode's arm-shot chance; -1: limbs never come off */
    u32 m = D.c ? (u32)(D.c - cfg->surv) : MAX_SURV;
    return m < MAX_SURV && cfg->dismember[m] != 0xFF ? (int)cfg->dismember[m] : -1;
}
/* fire among the horde (2026-12-23, the user: "only allow one zombie to chain off fire to up to 5 other zombies (chained
 * zombies shouldn't catch others on fire)"): the game's set-on-fire 0x333FA0 (a0 the fire manager, a1 its description:
 * +0x28 the character) asks here first. A zombie catching fire with no burning one near is a spreader (5 to light); one
 * lit near a spreader with some left is chained to it; near burning ones with none left it does not catch. -> 1: no fire */
#define MAX_FIRE 32
static u32 g_fire_c[MAX_FIRE], g_fire_at[MAX_FIRE];
static signed char g_fire_left[MAX_FIRE];   /* a spreader's lights left; -1 chained */
u32 sv_ignite(u32 desc) {
    if (!D.on || !D.c || !mapped(desc)) return 0;
    u32 c = R32(desc + 0x28);
    if (!mapped(c) || tier_of(R32(c + 0xCC)) < 0) return 0;   /* (a player, the keeper ...: as the game does) */
    u32 now = D.played;
    for (u32 i = 0; i < g_nfire;)   /* (burnt out: 8 s) */
        if (now - g_fire_at[i] > 8000) { g_nfire--; g_fire_c[i] = g_fire_c[g_nfire]; g_fire_at[i] = g_fire_at[g_nfire]; g_fire_left[i] = g_fire_left[g_nfire]; }
        else i++;
    s32 best = -1, any = -1;
    for (u32 i = 0; i < g_nfire; i++) {
        if (g_fire_c[i] == c) return 0;   /* (already burning: the game's own) */
        if (!mapped(g_fire_c[i]) || dist2(POS(c), POS(g_fire_c[i])) > 0x41100000u) continue;   /* 3 m */
        any = (s32)i;
        if (g_fire_left[i] > 0 && best < 0) best = (s32)i;
    }
    if (best < 0 && any >= 0) { say(0xF1E0, c, 0, 0); return 1; }
    if (g_nfire >= MAX_FIRE) return 0;
    u32 k = g_nfire++;
    g_fire_c[k] = c; g_fire_at[k] = now;
    if (best >= 0) { g_fire_left[best]--; g_fire_left[k] = -1; }
    else g_fire_left[k] = 5;
    say(0xF1E1, c, best >= 0 ? 1u : 0u, 0);
    return 0;
}

u32 sv_cut_dbg[4];   /* (tests: calls, the last skeleton, matches, -) */
void sv_cut_bones(u32 skel) {
    sv_cut_dbg[0]++;
    sv_cut_dbg[1] = skel;
    if (!g_ncut) return;
    for (u32 i = 0; i < g_ncut; i++) {
        if (g_cut_skel[i] != skel) continue;
        sv_cut_dbg[2]++;
        u32 loc = R32(skel + 4), n = R8(R32(skel));
        for (u32 b = 0; b < n && b < 64; b++) {
            if (!((b < 32 ? g_cut_lo[i] >> b : g_cut_hi[i] >> (b - 32)) & 1)) continue;
            u32 m = loc + 0x50 * b;
            for (u32 k = 0; k < 0x24; k += 4) W32(m + k, 0);
            W32(m, 0x3A83126Fu); W32(m + 0x10, 0x3A83126Fu); W32(m + 0x20, 0x3A83126Fu);   /* 0.001 */
        }
        return;
    }
}

/* a character moved (2026-12-23 on the PS2; the Xbox's MoveChar): its matrix (c +0x30: the place at +0x54 / +0x5C)
 * by dx / dz, and the game's own per-character world shift 0x269C08([c +0xC], &-move) so its mover, physics and AI
 * follow (the noclip's way) */
static void move_char(u32 c, u32 dx, u32 dz) {
    static u32 vec[4] __attribute__((aligned(16)));
    u32 parts = mapped(c) ? R32(c + 0x0C) : 0;
    if (!mapped(parts)) return;
    W32(c + 0x54, sv_fadd(R32(c + 0x54), dx));
    W32(c + 0x5C, sv_fadd(R32(c + 0x5C), dz));
    vec[0] = dx ^ 0x80000000u; vec[1] = 0; vec[2] = dz ^ 0x80000000u; vec[3] = 0;
    ((fn2)0x00269C08u)(parts, (u32)vec);
}
static int flt(u32 a, u32 b) { return (s32)sv_fsub(a, b) < 0; }   /* a < b (floats) */
static u32 fmul(u32 a, u32 b) { return sv_fmul(a, b); }
static u32 flen(u32 x, u32 z) { return sv_fsqrt(sv_fadd(fmul(x, x), fmul(z, z))); }

/* zombies hold their ground (2026-12-23 on the PS2; the Xbox's HoldGround): a zombie within 1.2 m of a player keeps
 * only its own step toward him (none inside 0.85 m) -- any shove undone; the player kept off it (0.9 m) by undoing only
 * his own step into it (no push through walls when cornered); zombies nearer than 0.7 m eased apart 2 cm a frame */
#define MAX_HG 32
static u32 g_hg_c[MAX_HG], g_hg_x[MAX_HG], g_hg_z[MAX_HG], g_hg_n;
static u32 g_hp_c[4], g_hp_x[4], g_hp_z[4], g_hp_n;
static void hold_ground(void) {
    u32 zs[MAX_HG], nz = 0, ps[4], np = players(ps), n = 0;
    for (u32 c = first_char(); mapped(c) && n < 512 && nz < MAX_HG; c = NEXT_CHAR(c), n++)
        if (zombie_kind(c) && alive(c)) zs[nz++] = c;
    static u32 said;
    for (u32 i = 0; i < nz; i++) {
        u32 z = zs[i], ax = R32(z + 0x54), az = R32(z + 0x5C), k = 0;
        for (; k < g_hg_n; k++) if (g_hg_c[k] == z) break;
        if (k == g_hg_n) continue;
        for (u32 q = 0; q < np; q++) {
            u32 p = ps[q], bx = R32(p + 0x54), bz = R32(p + 0x5C);
            u32 dx = sv_fsub(ax, bx), dz = sv_fsub(az, bz), dist = flen(dx, dz);
            if (flt(0x3F99999Au, dist) || flt(dist, 0x3C23D70Au)) continue;   /* (1.2 m, 0.01 m) */
            dx = sv_fdiv(dx, dist); dz = sv_fdiv(dz, dist);
            u32 mx = sv_fsub(ax, g_hg_x[k]), mz = sv_fsub(az, g_hg_z[k]);
            u32 toward = sv_fadd(fmul(mx, dx), fmul(mz, dz));
            if (!flt(toward, 0) || flt(dist, 0x3F59999Au)) toward = 0;   /* its own step at him kept (none inside 0.85 m) */
            u32 ux = sv_fsub(mx, fmul(toward, dx)), uz = sv_fsub(mz, fmul(toward, dz)), un = flen(ux, uz);
            if (flt(un, 0x3B449BA6u) || flt(0x3F000000u, un)) continue;   /* (none, or a knock far off: as it is) */
            move_char(z, ux ^ 0x80000000u, uz ^ 0x80000000u);
            ax = sv_fsub(ax, ux); az = sv_fsub(az, uz);
            u32 px = sv_fsub(ax, bx), pz = sv_fsub(az, bz), pd = flen(px, pz), w = 0;
            for (; w < g_hp_n; w++) if (g_hp_c[w] == p) break;
            if (flt(pd, 0x3F666666u) && w < g_hp_n) {   /* 0.9 m: his own step into it undone */
                u32 wx = sv_fsub(ax, g_hp_x[w]), wz = sv_fsub(az, g_hp_z[w]);
                u32 sx = sv_fsub(g_hp_x[w], bx), sz = sv_fsub(g_hp_z[w], bz), step = flen(sx, sz);
                if (flt(pd, flen(wx, wz)) && flt(0x3B03126Fu, step) && flt(step, 0x3F000000u)) move_char(p, sx, sz);
            }
            if (said++ < 8) say(0x60D0, z, un, 0);
        }
    }
    for (u32 i = 0; i < nz; i++)   /* apart from each other */
        for (u32 j = i + 1; j < nz; j++) {
            u32 dx = sv_fsub(R32(zs[i] + 0x54), R32(zs[j] + 0x54)), dz = sv_fsub(R32(zs[i] + 0x5C), R32(zs[j] + 0x5C));
            u32 d = flen(dx, dz);
            if (flt(0x3F333333u, d)) continue;   /* (0.7 m) */
            if (flt(d, 0x3C23D70Au)) { dx = 0x3F800000u; dz = 0; d = 0x3F800000u; }
            u32 sx = fmul(sv_fdiv(dx, d), 0x3CA3D70Au), sz = fmul(sv_fdiv(dz, d), 0x3CA3D70Au);   /* 2 cm */
            move_char(zs[i], sx, sz);
            move_char(zs[j], sx ^ 0x80000000u, sz ^ 0x80000000u);
        }
    g_hg_n = nz;
    for (u32 i = 0; i < nz; i++) { g_hg_c[i] = zs[i]; g_hg_x[i] = R32(zs[i] + 0x54); g_hg_z[i] = R32(zs[i] + 0x5C); }
    g_hp_n = np;
    for (u32 q = 0; q < np; q++) { g_hp_c[q] = ps[q]; g_hp_x[q] = R32(ps[q] + 0x54); g_hp_z[q] = R32(ps[q] + 0x5C); }
}

/* crawlers (2026-12-23 on the PS2; the Xbox's CrawlerTick): a zombie a player's explosive hurt and left alive is put out
 * of the way (no killer, no pay, its body moved off) and one of the mode's crawling kind called in, moved to where it
 * stood once it is up (1.2 s: its spawn first), with the health it had left */
#define MAX_BLAST 8
static u32 g_blast_c[MAX_BLAST], g_blast_at[MAX_BLAST], g_nblast;
typedef struct { u32 group, x, y, z, hp, since; } CrawlPend;
static CrawlPend g_crawl[4];
static u32 g_ncrawl;
static void crawl_forget(void) { g_nblast = g_ncrawl = 0; }
static int crawler_tier(void) {
    u32 m = D.c ? (u32)(D.c - cfg->surv) : MAX_SURV;
    return m < MAX_SURV && cfg->crawler[m] != 0xFF && cfg->crawler[m] < D.c->ntiers ? (int)cfg->crawler[m] : -1;
}
static void blasted(u32 victim) {   /* a player's explosive hit it (sv_hit) */
    {   /* (a kind whose "Crawler" box is unticked: never one -- Tier.reward bit 31) */
        int t = tier_of(R32(victim + 0xCC));
        if (t >= 0 && (D.c->tiers[t].reward & 0x80000000u)) return;
    }
    for (u32 i = 0; i < g_nblast; i++) if (g_blast_c[i] == victim) return;
    if (g_nblast < MAX_BLAST) { g_blast_c[g_nblast] = victim; g_blast_at[g_nblast] = D.played; g_nblast++; }
}
static void crawler_tick(u32 now) {
    for (u32 i = 0; i < g_ncrawl;) {
        CrawlPend *c = &g_crawl[i];
        u32 up = 0, n = 0;
        for (u32 ch = first_char(); mapped(ch) && n < 512; ch = NEXT_CHAR(ch), n++)
            if (R32(ch + 0xCC) == c->group && alive(ch)) up = ch;
        if (up && now - c->since > 1200) {
            move_char(up, sv_fsub(c->x, R32(up + 0x54)), sv_fsub(c->z, R32(up + 0x5C)));
            u32 hp = R32(up + 0x18);
            if (mapped(hp) && (s32)c->hp > 0) W32(hp + 0x10, flt(R32(hp + 0x14), c->hp) ? R32(hp + 0x14) : c->hp);
            if (dismember_pct() >= 0) { cut_bone(up, "knee_l"); cut_bone(up, "knee_r"); }
            say(0xC2A1, up, c->hp, 0);
            g_crawl[i] = g_crawl[--g_ncrawl];
            continue;
        }
        if (now - c->since > 6000) { g_crawl[i] = g_crawl[--g_ncrawl]; continue; }
        i++;
    }
    int ct = crawler_tier();
    for (u32 i = 0; i < g_nblast;) {
        u32 z = g_blast_c[i];
        if (now - g_blast_at[i] < 150) { i++; continue; }   /* (the blast's damage done first) */
        g_blast_c[i] = g_blast_c[g_nblast - 1]; g_blast_at[i] = g_blast_at[g_nblast - 1]; g_nblast--;
        int t = mapped(z) ? tier_of(R32(z + 0xCC)) : -1;
        if (ct < 0 || t < 0 || t == ct || !zombie_kind(z) || !alive(z) || g_ncrawl >= 4 || D.ncalled >= MAX_CALLED) continue;
        const Tier *tr = &D.c->tiers[ct];
        u32 free = 0;
        for (u32 k = 0; k < tr->ngroups && k < MAX_GROUPS && !free; k++) if (!group_busy(tr->groups[k])) free = tr->groups[k];
        u32 hp = R32(z + 0x18);
        if (!free || !mapped(hp)) { say(0xC2A0, z, 0, 0); continue; }
        CrawlPend *c = &g_crawl[g_ncrawl++];
        c->group = free; c->since = now; c->hp = R32(hp + 0x10);
        c->x = R32(z + 0x54); c->y = R32(z + 0x58); c->z = R32(z + 0x5C);
        for (u32 ch = first_char(), n = 0; mapped(ch) && n < 512; ch = NEXT_CHAR(ch), n++) if (R32(ch + 0xCC) == free) uncut(ch);
        deliver_group(free, CALL_IN);
        D.called[D.ncalled] = free; D.called_at[D.ncalled] = now; D.ncalled++;
        W32(hp + 0x10, 0);   /* the zombie: down with no killer (no pay), its body moved away */
        move_char(z, 0x43C80000u, 0x43C80000u);   /* (400 m) */
        say(0xC2A2, z, c->hp, free);
    }
}

/* the perks player 1 has: a badge each above the ammo (letters in the perk's colour) */
static void perk_badges(Run *r) {
    static const char *const TAG[PERK_KINDS] = {"DT", "JUG", "QR", "SU", "", "SC", "PHD", "DS"};
    static const u32 COL[PERK_KINDS] = {0x8020C0F0u, 0x803030E0u, 0x80FFA040u, 0x80208CFFu, 0, 0x8040D040u, 0x80E050B0u, 0x80909090u};   /* amber, red, blue, orange, green */
    u32 x = 6;
    for (u32 k = 0; k < PERK_KINDS; k++) {
        if (!r->perk[k] || !TAG[k][0]) continue;
        draw_text(TAG[k], x, 318, 0x3F333333u, COL[k]);   /* 0.7 */
        x += 6;
    }
}

/* the store's Square beside the shopkeeper; the perk machines' Square at their spots */
static u8 g_sq_was;
/* the weapon limit on the PS2 (2026-12-23, the user: "2 primaries, and a throwable ... Mule Kick ... up to 3 primaries
 * and all throwables ... when full on weapons, ask to swap"): as the Xbox's, but the gun IN HAND is never taken away (the
 * PS2's put-in-hand is not known): a gun bought when full takes the other gun's place; one picked up is put aside and
 * offered for the other ("Press Square to swap your other gun", 8 s); a throwable past the limit puts out the oldest.
 * Taken away: give weapon vt+0x10C(index, 0, 1, 0) -- the Xbox's take-away (its remove flag) */
static u32 g_wl_order[MAX_WEAPONS], g_wl_until;
static s32 g_wl_offer_ammo;
static void take_weapon(u32 p, s32 idx) {
    if (idx < 0 || !code_at(vt(p, 0x10C))) return;
    ((fn5)vt(p, 0x10C))(p, (u32)idx, 0, 1, 0);
    say(0x7A4E, (u32)idx, owns(p, (u32)idx), 0);
}
static int wl_gun(s32 i) { return i >= 0 && i < 64 && (cfg->wkind[i] & 4); }
static int wl_thrown(s32 i) { return i >= 0 && i < 64 && (cfg->wkind[i] & 8); }
static void wlimit_tick(u32 now, u32 p1, int *pressed) {
    u32 m = (u32)(D.c - cfg->surv);
    if (m >= MAX_SURV || !cfg->wlimit[m][0] || !mapped(p1)) return;
    g_wl_clock = now;
    Run *r = run_of(p1);
    if (!r || r->down) { g_wl_offer = -1; return; }
    int mule = r->perk[MULE_KICK] != 0;
    u32 glim = mule ? (cfg->wlimit[m][2] > cfg->wlimit[m][0] ? cfg->wlimit[m][2] : cfg->wlimit[m][0]) : cfg->wlimit[m][0];
    u32 tlim = mule ? 99 : cfg->wlimit[m][1];
    if (g_wl_offer >= 0) {
        if (now > g_wl_until) g_wl_offer = -1;
        else if (!g_prompt[0]) {
            put_s(g_prompt, "Press \xBD to swap your other gun for the one picked up");
            if (*pressed) {
                *pressed = 0;
                s32 in = equipped_weapon(p1), other = -1;
                u32 best = 0xFFFFFFFFu;
                for (s32 i = 0; i < MAX_WEAPONS; i++)
                    if (g_wl_order[i] && wl_gun(i) && i != in && g_wl_order[i] < best) { best = g_wl_order[i]; other = i; }
                if (other >= 0) take_weapon(p1, other);
                s32 got = g_wl_offer;
                g_wl_offer = -1;
                give(p1, got, g_wl_offer_ammo > 0 ? g_wl_offer_ammo : 1);
                g_gave_idx = -1;   /* (not a buy) */
                say(0x7A4F, (u32)other, (u32)got, 0);
            }
        }
    }
    if (g_wl_at && now - g_wl_at < 150) return;
    g_wl_at = now | 1;
    Held h[MAX_WEAPONS];
    u32 n = weapons(p1, h);
    u8 have[MAX_WEAPONS];
    for (u32 i = 0; i < MAX_WEAPONS; i++) have[i] = 0;
    for (u32 k = 0; k < n; k++) if (h[k].idx >= 0 && h[k].idx < MAX_WEAPONS) have[h[k].idx] = 1;
    s32 in = equipped_weapon(p1);
    if (!g_wl_seeded) {   /* what the player starts with: the one in hand first; past the limit put away */
        g_wl_seeded = 1;
        for (u32 i = 0; i < MAX_WEAPONS; i++) g_wl_order[i] = 0;
        if (in >= 0 && in < MAX_WEAPONS && have[in]) g_wl_order[in] = ++g_wl_seq;
        for (u32 i = 0; i < MAX_WEAPONS; i++) if (have[i] && !g_wl_order[i]) g_wl_order[i] = ++g_wl_seq;
        u32 ng = 0, nt = 0;
        {
            u32 cg = 0, ct = 0;
            for (s32 i = 0; i < MAX_WEAPONS; i++) if (have[i]) { if (wl_gun(i)) cg++; else if (wl_thrown(i)) ct++; }
            say(0x7A40, cg | (ct << 8) | (n << 16), (u32)in, glim | (tlim << 8));
        }
        for (u32 s2 = 1; s2 <= g_wl_seq; s2++)
            for (s32 i = 0; i < MAX_WEAPONS; i++) {
                if (g_wl_order[i] != s2) continue;
                if ((wl_gun(i) && ++ng > glim) || (wl_thrown(i) && ++nt > tlim)) { take_weapon(p1, i); g_wl_order[i] = 0; }
            }
        return;
    }
    for (u32 i = 0; i < MAX_WEAPONS; i++) {
        if (!have[i]) g_wl_order[i] = 0;
        else if (!g_wl_order[i]) g_wl_order[i] = ++g_wl_seq;
    }
    if (g_gave_idx >= 0 && g_gave_idx < MAX_WEAPONS && have[g_gave_idx] && now - g_gave_at < 3000)
        g_wl_order[g_gave_idx] = ++g_wl_seq;   /* (one our own code just gave is the newest) */
    for (int guard = 0; guard < 4; guard++) {
        u32 ng = 0, newest_o = 0, oldest_o = 0xFFFFFFFFu;
        s32 newest = -1, oldest = -1;
        for (s32 i = 0; i < MAX_WEAPONS; i++) {
            if (!g_wl_order[i] || !wl_gun(i)) continue;
            ng++;
            if (g_wl_order[i] > newest_o) { newest_o = g_wl_order[i]; newest = i; }
        }
        if (ng <= glim || newest < 0) break;
        for (s32 i = 0; i < MAX_WEAPONS; i++)
            if (g_wl_order[i] && wl_gun(i) && i != newest && i != in && g_wl_order[i] < oldest_o) { oldest_o = g_wl_order[i]; oldest = i; }
        if (newest == g_gave_idx && now - g_gave_at < 3000) {   /* ours: the other gun goes */
            if (oldest < 0) break;
            take_weapon(p1, oldest);
            g_wl_order[oldest] = 0;
        } else if (newest != in) {   /* picked up: put aside, offered */
            g_wl_offer = newest;
            g_wl_offer_ammo = 0;
            for (u32 k = 0; k < n; k++) if (h[k].idx == newest) g_wl_offer_ammo = h[k].ammo;
            g_wl_until = now + 8000;
            take_weapon(p1, newest);
            g_wl_order[newest] = 0;
        } else break;
    }
    for (int guard = 0; guard < 4; guard++) {
        u32 nt = 0, oldest_o = 0xFFFFFFFFu;
        s32 oldest = -1;
        for (s32 i = 0; i < MAX_WEAPONS; i++) {
            if (!g_wl_order[i] || !wl_thrown(i)) continue;
            nt++;
            if (i != in && g_wl_order[i] < oldest_o) { oldest_o = g_wl_order[i]; oldest = i; }
        }
        if (nt <= tlim || oldest < 0) break;
        take_weapon(p1, oldest);
        g_wl_order[oldest] = 0;
    }
}
static void prompts_tick(u32 now) {
    u32 held = R32(PAD1_HELD), sq = (held & PAD_SQUARE) != 0;
    int pressed = sq && !g_sq_was;
    g_sq_was = (u8)sq;
    g_prompt[0] = 0;
    u32 p1 = R32(PLAYERS);
    Run *r1 = mapped(p1) ? run_of(p1) : 0;
    int up = r1 && alive(p1) && !r1->out;
    const More *mo = &D.c->more;
    if (D.c->shop_group) {
        u32 n = 0;
        for (u32 c = first_char(); mapped(c) && n < 512; c = NEXT_CHAR(c), n++) {
            if (R32(c + 0xCC) != D.c->shop_group || !has_body(c)) continue;
            u32 hp = R32(c + 0x18);
            if (mapped(hp) && (s32)R32(hp + 0x10) > 0) W32(hp + 0x10, R32(hp + 0x14));   /* never hurt */
            if (!mo->shop_open || !up || D.phase != BREAK || !alive(c)) continue;
            if (dist2(POS(p1), POS(c)) > F_SHOP_NEAR || fabs_bits(sv_fsub(R32(POS(p1) + 4), R32(POS(c) + 4))) > F_HIGH) continue;
            put_s(g_prompt, "Press \xBD to shop");
            if (pressed && !D.shop_sent) {
                deliver(c, mo->shop_open);
                D.shop_sent = now | 1;
                pressed = 0;
                say(0x5409, D.round, 0, 0);
            }
        }
        if (D.shop_sent && now - D.shop_sent > 400) { deliver_group(D.c->shop_group, 0); D.shop_sent = 0; }
    }
    if (up && D.map >= 0) {
        static u32 spot[3];
        for (u32 i = 0; i < mo->nperks && i < MAX_PERKS; i++) {
            const Perk *k = &mo->perks[i];
            u32 kk = k->kind & 0xFFFF;
            if ((u32)D.round < k->round || kk >= PERK_KINDS) continue;
            spot[0] = k->at[D.map][0]; spot[1] = k->at[D.map][1]; spot[2] = k->at[D.map][2];
            if (!spot[0] && !spot[1] && !spot[2]) continue;
            if (dist2(POS(p1), (u32)spot) > F_PERK_NEAR || fabs_bits(sv_fsub(R32(POS(p1) + 4), spot[1])) > F_HIGH) continue;
            char *o;
            if (kk == PACK_A_PUNCH) { if (pap_at(p1, k->price, pressed)) pressed = 0; continue; }
            if (r1->perk[kk]) { o = put_s(g_prompt, PERK_NAME[kk]); put_s(o, ": yours"); continue; }
            o = put_s(g_prompt, "Press \xBD for ");
            o = put_s(o, PERK_NAME[kk]);
            o = put_s(o, " ($");
            o = put_n(o, (s32)k->price);
            put_s(o, ")");
            if (!pressed) continue;
            pressed = 0;
            s32 have = code_at(vt(p1, 0x16C)) ? (s32)((fn2)vt(p1, 0x16C))(p1, 0) : 0;
            if (have < (s32)k->price) { say(0x9E80, kk, (u32)have, k->price); continue; }
            g_buying = 1;
            add_money(p1, -(s32)k->price);
            g_buying = 0;
            r1->perk[kk] = 1;
            if (mapped(R32(SOUND_MGR))) ((fn4)F_PLAY_SOUND)(R32(SOUND_MGR), 0, 15, 0);   /* the health pick-up's gulp (bank 0) */
            say(0x9E81, kk, k->price, 0);
        }
    }
    zwin_tick(now, up, p1);
    if (up) {
        inhand_tick(p1);
        autofire_tick();
        perk_badges(r1);
        special_tick(p1);
        perm_tick(p1);
    }
    reload_set(r1 && r1->perk[SPEED_COLA] && !r1->out);
    rate_set(r1 && r1->perk[DOUBLE_TAP] && !r1->out);
    if (D.c->zomb.nwin && !D.over) { push_off(1); hold_ground(); }
    if (!D.over && (g_nblast || g_ncrawl)) crawler_tick(D.played);
    if (up) wlimit_tick(now, p1, &pressed);
    if (g_prompt[0]) draw_text(g_prompt, 50, 372, 0x3F19999Au, C_WHITE);   /* 0.6, near the bottom (the Xbox's size) */
}

/* a horde enemy just in: one of its kind's looks (<model>02..04 over the whole model, as a Showdown player's
 * alternate: the creature's +0x24, as 0x185340 sets it) */
static char g_texname[16];
static void give_look(u32 c, int t) {
    u32 mask = D.c->more.looks[t] & 0xFF, n = 0, pick;   /* (bits 4-7: the zombified <model>05..08, 2026-12-22/23) */
    const char *model = D.c->more.look_model[t];
    if (!(mask & 0xFE) || !model[0]) return;
    for (u32 b = 0; b < 8; b++) if (mask & (1u << b)) n++;
    pick = umod(rnd(), n);
    for (u32 b = 0; b < 8; b++)
        if (mask & (1u << b)) { if (!pick) { n = b; break; } pick--; }
    if (!n) { W32(c + 0x24, 0); return; }
    char *o = g_texname;
    for (u32 i = 0; i < TYPE_LEN && model[i]; i++) *o++ = model[i];
    *o++ = '0';
    *o++ = (char)('1' + n);
    *o = 0;
    ((fn1)F_TEX_POOL)(2);
    u32 tex = ((fn3)F_TEX_FIND)((u32)g_texname, 1, 0);
    if (mapped(tex) && tex != R32(DEFAULT_TEX)) W32(c + 0x24, tex);
    say(0x100C, c, n, tex);
}

/* the game over: every player out of lives -- GAME OVER, the rounds survived and each player's kills, headshots,
 * money earned and rounds; then back to the front end as the pause menu's Quit (the PS2 draws it as text) */

/* ---- the game over's camera, as the Xbox's (game::SurvivalCamera): after 1.2 s, shots of 5 s each around the middle
 * of every character there is, each a slow turn (0.09 rad a second) starting 2.1 rad on from the last, 14 or 18 m out
 * and 5-7 m up, looking at the middle 1 m above it. The camera hand-off 0x3BFBB8 renders from g_cam (rows: right, up,
 * back, position -- the PS2's own layout, read through Cam Lock 2026-12-21: right x up = back). */
#include "sintab.h"
static u32 g_centre[3], g_cam[12];
static int g_centre_ok;
#define F_ONE 0x3F800000u
static u32 sin_turn(u32 a) {               /* a: 1/65536 of a turn */
    u32 i = (a >> 8) & 255, fr = a & 255;
    u32 s0 = SIN256[i], s1 = SIN256[(i + 1) & 255];
    return sv_fadd(s0, sv_fmul(sv_fsub(s1, s0), sv_fdiv(sv_itof((s32)fr), 0x43800000u)));   /* / 256 */
}
static int normalise(u32 v[3]) {
    u32 len2 = sv_fadd(sv_fadd(sv_fmul(v[0], v[0]), sv_fmul(v[1], v[1])), sv_fmul(v[2], v[2]));
    if ((s32)len2 <= 0x3A83126F) return 0;   /* <= 0.001 */
    u32 len = sv_fsqrt(len2);
    for (int i = 0; i < 3; i++) v[i] = sv_fdiv(v[i], len);
    return 1;
}
static void end_centre(u32 *ps, u32 np) {
    u32 sum[3] = {0, 0, 0}, n = 0, k = 0;
    for (u32 c = first_char(); mapped(c) && k < 512; c = NEXT_CHAR(c), k++) {
        u32 x = R32(POS(c)), y = R32(POS(c) + 4), z = R32(POS(c) + 8);
        if (fabs_bits(x) > 0x461C4000u || fabs_bits(y) > 0x461C4000u || fabs_bits(z) > 0x461C4000u) continue;  /* 10000 */
        sum[0] = sv_fadd(sum[0], x); sum[1] = sv_fadd(sum[1], y); sum[2] = sv_fadd(sum[2], z); n++;
    }
    for (u32 i = 0; i < np; i++) {
        sum[0] = sv_fadd(sum[0], R32(POS(ps[i]))); sum[1] = sv_fadd(sum[1], R32(POS(ps[i]) + 4));
        sum[2] = sv_fadd(sum[2], R32(POS(ps[i]) + 8)); n++;
    }
    g_centre_ok = n > 0;
    if (n) for (int i = 0; i < 3; i++) g_centre[i] = sv_fdiv(sum[i], sv_itof((s32)n));
    say(0xCE17, g_centre[0], g_centre[1], g_centre[2]);
}
static int end_showing(void) {   /* the game-over screen is up (and its match still there: not the front end after) */
    return D.on && D.over && in_survival() && R32(CHAR_MGR) == D.world;
}
u32 sv_camera(u32 m) {
    (void)m;
    if (!end_showing() || !g_centre_ok || D.played - D.over_at < 1200) return 0;
    u32 t = D.played - D.over_at - 1200, shot = t / 5000, in = t - shot * 5000;
    u32 a = shot * 21904u + in * 939u / 1000u;               /* 2.1 rad a shot, 0.09 rad a second */
    u32 r = sv_itof(14 + (s32)(shot % 2) * 4), h = sv_itof(7 - (s32)(shot % 3));
    u32 pos[3], b[3], rt[3];
    pos[0] = sv_fadd(g_centre[0], sv_fmul(r, sin_turn(a)));
    pos[1] = sv_fadd(g_centre[1], h);
    pos[2] = sv_fadd(g_centre[2], sv_fmul(r, sin_turn(a + 16384)));   /* cos */
    b[0] = sv_fsub(pos[0], g_centre[0]);
    b[1] = sv_fsub(pos[1], sv_fadd(g_centre[1], F_ONE));
    b[2] = sv_fsub(pos[2], g_centre[2]);
    if (!normalise(b)) return 0;
    rt[0] = b[2]; rt[1] = 0; rt[2] = b[0] ^ 0x80000000u;      /* world up x back */
    if (!normalise(rt)) return 0;
    g_cam[0] = rt[0]; g_cam[1] = rt[1]; g_cam[2] = rt[2];
    g_cam[3] = sv_fsub(sv_fmul(b[1], rt[2]), sv_fmul(b[2], rt[1]));     /* back x right */
    g_cam[4] = sv_fsub(sv_fmul(b[2], rt[0]), sv_fmul(b[0], rt[2]));
    g_cam[5] = sv_fsub(sv_fmul(b[0], rt[1]), sv_fmul(b[1], rt[0]));
    g_cam[6] = b[0]; g_cam[7] = b[1]; g_cam[8] = b[2];
    g_cam[9] = pos[0]; g_cam[10] = pos[1]; g_cam[11] = pos[2];
    return (u32)g_cam;
}
/* 0x15FEA8, player 1's HUD about to be drawn: 1 leaves it out (the game-over screen, as the Xbox's) */
u32 sv_hud_off;   /* read by the hooks' gates on the HUD's health / money, ammo and arrow drawers (0x15FE5C, 0x15FE7C,
                    * 0x15FC94, 0x15FCDC, money 0x15E6D0 / 0x15FE44; found by switching each off in PCSX2 2026-12-21): set while the end screen is up */
u32 sv_hud_hidden(u32 hud) {
    sv_hud_off = end_showing();
    if (!sv_hud_off) return 0;
    /* the HUD's panels drawn before this point (0x15F990: +0x4400, then 12 at +0x4590 every 0x190, each shown while
     * its +0xC byte is set): hidden from the next frame on -- the match ends here, a new one makes its HUD again */
    if (mapped(hud)) {
        W8(hud + 0x4400 + 0xC, 0);
        for (u32 i = 0; i < 12; i++) W8(hud + 0x4590 + i * 0x190 + 0xC, 0);
    }
    return 1;
}

static void end_tick(u32 now) {
    u32 ps[4], np = players(ps);
    u32 t = now - D.over_at;
    char *o;
    draw_text("GAME OVER", 50, 110, 0x3FE66666u, C_RED);           /* 1.8, red as the Xbox's */
    o = put_s(g_top, "You Survived ");
    o = put_n(o, D.round - 1);
    put_s(o, D.round - 1 == 1 ? " Round" : " Rounds");
    draw_text(g_top, 50, 160, 0x3F4CCCCDu, C_CREAM);               /* 0.8 */
    if (t > 3000) {
        draw_text("Kills   Headshots   Money earned   Rounds", 50, 225, 0x3F19999Au, C_GOLD);
        for (u32 k = 0; k < np; k++) {
            Run *r = run_of(ps[k]);
            if (!r) continue;
            o = put_s(g_sub, "P");
            o = put_n(o, (s32)k + 1);
            o = put_s(o, ":  ");
            o = put_n(o, (s32)r->kills);
            o = put_s(o, "   ");
            o = put_n(o, (s32)r->heads);
            o = put_s(o, "   $");
            o = put_n(o, D.wallet);
            o = put_s(o, "   ");
            put_n(o, D.round - 1);
            draw_text(g_sub, 50, 252 + 24 * k, 0x3F19999Au, C_WHITE);
        }
    }
    if (t >= D.c->more.end_ms && !D.left) {
        D.left = 1;
        W32(QUIT_MATCH, R32(QUIT_MATCH) | 1);
        say(0x0E1D, D.round, 0, 0);
    }
}

/* the alignment table (6 x 6 bytes, [this][other]; bit 2 = hostile, as the Xbox's 0x4065A8): the horde (1) counts
 * itself and the shopkeeper (4) as enemies and shot at them instead of the players (2026-12-21). In Survival they are
 * one side; the game's own values (6) back otherwise -- set each frame of a Showdown match and as every level loads. */
static void horde_one_side(int surv) {
    W8(ALIGN_TABLE + 1 * 6 + 1, surv ? 4 : 6);
    W8(ALIGN_TABLE + 1 * 6 + 4, surv ? 4 : 6);
}

static int g_restarted;   /* the match's players were put back to the start (Restart Level) */

static void restart(void) {   /* the rounds start over: the horde down, the shopkeeper away */
    for (u32 i = 0; i < D.ncalled; i++) deliver_group(D.called[i], 0);
    u32 n = 0;
    for (u32 c = first_char(); mapped(c) && n < 512; c = NEXT_CHAR(c), n++)
        if (alive(c) && tier_of(R32(c + 0xCC)) >= 0) W32(R32(c + 0x18) + 0x10, 0);
    if (D.phase == BREAK && D.c->shop_group) deliver_group(D.c->shop_group, D.c->shop_leave);
    for (u32 i = 0; i < 4; i++) {   /* the same level goes on: its speeds as they were, Juggernog's health back */
        Run *r = &g_runs[i];
        slow_down(r);
        u32 hp = r->player ? R32(r->player + 0x18) : 0;
        if (r->max_base && mapped(hp)) {
            W32(hp + 0x14, r->max_base);
            if ((s32)R32(hp + 0x10) > (s32)r->max_base) W32(hp + 0x10, r->max_base);
        }
    }
    say(0x0FE, D.round, D.wallet, 0);
    /* the same level goes on: its torn boards put back by the keeper once the match is set up again (zset) */
    g_zfix_n = 0;
    for (u32 w = 0; w < D.nz; w++) {
        const ZWin *win = &D.c->zomb.win[D.zidx[w]];
        for (u32 k = D.zup[w]; k < win->boards && k < MAX_BOARDS && g_zfix_n < 32; k++)
            if (win->fix[k]) g_zfix[g_zfix_n++] = win->fix[k];
    }
    for (u32 i = 0; i < MAX_ZDOOR && i < D.c->zomb.ndoor; i++)   /* the doors bought shut again */
        if (D.zdopen[i] && D.c->zomb.door[i].shut && g_zfix_n < 32) g_zfix[g_zfix_n++] = D.c->zomb.door[i].shut;
    reset();
}

/* the user's own abilities (2026-12-23 on the PS2; the Xbox's AbilityTick): one used = the character's Dead Eye meter
 * dropped by 0.6 tank or more in one frame (a special takes a tank at once, Dead Eye drains slowly) -> its timed upgrade
 * started (0x35A400, the meter put back), health back, faster running for a while, money (Survival). Any Showdown. */
typedef struct { u32 p, last, speed_at, speed_until, speed_was[3]; } AbilRun;
static AbilRun g_abil_run[4];
static u32 g_abil_ms;
static char g_abil_name[40];
static void ability_tick(void) {
    if (!cfg->nabil || cfg->nabil > 16 || R32(GAME_MODE) != 1) return;
    u32 dt = ms_of_seconds(R32(FRAME_TIME));
    if (dt < 500) g_abil_ms += dt;
    u32 ps[4], np = players(ps);
    for (u32 k = 0; k < np; k++) {
        u32 p = ps[k];
        AbilRun *r = 0;
        for (u32 i = 0; i < 4 && !r; i++) if (g_abil_run[i].p == p) r = &g_abil_run[i];
        for (u32 i = 0; i < 4 && !r; i++) if (!g_abil_run[i].p) { r = &g_abil_run[i]; r->p = p; r->last = NO_HP; }
        if (!r) continue;
        if (r->speed_at && g_abil_ms >= r->speed_until) {
            for (int j = 0; j < 3; j++) W32(r->speed_at + RUN_SPEEDS[j], r->speed_was[j]);
            r->speed_at = 0;
        }
        u32 rec = R32(p + 0x36C), m = mapped(rec) ? R32(rec + 0x4CC) : 0;
        if (!mapped(m)) { r->last = NO_HP; continue; }
        u32 cur = R32(m), last = r->last;
        r->last = cur;
        if (last == NO_HP || (s32)sv_fsub(last, cur) < (s32)0x3F19999Au) continue;   /* (0.6) */
        u32 type = R32(p + 0x20);
        if (!mapped(type)) continue;
        char code[8];
        for (u32 j = 0; j < 8; j++) { char ch = (char)R8(type + 0x18 + j); code[j] = ch >= 'A' && ch <= 'Z' ? (char)(ch + 32) : ch; }
        for (u32 a = 0; a < cfg->nabil; a++) {
            const char *c = cfg->abil[a].code;
            u32 j = 0;
            while (j < 8 && c[j] && c[j] == code[j]) j++;
            if (j == 0 || (j < 8 && (c[j] || code[j]))) continue;
            say(0xAB11, p, a, cur);
            u32 body = R32(p + 0x0C), up = cfg->abil[a].upgrade;
            if (up && up <= 48 && mapped(body)) {
                const char *nm = cfg->spnames[up - 1];
                u32 q = 0;
                for (; q < 39 && nm[q]; q++) g_abil_name[q] = nm[q];
                g_abil_name[q] = 0;
                W8(p + 0x33D, 0);   /* (one running is ended for it) */
                ((fn2)0x0035A400u)(p, (u32)g_abil_name);
                W32(m, cur);
                r->last = cur;
            }
            u32 hp = R32(p + 0x18);
            if ((s32)cfg->abil[a].heal > 0 && mapped(hp)) {
                u32 v = sv_fadd(R32(hp + 0x10), cfg->abil[a].heal), mx = R32(hp + 0x14);
                W32(hp + 0x10, (s32)v > (s32)mx ? mx : v);
            }
            u32 sp = cfg->abil[a].speed, secs = cfg->abil[a].secs;
            if ((s32)sp > 0 && sp != 0x3F800000u && (s32)secs > 0 && !r->speed_at) {
                u32 b = speed_block(p);
                if (b) {
                    for (int j = 0; j < 3; j++) { r->speed_was[j] = R32(b + RUN_SPEEDS[j]); W32(b + RUN_SPEEDS[j], sv_fmul(r->speed_was[j], sp)); }
                    r->speed_at = b;
                    r->speed_until = g_abil_ms + ms_of_seconds(secs);
                }
            }
            if (cfg->abil[a].money && D.on) add_money(p, cfg->abil[a].money);
            break;
        }
    }
}

u32 sv_test_cut;   /* (tests over PINE: a character whose head comes off) */
u32 sv_test_move;  /* (tests over PINE: a character moved 1 m) */
static void tick(void) {
    ability_tick();
    if (sv_test_cut) { cut_bone(sv_test_cut, "neck_01"); sv_test_cut = 0; }
    if (sv_test_move) { move_char(sv_test_move, 0x3F800000u, 0); sv_test_move = 0; }   /* (tests: 1 m along x) */
    u32 mgr = R32(CHAR_MGR);
    int surv = in_survival() && mapped(mgr);
    horde_one_side(surv);
    if (g_restarted) {
        g_restarted = 0;
        if (D.on && surv && D.c) restart();
    }
    if (mgr != D.world || !surv) {
        if (D.world != mgr || D.on) {
            if (D.on) say(0x0FF, D.round, D.wallet, 0);
            reset();
        }
        D.world = mgr;
        if (!surv) return;
        D.on = 1;
        D.round = 1;
        D.c = surv_of(cur_mode());
        merge_teams();
        if (D.c) D.map = level_map();
        if (!D.c || !D.c->nrounds || !D.c->ntiers) { D.on = 0; say(0x0FF0, cur_mode(), 0, 0); return; }
        say(0x0011, cur_mode(), D.c->nrounds, D.c->ntiers);
        return;
    }
    if (!D.on) return;
    u32 dt = ms_of_seconds(R32(FRAME_TIME));
    if (dt < 500) D.played += dt;
    u32 now = D.played;

    /* a slot called in: its command cleared once it is in; with no spawn point free (4 s) its enemy comes again later */
    for (u32 i = 0; i < D.ncalled;) {
        u32 g = D.called[i];
        int in = group_has_body(g);
        if (in) {   /* its look; its health grown with the rounds */
            int t = tier_of(g);
            u32 n = 0;
            for (u32 c = first_char(); mapped(c) && n < 512; c = NEXT_CHAR(c), n++)
                if (R32(c + 0xCC) == g && has_body(c)) {
                    if (t >= 0) give_look(c, t);
                    grow_health(c);
                }
        }
        if (in || now - D.called_at[i] > 4000) {
            deliver_group(g, 0);
            if (!in && D.phase == ROUND) {
                int t = tier_of(g);
                if (t >= 0) push((u32)t);
                say(0x4A17, g, (u32)t, 0);
            }
            D.ncalled--;
            D.called[i] = D.called[D.ncalled];
            D.called_at[i] = D.called_at[D.ncalled];
        } else {
            i++;
        }
    }
    second_hits(now);
    uncut_risen(now);
    if (keep_inventory()) keep_tick(now);
    players_tick(now);
    if (D.c->more.lives > 0 && !D.over) {   /* every player out of lives: the game over */
        u32 ps[4], np = players(ps), out = 0;
        for (u32 k = 0; k < np; k++) { Run *r = run_of(ps[k]); if (r && r->out) out++; }
        if (np && out == np) {
            D.over = 1;
            D.over_at = now;
            end_centre(ps, np);
            say(0x0E1E, D.round, 0, 0);
            hush_music();
            hush_id(126);   /* (the mode's own intro / loop / round change music too) */
            hush_id(123);   /* (and its ambience) */
            g_amb_now = -2;
            hush_id(127);
            if (D.c->more.end_music >= 0 && mapped(R32(SOUND_MGR)))   /* its music: a stream of the map's list (bank 98) */
                say(0x05D, (u32)D.c->more.end_music, ((fn4)F_PLAY_SOUND)(R32(SOUND_MGR), 98, (u32)D.c->more.end_music, 0), 0);
        }
    }
    if (D.over) { end_tick(now); return; }
    music_tick(now);
    prompts_tick(now);

    u32 alive_n = 0;
    for (u32 t = 0; t < D.c->ntiers && t < MAX_TIERS; t++)
        for (u32 k = 0; k < D.c->tiers[t].ngroups && k < MAX_GROUPS; k++) {
            u32 n = 0, g = D.c->tiers[t].groups[k];
            for (u32 c = first_char(); mapped(c) && n < 512; c = NEXT_CHAR(c), n++)
                if (R32(c + 0xCC) == g && alive(c)) alive_n++;
        }

    switch (D.phase) {
    case OPENING:
    case BREAK:
        if (now - D.since >= (D.phase == OPENING ? D.c->opening_ms : D.c->break_ms)) {
            if (D.phase == BREAK && D.c->shop_group) {
                deliver_group(D.c->shop_group, D.c->shop_leave);
                say(0x5401, D.round, 0, 0);
            }
            D.phase = ROUND;
            D.round_at = now;
            {   /* a round change's music (not over the intro) */
                u32 m = (u32)(D.c - cfg->surv);
                if (m < MAX_SURV && mus_here(m).round >= 0 && !(D.round == 1 && mus_here(m).intro >= 0))
                    play_stream(mus_here(m).round);
            }
            build_round(D.round);
            D.total = D.qlen;
            D.since = now;
            say(0x0001, D.round, D.total, 0);
        }
        break;
    case ROUND:
        if (D.qlen) {
            u32 nr = D.c->nrounds < MAX_ROUNDS ? D.c->nrounds : MAX_ROUNDS;
            u32 at = (u32)(D.round - 1) < nr - 1 ? (u32)(D.round - 1) : nr - 1;
            if (now - D.since < D.c->rounds[at].gap_ms) break;
            /* the first in line whose kind has a free slot (2026-12-23, the user: "a steady flow of spawning": one
             * kind's slots all up held every other kind back) */
            u32 qi = D.qlen, gfree = 0;
            for (u32 q = 0; q < D.qlen && !gfree; q++) {
                u32 tq = D.queue[q];
                if (tq >= D.c->ntiers) continue;
                const Tier *tt = &D.c->tiers[tq];
                for (u32 k = 0; k < tt->ngroups && k < MAX_GROUPS; k++) if (!group_busy(tt->groups[k])) { gfree = tt->groups[k]; qi = q; break; }
            }
            if (!gfree || D.ncalled >= MAX_CALLED) break;
            u32 t = D.queue[qi];
            const Tier *tr = &D.c->tiers[t];
            for (u32 k = 0; k < tr->ngroups && k < MAX_GROUPS; k++) {   /* the free slot found */
                u32 g = tr->groups[k];
                if (g != gfree) continue;
                if (g_ncut) for (u32 c = first_char(), nn = 0; mapped(c) && nn < 512; c = NEXT_CHAR(c), nn++)
                    if (R32(c + 0xCC) == g) uncut(c);   /* (whole again when called in) */
                if (!zombie_call(g, t)) deliver_group(g, CALL_IN);
                D.called[D.ncalled] = g;
                D.called_at[D.ncalled] = now;
                D.ncalled++;
                for (u32 i = qi + 1; i < D.qlen; i++) D.queue[i - 1] = D.queue[i];
                D.qlen--;
                D.since = now;
                say(0x00CA, D.round, t, D.qlen);
                break;
            }
        } else if (!D.ncalled && !alive_n) {
            /* (the dead lie where they fell -- BODY_SECS in the Studio's dead state -- and do not hold the round up;
             * 2026-12-21, the user: they were back in their pool 3 s after dying and came straight in again) */
            say(0x0C1E, D.round, D.wallet, 0);
            if (D.c->shop_group) {
                deliver_group(D.c->shop_group, CALL_IN);
                say(0x5400, D.round, 0, 0);
            }
            D.round++;
            D.phase = BREAK;
            D.since = now;
        }
        break;
    }
    panel(alive_n);
}

/* ================================================================ the hooks' functions */

static u32 g_voice_set;   /* the sound set the horde types share in this level (0: none picked yet) */

/* 0x23D580, the AI characters' slots as a level loads (the story 15, Showdown 6) -> how many: a Survival match the
 * story's 15 (its horde had room for 5 with the shopkeeper) */
u32 sv_slots(void) {
    horde_one_side(R32(GAME_MODE) != 0 && in_survival());
    if (R32(GAME_MODE) == 0) return 15;
    if (in_survival()) { say(0x5107, 15, 0, 0); return 15; }
    return 6;
}

/* 0x22EB48, the respawn loop at a dead player (s0): 1 skips its prompt and its respawn (to 0x22ED38, the next) for a
 * player out of lives */
u32 sv_respawn(u32 p) {
    if (!D.on || !D.c || D.c->more.lives <= 0 || !in_survival()) return 0;
    for (u32 i = 0; i < 4; i++)
        if (g_runs[i].player == p) return g_runs[i].out;
    return 0;
}

/* 0x22A028, the level loader about to read the roster byte; sp = its frame ([sp+0x80] the roster number) -> the byte */
/* Showdown's power-up cards (the profile's +0x20: Off / Stud / Hold 'Em): none in a Survival match -- a dead player
 * dropped a card (2026-12-21, the user); the player's own choice back for the next other match */
static s32 g_powerups = -1;
static void powerups_for(int survival) {
    u32 prof = R32(PROFILE);
    if (!mapped(prof)) return;
    if (survival) {
        if (g_powerups < 0) g_powerups = (s32)R32(prof + 0x20);
        W32(prof + 0x20, 0);
    } else if (g_powerups >= 0) {
        W32(prof + 0x20, (u32)g_powerups);
        g_powerups = -1;
    }
}
u32 sv_roster(u32 sp) {
    u32 game = R32(GAME_MODE), mode = cur_mode();
    int base = game == 1 ? base_of(mode) : -1;
    powerups_for(game == 1 && base == 3);
    reset();
    g_restarted = 0;
    g_voice_set = 0;
    if (game == 1 && mode > 2 && base >= 0 && base <= 2) {   /* a Studio mode on a built-in one's rules */
        g_real_mode = (int)mode;
        W32(R32(PROFILE) + 8, base);
        say(0x0A00, mode, (u32)base, 0);
        return R8(ROSTER_ON);
    }
    if (game == 1 && base == 3 && map_of(surv_of(mode)) < 0) {
        /* the mode does not play this map (one player alone is put in the first Survival-based mode -- 2026-12-22,
         * Zombie Test got Survival, with no enemies or buys there): the one that does */
        for (u32 k = 0; k < cfg->nsurv && k < MAX_SURV; k++) {
            const SurvMode *o = &cfg->surv[k];
            if (o->mode != mode && map_of(o) >= 0) {
                say(0x0A02, mode, o->mode, 0);
                W32(R32(PROFILE) + 8, o->mode);
                mode = o->mode;
                break;
            }
        }
    }
    if (game == 1 && base == 3) {
        const SurvMode *m = surv_of(mode);
        if (m) W32(sp + 0x80, m->var);
        W8(ROSTER_ON, 1);
        say(0x0A01, mode, m ? m->var : 0, 0);
    }
    return R8(ROSTER_ON);
}

/* 0x354914, a Showdown player made (its slot, its team): which of its character's looks it gets (0: its own, 1-3: the
 * alternates <model>02-04.tex). The game goes by the slot; in Survival the team colour picks it -- the teams are one
 * side there, so a colour is only a look. (Slot n starts on team n: left alone, the looks are the game's own.) */
s32 sv_look(s32 slot, s32 team) {
    return in_survival() && team >= 0 && team < 4 ? team : slot;
}

/* 0x276D18, damage about to be done to a character (it, by whom): 1 when both are the horde's -- no damage (zombies reach over
 * each other for the player and killed one another, 2026-12-19) */
u32 sv_dt_mult = 0x40000000u;   /* Double Tap's damage times (float bits; the hook reads it) */
/* the damage call's arguments, kept by the hook before sv_hit (a0-a3, t0-t2, f12's bits) */
u32 sv_hitargs[8];
extern void sv_damage_again(u32 *args);
/* a zombie's double swing hits twice (2026-12-22, the user: "actually melee twice. The second attack 0.5 seconds after
 * the first"): its hit on a player done again 0.5 s on, the zombie still up and within 2.6 m */
#define F_SECOND_NEAR 0x41100000u   /* 3 m squared */
static void second_hits(u32 now) {
    for (u32 i = 0; i < g_nsecond;) {
        if (now < g_second[i].due) { i++; continue; }
        u32 by = g_second[i].by, v = g_second[i].victim;
        static u32 args[8];
        for (u32 k = 0; k < 8; k++) args[k] = g_second[i].args[k];
        g_nsecond--;
        g_second[i] = g_second[g_nsecond];
        if (!alive(v) || (by && (!alive(by) || dist2(POS(by), POS(v)) > F_SECOND_NEAR))) continue;   /* (by 0: a pierce shot's) */
        g_in_second = 1;
        sv_damage_again(args);
        g_in_second = 0;
        say(0x2D02, v, by, args[7]);
    }
}
static int zombie_kind(u32 c) {   /* a character of a zombie AI's kind (Zomb.tiers) */
    int t = tier_of(R32(c + 0xCC));
    return t >= 0 && t < 32 && (D.c->zomb.tiers & (1u << t));
}
/* what a weapon's shots can do (2026-12-23: the Weapons tab's Dismemberment / Pierce shot, Pack-a-Punch's on top):
 * 1 it can take limbs off, 2 its shots go through; bits 8-15 its own limb-off chance + 1 (0: the mode's) */
static u32 weapon_shots(u32 who) {
    s32 w = equipped_weapon(who);
    if (w < 0) w = g_inhand;
    if (w < 0 || w >= 64) return 1;
    const Pap *pp = &D.c->pap;
    s32 from = -1;
    u32 pf = 0;
    u32 pc = 0;
    for (u32 i = 0; i < pp->n && i < MAX_PAP; i++)
        if ((s32)pp->w[i].to == w) { from = pp->w[i].from; pf = pp->w[i].autofire; pc = pp->w[i].chance; }
    s32 src = w;
    if (!cfg->wx[w][1] && !cfg->wx[w][2] && from >= 0 && from < 64) src = from;   /* (a Pack-a-Punched one: its weapon's) */
    u32 f = cfg->wx[src][1], ch = cfg->wx[src][2];
    u32 out = (f & 1) ? 0 : 1;
    if (f & 2) out |= 2;
    if (pf & 4) out |= 1;
    if (pf & 8) out |= 2;
    if (pc) ch = pc;
    return out | (ch << 8);
}
/* a pierce shot: every other horde enemy on the line from the shooter on past the one hit (30 m out, 0.7 m either side, 2 m
 * up or down) takes the same hit -- in the tick, as a second hit with no reach check (by 0) */
static void pierce_queue(u32 victim, u32 by) {
    u32 ax = R32(by + 0x54), az = R32(by + 0x5C), bx = R32(victim + 0x54), bz = R32(victim + 0x5C), vy = R32(victim + 0x58);
    u32 dx = sv_fsub(bx, ax), dz = sv_fsub(bz, az), len = flen(dx, dz), n = 0, q = 0;
    if (flt(len, 0x3E99999Au)) return;   /* (0.3 m) */
    dx = sv_fdiv(dx, len); dz = sv_fdiv(dz, len);
    u32 past = sv_fsub(len, 0x3E4CCCCDu);   /* (0.2 m short of the one hit) */
    for (u32 c = first_char(); mapped(c) && n < 512; c = NEXT_CHAR(c), n++) {
        if (c == victim || c == by || !alive(c) || tier_of(R32(c + 0xCC)) < 0) continue;
        u32 px = sv_fsub(R32(c + 0x54), ax), pz = sv_fsub(R32(c + 0x5C), az);
        u32 along = sv_fadd(fmul(px, dx), fmul(pz, dz));
        u32 side = sv_fsub(fmul(px, dz), fmul(pz, dx)) & 0x7FFFFFFFu, dy = sv_fsub(R32(c + 0x58), vy) & 0x7FFFFFFFu;
        if (flt(along, past) || flt(0x41F00000u, along) || flt(0x3F333333u, side) || flt(0x40000000u, dy)) continue;
        if (g_nsecond >= MAX_SECOND) break;
        u32 slot = g_nsecond++;
        for (u32 j = 0; j < 8; j++) g_second[slot].args[j] = sv_hitargs[j];
        g_second[slot].args[0] = c;   /* (a0: who takes it) */
        g_second[slot].due = D.played;
        g_second[slot].by = 0;
        g_second[slot].victim = c;
        q++;
    }
    if (q) say(0x9E5E, victim, q, by);
}
u32 sv_hits[4];   /* calls: all, on a player, horde on horde, on the shopkeeper (the tests read them over PINE) */
u32 sv_hit(u32 victim, u32 attacker, u32 zone) {
    sv_hits[0]++;
    if (!D.on || !in_survival() || !mapped(victim)) return 0;
    if (is_player(victim)) { sv_hits[1]++; if (sv_hits[1] < 12) say(0x2018, victim, attacker, zone); }
    if (mapped(attacker) && tier_of(R32(victim + 0xCC)) >= 0 && tier_of(R32(attacker + 0xCC)) >= 0) sv_hits[2]++;
    if (D.c->shop_group && R32(victim + 0xCC) == D.c->shop_group) sv_hits[3]++;
    if (D.c->shop_group && R32(victim + 0xCC) == D.c->shop_group) return 1;   /* the shopkeeper: never hurt */
    if (D.c->zomb.keeper && R32(victim + 0xCC) == D.c->zomb.keeper) return 1;   /* the boards' / doors' keeper too */
    if (is_player(victim) && !(mapped(attacker) && tier_of(R32(attacker + 0xCC)) >= 0)) {
        /* PHD Flopper (2026-12-22, the user: "immune to fire damage"): only the horde hurts who has it -- fire,
         * explosions and their own weapons do nothing */
        Run *pr = run_of(victim);
        if (pr && pr->perk[PHD_FLOPPER]) return 1;
    }
    if (is_player(victim) && mapped(attacker) && zombie_kind(attacker)) {
        /* no higher than its head, no lower than its feet (2026-12-23, the user: "infinite upward reach") */
        u32 dy = sv_fsub(R32(victim + 0x58), R32(attacker + 0x58));
        if (!((s32)sv_fsub(dy, 0x3FD9999Au) < 0) || ((s32)sv_fsub(dy, 0xBF19999Au) < 0)) return 1;   /* 1.7 m, -0.6 m */
    }
    if (!g_in_second && is_player(victim) && mapped(attacker) && zombie_kind(attacker)) {   /* its second hit in 0.5 s */
        u32 k = 0, slot = MAX_SECOND;
        for (; k < MAX_SECOND; k++) if (g_swing_by[k] == attacker) break;
        if (k == MAX_SECOND || D.played - g_swing_at[k] > 700) {
            if (k == MAX_SECOND) { k = umod(rnd(), MAX_SECOND); for (u32 j = 0; j < MAX_SECOND; j++) if (!g_swing_by[j]) { k = j; break; } }
            g_swing_by[k] = attacker;
            g_swing_at[k] = D.played;
            if (g_nsecond < MAX_SECOND) slot = g_nsecond++;
            if (slot < MAX_SECOND) {
                for (u32 j = 0; j < 8; j++) g_second[slot].args[j] = sv_hitargs[j];
                g_second[slot].due = D.played + 500;
                g_second[slot].by = attacker;
                g_second[slot].victim = victim;
            }
        }
    }
    /* a zombie's hit on a player that does not kill: the health taken here, the game's damage (and the player's hit
     * reaction: staggered at every swing) skipped -- 2026-12-22, the user; a hit that kills goes through the game's */
    if (is_player(victim) && mapped(attacker) && zombie_kind(attacker) && !(D.c->zomb.tiers & ZSTUN_PLAYER)) {
        u32 hp = R32(victim + 0x18), dmg = sv_hitargs[7];
        if (mapped(hp) && (s32)dmg > 0) {
            u32 left = sv_fsub(R32(hp + 0x10), dmg);
            if ((s32)left > 0x3F000000) { W32(hp + 0x10, left); return 1; }   /* (above 0.5 left) */
        }
    }
    if (!mapped(attacker)) return 0;
    if (!g_in_second && victim != attacker && zombie_kind(attacker) && tier_of(R32(victim + 0xCC)) >= 0) {
        /* a zombie's swing that met another zombie (2026-12-23 on the PS2; the Xbox's 2026-12-22, the user: "a hard
         * time actually hitting the player when surrounding him ... their melee attacks hitting each other"): the player
         * within its reach (2.8 m) is hit instead, now and 0.5 s on (once a swing: 0.7 s apart) */
        u32 ps[4], np = players(ps), best = 0, bd = 0x40FAE148u;   /* 2.8 m squared */
        for (u32 i = 0; i < np; i++)
            if (alive(ps[i])) { u32 d2 = dist2(POS(attacker), POS(ps[i])); if (d2 < bd) { bd = d2; best = ps[i]; } }
        u32 k = 0;
        for (; k < MAX_SECOND; k++) if (g_swing_by[k] == attacker) break;
        if (best && (k == MAX_SECOND || D.played - g_swing_at[k] > 700)) {
            if (k == MAX_SECOND) { k = umod(rnd(), MAX_SECOND); for (u32 j = 0; j < MAX_SECOND; j++) if (!g_swing_by[j]) { k = j; break; } }
            g_swing_by[k] = attacker;
            g_swing_at[k] = D.played;
            for (u32 t = 0; t < 2 && g_nsecond < MAX_SECOND; t++) {
                u32 slot = g_nsecond++;
                for (u32 j = 0; j < 8; j++) g_second[slot].args[j] = sv_hitargs[j];
                g_second[slot].args[0] = best;   /* (a0: who takes it) */
                g_second[slot].due = D.played + (t ? 500 : 0);
                g_second[slot].by = attacker;
                g_second[slot].victim = best;
            }
            say(0x2D05, best, attacker, victim);
        }
    }
    if (tier_of(R32(victim + 0xCC)) >= 0 && tier_of(R32(attacker + 0xCC)) >= 0) return 1;
    if (victim != attacker && is_player(victim) && is_player(attacker)) return 1;   /* the players are one side */
    if ((D.c->zomb.tiers & ZNO_STUN_ZOMBIE) && is_player(attacker) && zombie_kind(victim)) {
        /* "Player stuns zombies" off (2026-12-24): a hit that does not kill only takes health (no hit reaction) */
        u32 hp = R32(victim + 0x18), dmg = sv_hitargs[7];
        if (mapped(hp) && (s32)dmg > 0) {
            u32 left = sv_fsub(R32(hp + 0x10), dmg);
            if ((s32)left > 0x3F000000) {
                zone_put(victim, zone | (sv_hitargs[3] ? 0 : 0x100u));
                W32(hp + 0x10, left);
                return 1;
            }
        }
    }
    if (is_player(attacker) && tier_of(R32(victim + 0xCC)) >= 0) {
        zone_put(victim, zone | (sv_hitargs[3] ? 0 : 0x100u));   /* (a3 0: a punch, knife or throw -- the Xbox's 3rd
                                                                  * argument, 1 for a shot) */
        if (crawler_tier() >= 0 && g_inhand >= 0 && g_inhand < 64 && (cfg->wkind[g_inhand] & 3) == 1) blasted(victim);
        u32 ws = weapon_shots(attacker);
        int arm = (ws & 1) ? dismember_pct() : -1;   /* a limb shot: off at the weapon's chance, else the mode's */
        if (arm >= 0 && (ws >> 8)) arm = (int)((ws >> 8) & 0xFF) - 1;
        if (arm > 0 && sv_hitargs[3] && (zone == 4 || zone == 7) && (int)umod(rnd(), 100) < arm)
            cut_bone(victim, zone == 4 ? "elbow_r" : "elbow_l");
        /* a leg (zones Rfoot 2, Rleg 3, Lfoot 5, Lleg 6): a crawler if it lives (2026-12-23) */
        if (arm > 0 && sv_hitargs[3] && (zone == 2 || zone == 3 || zone == 5 || zone == 6) && crawler_tier() >= 0 &&
            (int)umod(rnd(), 100) < arm) blasted(victim);
        if ((ws & 2) && sv_hitargs[3] && !g_in_second) pierce_queue(victim, attacker);
        Run *r = run_of(attacker);
        static u32 said;
        if (said++ < 24) say(0x2017, victim, zone, attacker);
        if (r && r->perk[DOUBLE_TAP]) {   /* the hook multiplies the damage (f12) by sv_dt_mult */
            sv_dt_mult = sv_fdiv(sv_itof((s32)perk_pct(DOUBLE_TAP)), 0x42C80000u);
            return 2;
        }
    }
    return 0;
}

/* 0x27AA68, a character type's .swt read (name, type): its sound set (+0x23C), whose bank the level then loads. The
 * PS2's sound memory holds the shared banks, the map's own and one per character type: two players and five horde types
 * did not fit (bank 101 not loaded -> the level waited for ever, 2026-12-18). In a Survival level every horde type gets
 * the one set the Studio picked (the smallest bank of the mode's types): one bank for the whole horde. -> the set */
static int horde_type(const SurvMode *m, u32 name) {
    for (u32 i = 0; i < m->ntypes && i < MAX_TYPES; i++) {
        const char *t = m->types[i];
        u32 k = 0;
        while (k < TYPE_LEN && t[k] && lower(R8(name + k)) == (u8)t[k]) k++;
        if (k == TYPE_LEN || (!t[k] && !R8(name + k))) return 1;
    }
    return 0;
}
u32 sv_sound_set(u32 name, u32 type) {
    u32 set = R32(type + 0x23C);
    if (R32(GAME_MODE) != 1 || !R8(ROSTER_ON) || !mapped(name & ~3u)) return set;
    const SurvMode *m = surv_of(cur_mode());
    if (!m || !horde_type(m, name)) return set;
    if (!g_voice_set) g_voice_set = m->voice_set ? m->voice_set : set;
    if (set != g_voice_set) {
        W32(type + 0x23C, g_voice_set);
        say(0x50D5, set, g_voice_set, 0);
    }
    return g_voice_set;
}

/* the options page's rows (replaces 0x1274A0 (page, mode)): its base's rows, Power ups, Keep Inventory for Survival */
static void show(u32 w, int on) {
    if (mapped(w) && code_at(vt(w, 0x54))) ((fn2)vt(w, 0x54))(w, on ? 1 : 0);
}
static u32 keep_row(u32 page) {
    u32 w = ((fn2)F_FIND_COMBO)(page, (u32) "Keep Inventory");
    return mapped(w) ? w : 0;
}
void sv_rows(u32 page, u32 mode, u32 ra) {
    put_back_mode();
    int base = base_of(mode);
    if (base < 0) return;
    u32 modes = R32(page + 0x450);
    if (mapped(modes) && R32(modes + 0x128C) > mode) W32(modes + 0x1290, mode);
    show(R32(page + 0x458), base == 0);   /* Bounty Limit */
    show(R32(page + 0x45C), base == 1);   /* Fight Time */
    show(R32(page + 0x460), base == 2);   /* Number of Wins */
    show(R32(page + 0x468), 0);           /* Dueling */
    show(R32(page + 0x46C), base != 2 && base != 3);   /* Power ups: none in Survival (no cards dropped) */
    u32 row = keep_row(page);
    if (row) {
        if (ra == PAGE_OPENED && R32(row + 0x128C) >= 2) W32(row + 0x1290, g_keep == 0 ? 1 : 0);
        show(row, base == 3);
    }
}

/* 0x127630, the options page's Accept (page): Keep Inventory's choice kept (On first, Off second) */
void sv_accept(u32 page) {
    u32 row = keep_row(page);
    if (row) g_keep = R32(row + 0x1290) == 0 ? 1 : 0;
}

/* 0x3582C8, a kill's Showdown stats (killer, victim) -> 1 skips it: a horde enemy's kill (it crashed the Xbox), or a
 * victim with a player record that is no player. A horde enemy down pays its reward to every player. */
static int g_inner_kill;
u32 sv_kill(u32 killer, u32 victim) {
    if (g_inner_kill || R32(GAME_MODE) != 1) return 0;
    u32 skip = !is_player(killer) || (!is_player(victim) && mapped(victim) && R32(victim + 0x5E8) != 0);
    u32 m = D.c ? (u32)(D.c - cfg->surv) : MAX_SURV;
    int flat = D.on && m < MAX_SURV && cfg->grow[m].nocombo;
    if (D.on && mapped(victim) && is_player(killer) && tier_of(R32(victim + 0xCC)) >= 0) {
        Run *r = run_of(killer);
        if (r) { r->kills++; if (zone_of(victim) == 1) r->heads++; }
        if (dismember_pct() >= 0) {   /* a headshot kill takes the head, an explosion's a limb */
            static const char *const LIMB[4] = {"knee_l", "knee_r", "elbow_l", "elbow_r"};
            if (g_inhand >= 0 && g_inhand < 64 && (cfg->wkind[g_inhand] & 3) == 1) cut_bone(victim, LIMB[umod(rnd(), 4)]);
            else if (zone_of(victim) == 1) cut_bone(victim, "neck_01");
        }
        if (r && r->perk[DEADSHOT] && m < MAX_SURV && (s32)cfg->grow[m].ds_kill > 0 && deadeye_add(killer, cfg->grow[m].ds_kill))
            say(0xDE5D, killer, cfg->grow[m].ds_kill, 0);   /* Deadshot: Dead Eye for the kill */
        /* 2026-12-21, the user: not every kill added to the combo -- a horde enemy with a word at +0x5E8 was kept out
         * of the stats (and their kill streak); they run now with that word cleared for the call */
        if (skip && !flat && R32(victim + 0x5E8)) {
            u32 keep = R32(victim + 0x5E8);
            W32(victim + 0x5E8, 0);
            g_inner_kill = 1;
            ((fn2)F_KILL_STATS)(killer, victim);
            g_inner_kill = 0;
            W32(victim + 0x5E8, keep);
        }
    }
    if (flat && mapped(victim) && tier_of(R32(victim + 0xCC)) >= 0) {
        /* no combo (2026-12-22): the game's kill bounty and combo left out, a flat pay instead (hits still pay) */
        u32 ps[4], np = players(ps);
        int z = zone_of(victim);
        u32 wk = g_inhand >= 0 && g_inhand < 64 ? (cfg->wkind[g_inhand] & 3u) : 0;   /* the weapon in hand: dynamite, a fire bottle */
        s32 r = (s32)(wk == 1 ? cfg->grow[m].blast_pay : wk == 2 ? cfg->grow[m].fire_pay
                      : z >= 0 && (z & 0x100) ? cfg->grow[m].melee_pay : z == 1 ? cfg->grow[m].head_pay : cfg->grow[m].kill_pay);
        D.wallet += r;
        for (u32 i = 0; i < np; i++) add_money(ps[i], r);
        say(0x0BAE, (u32)r, (u32)D.wallet, 0);
        return 1;
    }
    if (D.on && mapped(victim)) {
        int t = tier_of(R32(victim + 0xCC));
        if (t >= 0 && (D.c->tiers[t].reward & 0x3FFFFFFFu)) {
            u32 ps[4], np = players(ps);
            s32 r = (s32)(D.c->tiers[t].reward & 0x3FFFFFFFu);   /* (its top bits: no crawler / no limbs off) */
            D.wallet += r;
            for (u32 i = 0; i < np; i++) add_money(ps[i], r);
            say(0x0BAD, (u32)t, (u32)r, (u32)D.wallet);
        }
    }
    return skip;
}

/* 0x1336A0, the select screen's ready test: count = confirmed players, choosing = someone still picking, confirmed =
 * someone confirmed, legal = the team setup is legal -> ready | legal << 1. One player is enough, and his mode is
 * then a Survival one; in Survival one team for everyone is legal. */
u32 sv_ready(u32 count, u32 choosing, u32 confirmed, u32 legal) {
    put_back_mode();
    u32 ready = !choosing && confirmed && count >= 2;
    if (!choosing && confirmed && count == 1) {
        ready = 1;
        u32 p = R32(PROFILE);
        if (mapped(p) && !survival_mode(R32(p + 8)) && cfg->magic == CONFIG_MAGIC) {
            W32(p + 8, cfg->first_survival);
            say(0x5010, cfg->first_survival, 0, 0);
        }
    }
    if (survival_mode(cur_mode())) legal = 1;
    return (ready ? 1u : 0u) | (legal ? 2u : 0u);
}

/* 0x36F148, a player's money set (player, value), ra its caller: in Survival lower only from the store's purchase */
s32 sv_money_set(u32 player, s32 want, u32 ra) {
    if (!in_survival()) return want;
    u32 rec = R32(player + 0x5F0);
    if (!mapped(rec)) return want;
    s32 now = (s32)R32(rec + 0xC);
    if (ra == MATCH_RESET) {   /* a level loaded, or Restart Level: from nothing again */
        if (D.on) g_restarted = 1;
        return want;
    }
    if (want < now && ra != STORE_PAID && !g_buying) return now;
    return want;
}

/* 0x35B768 / 0x35BDAC, the HUD's money put to the story's (a new HUD, a respawn): in Survival the HUD's own stays */
s32 sv_hud_money(u32 hud, s32 value) {
    if (!in_survival() || !D.on || !mapped(hud)) return value;
    s32 keep = (s32)R32(hud + 0x587C);
    if (keep < 0 || keep > 9999999) return value;
    return keep;
}

/* the store's rows: the mode's price, its rebuy price when the player has the weapon, the round it comes in */
static const Item *shop_row(u32 row) {
    if (!in_survival() || !D.on || !D.c || !mapped(row & ~3u)) return 0;
    for (u32 i = 0; i < D.c->nitems && i < MAX_ITEMS; i++)
        if (same_name(D.c->items[i].name, row)) return &D.c->items[i];
    return 0;
}
static int player_owns(u32 name) {
    u32 p = R32(STORE_PLAYER);
    if (!mapped(p) || !code_at(vt(p, 0x14C))) return 0;
    s32 idx = (s32)((fn1)F_WEAPON_INDEX)(name);
    if (idx < 0 || idx >= 96) return 0;
    return (((fn2)vt(p, 0x14C))(p, (u32)idx) & 0xFF) != 0;
}
/* 0x3FED80: the row's price (row, price) -> price */
s32 sv_price(u32 row, s32 price) {
    const Item *it = shop_row(row);
    if (!it) return price;
    s32 p = player_owns(row) && it->rebuy >= 0 ? it->rebuy : it->price;
    if (p >= 0) return p == 0 ? 1 : p;   /* 0 would fall back to the list's */
    return price;
}
/* 0x3FEBE8: 1 skips the row while its round is still ahead (in the break after round N: rounds <= N) */
u32 sv_row_hidden(u32 row) {
    const Item *it = shop_row(row);
    return it && (s32)it->round > D.round - 1;
}

/* 0x15FEA8, the HUD drawn (hud): player 1's HUD runs the director and draws the round panel */
void sv_frame(u32 hud) {
    u32 p1 = R32(PLAYERS);
    if (!mapped(p1) || R32(p1 + 0x8A8) != hud) return;
    tick();
}
