"""Showdown game modes (2026-12-18): the Showdown > Gamemodes tab.

Every Showdown mode the game's Game Modes list offers: the game's three (Bounty Hunter, Sundown, High Noon), Survival,
and modes of the user's own, each one based on one of the four. Kept in data_editor/showdown_modes.json; Apply writes:

  * FRONT.DAT / SWAT.DAT  mpmode.swui      the Game Modes list (every mode by name), the option rows' values and the
                                           Keep Inventory row (shown in a Survival-based mode only)
  * a Survival-based mode, for each map it is on (its 2- and 4-player archives):
        lvl_<map>2/4_var_<n>.enm          its roster: a slot per enemy that can be up at once + the shopkeeper
        lvl_<map>2/4.aisp                  + SurvivalSpawns (where enemies come in), SurvivalGround, SurvivalShop
        shop_ingame_lvl_<map>2/4_<n>.csv   the store's list: Bundle Size = cartridges a purchase gives,
                                           Bundles On Hand = how many times it can be bought
  * SWAT.DAT   sv<n>_<slot>.tbl / _start.stateb / _always.stateb  each slot's AI; sv<n>_shop.* the shopkeeper;
               sv<n><letter>.*  a kind's own character type (its health, speed, hit damage; _type_files);
               sv_zwalk_* / sv_zrun_*  the zombie AIs (_zombie_files);
               sv<n>_<kind>_<event>.csv + sv<n>_vo_<code>.actb  the voice lines (a random one each time);
               snd_<SndBegin + 98>.csv  each map's own list of streams, with the modes' lines added (voice_lists)
  * the Xbox recomp: showdown_modes.txt + survival_mode<N>.txt in mods\\RDR Modding Studio (hookmods.write_xbox): the
    director's rounds (fixed enemies + random picks from a pool), rewards, the store's prices / rebuy prices /
    unlock rounds, opening and break seconds, Keep Inventory's default (src/game/survival.cpp in the recomp)

  * the PS2: the same game files, and the code mod "survival" (codemods_survival: its C in 03_Tools/ps2code/survival)
    put on the working disc's executable by the Data Editor's build whenever there is a Survival-based mode
    (ps2_wanted), with the modes' table this module packs (ps2_config: the same rules as the recomp's files, PS2
    limits in check()). A shopkeeper the working disc's SWAT.DAT does not have is brought into it from the level
    archive that has him (_bring_keeper; the game's own01 is in both games' SWAT.DAT).
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import struct
import zlib

from . import actbfile as AF
from . import stateb as SB
from .doorwork import name_hash, _ftext

FILE = "showdown_modes.json"
CUE = -166898972                      # 0xF60D52E4: the command the director calls a slot in with
LEAVE = "SurvShopLeave"               # the command that sends the shopkeeper away (its name hash)
OPEN = "SurvShopOpen"                 # the command that opens his store: the game code sends it on X / Square beside him
# perk machines (2026-12-21, the user: "Double Tap (double damage), Juggernog (Double health), Quick Revive (Faster
# health regen), Stamina Up (1.5x run speed)"): a spot on each map where X / Square buys the perk; lost with a life
PERKS = [("doubletap", "Double Tap", "double damage"), ("juggernog", "Juggernog", "double health"),
         ("quickrevive", "Quick Revive", "health comes back twice as fast, after half the wait"),
         ("staminup", "Stamina Up", "runs 1.35 times as fast"),
         # (2026-12-21, the user: "For Pack-a-Punch, add more damage, bigger clip, fully automatic mode, and faster fire
         # rate as options for weapons") -- a machine like the perks', its settings per weapon (pap_options)
         ("packapunch", "Pack-a-Punch", "upgrades a weapon: more damage, a bigger clip, faster or fully automatic fire"),
         ("speedcola", "Speed Cola", "reloads twice as fast"),
         # (2026-12-22, the user: "PHD Flopper, that makes the player immune to fire damage") -- fire, explosions and
         # one's own weapons do nothing to who has it (game/survival.cpp, survival.c)
         ("phdflopper", "PHD Flopper", "no damage from fire, explosions or your own weapons"),
         # (2026-12-22, the user: "Deadshot ... a slow deadeye recharge overtime, plus awards a quarter bar of deadeye,
         # every kill"): the Dead Eye meter found 2026-12-23 (Xbox: the player's record +0x4CC, in tanks)
         ("deadshot", "Deadshot", "Dead Eye comes back slowly, and a quarter tank for every kill"),
         # (2026-12-23, the user: "an added perk called, Mule Kick that will allow the user to have up to 3 primaries and
         # all throwables") -- with the mode's weapon limit (Rules)
         ("mulekick", "Mule Kick", "carries one more gun (still one throwable)"),
         # (2026-12-25, the user: "Widows Wine, that will, when hit explode your throwable weapon on top of you without
         # hurting the player and damages nearby zombies and consumes ammo doing so")
         ("widowswine", "Widow's Wine", "when a zombie hits you, your throwable goes off on you: it hurts the zombies near, "
                                        "not you (one of it used)"),
         # (2026-12-25, the user: "PHD Slider that makes it so when you forward dive, side flip and back pedal, you can
         # push zombies out of the way")
         ("phdslider", "PHD Slider", "diving, rolling or flipping pushes zombies out of your way")]
XBOX_ONLY_PERKS = ("widowswine", "phdslider")   # (Xbox only: the PS2's Survival code has the first nine)
PERK_IDS = [p[0] for p in PERKS]
DEFAULT_PERKS = [dict(kind="juggernog", price=2500, round=1), dict(kind="doubletap", price=2000, round=2),
                 dict(kind="quickrevive", price=1500, round=1), dict(kind="staminup", price=2000, round=3)]
MAX_PERKS = 6
SPAWN_GROUP = "SurvivalSpawns"
GROUND_GROUP = "SurvivalGround"        # the main floor's points alone (_main_floor): zombies and the shopkeeper
SHOP_GROUP_POINTS = "SurvivalShop"
BASES = ("bounty", "sundown", "highnoon", "survival")
BASE_NAMES = {"bounty": "Bounty Hunter", "sundown": "Sundown", "highnoon": "High Noon", "survival": "Survival"}
# the Showdown maps (their 2- and 4-player archives are lvls_m2/<map>2.dat and lvls_m4/<map>4.dat)
MAPS = ["bridge", "coach", "core", "flash", "fort", "ghost", "gun", "hng", "int", "mans", "perf", "ranch", "shernit",
        "colseum"]
# as the map poster names them (postermultiview.swui LOOKUPDATA)
MAP_NAMES = {"bridge": "The Bridge", "coach": "Sunset Canyon", "core": "The Mine", "flash": "Fallen Creek",
             "fort": "Desert Fortress", "ghost": "Fairground", "gun": "Ghost Town", "hng": "Twin Rocks",
             "int": "The Mansion", "mans": "Mansion Grounds", "perf": "Broken Creek", "ranch": "The Ranch",
             "shernit": "Widows Patch", "colseum": "The Coliseum"}

# the AI an enemy kind fights with: the Showdown bots' own (these work on any Showdown map; Mansion's soldier AI crashed
# a Showdown map, 2026-12-18)
AI = {
    "gunman": dict(label="Gunman (bot AI, pistols)", attack="hedgehog_bot_attack", dodge="hedgehog_bot_dodge",
                   search="hedgehog_bot_search", partner="ncbdodge", special="ncbdodge"),
    # (2026-12-21: the game's Unified bot fights only an enemy it has noticed (who2(3,1)) and a horde enemy never notices
    # a Showdown player -- Ugly Chris and the rsd riflemen walked up and stood there. Now the gunman's own AI, which
    # goes for the Showdown opponent, without its pistol checks: _gun_files)
    "unified": dict(label="All-round (any weapon)", attack="sv_gun_attack", dodge="sv_gun_dodge",
                    search="hedgehog_bot_search", partner="ncbdodge", special="ncbdodge", gun=True),
    # ours (_zombie_files): no gun AI -- straight at the nearest player wherever they are, and a kick up close
    "zombie": dict(label="Zombie, walks (melee only)", attack="sv_zwalk_attack", dodge="sv_zwalk_dodge",
                   search="sv_zwalk_search", partner="sv_zwalk_dodge", special="sv_zwalk_dodge", melee=True, pace=0.4),
    "zombie_run": dict(label="Zombie, runs (melee only)", attack="sv_zrun_attack", dodge="sv_zrun_dodge",
                       search="sv_zrun_search", partner="sv_zrun_dodge", special="sv_zrun_dodge", melee=True, pace=1),
}


def _has_clip(name):
    try:
        from . import zombie_swing_blob as _ZS
        return name + ".anim" in _ZS.clips()
    except Exception:                                           # noqa: BLE001
        return False


# a crawler (2026-12-23, the user: "implement crawler zombies. Creating a crawler should come from exploding a zombie
# without killing it"): the Black Ops crawl clips for every move (personal builds, where the clips are -- a .rep must
# never name a clip the build does not ship); the game code turns a zombie a blast leaves alive into one (CRAWLER line)
CRAWL_ZOMBIE = {}


def clips_changed():
    """The crawling kinds there are, by the clips there are now (a Mod imported can bring them: zombieclips.py)."""
    AI.pop("zombie_crawl", None)
    AI.pop("zombie_crawl_run", None)
    if _has_clip("zmb_crawl"):
        AI["zombie_crawl"] = _CRAWL_AI
    if _has_clip("zmb_crawl_run"):
        AI["zombie_crawl_run"] = _CRAWL_RUN_AI
    run = "zmb_crawl_run" if _has_clip("zmb_crawl_run") else "zmb_crawl"
    CRAWL_ZOMBIE.update(_CRAWL_SLOTS, _for_run=run, _for_run2=run)


_CRAWL_AI = dict(label="Zombie, crawls (melee only)", attack="sv_zcrawl_attack", dodge="sv_zcrawl_dodge",
                 search="sv_zcrawl_search", partner="sv_zcrawl_dodge", special="sv_zcrawl_dodge", melee=True,
                 pace=0.4, crawl=True)
# a running crawler (2026-12-23, the user: "different speed animations for when they're going at a walking speed or
# running speed for crawling too. Use them accordingly"): a running kind's crawling copy runs (pace 1) on the crawl
# sprint (zmb_crawl_run, the crawlers' run slots); a walking kind's crawls at a walk
_CRAWL_RUN_AI = dict(label="Zombie, crawls fast (melee only)", attack="sv_zcrawlr_attack",
                     dodge="sv_zcrawlr_dodge", search="sv_zcrawlr_search", partner="sv_zcrawlr_dodge",
                     special="sv_zcrawlr_dodge", melee=True, pace=1, crawl=True)
_CRAWL_SLOTS = {"_for_wlk": "zmb_crawl", "_for_run": "", "_for_run2": "",
                "_stn_idl_01": "zmb_crawl_idl", "_stn_idl_02": "zmb_crawl_idl", "_stn_idl_03": "zmb_crawl_idl",
                "_stn_idl_04": "zmb_crawl_idl", "_fst_rgt_hit": "zmb_crawl_atk", "_fst_lft_hit": "zmb_crawl_atk",
                "_fst_rgt_pst_hit": "zmb_crawl_rec", "_for_kck": "zmb_crawl_atk"}
clips_changed()
# (2026-12-27, the user: "Crawler attack animations are still too long. They attack, wait for like 5 seconds": the swing was
# 1.5 s and what plays after a swing (_pst_hit) the crawl's idle, 2.6 s: the swing played faster (its wind-up and its lying
# there cut), and 0.13 s of its own end after it)
CRAWL_ATK_FRAMES = [0, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 28, 31, 34, 36, 38, 40, 42, 43]
CRAWL_SPEED = 45   # % of its character's walk, where the kind sets none
# fire rate / accuracy presets (swat.dat tables)
FIRE = ["FireTbl_easy", "FireTbl_med", "FireTbl_hard", "NormalBotFiretbl", "nofire"]
ACCURACY = ["AccuracyTbl_low", "AccuracyTbl_med", "AccuracyTbl_high"]
# What an enemy fights with. A roster names a weapon by its place in the character's own list (<code>.ars, else the
# game's npc.ars), so a kind's weapon is looked up there by name
# (2026-12-19; a fixed table before gave Ugly Chris his sawn-off for a "repeater"). name: (the usual place, the weapons it
# stands for, the best first, how many it carries: thrown ones run out)
WEAPON_CLASSES = {
    "pistol": (0, ("six_shooter", "revolver", "pacificador", "inquisitor", "widowmaker", "scorpion", "old_pistol",
                   "black_pistol", "showstopper", "faith", "lightning"), 1),
    "twin pistols": (1, ("twin_revolvers", "showstoppers"), 1),
    "shotgun": (2, ("sawn_off", "escopeta", "zwei_fasser", "twelve_guage"), 1),
    "rifle": (3, ("repeater_rifle", "halcon_rifle", "bayonet_rifle", "oppressor", "breech_loader", "owl_rifle",
                  "high_calibre", "the_lion"), 1),
    "bow": (4, ("sacred_bow",), 1),
    "knife": (5, ("knife", "hunting_knife"), 1),
    "dynamite": (6, ("dynamite",), 100),
    "molotov": (7, ("molotov",), 100),
    "none": (-1, (), 0),                        # bare hands: the zombie AI's
}
OLD_WEAPONS = {"repeater": "shotgun"}           # a name saved before 2026-12-19 -> what it gave in the game
# 2026-12-21, the user: "Make the weapon select for enemies be specific weapons rather than pistol, rifle, shotgun". A
# kind names one weapon; a class saved before is the weapon it gave (npc.ars' own, the first of its class there)
CLASS_WEAPON = {"pistol": "six_shooter", "twin pistols": "twin_revolvers", "shotgun": "sawn_off", "rifle": "halcon_rifle",
                "bow": "sacred_bow", "knife": "knife", "dynamite": "dynamite", "molotov": "molotov"}
NPC_ARS = ("six_shooter", "twin_revolvers", "sawn_off", "halcon_rifle", "sacred_bow", "knife", "dynamite", "molotov")


def weapon_class(w):
    """The class (WEAPON_CLASSES' key) of a weapon name or class, None when unknown."""
    w = str(w or "").lower()
    if w in WEAPON_CLASSES:
        return w
    return next((c for c, (_u, names, _n) in WEAPON_CLASSES.items() if w in names), None)


def weapon_label(w):
    return "_".join(p.capitalize() if p not in ("of",) else p for p in str(w).split("_"))
USUAL_WEAPONS = 8                               # with neither list to read
# _type_files: RepulsionDist -- the game's own 0.45 m (2026-12-21, the user: "separate a little bit from each other so
# they're not just on top of one another"; 0 had them in one spot, 0.7 kept them so far apart their punches missed)
ZOMBIE_SPACE = 0.45
# a zombie swings at a player this near (1.8, then 2.2, 2.6: "more reach", 2026-12-22; 1.9 on 2026-12-24, the user:
# "they swing before they're actually in distance to hitting you, causing avoiding their attacks to be a little too
# easy" -- the hit itself still lands up to 3 m, game/survival.cpp)
FAR_M = 45.0          # far zombies respawn (m; 0 off) -- the default
SPAWN_NEAR_M = 35.0   # open-ground zombies come in this near a player (m; 0 anywhere)
ZOMBIE_REACH = 1.5   # (1.9 until 2026-12-24, the user: "they need to get a little closer to the player before swinging to actually connect their attack from the front")
ZW_NEAR, ZW_FAR = 2.0, 2.6              # at its window: a player this near is attacked, back to the boards past ZW_FAR
# a zombie's walk: ours (zombie_swing_blob.py), the game's walk with its steps kept and the arms held out -- the drag walk
# (red_grb_for_wlk) the first zombies had stuttered, lurching back again and again (the user, 2026-12-21)
WALK_ZOMBIE = "zmb_walk"
# a zombie's punches and kick: our own overhead arm swings (zombie_swing_blob.py; 2026-12-21, the user: "a zombie type
# arm swing for when they attack" instead of the regular punch)
# (2026-12-22, the user: the game plays a zombie's right punch and then its left one -- two swings; the double clip in
# both made four. "Swinging twice, and that one animation send out two attacks": the right / left swings again, and the
# director deals a second hit 0.5 s after the first, game/survival.cpp SecondHits / survival.c second_hits)
SWING_ZOMBIE = {"_fst_rgt_hit": "zmb_swing_r", "_fst_rgt_pst_hit": "zmb_swing_l", "_for_kck": "zmb_swing_r",
                "_fst_lft_hit": "zmb_swing_l"}   # (the follow-through the left swing: one arm, then the other)
# the run and the deaths, played only when the project has such clips (zombieclips.py:
# 2026-12-23, the user: "wire the starter set into Zombies mode"); a .rep must never name a clip the build does not ship.
# The game's _for_die is shot from the front (Red's falls back), _rev_die from behind (falls forward 2.6 m)
MORE_ZOMBIE = {"_for_run": "zmb_run", "_for_run2": "zmb_run",
               "_for_die": "zmb_dth_f", "_bod_for_die": "zmb_dth_f", "_sho_for_die": "zmb_dth_f", "_low_for_die": "zmb_dth_f",
               "_bod_rev_die": "zmb_dth_b", "_sho_rev_die": "zmb_dth_b", "_low_rev_die": "zmb_dth_b",
               # the climbs' jumps (2026-12-25, the user: "Use the BO3 jump animations"): started by the game code
               "_upp_jmp": "zmb_jump_up", "_for_jmp": "zmb_jump_dn", "_for_big_jmp": "zmb_jump_dn"}
RUNNER_REACH = 2.8   # (12-25: was 3.0, "dialed back just a smidge" to 2.6; then "a very slight increase in their attack reach" with a slower run: 2.8); a running zombie's swing begins this far off (its lunge carries it in; game/survival.cpp HoldGround)
VOICE_EVENTS = ("spawn", "hurt", "foot", "death", "idle", "ambient", "sprint", "near", "taunt", "attack", "window", "burn")
# the lines that come again and again (2026-12-23, the user: "add more voice line options, as you're currently not
# covering all options" -- Black Ops' zombies have ambient, sprint, behind, attack, taunt, crawler, burning ones): each
# plays from the kind's always-running state when its condition holds, then waits this long before the next
VOICE_WAIT = {"idle": 9.0, "ambient": 7.0, "sprint": 5.0, "near": 5.0, "taunt": 8.0, "attack": 4.0, "window": 6.0, "burn": 4.0}
BANK_HOLD = 3.5   # (a bank line of a moment with no wait: its action held this long, its sound with it)
# (2026-12-24, the user: "lines added for when one's shot in the foot and some random taunts of when they're chasing
# you": "foot" when a lower leg is hit, in place of the hurt line; "taunt" now and then while it comes at a player)
FOOT_HIT = "(who1(0).justhitlegleftlower == 1) or (who1(0).justhitlegrightlower == 1)"
_ALIVE = "who1(0).health > 0"
VOICE_WHEN = {   # (condition, priority) in the always-running state; "sprint" takes the place of "ambient" for runners
    "burn": ("who1(0).onfire == 1", 4),
    "attack": ("who2(3,1).dist < 2.2", 3),
    "near": ("(who2(3,1).dist >= 2.2) and (who2(3,1).dist < 6)", 2),
    "taunt": ("(who2(3,1).dist >= 3) and (who2(3,1).dist < 25)", 1),
    "window": ("who0(17).dist <= 1.2", 2),
    # (2026-12-24, the user: "Add another voice line for the zombies for when they're idle": no player within 25 m --
    # the walking / running growls from 6 to 25 m now)
    "idle": ("who2(3,1).dist >= 25", 1),
    "ambient": ("(who2(3,1).dist >= 6) and (who2(3,1).dist < 25)", 1),
    "sprint": ("(who2(3,1).dist >= 6) and (who2(3,1).dist < 25)", 1),
}
# the in-game Lives row's choices (game/survival.cpp kLivesChoices -- the same, in order; 100 rows crashed the page)
LIVES_CHOICES = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 25, 30, 40, 50, 75, 99)
# the moments the Xbox game code voices itself in a Zombies mode (a sound bank's line now and then by distance, game/
# survival.cpp VoiceTick) -- left out of the AI's always-running state there, where they were never heard (2026-12-24).
# 2026-12-26, the user: "zombies would go up to them and just stand there": the swinging, hit, window and burning ones too --
# each such line held the AI's one action 4 s and more, so a zombie beside a player swung once in 7.7 s
BOSS_SHOUT = "shout"   # (the boss's own moment: his shout as he gets up, 2026-12-29)
GAME_VOICE = ("taunt", "ambient", "sprint", "idle", "near", "attack", "window", "burn", "hurt", "foot")
# the PS2 code's table (ps2code/survival/survival.h: MAX_SURV, MAX_TIERS, MAX_ROUNDS, MAX_ITEMS, MAX_PARTS)
PS2_MAX = dict(modes=4, kinds=12, rounds=16, items=24, parts=12, at_once=14)
# 2026-12-21, the user: "Xbox will be able to handle more, so we could have more enemy types, more spawned in at a
# time". The game makes 15 slots for AI characters as it starts (the horde and the shopkeeper share them): the PS2 keeps
# those (14 enemies at once); the recomp makes 48 when a Survival mode is set up. A mode past the PS2's counts is played
# in full on the Xbox; the PS2 takes its first kinds / rounds / items (ps2_notes says which).
XBOX_MAX = dict(kinds=24, rounds=99, at_once=90)   # the physics holds 100 moving bodies (2026-12-23)   # (32 until 2026-12-22: 72 AI slots now)
PS2_MAGIC = 0x46435653                 # "SVCF"

DEFAULT_ENEMIES = [
    dict(id="gunman", name="Gunman", type="rhd", ai="gunman", weapon="six_shooter", fire="FireTbl_easy",
         accuracy="AccuracyTbl_low", reward=50, at_once=5, voice={}),
    dict(id="rifleman", name="Rifleman", type="rsd", ai="unified", weapon="halcon_rifle", fire="FireTbl_med",
         accuracy="AccuracyTbl_med", reward=100, at_once=2, voice={}),
    dict(id="brute", name="Brute", type="ugl", ai="unified", weapon="sawn_off", fire="FireTbl_med",
         accuracy="AccuracyTbl_med", reward=200, at_once=2, voice={}),
    dict(id="boss", name="Boss", type="sev", ai="unified", weapon="sawn_off", fire="FireTbl_hard",
         accuracy="AccuracyTbl_med", reward=600, at_once=1, voice={}),
]
DEFAULT_ROUNDS = [
    dict(gap=4, fixed={"gunman": 3}, pool={}, picks=0),
    dict(gap=3, fixed={"gunman": 4, "rifleman": 1}, pool={"gunman": 3, "rifleman": 1}, picks=1),
    dict(gap=3, fixed={"gunman": 4, "rifleman": 2, "brute": 1}, pool={"gunman": 3, "rifleman": 2}, picks=2),
    dict(gap=2.5, fixed={"gunman": 5, "brute": 2, "boss": 1}, pool={"gunman": 4, "rifleman": 2, "brute": 1}, picks=3),
]
DEFAULT_SHOP = [
    dict(item="Sawn_Off", price=250, rebuy=60, ammo=12, stock=9, round=1),
    dict(item="Twelve_Guage", price=675, rebuy=90, ammo=16, stock=9, round=2),
    dict(item="Repeater_Rifle", price=800, rebuy=100, ammo=30, stock=9, round=2),
    dict(item="Twin_Revolvers", price=800, rebuy=80, ammo=24, stock=9, round=3),
    dict(item="Widowmaker", price=2000, rebuy=150, ammo=24, stock=9, round=4),
    dict(item="Dynamite", price=220, rebuy=220, ammo=3, stock=5, round=1),
    dict(item="Bayonet_Rifle", price=600, rebuy=70, ammo=20, stock=9, round=2),
    dict(item="The_Lion", price=750, rebuy=80, ammo=24, stock=9, round=3),
    dict(item="High_Calibre", price=3000, rebuy=200, ammo=12, stock=9, round=4),
]
# the ready-made Zombie Horde (the editor's Add a mode): slow ones in numbers, runners later, a few big ones. Each
# punches about every 0.6 s, for its hit (a Showdown player has 150 health)
ZOMBIE_ENEMIES = [
    dict(id="zombie", name="Zombie", type="gwk", ai="zombie", weapon="none", fire="nofire",
         accuracy="AccuracyTbl_low", reward=30, at_once=8, health=60, speed=100, hit=5, voice={}),
    dict(id="runner", name="Runner", type="rhd", ai="zombie_run", weapon="none", fire="nofire",
         accuracy="AccuracyTbl_low", reward=60, at_once=4, health=40, speed=90, hit=4, voice={}),
    dict(id="hulk", name="Hulk", type="ugl", ai="zombie", weapon="none", fire="nofire",
         accuracy="AccuracyTbl_low", reward=250, at_once=2, health=600, speed=80, hit=15, voice={}),
]
ZOMBIE_ROUNDS = [
    dict(gap=2, fixed={"zombie": 6}, pool={}, picks=0),
    dict(gap=1.5, fixed={"zombie": 10}, pool={"zombie": 1}, picks=2),
    dict(gap=1.5, fixed={"zombie": 10, "runner": 3}, pool={"zombie": 3, "runner": 1}, picks=4),
    dict(gap=1.2, fixed={"zombie": 14, "runner": 5, "hulk": 1}, pool={"zombie": 3, "runner": 2}, picks=5),
    dict(gap=1, fixed={"zombie": 16, "runner": 8, "hulk": 2}, pool={"zombie": 3, "runner": 2}, picks=8),
]
# What the game's store can sell (2026-12-19, seen on the Xbox): it shows a row only when its picture set (the list's
# movie, shop_gun: Tombstone's gun shop) has that item, so a Molotov, a Hot Bath or a Strong Drink never showed. The gun
# shop's weapons (invmasterlist "weapon" rows named in shop_gun), their upgrades (_u) included.
SHOP_SELLABLE = (
    "Old_Pistol", "Old_Pistol_u", "Revolver", "Revolver_u", "Twin_Revolvers", "Twin_Revolvers_u", "Widowmaker",
    "Widowmaker_u", "Scorpion", "Breech_Loader", "Breech_Loader_u", "The_Lion", "The_Lion_u", "Twelve_Guage",
    "Twelve_Guage_u", "Owl_Rifle", "Owl_Rifle_u", "Repeater_Rifle", "Repeater_Rifle_u", "High_Calibre",
    "High_Calibre_u", "Six_Shooter", "Six_Shooter_u", "Pacificador", "Pacificador_u", "Inquisitor", "Halcon_Rifle",
    "Halcon_Rifle_u", "Bayonet_Rifle", "Bayonet_Rifle_u", "Oppressor", "Sawn_Off", "Sawn_Off_u", "Escopeta",
    "Escopeta_u", "Zwei_Fasser", "Knife", "Dynamite")
_SELLABLE_LOW = {n.lower() for n in SHOP_SELLABLE}
# the first defaults' store rows the store never showed -> the defaults' rows in their place
_UNSELLABLE_SWAP = {"molotov": "Bayonet_Rifle", "hotbath": "The_Lion", "strongdrink": "High_Calibre"}


def default_survival():
    """Every map: on one the mode has no files for, its first round never ends (no enemy can come in; 2026-12-19)."""
    return dict(var=1, opening=8, brk=25, keep=True, endless=1, shopkeeper="own01", maps=list(MAPS),
                enemies=copy.deepcopy(DEFAULT_ENEMIES), rounds=copy.deepcopy(DEFAULT_ROUNDS),
                shop=copy.deepcopy(DEFAULT_SHOP), **copy.deepcopy(MORE_DEFAULTS))


# the settings of 2026-12-21 (lives, health back, the game-over screen, perk machines): an older mode gets these
MORE_DEFAULTS = dict(lives=0, regen_delay=5.0, regen_rate=0.0, end_music="", end_secs=18.0, perks=[],
                     intro_music="", loop_music="", round_music="", music_off=False, win_music="")
# the mode's music slots (2026-12-23): its stream list rows' music ID -- the game-over one as the levels' own music (124, the
# one faded out as the game ends); the intro and level loop 126 (the level's own 124 is faded while they play), a round
# change 127 (over the loop)
MUSIC_SLOTS = (("end_music", 124), ("win_music", 124), ("intro_music", 126), ("loop_music", 126), ("round_music", 127))


# downed and revived (2026-12-26, the user: "a whole bleed out system of going into a crawl animation, being able to shoot
# your pistol and crawl around slowly while on a countdown until you bleed out and die ... reviving a downed player ... a
# hold time of like 5 seconds and get halved when you have Quick Revive"): each number's (default, least, most)
# (crawl 25 until 2026-12-27, the user: "Slow down the crawl speed of being downed": a stored 25 becomes 15 once, load(); and 7.5 since
# later that day, "crawling is still a bit too fast, maybe halve the current speed": new modes, a stored number is kept;
# gun: the bullets the pistol has while down)
DOWN_NUMS = dict(bleed=(45.0, 5, 600), hold=(5.0, 0.5, 60), quick=(2.5, 0.25, 60), crawl=(7.5, 1, 100), health=(50.0, 1, 100),
                 lose=(5.0, 0, 100), losemax=(500.0, 0, 1000000), gun=(32.0, 0, 999))


def down_rules(sv):
    """{on, bleed, hold, quick, crawl, health, lose, losemax, gun, perks (lost going down)} of a Survival-based mode: on by default in a Zombies mode only."""
    d = sv.get("down") if isinstance(sv.get("down"), dict) else {}
    out = dict(on=bool(d["on"] if d.get("on") is not None else sv.get("zombies")),
               perks=bool(d["perks"] if d.get("perks") is not None else True))
    for k, (dflt, lo, hi) in DOWN_NUMS.items():
        try:
            v = float(d[k]) if d.get(k) not in (None, "") else dflt
        except (TypeError, ValueError):
            v = dflt
        out[k] = max(lo, min(hi, v))
    return out


def shield_rules(sv):
    """{on, health} of the shield built at a table on the map (2026-12-27, the user's shield build tables: three parts, 1,000
    health, a new one free at the table once it breaks): on by default in a Zombies mode only."""
    d = sv.get("shield") if isinstance(sv.get("shield"), dict) else {}
    try:
        hp = int(float(d["health"])) if d.get("health") not in (None, "") else 1000
    except (TypeError, ValueError):
        hp = 1000
    # worn (2026-12-28, the user: "options for "Damaged models" that shows the shield model being physically damaged when it's
    # health gets to a specified increment"): the shares of its health its three damaged models show from; 0: that one unused
    worn = []
    for i, dflt in enumerate(SHIELD_WORN):
        try:
            worn.append(max(0.0, min(100.0, float((d.get("worn") or [])[i]))))
        except (TypeError, ValueError, IndexError):
            worn.append(dflt)
    return dict(on=bool(d["on"] if d.get("on") is not None else sv.get("zombies")), health=max(1, min(100000, hp)),
                show_worn=bool(d.get("show_worn", True)), worn=worn)


SHIELD_WORN = (75.0, 50.0, 25.0)

# The power-up cards a killed zombie can drop (2026-12-28, the user: "I want to add a powerup system using the cards"): the
# kind -> (name, seconds, dollars for each player, weight); the picture on them and their models: power_models.py
POWER_CARDS = {"insta": ("Insta-Kill", 30, 0, 10), "double": ("Double Points", 30, 0, 10), "nuke": ("Nuke", 0, 400, 7),
               "hammer": ("Hammer", 0, 200, 8), "ammo": ("Max Ammo", 0, 0, 10)}


def _num(v, dflt, low, high):
    try:
        v = float(v)
        return max(low, min(high, v)) if v == v else dflt
    except (TypeError, ValueError):
        return dflt


def power_rules(sv):
    """{on, chance (% a kill), most (a round), cards: {kind: {on, weight, secs, points}}}: on by default in a Zombies mode."""
    d = sv.get("powerups") if isinstance(sv.get("powerups"), dict) else {}
    cards = {}
    for k, (_name, secs, points, weight) in POWER_CARDS.items():
        c = (d.get("cards") or {}).get(k) or {}
        cards[k] = dict(on=bool(c.get("on", True)), weight=int(_num(c.get("weight"), weight, 0, 100)),
                        secs=_num(c.get("secs"), secs, 0, 600), points=int(_num(c.get("points"), points, 0, 100000)),
                        loud=_num(c.get("loud"), 100, 0, 200))
    return dict(on=bool(d["on"] if d.get("on") is not None else sv.get("zombies")), chance=_num(d.get("chance"), 4.0, 0, 100),
                most=int(_num(d.get("most"), 4, 0, 50)), cards=cards, size=_num(d.get("size"), 100, 20, 150))


def yard_of(box, doors):
    """The train yard [x0, z0, x1, z1] a boss fight is locked in: the wreck's own box, each side drawn in to the inside of a door
    that stands in it or near it (2026-12-28, the user: "Lock the player in the train yard")."""
    x0, z0, x1, z1 = (float(v) for v in box)
    q, r = [x0 + .6, z0 + .6, x1 - .6, z1 - .6], .45             # (r: a player's own half width, the door's)
    for dr in doors:
        at = dr.get("at") or []
        if len(at) != 3:
            continue
        x, z = float(at[0]), float(at[2])
        if x0 - 1 < x < x1 + 1:
            if abs(z - z0) < 4:
                q[1] = max(q[1], z + r)
            elif abs(z - z1) < 4:
                q[3] = min(q[3], z - r)
        if z0 + 4 < z < z1 - 4:
            if abs(x - x0) < 4:
                q[0] = max(q[0], x + r)
            elif abs(x - x1) < 4:
                q[2] = min(q[2], x - r)
    return q


def boz_most(sv):
    """BOZ rounds: the most zombies up at once (2026-12-29, the user: "the max zombie count is only 18 seemingly. I'd like that
    increased to 30 on the BOZ round settings")."""
    return int(_num(sv.get("boz_max"), 30, 1, XBOX_MAX["at_once"]))


def up_rounds(sv):
    """[(first round, last round, most zombies out at one time)] -- 2026-12-29, the user: "add a Zombies at one time limit per round
    ... if not specified, max amount is used". Where two rows meet, the later one counts."""
    out = []
    for r in sv.get("up_rounds") or []:
        a = int(_num(r.get("from"), 1, 1, 999))
        out.append((a, max(a, int(_num(r.get("to"), a, 1, 999))), int(_num(r.get("most"), XBOX_MAX["at_once"], 1, XBOX_MAX["at_once"]))))
    return out


def crawl_slow(sv):
    """(how many % of the running crawlers are slow ones, their speed as a share of a runner's) -- 2026-12-29, the user: "add some
    slow variants to the running crawlers"."""
    return _num(sv.get("crawl_slow"), 60, 0, 100), _num(sv.get("crawl_slow_speed"), 0.45, 0.1, 1)


def boz_pace(sv):
    """How fast the zombies come in with BOZ on, in % of Black Ops' own pace (2 s between two in round 1) -- 2026-12-29, the user:
    "zombies may be spawning in too many too quick": there they have a window to get through first, here they come up near the players."""
    return int(_num(sv.get("boz_pace"), 70, 20, 300))


def run_pace(sv):
    """(the running kinds' speed as a share of their own, the round they run at their own from) -- 2026-12-29, the user:
    "runner zombies should have slower run, and then late runs start running at this speed instead"."""
    return _num(sv.get("run_early"), 0.75, 0.3, 1), int(_num(sv.get("run_full"), 15, 1, 999))


def loose_change(sv):
    """The money for crouching in front of a perk machine, once a machine for one player (2026-12-29, the user); 0: off."""
    d = sv.get("loose_change") if isinstance(sv.get("loose_change"), dict) else {}
    return 0 if d.get("on") is False else int(_num(d.get("money"), 100, 0, 100000))


def special_more(sp):
    """The special rounds' growth for every normal round played (2026-12-29, the user: "Each time a normal round, make it count
    towards the fidget round getting it's spawn increase"): not set, a third of the growth a special round."""
    grow = max(0, min(99, int(_num(sp.get("grow"), 0, 0, 99))))
    return int(_num(sp.get("grow_normal"), int(grow / 3.0 + 0.5), 0, 99))


def special_start(sp):
    """The first special round's enemies for a player alone, the later ones then growing as the normal rounds do (2026-12-29, the user:
    "The increase is way too high. Starting at 25 on solo seems good, then make it increment the way normal rounds do"); 0: by its
    own table."""
    return 0 if sp.get("natural") is False else max(1, min(200, int(_num(sp.get("start"), 25, 1, 200))))


def box_sure(sv):
    """(from, to): the mystery box's first spins that always give a weapon, a number picked between them each match (2026-12-29, the
    user: "Mystery box should have guranteed weapon hits for the first 3-5 spins"); 0 0: none."""
    v = sv.get("box_sure") if isinstance(sv.get("box_sure"), (list, tuple)) and len(sv.get("box_sure")) == 2 else (3, 5)
    a, b = int(_num(v[0], 3, 0, 99)), int(_num(v[1], 5, 0, 99))
    return a, max(a, b)


def special_drops(sv):
    """{last, card, perfect, perfect_card}: what a special round leaves behind (2026-12-28, the user: "Special round needs the option
    to have the final zombie drop a powerup, add an extra power up option for if 100% accuracy was met too"); a card's name or any."""
    d = ((sv.get("special") or {}).get("drops") or {}) if isinstance((sv.get("special") or {}).get("drops"), dict) else {}
    card = lambda k: d.get(k) if d.get(k) in POWER_CARDS else "any"
    return dict(last=bool(d.get("last")), card=card("card"), perfect=bool(d.get("perfect")), perfect_card=card("perfect_card"))


def voice_rest(sv):
    """Seconds before the same line may be heard again from any zombie (2026-12-28, the user: "I need a limiter on this so you
    don't constantly hear the same sounds over and over")."""
    return _num(sv.get("voice_rest"), 10.0, 0, 120)


def banks_rule(sv):
    """"own" (each player their own money) or "shared" (every kill pays every player): own by default in a Zombies mode."""
    v = sv.get("banks")
    return v if v in ("own", "shared") else "own" if sv.get("zombies") else "shared"


def ally_bots(sv):
    """The computer's players fight as allies and train the zombies: by default in a Zombies mode."""
    v = sv.get("ally_bots")
    return bool(v if v is not None else sv.get("zombies"))


def zombie_survival():
    """The ready-made Zombie Horde: Survival's rules, store and maps with the zombies' enemies and rounds."""
    return dict(default_survival(), endless=3, enemies=copy.deepcopy(ZOMBIE_ENEMIES), rounds=copy.deepcopy(ZOMBIE_ROUNDS),
                zombies=True, no_combo=True, kill_pay=60, head_pay=100, melee_pay=130, box_price=BOX_PRICE, box_weapons=list(BOX_WEAPONS))


# the mystery box (2026-12-21, the user's Zombies list): its price and what it can give (swat.guns names)
BOX_PRICE = 950
BOX_CARTRIDGES = 60      # what a box weapon comes with (its own "Cartridges": Game Modes > Zombies > Mystery box)
# (the plain ones: on a map with Pack-a-Punch the upgraded "+" ones are the Pack-a-Punched ones)
BOX_WEAPONS = ("twin_revolvers", "showstoppers", "widowmaker", "twelve_guage", "zwei_fasser", "escopeta",
               "high_calibre", "the_lion", "repeater_rifle", "oppressor", "sacred_bow", "dios_martillo",
               "dynamite", "molotov")


# the game's own option rows (mpmode.swui), editable values: [label, value]
DEFAULT_OPTIONS = {
    "bounty": {"Bounty Limit": [["3000", "3000"], ["5000", "5000"], ["10000", "10000"], ["15000", "15000"],
                                ["20000", "20000"]]},
    "sundown": {"Fight Time": [["3 minutes", "180"], ["5 minutes", "300"], ["10 minutes", "600"], ["15 minutes", "900"],
                               ["1 minute", "60"]]},
    "highnoon": {"Number of Wins": [["3", "3"], ["5", "5"], ["7", "7"], ["10", "10"], ["1", "1"]],
                 "Duel Rules": [["To the Death", "death"], ["First Hit", "onehit"]]},
}
POWER_UPS = [["Off", "0"], ["Stud", "1"], ["Hold 'Em", "2"]]


def defaults():
    # (Survival only when it is added: the Gamemodes list's + Survival / + Zombies, 2026-12-21, the user)
    modes = [dict(id=b, name=BASE_NAMES[b], base=b, builtin=True) for b in ("bounty", "sundown", "highnoon")]
    return dict(options=copy.deepcopy(DEFAULT_OPTIONS), power_ups=copy.deepcopy(POWER_UPS), modes=modes)


def _swap_unsellable(sv):
    """A store saved with the first defaults' Molotov / Hot Bath / Strong Drink (which the game's store never shows):
    the defaults' weapons in their place, as the defaults have them now."""
    have = {str(it.get("item") or "").lower() for it in sv.get("shop") or []}
    rows = {it["item"]: it for it in DEFAULT_SHOP}
    for it in sv.get("shop") or []:
        new = _UNSELLABLE_SWAP.get(str(it.get("item") or "").lower())
        if new and new.lower() not in have:
            it.clear()
            it.update(copy.deepcopy(rows[new]))
            have.add(new.lower())


class ModeError(ValueError):
    pass


def _path(de):
    return os.path.join(de.home, FILE)


def load(de):
    try:
        with open(_path(de), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and d.get("modes"):
            base = defaults()
            for k in ("options", "power_ups"):
                d.setdefault(k, base[k])
            for m in d["modes"]:
                if isinstance(m.get("survival"), dict):
                    _swap_unsellable(m["survival"])
                    dn = m["survival"].get("down")
                    if isinstance(dn, dict) and dn.get("v") != 2:   # (the old crawl default, stored, to the new one: once)
                        if dn.get("crawl") == 25:
                            dn["crawl"] = 15
                        dn["v"] = 2
                    for k, v in MORE_DEFAULTS.items():
                        m["survival"].setdefault(k, copy.deepcopy(v))
                    for k in m["survival"].get("perks") or []:   # (Stamina Up's old default, stored, to the new one: once)
                        if k.get("kind") == "staminup" and k.get("v") != 2:
                            if k.get("mult") == STAMIN_WAS:
                                del k["mult"]
                            k["v"] = 2
                    for e in m["survival"].get("enemies") or []:
                        e["weapon"] = OLD_WEAPONS.get(e.get("weapon"), e.get("weapon"))
                        e["weapon"] = CLASS_WEAPON.get(e["weapon"], e["weapon"])
            return d
    except (OSError, ValueError):
        pass
    return defaults()


def check(d):
    """The data as the editor sent it, checked: -> problems (sentences). check_paths gives each its field."""
    return [msg for msg, _path in check_paths(d)]


def check_paths(d):
    """-> [(sentence, field)]: field names what the editor outlines in red (2026-12-21, the user: "warn the user and say
    what needs to be changed ... Outline the problems with red"): "m<i>.<key>", "m<i>.e<j>.<key>" (an enemy kind),
    "m<i>.r<k>" (a round), "m<i>.s<k>" (a store row), "m<i>.p<k>.<key>" (a perk machine), "" (the whole list)."""
    probs = []
    where = [""]

    class _P(list):
        def append(self, msg):
            list.append(self, (msg, where[0]))
    probs = _P()
    ids = set()
    for i, m in enumerate(d.get("modes") or []):
        name = (m.get("name") or "").strip()
        where[0] = "m%d.name" % i
        if not name:
            probs.append("Mode %d has no name." % (i + 1))
        if re.search(r"[:<>\r\n]", name):
            probs.append("%s: a mode's name cannot hold : < or >." % name)
        where[0] = "m%d.base" % i
        if m.get("base") not in BASES:
            probs.append("%s: its rules must be one of %s." % (name, ", ".join(BASE_NAMES.values())))
        mid = m.get("id") or ""
        if not re.match(r"^[a-z0-9_]+$", mid) or mid in ids:
            probs.append("%s: its id must be unique, lower case letters and digits." % name)
        ids.add(mid)
        if i < 3 and (not m.get("builtin") or m.get("base") != BASES[i]):
            probs.append("The game's three modes stay first, in their order.")
        sv = m.get("survival")
        if m.get("base") == "survival":
            if not isinstance(sv, dict):
                probs.append("%s: no Survival rules." % name)
                continue
            kinds = [e.get("id") for e in sv.get("enemies") or []]
            where[0] = "m%d.enemies" % i
            if not kinds:
                probs.append("%s: it needs at least one kind of enemy." % name)
            if len(set(kinds)) != len(kinds):
                probs.append("%s: two enemy kinds have the same id." % name)
            for j, e in enumerate(sv.get("enemies") or []):
                where[0] = "m%d.e%d.ai" % (i, j)
                if e.get("ai") not in AI:
                    probs.append("%s: %s's AI is not one of the list." % (name, e.get("name")))
                where[0] = "m%d.e%d.weapon" % (i, j)
                if weapon_class(e.get("weapon")) is None:
                    probs.append("%s: %s's weapon is not one of the list." % (name, e.get("name")))
                elif e.get("weapon") == "none" and not (AI.get(e.get("ai")) or {}).get("melee"):
                    probs.append("%s: %s has no weapon: only the zombie AIs fight with bare hands." % (name, e.get("name")))
                for key, label, low, high in (("health", "health", 1, 99999), ("speed", "speed", 10, 400),
                                              ("hit", "hit damage", 0, 1000)):
                    v = e.get(key)
                    where[0] = "m%d.e%d.%s" % (i, j, key)
                    if v in (None, ""):
                        continue
                    if not isinstance(v, (int, float)) or not low <= v <= high:
                        probs.append("%s: %s's %s must be %d to %d (empty: the character's own)."
                                     % (name, e.get("name"), label, low, high))
                where[0] = "m%d.e%d.looks" % (i, j)
                for key, top in (("heads", 99), ("looks", 7)):
                    for x in e.get(key) or []:
                        if not isinstance(x, int) or not 0 <= x <= top:
                            probs.append("%s: %s's %s are numbered 0 to %d." % (name, e.get("name"), key, top))
                            break
                where[0] = "m%d.e%d.voice" % (i, j)
                for event in VOICE_EVENTS:
                    for v in (e.get("voice") or {}).get(event) or []:
                        if isinstance(v, dict) and v.get("bank") not in (None, ""):
                            try:
                                int(v["bank"]), int(v["code"])
                            except (KeyError, TypeError, ValueError):
                                probs.append("%s: %s has a sound bank line without its bank and code." % (name, e.get("name")))
                            continue
                        if not re.match(r"^[\w\-]{1,60}$", str((v or {}).get("name") or "")):
                            probs.append("%s: %s's voice line %s was picked in an older Studio: take it out and pick it again."
                                         % (name, e.get("name"), (v or {}).get("caption") or ""))
            slots = at_once_total(sv)   # (a special round's kinds counted on their own: it calls only those)
            where[0] = "m%d.at_once" % i
            if slots > XBOX_MAX["at_once"]:
                probs.append("%s: %d enemies at once (the \"At once\" column added up) is more than the Xbox has room for: "
                             "lower At once to %d in all (%d for the PS2)." % (name, slots, XBOX_MAX["at_once"], PS2_MAX["at_once"]))
            for r_i, r in enumerate(sv.get("rounds") or []):
                for part in ("fixed", "pool"):
                    for k in (r.get(part) or {}):
                        where[0] = "m%d.r%d" % (i, r_i)
                        if k not in kinds:
                            probs.append("%s, round %d: no enemy kind %s." % (name, r_i + 1, k))
            where[0] = "m%d.rounds" % i
            if not sv.get("rounds"):
                probs.append("%s: it needs at least one round." % name)
            # the PS2's table (codemods_survival / ps2code/survival/survival.h)
            where[0] = "m%d.enemies" % i
            if len(kinds) > XBOX_MAX["kinds"]:
                probs.append("%s: at most %d kinds of enemy." % (name, XBOX_MAX["kinds"]))
            where[0] = "m%d.rounds" % i
            if len(sv.get("rounds") or []) > XBOX_MAX["rounds"]:
                probs.append("%s: at most %d rounds (past the last one its pattern repeats, with more random picks)."
                             % (name, XBOX_MAX["rounds"]))
            where[0] = "m%d.shop" % i
            bad = [str(it.get("item")) for it in sv.get("shop") or [] if str(it.get("item") or "").lower() not in _SELLABLE_LOW]
            if bad:
                probs.append("%s: the game's store can not show %s (its gun shop has pictures of its weapons only)."
                             % (name, ", ".join(bad)))
            for it in sv.get("shop") or []:
                if len(str(it.get("item") or "")) >= 24:
                    probs.append("%s: the store's %s: names of 23 letters at most." % (name, it.get("item")))
            where[0] = "m%d.maps" % i
            if not sv.get("maps"):
                probs.append("%s: pick at least one map it is played on." % name)
            for key, label, low, high in (("regen_delay", "health back after", 0, 120),
                                          ("regen_rate", "health back a second", 0, 1000), ("end_secs", "game-over screen", 6, 60)):
                v = sv.get(key, MORE_DEFAULTS[key])
                where[0] = "m%d.%s" % (i, key)
                if not isinstance(v, (int, float)) or not low <= v <= high:
                    probs.append("%s: %s must be %g to %g." % (name, label, low, high))
            for mk, _mid in MUSIC_SLOTS:
                where[0] = "m%d.%s" % (i, mk)
                if sv.get(mk) and not re.match(r"^[\w\-]{1,60}$", str(sv[mk])):
                    probs.append("%s: pick the %s again (a stream of the game's)." % (
                        name, {"end_music": "game-over music", "win_music": "game-over music after an escape", "intro_music": "intro song", "loop_music": "level music",
                               "round_music": "round change music"}[mk]))
            perks = sv.get("perks") or []
            where[0] = "m%d.perks" % i
            for p_i, k in enumerate(perks):
                where[0] = "m%d.p%d.kind" % (i, p_i)
                if k.get("kind") not in PERK_IDS:
                    probs.append("%s: a perk machine's perk is not one of the list." % name)
                for key, low, high in (("price", 0, 9999999), ("round", 1, 999)):
                    where[0] = "m%d.p%d.%s" % (i, p_i, key)
                    if not isinstance(k.get(key), (int, float)) or not low <= k[key] <= high:
                        probs.append("%s: a perk machine's %s must be %d to %d." % (name, key, low, high))
    survival = [m for m in d.get("modes") or [] if m.get("base") == "survival"]
    where[0] = ""
    if len(voice_names(d)) > VOICE_MAX:
        probs.append("At most %d different voice lines, all modes together." % VOICE_MAX)
    for b in d.get("banks") or []:
        try:
            if int(b["bank"]) not in BANK_FREE:
                probs.append("Sound bank %s: a new bank is numbered %d to %d." % (b.get("bank"), BANK_FREE[0], BANK_FREE[-1]))
        except (KeyError, TypeError, ValueError):
            probs.append("A new sound bank has no number.")
    if len(d.get("modes") or []) > 8:
        probs.append("At most 8 modes (the options page's list).")
    return list(probs)


def ps2_notes(d):
    """[sentences] what the PS2 leaves out of modes made for the Xbox's bigger counts."""
    return [msg for msg, _p in ps2_note_paths(d)]


def ps2_note_paths(d):
    """[(sentence, field)] as ps2_notes, each with the field the editor outlines (check_paths' names)."""
    out = []

    class _O(list):
        def append(self, msg):
            list.append(self, (msg, where[0]))
    out = _O()
    where = [""]
    for i, m in enumerate(d.get("modes") or []):
        sv = m.get("survival") if m.get("base") == "survival" else None
        if not isinstance(sv, dict):
            continue
        kinds = sv.get("enemies") or []
        where[0] = "m%d.enemies" % i
        if len(kinds) > PS2_MAX["kinds"]:
            out.append("%s: the PS2 sends its first %d kinds of enemy (%s left out there): keep %d kinds for both."
                       % (m["name"], PS2_MAX["kinds"], ", ".join(e.get("name", "") for e in kinds[PS2_MAX["kinds"]:]),
                          PS2_MAX["kinds"]))
        # (2026-12-24, the user: "I set the 'At once' options to 14 and it still shows it as an error" -- the special
        # round's own At once, 90, was in the total; said apart now, each at its own field, as a note)
        regular, special = at_once_parts(dict(sv, enemies=kinds[:PS2_MAX["kinds"]]))
        if regular > PS2_MAX["at_once"]:
            where[0] = "m%d.at_once" % i
            out.append("%s: the regular rounds' \"At once\" add up to %d; the PS2 has %d up at a time (the rest wait their "
                       "turn there -- nothing is left out)." % (m["name"], regular, PS2_MAX["at_once"]))
        if special > PS2_MAX["at_once"]:
            where[0] = "m%d.special" % i
            out.append("%s: the special round has %d at once; the PS2 has %d up at a time (the rest wait their turn there)."
                       % (m["name"], special, PS2_MAX["at_once"]))
        bw = [w for w in (sv.get("box_weapons") or []) if (sv.get("box_weights") or {}).get(w, 10) != 0]
        if len(bw) > 16:   # (the Xbox's box holds 64)
            where[0] = "m%d.box" % i
            out.append("%s: the Mystery Box has %d weapons; the PS2's holds the first 16." % (m["name"], len(bw)))
        where[0] = "m%d.rounds" % i
        if len(sv.get("rounds") or []) > PS2_MAX["rounds"]:
            out.append("%s: the PS2 plays its first %d rounds, then repeats the last with more picks."
                       % (m["name"], PS2_MAX["rounds"]))
        # (2026-12-22, the user: a setting the PS2 can't take is saved, outlined, not refused)
        where[0] = "m%d.shop" % i
        if len(sv.get("shop") or []) > PS2_MAX["items"]:
            out.append("%s: the PS2's store has its first %d things only." % (m["name"], PS2_MAX["items"]))
        where[0] = "m%d.perks" % i
        if len(sv.get("perks") or []) > MAX_PERKS:
            out.append("%s: the PS2 has its first %d perk machines only (%s left out there)."
                       % (m["name"], MAX_PERKS, ", ".join(str(k.get("kind")) for k in sv["perks"][MAX_PERKS:])))
    survival = [m for m in d.get("modes") or [] if m.get("base") == "survival"]
    if len(survival) > PS2_MAX["modes"]:
        where[0] = "m%d" % (d["modes"].index(survival[PS2_MAX["modes"]]))
        out.append("The PS2 has the first %d Survival-based modes only (%s left out there)."
                   % (PS2_MAX["modes"], ", ".join(m["name"] for m in survival[PS2_MAX["modes"]:])))
    return list(out)


def save(de, d):
    probs = check_paths(d)
    if probs:
        ex = ModeError(" ".join(msg for msg, _p in probs[:4]))
        ex.problems = [dict(text=msg, field=f) for msg, f in probs]
        raise ex
    # a Survival-based mode's roster number: in list order, 1, 2, ...
    n = 0
    for m in d["modes"]:
        if m["base"] == "survival":
            n += 1
            m["survival"]["var"] = n
    with open(_path(de), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    return d


# ---------------------------------------------------------------- generation
def u32(h):
    return h & 0xFFFFFFFF


def s32(h):
    h &= 0xFFFFFFFF
    return h - 0x100000000 if h & 0x80000000 else h


def _all(conds):
    if not conds:
        return "1 == 1"
    if len(conds) == 1:
        return conds[0]
    return "(%s) and (%s)" % (conds[0], _all(conds[1:]))


def _stateb(states):
    doc, probs = SB.from_edit({"version": 1.0, "states": states})
    if probs:
        raise ModeError("an AI state could not be written: %s" % probs[0])
    return SB.write(doc)


def _actb(cmds, when="acttime < 0.001", *more):
    """An action file: the commands while `when` holds, then each (commands, when) of `more`, then done."""
    ed = {"actions": [{"name": None, "head": [], "kind": "cmds", "when": w, "cmds": c} for c, w in ((cmds, when),) + more]
                     + [{"name": None, "head": [], "kind": "one", "one": 7}]}
    r = AF.from_edit(ed)
    return AF.write(r[0] if isinstance(r, tuple) else r)


def _ev(n, params=()):
    return {"kind": "event", "event": n, "params": [({"key": k, "str": v} if v is not None else {"key": k})
                                                     for k, v in params]}


def _go(target, when):
    return {"kind": "goto", "target": '"%s"' % target, "when": when, "priority": 5}


def _do(action, when, value=5):
    return {"kind": "do", "action": '"%s"' % action, "when": when, "value": value}


def _prefix(mode):
    return "sv%d" % mode["survival"]["var"]


def kind_at_once(sv, e):
    """How many of a kind can be up at once: its own "At once", or -- a kind of the special rounds -- the special rounds'
    own "At once" if that is more (2026-12-23, the user: "a unique option for the special round zombies so that they can
    have as many as needed without counting towards a regular rounds limit")."""
    n = max(1, int(e.get("at_once") or 1))
    sp = sv.get("special") or {}
    if sp.get("on") and e.get("id") in (sp.get("kinds") or []):
        try:
            n = max(n, min(XBOX_MAX["at_once"], int(sp.get("at_once") or 0)))
        except (TypeError, ValueError):
            pass
    return n


def regular_kind_ids(sv):
    """The kinds a regular round calls (its fixed ones and its picks), and the crawling / running copies' kinds."""
    ids = set()
    for r in sv.get("rounds") or []:
        for part in ("fixed", "pool"):
            ids |= set((r.get(part) or {}).keys())
    return ids


def at_once_parts(sv):
    """(regular rounds' "At once" together, a special round's) -- at_once_total's two parts."""
    sp_ids = set((sv.get("special") or {}).get("kinds") or []) if (sv.get("special") or {}).get("on") else set()
    reg = regular_kind_ids(sv)
    regular = special = 0
    for e in sv.get("enemies") or []:
        n = kind_at_once(sv, e)
        if e.get("id") in sp_ids and e.get("id") not in reg:
            special += n
        else:
            regular += max(1, int(e.get("at_once") or 1))
            if e.get("id") in sp_ids:
                special += n
    return regular, special


def at_once_total(sv):
    """The "At once" added up as the game meets it: the regular rounds' kinds together, a special round's kinds on their
    own (a special round calls only those) -- the larger."""
    sp_ids = set((sv.get("special") or {}).get("kinds") or []) if (sv.get("special") or {}).get("on") else set()
    reg = regular_kind_ids(sv)
    regular = special = 0
    for e in sv.get("enemies") or []:
        n = kind_at_once(sv, e)
        if e.get("id") in sp_ids and e.get("id") not in reg:
            special += n
        else:
            regular += max(1, int(e.get("at_once") or 1))
            if e.get("id") in sp_ids:
                special += n
    return max(regular, special)


def slots_of(mode, ps2=False):
    """[(slot name, enemy)] -- a slot per enemy that can be up at once. On the PS2 at most PS2_MAX["at_once"] a kind (no
    more can be up there: 2026-12-24, the user's special round's 90 slots of one kind cost the PS2 game ~3 MB while a map
    loads -- the mansion hung loading in Zombies)."""
    out = []
    sv = mode["survival"]
    for e in sv["enemies"]:
        n = kind_at_once(sv, e)
        for k in range(min(n, PS2_MAX["at_once"]) if ps2 else n):
            out.append(("%s_%s%d" % (_prefix(mode), e["id"], k + 1), e))
    return out


def _group(slot):
    return "G" + slot      # the roster group of a slot


def _voice_name(mode, e, event):
    return "%s_%s_%s" % (_prefix(mode), e["id"], event)


# ---- an enemy kind's own character type. Health, walking / running speed, what a kick takes and the walk itself belong
# to a character type (<code>.cr, .swt, .rep), so a kind that changes one gets a type of its own: a copy of its
# character's files under a new code, borrowing the model and skeleton, as the game's own dg2, sev2 or msrd do.
TYPE_FILES = (".cr", ".swt", ".dam", ".msd", ".rep", ".hot", ".sphs", ".ars", ".acc", ".armr", ".tail")


def own_type(e):
    """True when this kind needs a character type of its own."""
    w = str(e.get("weapon") or "").lower()
    if w not in WEAPON_CLASSES and w not in NPC_ARS:         # a weapon the usual list has not: a list of its own
        return True
    return (any(e.get(k) not in (None, "") for k in ("health", "hit")) or e.get("speed") not in (None, "", 100)
            or bool((AI.get(e.get("ai")) or {}).get("melee")) or kind_bank(e) is not None or bool(kind_anims(e)))


# a kind's own animations (2026-12-23, the user: "add a animation choosing option for enemies in the mode"): {.rep slot
# (_for_wlk, _fst_rgt_hit ...): clip (an .anim of SWAT.DAT, or one of the Studio's own zmb_ clips)}, in its type's .rep
# (2026-12-29, the user: "zombies dont always do their walk animation": one that faces a little off the way it goes is moved by the side
# steps' slots, which kept the townsman's plain walk -- all of them the same walk / run now)
SIDE_STEPS = ("fwl", "fwr", "lft", "rgt", "rvl", "rvr", "rev", "cir_rgt")
SIDE_WALKS, SIDE_RUNS = tuple("_%s_wlk" % s for s in SIDE_STEPS), tuple("_%s_run" % s for s in SIDE_STEPS)
ANIM_SLOTS = (("walk", "Walk", ("_for_wlk",) + SIDE_WALKS), ("run", "Run", ("_for_run", "_for_run2") + SIDE_RUNS),
              ("idle", "Stand", ("_stn_idl_01", "_stn_idl_02", "_stn_idl_03", "_stn_idl_04")),
              ("swing_r", "Swing / punch (right)", ("_fst_rgt_hit",)), ("swing_l", "Swing / punch (left)", ("_fst_lft_hit", "_fst_rgt_pst_hit")),
              ("kick", "Kick", ("_for_kck",)),
              ("die_f", "Dies (shot from the front)", ("_for_die", "_bod_for_die", "_sho_for_die", "_low_for_die")),
              ("die_b", "Dies (shot from behind)", ("_bod_rev_die", "_sho_rev_die", "_low_rev_die")))


def kind_anims(e):
    """{.rep slot: clip} the kind's own animations (its picks per ANIM_SLOTS group, and any slot set by name)."""
    out = {}
    groups = {g: slots for g, _l, slots in ANIM_SLOTS}
    for k, v in (e.get("anims") or {}).items():
        v = str(v or "").strip()
        if v.lower().endswith(".anim"):
            v = v[:-5]
        if not re.fullmatch(r"[\w\-]+", v):
            continue
        for slot in groups.get(k) or ((k,) if re.fullmatch(r"_\w+", str(k)) else ()):
            out[slot] = v
    return out


def type_code(mode, e):
    """The character type the roster names for this kind: its character's, or its own (sv<n><letter>)."""
    if not own_type(e):
        return str(e.get("type") or "").lower()
    return "%s%s" % (_prefix(mode), chr(ord("a") + [x.get("id") for x in mode["survival"]["enemies"]].index(e.get("id"))))


def _set_value(text, key, value, count=0):
    out, n = re.subn(r"(?m)^(\s*%s[ \t]+)\S+" % re.escape(key), lambda m: "%s%.6f" % (m.group(1), value), text, count=count)
    if not n:
        raise ModeError("the character's files have no %s to change" % key)
    return out


def _type_files(mode, e, read, ps2=False):
    """{file: bytes} of a kind's own character type ({} when it uses its character as it is)."""
    if not own_type(e):
        return {}
    base, code, ai = str(e["type"]).lower(), type_code(mode, e), AI[e["ai"]]
    got = {x: read("SWAT.DAT", base + x) for x in TYPE_FILES}
    got[".ars"] = _ars_of(e, read)                        # its weapon in it (a list of its own when the usual has not)
    if not got[".cr"] or not got[".swt"]:
        raise ModeError("%s: the character %s has no files to copy (its .cr / .swt is not in SWAT.DAT): pick another, or "
                        "leave its health, speed and hit damage empty." % (e.get("name") or e["id"], base))
    cr = got[".cr"].decode("latin-1")
    for key in ("FileNameRender", "FileNameSkel"):           # named after itself where the file leaves it out
        if not re.search(r"(?m)^\s*%s[ \t]+\S" % key, cr):
            raise ModeError("%s: the character %s names no model of its own." % (e.get("name") or e["id"], base))
    if e.get("health") not in (None, ""):
        cr = _set_value(cr, "MaxHitPoints", float(e["health"]))
    pace = float(e.get("speed") or (CRAWL_SPEED if ai.get("crawl") else 100)) / 100.0
    if pace != 1:
        def band(m):
            return re.sub(r"(?m)^(\s*\w*Speed[ \t]+)(\S+)", lambda v: "%s%.6f" % (v.group(1), float(v.group(2)) * pace),
                          m.group(0))
        cr, n = re.subn(r"SpeedBand\s*\{[^}]*\}", band, cr)
        if not n:
            raise ModeError("%s: the character %s has no speeds to change." % (e.get("name") or e["id"], base))
    if ai.get("melee") and re.search(r"(?m)^\s*PushDecay\s", cr):
        cr = _set_value(cr, "PushDecay", 1000.0)
    if ai.get("crawl"):   # its body low on the ground: jumped over (2026-12-23, the user: "make it so you can jump over
        # crawlers, it current acts as if they're standing") -- the mover's sphere 0.3 m up, 0.35 m round (0.8 / 0.46)
        for key, v in (("SphereHeight", 0.3), ("SphereRadius", 0.35), ("SneakSphereRadius", 0.35)):
            if re.search(r"(?m)^\s*%s\s" % key, cr):
                cr = _set_value(cr, key, v)
    got[".cr"] = cr.encode("latin-1")
    swt = got[".swt"].decode("latin-1")
    if e.get("hit") not in (None, ""):
        for key in ("PunchDamage", "PunchStealthDamage", "KickDamage", "NutKickDamage"):
            swt = _set_value(swt, key, float(e["hit"]))
    if kind_bank(e) is not None:   # its sound set: the bank its picked lines are from, loaded with it
        swt = re.sub(r"(?m)^(\s*CreatureSoundSet[ \t]+)\S+", lambda m: m.group(1) + str(kind_bank(e)), swt)   # a whole number, as the game writes it
    if ai.get("melee"):   # how far it keeps others off (0.7 m: two of them stood 1.4 m apart and every punch missed)
        swt = _set_value(swt, "RepulsionDist", ZOMBIE_SPACE)
        # it does not give way when the player walks into it, so a crowd can corner him (2026-12-22, the user: "can't
        # push the zombies out of the way"): no yielding (RepulsionRate), a bump's push gone at once (.cr PushDecay)
        if re.search(r"(?m)^\s*RepulsionRate\s", swt):
            swt = _set_value(swt, "RepulsionRate", 0.0)
    got[".swt"] = swt.encode("latin-1")
    if ai.get("melee") and got[".rep"]:
        rep = got[".rep"].decode("latin-1")
        if not e.get("own_moves"):
            rep = re.sub(r"(?m)^(_for_wlk[ \t]+)\S+", lambda m: m.group(1) + WALK_ZOMBIE, rep)
        # (a running zombie's swing its own: a two-arm slam on the run -- 2026-12-22, the user: "a running hit
        # animation for when zombies are sprinting at you")
        swing = dict(SWING_ZOMBIE, _fst_rgt_hit="zmb_lunge", _for_kck="zmb_lunge") if ai.get("pace", 0) >= 1 \
            else SWING_ZOMBIE
        from . import zombie_swing_blob as _ZS
        have = set(_ZS.clips())
        swing = dict(swing, **{k: v for k, v in MORE_ZOMBIE.items() if v + ".anim" in have})
        # tearing a board off (2026-12-23, the agenda: the Black Ops 3 board tear): the window's swing is the kick (op
        # 1122 falls back to _for_kck for a zombie's bare hands) -- the board pull there, its punches left as they are
        if "zmb_tear.anim" in have:
            swing = dict(swing, _for_kck="zmb_tear")
        # the climb through a window (2026-12-23, the user: "after a zombie breaks the barricade it has to climb
        # through, and use the animations of zombies climbing through from BO3's assets"): its duck walk, which the
        # window's way in asks for (a window barricade: _zw_files ducks it, op 1477, while it crosses)
        climb = "zmb_wintrav_run" if ai.get("pace", 0) >= 1 else "zmb_wintrav"
        if climb + ".anim" in have:
            swing = dict(swing, _dck_for_wlk=climb)
        # an explosion throws a character through the air (_air_for_inj / _air_rev_inj): a zombie takes it standing, as
        # a hit to the body (2026-12-23, the user: "Make it so zombies no longer ragdoll from explosives")
        for air, body in (("_air_for_inj", "_bod_mid_for_inj"), ("_air_rev_inj", "_bod_mid_rev_inj")):
            mb = re.search(r"(?m)^%s[ \t]+(\S+)" % body, rep)
            if mb and air not in swing:
                swing = dict(swing, **{air: mb.group(1)})
        # on fire (_mol_for_inj flailing, _mol_for_rol rolling it out, _mol_upp_jmp): a zombie keeps coming -- its walk
        # (2026-12-23, the user: "Make sure zombies don't react to being on fire")
        walk_now = swing.get("_for_wlk") or WALK_ZOMBIE
        for burn in ("_mol_for_inj", "_mol_for_rol", "_mol_upp_jmp"):
            if burn not in swing and re.search(r"(?m)^%s[ \t]" % burn, rep):
                swing = dict(swing, **{burn: walk_now})
        swing = dict(swing, **{k: walk_now for k in SIDE_WALKS}, **({k: swing["_for_run"] for k in SIDE_RUNS} if swing.get("_for_run") else {}))
        if e.get("own_moves"):   # (the boss: his character's own run, punches and deaths; of a zombie's only the climb through a
            # window, blasts and fire taken standing -- and where a zombie kicks or slams, his punch)
            swing = {k: v for k, v in swing.items() if k == "_dck_for_wlk" or k.startswith(("_air_", "_mol_"))}
            for k in swing:
                if k.startswith("_mol_"):
                    swing[k] = kind_anims(e).get("_for_wlk") or "ncb_for_wlk"
            swing["_for_kck"] = "ncb_fst_rgt_hit"
        if ai.get("crawl"):   # every slot of its map on the ground (2026-12-23, the user: "Crawler animations a bit
            # janky ... they do an attack stop and then stand up"): its moves the crawl (a run the crawl sprint), its
            # swings and kicks the crawl's attack, its deaths the crawl's death, ALL else (stances, turns, side steps,
            # reactions, getting up ...) the crawl's idle -- a slot left as it was stood it up after each attack
            # (one way of moving: a walking crawler only the crawl, a running one only the crawl sprint -- the game
            # switching between the two by its speed looked "sporadic", 2026-12-23)
            move = CRAWL_ZOMBIE["_for_run"] if ai.get("pace", 0) >= 1 else "zmb_crawl"
            swing = dict(CRAWL_ZOMBIE, _for_wlk=move, _for_run=move, _for_run2=move)
            for m in re.finditer(r"(?m)^(_\w+)[ \t]+\S+", rep):
                slot = m.group(1)
                if slot in swing:
                    continue
                if "_die" in slot:
                    swing[slot] = "zmb_crawl_dth"
                elif "_pst_hit" in slot:
                    swing[slot] = "zmb_crawl_rec"
                elif re.search(r"_(run|spr)|_wlk|_walk", slot):
                    swing[slot] = move
                elif re.search(r"_fst_|_kck|_bay_|_rgt_hit$|_lft_hit$", slot):
                    swing[slot] = "zmb_crawl_atk"
                else:
                    swing[slot] = "zmb_crawl_idl"
            if ps2:
                # the PS2's animation memory (two 2.6 MB heaps, ~98 KB left with a Zombies roster loaded) does not hold
                # the four crawl clips (135 KB): the crawler's type did not load and the game stopped loading the map
                # (2026-12-24, the user's mansion: "sv2f"). There: its idle the crawl itself, its deaths the zombies'
                # own falls (already loaded) -- the crawl and its attack only (58 KB)
                for slot, clip in list(swing.items()):
                    if clip in ("zmb_crawl_idl", "zmb_crawl_rec"):
                        swing[slot] = "zmb_crawl"
                    elif clip == "zmb_crawl_dth":
                        swing[slot] = "zmb_dth_f"
                    elif clip == CRAWL_ZOMBIE["_for_run"] != "zmb_crawl":
                        swing[slot] = "zmb_crawl"
        rep = re.sub(r"(?m)^(%s)([ \t]+)\S+" % "|".join(swing),
                     lambda m: m.group(1) + m.group(2) + swing[m.group(1)], rep)
        got[".rep"] = rep.encode("latin-1")
    picks = kind_anims(e)
    if picks and got[".rep"]:   # its own animations (Game Modes > the kind's Animations)
        rep = got[".rep"].decode("latin-1")
        nl = "\r\n" if "\r\n" in rep else "\n"
        added = 0
        for slot, clip in picks.items():
            rep, n = re.subn(r"(?m)^(%s)([ \t]+)\S+" % re.escape(slot), lambda m, c=clip: m.group(1) + m.group(2) + c, rep)
            if not n:
                rep = rep.rstrip() + nl + "%s\t%s" % (slot, clip) + nl
                added += 1
        if added:
            rep = re.sub(r"(?m)^(NumReplacements[ \t]+)(\d+)", lambda m: m.group(1) + str(int(m.group(2)) + added), rep, count=1)
        got[".rep"] = rep.encode("latin-1")
    return {code + x: b for x, b in got.items() if b}


# each of our clips with the game clip whose steps / timing it keeps: its .gait (the walk code reads a clip's speed, stride
# and foot timing there -- zmb_walk without one crashed the Xbox game as the level loaded, 2026-12-21) and .animsnd
# (footsteps, the punch's whoosh)
ZOMBIE_CLIP_BASE = {"zmb_walk": "red_for_wlk", "zmb_swing_r": "bty_fst_rgt_hit", "zmb_swing_l": "bty_fst_rgt_hit",
                    "zmb_swing_double": "bty_fst_rgt_hit", "zmb_lunge": "bty_fst_rgt_hit",
                    "zmb_run": "red_for_run", "zmb_dth_f": "red_bod_for_die", "zmb_dth_b": "red_bod_rev_die",
                    "zmb_crawl": "red_for_wlk", "zmb_crawl_atk": "bty_fst_rgt_hit", "zmb_crawl_rec": "bty_fst_rgt_hit", "zmb_crawl_idl": "red_stn_idl_01",
                    "zmb_crawl_dth": "red_bod_for_die", "zmb_crawl_run": "red_for_run",
                    "zmb_wintrav": "red_dck_for_wlk", "zmb_wintrav_run": "red_dck_for_wlk",
                    "zmb_jump_up": "red_upp_jmp", "zmb_jump_dn": "red_for_jmp"}


def _clip_frames(raw, frames):
    """A clip (17 bytes, then frames x 162 floats) of some of its frames only."""
    n, ch = struct.unpack_from("<II", raw, 4)
    if ch != 162 or len(raw) != 17 + n * ch * 4 or max(frames) >= n:
        return raw
    return raw[:4] + struct.pack("<I", len(frames)) + raw[8:17] + b"".join(raw[17 + f * ch * 4:17 + (f + 1) * ch * 4] for f in frames)


def _zombie_clips(read):
    from . import zombie_swing_blob as _ZS
    out = dict(_ZS.clips())
    if "zmb_crawl_atk.anim" in out:
        atk = out["zmb_crawl_atk.anim"]
        out["zmb_crawl_atk.anim"] = _clip_frames(atk, CRAWL_ATK_FRAMES)
        out["zmb_crawl_rec.anim"] = _clip_frames(atk, [40, 41, 42, 43])
    for new, base in ZOMBIE_CLIP_BASE.items():
        if new + ".anim" not in out:
            continue
        for ext in (".gait", ".animsnd"):
            try:
                raw = read("SWAT.DAT", base + ext)
            except Exception:                                   # noqa: BLE001
                raw = None
            if raw:
                out[new + ext] = raw
    return out


def _gun_files(read):
    """{file: bytes} the any-weapon AI: the gunman bot's attack and dodge states (hedgehog_bot_*) with every check for a
    pistol taken out (with no pistol it dodged for ever, or ran and surrendered: ChickenRun gone too), and its dodge
    back to the attack after 4 s rather than 20."""
    import json as _json
    from . import stateb as SB
    out = {}
    for kind in ("attack", "dodge"):
        raw = read("SWAT.DAT", "hedgehog_bot_%s.stateb" % kind)
        if not raw:
            continue
        doc = SB.parse(raw)
        doc["states"] = [s for s in doc["states"] if s["name"].lower() != "chickenrun"]
        for s in doc["states"]:
            items = []
            for it in s["items"]:
                when = _json.dumps(it.get("when"))
                if "haspistol" in when or "ChickenRun" in str(it.get("goto", "")):
                    continue
                if kind == "dodge" and it.get("goto") == '"attack"' and '"time"' in when:
                    it = dict(it, when={"cmp": 1, "a": {"const": "time"}, "b": {"num": 4.0}})
                items.append(it)
            s["items"] = items
        out["sv_gun_%s.stateb" % kind] = SB.write(doc)
    return out


def _ally_files(read):
    """{file: bytes} the computer's players in a mode with "allybots" (2026-12-26, the user: "make them some ai that will try
    and train the zombies in running around and avoiding them while shooting them"): the AI table sv_ally, which the Xbox
    game's code gives every computer player of the match. With an enemy close, or none in sight, it runs (where to is the
    game code's: game/survival.cpp RouteTick); with one in sight and not at its throat it stops and shoots, as the game's
    own Bot_ShootInPlace does; with none about it follows the player. (The match brings a player in and back by itself, so
    its start only waits: the story bot's start this had first waited for a spawn group no Showdown map has, and stood.)"""
    who = "who2(3,1)"                                           # the nearest enemy, noticed or not
    look = [{"op": op, "args": [{"k": "SUBJECT", "v": who}]} for op in (1019, 1018)]
    go = [{"op": 1170, "args": [{"k": "float", "v": "1"}, {"k": "int", "v": "0"}]}]
    shoot = [{"op": 1215, "args": [{"k": "float", "v": "0.6"}, {"k": "float", "v": "0.3"}]}]
    # (2026-12-31: "onbear", a value no file of the game's reads: the Xbox game's code says 1 while it is out to buy something, else
    # it stood and shot at the first zombie in sight and never got there; without that code it is 0 and nothing changes)
    # (2026-12-31, the user: "Make sure bots actually aim where they shoot. If they are running away and shooting, make them run
    # backwards as they face forward, and shoot straight ahead": the code's answer is 1 or 2 for running with no shot, 3 for
    # standing and shooting, 10 to 17 for going that many eighths of a turn round from its target, facing and shooting it)
    guns, hold = [{"op": 1003, "args": [{"k": "str", "v": "FireTbl_hard"}]}], [{"op": 1003, "args": [{"k": "str", "v": "nofire"}]}]
    quick = [{"op": 1215, "args": [{"k": "float", "v": "0.1"}, {"k": "float", "v": "0.3"}]}]   # (the trigger pulled on the move too)
    back = [([{"op": 1016, "args": []}, {"op": 1180, "args": []}] + look + guns + [{"op": 1007, "args": [{"k": "float", "v": "1"}, {"k": "int", "v": str(45 * k)}]}] + quick,
             "(who1(0).onbear == %d) and (acttime < 1.5)" % (10 + k)) for k in (4, 3, 5, 2, 6, 1, 7, 0)]
    run = _actb(*back[0], *back[1:],
                (look + hold + go, "(((who1(0).onbear == 1) or (who1(0).onbear == 2)) or ((who1(0).onbear == 0) and ((%s.dist < 7) or "
                                   "((who1(0).seetarget == 0) or (who1(0).reloading == 1))))) and (acttime < 1.4)" % who),
                ([{"op": 1016, "args": []}, {"op": 1180, "args": []}] + look + guns + shoot, "((shootcount < 5) and (%s.dist > 0.2)) and ((who1(0).reloading == 0) and (((who1(0).onbear == 0) or (who1(0).onbear == 3)) and (acttime < 1.8)))" % who))
    # (2026-12-27, the user: "NPC bots still target and shoot the player": the follow action aimed (op 1018) at the player it
    # goes to while the state's fire table was on: it looks only, and follows in a state of its own with no fire at all)
    pal = [{"op": 1019, "args": [{"k": "SUBJECT", "v": "who1(11)"}]}]
    # (2026-12-31: it walks whatever way the game's code gives it, near the player too: to a gun or a door it buys between rounds;
    # with nothing to buy the code has it stand once it is there, BotRest)
    follow = _actb(pal + go, "acttime < 3", (pal + [{"op": 1001, "args": []}], "acttime < 0.5"))
    fire = _ev(1, [(0, "FireTbl_Hard"), (2, "AccuracyTbl_high"), (6, "bodyregiontbl_33")])
    out = {"sv_ally.tbl": ("\r\n".join("%-20s%s" % kv for kv in (
        ("StartState:", "sv_ally_start"), ("AttackState:", "sv_ally_attack"), ("DodgeState:", "sv_ally_dodge"),
        ("SearchState:", "sv_ally_search"), ("PartnerState:", "sv_ally_dodge"), ("EndState:", "defaultbot_end"),
        ("SpecialState:", "sv_ally_dodge"), ("DontMoveState:", "default_dontmove_state"),
        ("UniversalState:", "sv_ally_always"))) + "\r\n").encode("latin-1"),
        "sv_ally_start.stateb": _stateb([
            {"name": "reset", "items": [_ev(1, [(0, "nofire")]), _go("attack", "time > 0.5")]},
            {"name": "dying", "items": [_ev(5)]},
            {"name": "dead", "items": [_ev(0), _go("reset", "time > 3")]}]),
        # (knocked down: defaultbot_end's getting up again, then back to the attack)
        "sv_ally_always.stateb": _stateb([{"name": "always", "items": [
            _ev(5), _go("RollingGetup", "(who1(0).knockeddown == 1) and (who1(0).health > 0)")]}]),
        "sv_ally_attack.stateb": _stateb([{"name": "attack", "items": [
            fire, _go("follow", who + ".exists == 0"), _do("sv_ally_run", who + ".exists == 1", 2)]},
            {"name": "follow", "items": [
            _ev(1, [(0, "nofire")]), _go("attack", who + ".exists == 1"), _do("sv_ally_follow", "1 != 0", 1)]}]),
        "sv_ally_run.actb": run, "sv_ally_follow.actb": follow}
    for st in ("dodge", "search"):
        out["sv_ally_%s.stateb" % st] = _stateb([{"name": st, "items": [fire, _go("attack", "1 != 0")]}])
    return out


def rise_clips():
    """{file: bytes} the climbs up out of the ground (zombieclips.py, a mod's own; none in
    a public one, where a zombie of such a spawn comes up through the ground in its standing pose)."""
    try:
        from . import zombieclips as _bo3
        return _bo3.rise()
    except (ImportError, AttributeError):
        return {}


# the one of them that breaks out of the ground hands first and climbs up (2026-12-27, the user: "looks like a crawling animation
# rather than the actual animation zombies use in BO3"): 1 to 3 are the belly crawl out from under something, still there to pick
RISE_CLIMBS = ("zmb_rise_4",)


def rise_out():
    """[clip name] what a "climb out of the ground" spawn plays, one picked each time."""
    have = sorted(n[:-5] for n in rise_clips())
    return [n for n in have if n in RISE_CLIMBS] or have


def spawn_way(q):
    """How a zombie comes in at an open spawn [x, y, z, turn, door, way] (2026-12-27, the user: "Make different spawn types for
    making it so they either just popped in like they do, spawn underground and climb up through the ground ... or custom
    animation upon spawning"): "" pops in, "ground" climbs out of the ground, "clip:<clip>" plays that clip."""
    w = str(q[5]) if len(q) > 5 and isinstance(q[5], str) else ""
    return w if w == "ground" or re.fullmatch(r"clip:[\w\-]{1,40}", w) else ""


def clip_plain(raw, name, end_up=0.95):
    """A game clip of the human skeleton as the Xbox game's code reads one (17 bytes, then every frame's 162 floats, 30 a
    second), ended over its spot: its last frame's place at 0, 0 and, when it ends far off standing or lying height, at
    standing height."""
    from . import animbatch as AB
    a = AB.decode_clip(raw, name)
    if a.channels != 162:
        raise ModeError("%s moves %d values, not the human skeleton's 162" % (name, a.channels))
    rows = [list(a.at_key(k)) for k in range(a.keys)]
    if getattr(a, "half_rate", False):   # (15 a second: one between each two; a turn past half a circle goes the short way)
        full = []
        for p, q in zip(rows, rows[1:] + rows[-1:]):
            full += [p, [x + ((y - x) if c < 3 else (y - x + math.pi) % (2 * math.pi) - math.pi) / 2 for c, (x, y) in enumerate(zip(p, q))]]
        rows = full
    rows = rows[:600]
    ex, ey, ez = rows[-1][:3]
    lift = end_up - ey if not 0.05 <= ey <= 1.35 else 0.0
    for r in rows:
        r[0] -= ex
        r[1] += lift
        r[2] -= ez
    return b"\0\0\0\0" + struct.pack("<II", len(rows), 162) + b"\0" * 5 + b"".join(struct.pack("<162f", *r) for r in rows)


SPAWN_CLIP_FILE = "zspawn_%s.anim"


def spawn_clips(d, zmaps, read):
    """({file: bytes}, [clip not there: why]) the clips the played maps' open spawns bring zombies in with, for beside the
    mode's rules."""
    out, missing, seen = {}, [], set()
    for m in d.get("modes") or []:
        sv = m.get("survival") if m.get("base") == "survival" else None
        if not isinstance(sv, dict) or not sv.get("zombies"):
            continue
        for mp in sv.get("maps") or []:
            for q in ((zmaps or {}).get(mp) or {}).get("open_spawns") or []:
                seen.add(spawn_way(q) if isinstance(q, (list, tuple)) else "")
    if "ground" in seen:
        out.update({SPAWN_CLIP_FILE % n: rise_clips()[n + ".anim"] for n in rise_out()})
    ours = None
    for w in sorted(seen):
        if not w.startswith("clip:"):
            continue
        name = w[5:]
        if name + ".anim" in rise_clips():
            out[SPAWN_CLIP_FILE % name] = rise_clips()[name + ".anim"]
            continue
        ours = _zombie_clips(read) if ours is None else ours
        raw = ours.get(name + ".anim")
        try:
            out[SPAWN_CLIP_FILE % name] = clip_plain(raw or read("SWAT.DAT", name + ".anim") or b"", name)
        except Exception as ex:                                 # noqa: BLE001
            missing.append("%s: %s" % (name, ex or "not in the game"))
    return out, missing


# climbing in at a window whose boards are down (2026-12-30, the user: "I've been meaning to have an animation added of the
# zombie actually climbing in"): the game plays one of them once and carries the zombie along with it (survival_rise.inl
# RiseWindow); without them the duck walk's clip as before
# over a fence at a vault (2027-01-01, the user: "zombies coming into brimstone on the south side from out of bounds, get stuck jumping
# over and over. Make it so they climb over the fences with an animation instead"): the game takes the one made for about that height,
# r a runner's, w a walker's (survival_rise.inl RiseFence); without them the hop as before
FENCE_CLIPS = ("zmb_fen_r48", "zmb_fen_r72", "zmb_fen_r96", "zmb_fen_w72", "zmb_fen_w96")
WINDOW_CLIPS = {"walk": ("zmb_win_w1", "zmb_win_w2"), "run": ("zmb_win_r1", "zmb_win_s1")}


def window_clips():
    """{clip name: bytes}, a mod's own (zombieclips.py)."""
    try:
        from . import zombieclips as _bo3
        return {k[:-5]: v for k, v in _bo3.windows().items()}
    except (ImportError, AttributeError):
        return {}


def crawl_clips(d):
    """{file: bytes} the crawlers' clips for the Xbox game's code, which sets every bone of a crawler from them itself
    (survival_crawl.inl -- 2026-12-28, the user: "Fix the crawler animations, they're still a jumbled up mess": the game's own
    mixing of a character's clips is made for one that stands)."""
    if not any(str(e.get("ai") or "").startswith("zombie_crawl") for m in d.get("modes") or []
               for e in ((m.get("survival") or {}).get("enemies") or [])):
        return {}
    ours = _zombie_clips(lambda *a: None)
    return {SPAWN_CLIP_FILE % n: ours[n + ".anim"] for n in ("zmb_crawl", "zmb_crawl_run", "zmb_crawl_atk", "zmb_crawl_idl", "zmb_crawl_dth")
            if n + ".anim" in ours}


def down_clips():
    """{file: bytes} the downed players' poses for the Xbox game's code (beside the mode's rules): on his back, up on the
    left elbow, his legs pushing when he moves (downed_clips.py, made by hand -- 2026-12-26, the user: "the downed crawling
    animation ... should be using Black Ops 3 Downed animation instead, where the character in on their back")."""
    from . import downed_clips
    return downed_clips.clips()


def _zombie_files(ai):
    """{file: bytes} a zombie AI's states and actions (one set for every kind that uses it). Its target is who2(3,1),
    the nearest enemy whether it has noticed it or not (the bots' own AutoDetect walks to that one); the kick is the
    game's (kickaxn / fort_starwars_meleeattack), gone back to at once."""
    stem = ai["attack"][:-len("_attack")]
    # (2026-12-26, the user: "make it so zombies target the closest player ... zombies would go up to them and just stand
    # there": this was who2(3,4), taken for the nearest -- the game's picker (Xbox 0xE23E0) has 1 nearest, 2 farthest, 3 the
    # least health, 4 the MOST health: a player just hit was no longer the healthiest, and the zombie beside him waited)
    who = "who2(3,1)"
    look = [{"op": op, "args": [{"k": "SUBJECT", "v": who}]} for op in (1019, 1018)]
    go = look + [{"op": 1170, "args": [{"k": "float", "v": "%g" % ai["pace"]}, {"k": "int", "v": "0"}]}]
    # Go to ends 1.4 m away, out of a punch's reach: the last step is a plain Move ahead, in the punch's own action (as a
    # separate one, picked by distance, it cut every swing short). Then as the game's melee actions have it: stop and
    # turn, and one punch (the game's Kick) when facing the target
    # (2026-12-26, the user: "zombies would go up to them and just stand there": the turn had 0.05 s a try and the punch
    # needs the target within 35 degrees ahead, so a zombie beside a player stood 5-8 s turning round in small steps.
    # Now the game's own turn, as its fighters do it (actnumtest / close_train_attack: op 1008 until the target is ahead))
    turn = look + [{"op": 1008, "args": [{"k": AF.OPS[1008][0], "v": "1"}]}, {"op": 1016, "args": []}]
    step = look + [{"op": 1016, "args": []},
                   {"op": 1005, "args": [{"k": "float", "v": "%g" % ai["pace"]}, {"k": "int", "v": "0"}]}]
    kick = look + [{"op": 1016, "args": []}, {"op": 1122, "args": []}]
    # a running zombie's lunge (2026-12-22, the user: "a running attack"): it keeps going while it swings
    lunge = look + [{"op": 1005, "args": [{"k": "float", "v": "%g" % ai["pace"]}, {"k": "int", "v": "0"}]},
                    {"op": 1122, "args": []}]
    calm = [(0, "nofire"), (6, "bodyregiontbl_25")]
    # the swing: a combo of two (2026-12-22, the user: "how regular punches work where it's a combo of two punches ...
    # so it can also cancel out the second one if you get away"): the game's punch is its right swing (its hit) and
    # then its follow-through, which is our left swing (SWING_ZOMBIE); the action goes on through the left one only
    # while the player is still in reach -- out of reach it ends there, the walk takes over and cuts the swing short --
    # and its hit is the director's second one, 0.5 s after the first (game/survival.cpp SecondHits, survival.c)
    # (2026-12-27, the user: "They shouldn't attack if you're above their head or below their feet": `dist` is measured flat;
    # `height` is the target's feet over its own)
    level = "((%s.height < 1.6) and (%s.height > -1.2))" % (who, who)
    near = "((%s.dist <= %g) and %s)" % (who, ZOMBIE_REACH + 0.2, level)
    first = (kick, "(acttime < 0.5) and ((who0(18).angle > -35) and (who0(18).angle < 35)) and %s" % near)
    # (its step keeps facing the player: a step with no command at all crashed the game's command runner, 0xE62C0
    # reading a list that was not there -- 2026-12-22, the user's game after a kill at a window)
    second = (look, "(acttime < 0.55) and %s" % near)
    if ai.get("crawl"):   # a crawler: no turning on the spot (its turn clips are the crawl's idle, which never turn
        # it -- it lay beside the player "stuck", 2026-12-23): it crawls on toward the player looking at him, which turns
        # it, and swings once it faces him within 60 degrees
        facing = "((who0(18).angle > -60) and (who0(18).angle < 60))"
        away = "((who0(18).angle < -60) or (who0(18).angle > 60))"
        hit = _actb(step, "((%s.dist > 1.1) or %s) and (acttime < 0.6)" % (who, away),
                    # (2026-12-27, the user: "as soon as they attack, let them decide to chase or attack again")
                    (kick, "(acttime < 0.45) and %s and %s" % (facing, near)), (look, "(acttime < 0.3) and %s" % near))
    elif ai.get("pace", 0) >= 1:   # a runner: the lunge from further off, no stop
        # (2026-12-24, the user: "Make sure that sprinting zombies can swing while keeping their speed, while having
        # only slight decrease in speed": the follow-through had no move in it -- it stood still for half a second)
        keep = look + [{"op": 1005, "args": [{"k": "float", "v": "%g" % (0.85 * ai["pace"])}, {"k": "int", "v": "0"}]}]
        # (2026-12-24, the user, again: "They still stop" -- from 1.5 m off the runner was on the player before its swing
        # began: the lunge from 3 m, the game code carrying it on through the swing)
        rnear = "((%s.dist <= %g) and %s)" % (who, RUNNER_REACH + 0.3, level)
        hit = _actb(lunge, "(acttime < 0.5) and %s" % rnear, (keep, "(acttime < 0.6) and %s" % rnear))
    else:
        hit = _actb(step, "(%s.dist > 1.0) and (acttime < 0.4)" % who, (turn, "((who0(18).angle < -20) or (who0(18).angle > 20)) and (acttime < 1)"),
                    first, second)
    return {
        stem + "_attack.stateb": _stateb([{"name": "attack", "items": [
            _ev(1, calm), _do(stem + "_hit", "(%s.dist <= %g) and %s" % (who, RUNNER_REACH if ai.get("pace", 0) >= 1 and not ai.get("crawl")
                                                                     else ZOMBIE_REACH, level), 1), _do(stem + "_go", "1 != 0", 2)]}]),
        stem + "_dodge.stateb": _stateb([{"name": "dodge", "items": [_ev(1, calm), _go("attack", "1 != 0")]}]),
        stem + "_search.stateb": _stateb([{"name": "search", "items": [_ev(1, calm), _go("attack", "1 != 0")]}]),
        # (over or under him it walks on, its way there; 5 s at most: one who went down meanwhile is let go of sooner)
        stem + "_go.actb": _actb(go, "((%s.dist > 1.5) or ((%s.height >= 1.6) or (%s.height <= -1.2))) and (acttime < 5)" % (who, who, who)),
        # (2026-12-21, the user: attacks "much quicker" and a longer reach: the swing from further off, the step in
        # shorter, a wider turn allowed)
        stem + "_hit.actb": hit,
    }


# A voice line plays by a sound bank and a code (operation 1343) and only when the level has that bank loaded: the code
# looks it up among the loaded ones and plays nothing otherwise (PS2 0x2E76B4 -> 0x280130; 2026-12-19). A character's
# lines are in its own bank, so most of the game's lines were silent in a Survival match. Every Showdown map loads its
# own list of streams as bank 98, snd_<SndBegin + 98>.csv: a list without samples, it costs no sound memory. The modes'
# lines are added there, each under a code no map uses, so any line plays for any enemy on any map of the mode.
VOICE_BANK = 98
VOICE_MAX = 100                        # different lines, all modes together (112 codes are free in every map's list)
VOICE_MARK = "Survival voice line"     # our rows' comment: taken out and written again each time


def _stream_ms(read, name, default=40000):
    """A stream's length in ms from its header (STREAMS.DAT), the default when it cannot be read."""
    if not name or read is None:
        return 0
    from . import stm as _stm
    for arc, fn in (("STREAMS.DAT", name + ".stm"), ("STREAMS.DAT", name.lower() + ".stm")):
        try:
            data = read(arc, fn)
        except Exception:                                       # noqa: BLE001
            data = None
        if not data:
            continue
        try:
            h = _stm.parse_header(data[:_stm.HEADER_SIZE])
            nch = h["channels"] or 1
            if h["rate"]:
                return int(1000.0 * (h["data_size"] * 2 // nch) / float(h["rate"]))
        except Exception:                                       # noqa: BLE001
            pass
    return default


def _lim(v, default, low):
    try:
        return max(low, min(9, int(v if v is not None else default)))
    except (TypeError, ValueError):
        return default


def weapon_types(read):
    """{swat.guns index: (WeaponType, its name in plain words)} -- 0-4 and 8 guns, 5-7 thrown (knives, dynamite,
    molotovs)."""
    out = {}
    if read is None:
        return out
    try:
        from . import guns
        raw = read("SWAT.DAT", "swat.guns")
    except Exception:                                           # noqa: BLE001
        return out
    for i, w in enumerate(guns.parse(raw)):
        f = w.fields.get("WeaponType")
        if f and f["numeric"]:
            out[i] = (int(f["value"]), zweapon_label(w.name))
    return out


def _music_maps(sv):
    """{map: music settings} the maps of a mode with music of their own (Game Modes > Music > Music for, 2026-12-24)."""
    mm = sv.get("music_maps") if isinstance(sv, dict) else None
    maps = {str(x).lower() for x in (sv.get("maps") or [])} if isinstance(sv, dict) else set()
    return {k: v for k, v in (mm or {}).items() if isinstance(v, dict) and str(k).lower() in maps}


def music_codes(sv, codes, read):
    """(intro code, its length in ms, level loop code, round change code, no level music) -- codes -1 for none."""
    c = lambda k: codes.get(str(sv.get(k) or "").lower(), -1) if sv.get(k) else -1
    intro = c("intro_music")
    return (intro, _stream_ms(read, str(sv.get("intro_music") or "")) if intro >= 0 else 0, c("loop_music"),
            c("round_music"), int(bool(sv.get("music_off"))))


def voice_names(d):
    """[stream name] every voice line the Survival modes use, each once, in order."""
    out = []
    for m in d.get("modes") or []:
        if m.get("base") != "survival" or not isinstance(m.get("survival"), dict):
            continue
        for src in [m["survival"]] + list(_music_maps(m["survival"]).values()):   # (each map's own too, 2026-12-24)
            for mk, _mid in MUSIC_SLOTS:                       # the mode's music: streams of the same lists
                music = str(src.get(mk) or "")
                if music and music.lower() not in {x.lower() for x in out}:
                    out.append(music)
        # (the boss's last: he is no kind of the mode's list, boss_twin adds him)
        for e in (m["survival"].get("enemies") or []) + [dict(voice=boss_voice(m["survival"]))]:
            for event in VOICE_EVENTS + (BOSS_SHOUT,):
                for v in (e.get("voice") or {}).get(event) or []:
                    n = str((v or {}).get("name") or "")
                    if n and n.lower() not in {x.lower() for x in out}:
                        out.append(n)
    for m in d.get("modes") or []:   # ambience last (2026-12-24): every other line keeps its code
        sv = m.get("survival") if m.get("base") == "survival" else None
        if isinstance(sv, dict):
            for nm in [sv.get("ambience")] + list(sv.get("_amb_names") or []):
                nm = str(nm or "")
                if nm and nm.lower() not in {x.lower() for x in out}:
                    out.append(nm)
    return out


def _voice_list_files(read, maps):
    """{(archive, snd_<n>.csv): text} these maps' stream lists, our rows taken out; and those that had some. A map's 2-
    and 4-player archives each have a copy, and a level reads its own (PCSX2 2026-12-19: lines in SWAT.DAT's copy alone
    were not there); SWAT.DAT's is kept the same."""
    lists, had = {}, set()
    for mp in maps:
        for n in ("2", "4"):
            try:
                cfg = read("SWAT.DAT", "snd_cfg_lvl_%s%s.csv" % (mp, n))
            except Exception:                                   # noqa: BLE001
                cfg = None
            if not re.search(rb"SndBegin,\d+", cfg or b""):
                # a map of your own carries its sound set-up in its own archive, not SWAT.DAT (2026-12-22: Zombie
                # Test's game-over music was added to no list, and none played)
                try:
                    cfg = read("LVLS_M%s/%s%s.DAT" % (n, mp.upper(), n), "snd_cfg_lvl_%s%s.csv" % (mp, n))
                except Exception:                               # noqa: BLE001
                    cfg = None
            m = re.search(rb"SndBegin,(\d+)", cfg or b"")
            if not m:
                continue
            f = "snd_%d.csv" % (int(m.group(1)) + VOICE_BANK)
            for key in (("SWAT.DAT", f), ("LVLS_M%s/%s%s.DAT" % (n, mp.upper(), n), f)):
                if key in lists:
                    continue
                try:
                    data = read(*key)
                except Exception:                               # noqa: BLE001  (a map's archive not on this disc)
                    data = None
                if data is None:
                    continue
                rows = data.decode("latin-1").splitlines(True)
                keep = [r for r in rows if VOICE_MARK not in r]
                if len(keep) != len(rows):
                    had.add(key)
                lists[key] = "".join(keep)
    return lists, had


def voice_codes(d, read):
    """{stream name (lower case): code}: each line a code free in the list of every map a Survival mode is on."""
    names = voice_names(d)
    if not names:
        return {}
    maps = sorted({mp for m in d["modes"] if m.get("base") == "survival" for mp in m["survival"].get("maps") or []})
    lists, _had = _voice_list_files(read, maps)
    used, top = set(), 290
    for t in lists.values():
        m = re.search(r"MaxCode,(\d+)", t)
        if m:
            top = min(top, int(m.group(1)))
        used |= {int(c) for c in re.findall(r"(?m)^[^,\r\n]*,(\d+),", t)}
    free = [c for c in range(top - 1, 0, -1) if c not in used]
    if len(names) > len(free):
        raise ModeError("Only %d voice lines fit in these maps' sound lists (the modes use %d)." % (len(free), len(names)))
    return {n.lower(): c for n, c in zip(names, free)}


def voice_lists(d, read):
    """{(archive, snd_<n>.csv): bytes} the maps' stream lists with the modes' lines (and without them where they are not
    wanted any more). A row as the game's own spoken lines: pan -1 is heard from the character who says it."""
    codes = voice_codes(d, read)
    names = {n.lower(): n for n in voice_names(d)}
    # the game-over music: a row as the levels' own music has it -- top priority, the music ID (124), not from anyone's
    # place (pan 64: in the middle). As a spoken line (pan -1) it played at the player, heard nowhere from the game-over
    # screen's camera far off (2026-12-22, the user: "Gameover screen still has no music")
    music = {}                                                 # {stream: (music ID, looped)}
    for m in d.get("modes") or []:
        sv0 = m.get("survival") or {}
        for src in [sv0] + list(_music_maps(sv0).values()):
            for mk, mid in MUSIC_SLOTS:
                nm = str(src.get(mk) or "").lower()
                if nm and nm not in music:
                    music[nm] = (mid, mk == "loop_music")
        for nm in [sv0.get("ambience")] + list(sv0.get("_amb_names") or []):   # ambience: looped, its own ID
            nm = str(nm or "").lower()
            if nm and nm not in music:
                music[nm] = (AMB_ID, True)
    wanted = {}
    for m in d["modes"]:
        if m.get("base") == "survival":
            mine = voice_names({"modes": [m]})
            for mp in m["survival"].get("maps") or []:
                wanted.setdefault(mp, set()).update(n.lower() for n in mine)
    per_list = {}
    for mp, ns in wanted.items():
        for key in _voice_list_files(read, [mp])[0]:
            per_list.setdefault(key, set()).update(ns)
    # (the game's own maps and every map a mode plays: a map of your own was left out, 2026-12-22)
    lists, had = _voice_list_files(read, list(MAPS) + sorted(m for m in wanted if m not in MAPS))
    out = {}
    for key, text in lists.items():
        ns = sorted(per_list.get(key) or (), key=lambda n: codes[n])
        if not ns and key not in had:
            continue
        head = next((r for r in text.splitlines() if r.upper().startswith("SAMPLES,")), "").upper().split(",")
        if text and not text.endswith("\n"):
            text += "\r\n"
        for n in ns:
            for platform in (("PS2", "XBOX") if "PLATFORM" in head else (None,)):
                row = ([names[n], codes[n], VOICE_BANK, 0, 0, 127, music[n][0], 0, 45, 64, 0, 0, -1, 1,
                        int(music[n][1]), 0] if n in music else
                       [names[n], codes[n], VOICE_BANK, 0, 0, 107, 60, 0, 85, -1, 0, 0, -1, 1, 0, 0])
                if platform:
                    row.append(platform)
                if "GROUPDELAY" in head:
                    row.append(0)
                if "MINVOL" in head:
                    row.append(40)
                text += ",".join(str(x) for x in row + [VOICE_MARK]) + "\r\n"
        out[key] = text.encode("latin-1")
    return out


# ---- a character's own sound bank (2026-12-20, the user: "choose from character sound banks for these as well as the
# current search", "add new character sound banks, copy from existing characters"). A character's .swt names its set
# (CreatureSoundSet N): BANKS.DAT snd_<N>.bd/.hd on the PS2, snd_<N>.xbd/.xhd on the Xbox, and snd_<N>.csv (the same file
# on both) numbers its sounds: a code is a group of takes, one played at random (code 0 the battle cry, 1 / 2 hurt, 3
# death ...). Operation 1343(N, code) plays one -- only while the bank is loaded, so a kind with lines of a bank gets a
# type of its own whose set is that bank (_type_files). A new bank is a copy of one under a number no bank has.
BANK_FREE = range(190, 300)            # after the characters' 101-188, before the levels' sets (300 on)


# the sound names' short words, in plain ones
BANK_WORDS = (("kiai", "battle cry"), ("sminj", "small hurt"), ("lginj", "big hurt"), ("inj", "hurt"), ("death", "dying"),
              ("die", "dying"), ("laugh", "laugh"), ("burn", "burning"), ("taunt", "taunt"), ("grunt", "grunt"),
              ("scream", "scream"), ("yell", "yell"), ("cough", "cough"), ("breath", "breathing"), ("pain", "pain"))


def kind_bank(e):
    """The sound bank a kind's picked bank lines are from, or None."""
    for event in VOICE_EVENTS + (BOSS_SHOUT,):
        for v in (e.get("voice") or {}).get(event) or []:
            if isinstance(v, dict) and v.get("bank") not in (None, ""):
                return int(v["bank"])
    return None


def kind_banks(e):
    """[bank] every sound bank a kind's picked lines are from, the first one (kind_bank: its own sound set) first."""
    out = []
    for event in VOICE_EVENTS + (BOSS_SHOUT,):
        for v in (e.get("voice") or {}).get(event) or []:
            if isinstance(v, dict) and v.get("bank") not in (None, "") and int(v["bank"]) not in out:
                out.append(int(v["bank"]))
    return out


def bank_rows(text):
    """[(code, sample name, split, stream, program)] of a bank's .csv, the PS2's rows (the same codes as the Xbox's)."""
    out = []
    head = None
    for line in text.splitlines():
        c = [x.strip() for x in line.split(",")]
        if not c or not c[0] or c[0].startswith("#"):
            continue
        if c[0].upper() == "SAMPLES":
            head = [x.upper() for x in c]
            continue
        if head is None or c[0].upper() == "MAXCODE" or len(c) < len(head) - 2:
            continue
        row = dict(zip(head, c))
        if row.get("PLATFORM", "").upper() == "XBOX":
            continue
        try:
            out.append((int(row["CODE"]), c[0], int(row.get("SPLIT") or 0), row.get("STREAM", "0") == "1", int(row.get("PRG") or 0)))
        except (KeyError, ValueError):
            continue
    return out


def bank_lines(text, hd=None):
    """[{code, takes: [{name, split, stream, wave}], label}] the codes of a bank, in order. hd: the bank's .hd, which
    turns a row's program and key ("Split") into the wave played (vag.key_sets / set_waves): split 13 of the Buffalo
    Soldier's is wave 0 of his 6."""
    from . import vag
    keys, waves = (vag.key_sets(hd), vag.set_waves(hd)) if hd else ({}, {})
    codes = {}
    for code, name, split, stream, prg in bank_rows(text):
        takes = codes.setdefault(code, [])
        if all(t["name"].lower() != name.lower() for t in takes):
            sset = keys.get((prg, split))
            ws = waves.get(sset) if isinstance(waves, dict) else (waves[sset] if sset is not None and sset < len(waves) else None)
            takes.append(dict(name=name, split=split, stream=stream, wave=(ws[0] if ws else None)))
    out = []
    for code in sorted(codes):
        first = codes[code][0]["name"]
        raw = re.sub(r"\d+$", "", first.split("_")[-1] if "_" in first else first)
        plain = next((w for k, w in BANK_WORDS if k in raw.lower()), "")
        out.append(dict(code=code, takes=codes[code], label=raw + (" (%s)" % plain if plain else "")))
    return out


def made_banks(d):
    """{bank: copy_of} the banks the modes' editor made."""
    out = {}
    for b in d.get("banks") or []:
        try:
            out[int(b["bank"])] = int(b["copy_of"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def bank_files(d, read):
    """{(archive, file): bytes} the PS2's copies of the made banks (BANKS.DAT .bd / .hd, SWAT.DAT .csv / .hd)."""
    out = {}
    for new, old in made_banks(d).items():
        for ext in ("bd", "hd"):
            b = read("BANKS.DAT", "snd_%d.%s" % (old, ext))
            if b is None:
                raise ModeError("Sound bank %d: the bank it copies (%d) is not in the game." % (new, old))
            out[("BANKS.DAT", "snd_%d.%s" % (new, ext))] = b
        csv = read("SWAT.DAT", "snd_%d.csv" % old)
        if csv is None:
            raise ModeError("Sound bank %d: the bank it copies (%d) has no list of sounds." % (new, old))
        # its rows name the bank they are in (the VB column)
        out[("SWAT.DAT", "snd_%d.csv" % new)] = re.sub(rb"(?m)^([^#,\r\n][^,\r\n]*,-?\d+,)%d," % old,
                                                    lambda m: m.group(1) + b"%d," % new, csv)
        hd = read("SWAT.DAT", "snd_%d.hd" % old)
        if hd is not None:
            out[("SWAT.DAT", "snd_%d.hd" % new)] = hd
    return out


# the taunts said now and then among the lines of a chase (2026-12-24, the user: "their taunting lines also don't seem to
# play at all" -- its own moment lost to the walking / running growls at the same priority): put into the walking,
# running and near tables (a line picked at random each time), its own moment only for a kind with none of those
TAUNT_IN = ("ambient", "sprint", "near")


def _event_lines(voice, event):
    own = list((voice or {}).get(event) or [])
    if event in TAUNT_IN:
        own += list((voice or {}).get("taunt") or [])
    if event == "taunt" and any((voice or {}).get(ev) for ev in TAUNT_IN):
        return []
    return own


def _voice_files(mode, e, codes):
    """{file: bytes}: a choice table per event (a random line each time) + an action per line. codes: voice_codes."""
    out = {}
    voice = e.get("voice") or {}
    for event in VOICE_EVENTS:
        lines = [v for v in _event_lines(voice, event) if v and v.get("name")]
        if not lines and not any(isinstance(v, dict) and v.get("bank") not in (None, "")
                                 for v in _event_lines(voice, event)):
            continue
        names = []
        wait = VOICE_WAIT.get(event)          # a line that comes again: played, then a wait before the next one
        tail = (([], "acttime < %g" % wait),) if wait else ()
        sfx = "_w%d" % int(wait) if wait else ""
        for v in [x for x in _event_lines(voice, event) if isinstance(x, dict) and x.get("bank") not in (None, "")]:
            bank, code = int(v["bank"]), int(v["code"])
            # (a bank's sound plays while its action runs: a moment with no wait -- hurt, foot, spawn -- ended its
            # action at once and the user's zombie lines were "cutoff in most cases", 2026-12-24: held 3.5 s)
            btail, bsfx = (tail, sfx) if wait else ((([], "acttime < %g" % BANK_HOLD),), "_h")
            act = "%s_vb_%d_%d%s" % (_prefix(mode), bank, code, bsfx)
            out[act + ".actb"] = _actb([{"op": 1343, "args": [{"k": "int", "v": str(bank)}, {"k": "int", "v": str(code)}]}],
                                      "numstreamsavailable > 0", *btail)
            names.append(act)
        for v in lines:
            code = codes[str(v["name"]).lower()]
            act = "%s_vo_%d%s" % (_prefix(mode), code, sfx)
            out[act + ".actb"] = _actb([{"op": 1343, "args": [{"k": "int", "v": str(VOICE_BANK)}, {"k": "int", "v": str(code)}]}],
                                      "(who0(28,%d,%d).isactive == 0) and (numstreamsavailable > 0)" % (VOICE_BANK, code), *tail)
            names.append(act)
        # (a table's row has 32 places: with more lines than that each kind starts at another one, so all of them are heard)
        first = zlib.crc32(str(e.get("id") or "").encode("utf-8")) % len(names) if len(names) > 32 else 0
        row = ",".join(names[(first + i) % len(names)] for i in range(32))
        out[_voice_name(mode, e, event) + ".csv"] = ("\r\n".join([row] * 16) + "\r\n").encode("latin-1")
    return out


# 2026-12-21, the user: "AI seems buggy on boss where he doesn't attack the player, make it so as soon as any enemy
# spawns they try to hunt down the player". A gun AI fights only what it has noticed, and a bot that had lost sight
# stood in its search state. Now an enemy runs at the nearest player (who2(3,1): the nearest enemy, noticed or not) from
# the moment it is in, and whenever its own AI loses the player (its SearchState is this hunt), until it is close
# enough for its attack state to take over.
BODY_SECS = 20.0      # a dead enemy lies this long before going back to its pool (3 s before: the user saw them vanish
                      # and come straight back in at a round's end, 2026-12-21)
HUNT_NEAR = 12.0      # close enough to fight from -- when it can see the player
HUNT_CLOSE = 3.0      # close enough to fight from anyway
HUNT_GO = "sv_hunt_go"
# 2026-12-21 PS2: two gunmen ran to 10 m from Red behind a wall and stood there: the attack state needs its target in
# sight and handed back to the hunt, which had stopped at HUNT_NEAR. Now the hunt runs on until the enemy sees the
# player (who1(0).seetarget, the game's own test) or is HUNT_CLOSE away.
SEES = "who1(0).seetarget == 1"
NOT_SEES = "who1(0).seetarget != 1"


def _hunt_state(e):
    who = "who2(3,1)"
    return {"name": "hunt", "items": [_ev(1, [(0, e["fire"]), (2, e["accuracy"]), (6, "bodyregiontbl_25")]),
                                      _do(HUNT_GO, "%s.dist > %g" % (who, HUNT_NEAR), 2),
                                      _do(HUNT_GO, _all(["%s.dist > %g" % (who, HUNT_CLOSE), NOT_SEES]), 2),
                                      _go("attack", _all(["%s.dist <= %g" % (who, HUNT_NEAR), SEES])),
                                      _go("attack", "%s.dist <= %g" % (who, HUNT_CLOSE))]}


def _hunt_files():
    who = "who2(3,1)"
    look = [{"op": op, "args": [{"k": "SUBJECT", "v": who}]} for op in (1019, 1018)]
    go = look + [{"op": 1170, "args": [{"k": "float", "v": "1"}, {"k": "int", "v": "0"}]}]
    return {HUNT_GO + ".actb": _actb(go, "(%s.dist > %g) and (acttime < 8) and ((%s.dist > %g) or (%s))" % (
        who, HUNT_CLOSE, who, HUNT_NEAR - 2, NOT_SEES))}


def _slot_files(mode, slot, e, zwins=None):
    ai = AI[e["ai"]]
    # (a crawler comes in out of sight -- the keeper's spot -- and the game code puts it where its zombie stood: it
    # appeared on the floor and jumped there, 2026-12-23)
    sp = u32(name_hash(ZCRAWLIN if ai.get("crawl") else GROUND_GROUP if ai.get("melee") else SPAWN_GROUP))
    cue = "who1(0).command == %s" % _ftext(u32(CUE))
    voice = (e.get("voice") or {})
    is_zombie_mode = bool((mode.get("survival") or {}).get("zombies"))
    spawn_items = [_ev(1, [(0, e["fire"]), (2, e["accuracy"]), (6, "bodyregiontbl_25")])]
    if voice.get("spawn"):
        spawn_items.append(_do(_voice_name(mode, e, "spawn"), "time < 0.5", 2))
    spawn_items.append(_go("attack" if ai.get("melee") else "hunt", "time > 0.6" if voice.get("spawn") else "1 != 0"))
    reset = [_ev(0), _go("spawn", _all([cue, "call5(who1(11), 1, 2, 2, who7(0,%d)) != 0" % sp]))]
    wstates = []
    for mp, bars in sorted((zwins or {}).items()):   # a Zombies mode's zombie: in at a window's spawns, to it, at
        for b in range(len(bars)):                    # it, through it (states and actions of each map's own)
            wsp = u32(name_hash(ZSPAWN % b))
            st = "zw_%s_%d" % (mp, b)
            reset.append(_go(st, _all(["who1(0).command == %s" % _zw_cmd(ZCUE % (mp, b)),
                                        "call5(who1(11), 1, 2, 2, who7(0,%d)) != 0" % wsp])))
            calm = [(0, "nofire"), (6, "bodyregiontbl_25")]
            crawl = "who1(0).command == %s" % _zw_cmd(ZCRAWL)
            wstates += [{"name": st, "items": [_ev(1, calm), _do("sv_zw_%s_%d_go" % (mp, b), "1 != 0", 2),
                                                _go(st + "at", _all(["time > 1", "who0(17).dist <= 0.8"])), _go(st + "in", crawl)]},
                        {"name": st + "at", "items": [_ev(1, calm), _do("sv_zw_%s_%d_swing" % (mp, b), "1 != 0", 2),
                                                       _go(st + "in", crawl), _go(st + "hit", "who2(3,1).dist < %g" % ZW_NEAR)]},
                        # a player come too near the window: swung at, then back to the boards (the user, 2026-12-21)
                        {"name": st + "hit", "items": [_ev(1, calm), _do(ai["attack"][:-len("_attack")] + "_hit", "1 != 0", 2),
                                                        _go(st + "in", crawl), _go(st + "at", "who2(3,1).dist > %g" % ZW_FAR)]},
                        {"name": st + "in", "items": [_ev(1, calm), _do("sv_zw_%s_%d_in" % (mp, b), "1 != 0", 2),
                                                       _go("attack", _all(["time > 1", "who0(17).dist <= 1.0"])),
                                                       _go("attack", "time > 8")]}]
    states = [
        {"name": "reset", "items": reset},
        {"name": "spawn", "items": spawn_items},
        {"name": "dead", "items": [_ev(0), _go("reset", "time > %g" % BODY_SECS)]},
        _hunt_state(e),
        # the bot AI jumps to these two, which live in its own start file (Normal_Out_Of_Ammo nowhere at all)
        {"name": "Easy_Surrender", "items": [_ev(1, [(0, e["fire"])]), _do("Bot_Surrender", "1 != 0", 2),
                                             _go("dodge", "time > 1e+01")]},
        {"name": "Normal_Out_Of_Ammo", "items": [_ev(1, [(0, e["fire"])]), _go("attack", "1 != 0")]},
    ]
    states += wstates
    if voice.get("death"):   # the death line (the state the game puts a dying character in)
        states.insert(2, {"name": "dying", "items": [_ev(5), _do(_voice_name(mode, e, "death"), "time < 0.5", 1)]})
    files = {slot + "_start.stateb": _stateb(states)}
    if not ai.get("melee"):
        files[slot + "_hunt.stateb"] = _stateb([_hunt_state(e)])
    lines = ["StartState:        %s_start" % slot, "AttackState:       %s" % ai["attack"],
             "DodgeState:        %s" % ai["dodge"],
             "SearchState:       %s" % (ai["search"] if ai.get("melee") else slot + "_hunt"),
             "PartnerState:      %s" % ai["partner"], "EndState:          enemy_end",
             "SpecialState:      %s" % ai["special"], "DontMoveState:     default_dontmove_state"]
    # the always-running state: the hurt line when hit, and the lines that come again (walking, running, near, swinging,
    # at a window, on fire)
    always = []
    zgame = {ev for ev in GAME_VOICE if is_zombie_mode and any(isinstance(v, dict) and v.get("bank") not in (None, "") for v in voice.get(ev) or [])}
    if voice.get("foot") and "foot" not in zgame:   # (before the hurt line: a foot shot says its own)
        always.append(_do(_voice_name(mode, e, "foot"), _all(["who1(0).justhit == 1", FOOT_HIT]), 6))
    if voice.get("hurt") and "hurt" not in zgame:
        always.append(_do(_voice_name(mode, e, "hurt"), "who1(0).justhit == 1", 5))
    runner = ai.get("pace", 0) >= 1
    for ev, (cond, pri) in VOICE_WHEN.items():
        if not _event_lines(voice, ev):
            continue
        if ev in zgame or (is_zombie_mode and ev in GAME_VOICE[:5]):   # (the game code plays these: zvoice lines)
            continue
        if ev == "ambient" and runner and voice.get("sprint"):
            continue
        if ev == "sprint" and not runner and voice.get("ambient"):
            continue
        if ev == "window" and not zwins:
            continue
        always.append(_do(_voice_name(mode, e, ev), _all([_ALIVE, cond]), pri))
    if always:
        files[slot + "_always.stateb"] = _stateb([{"name": "always", "items": [_ev(5)] + always}])
        lines.append("UniversalState:    %s_always" % slot)
    files[slot + ".tbl"] = ("\r\n".join(lines) + "\r\n").encode("latin-1")
    return files


# The store opens on the command OPEN, which the game code sends when player 1 presses X (Xbox) / Square (PS2) beside the
# shopkeeper with its prompt up (2026-12-21, the user: walking up opened it -- also from a dead shopkeeper, and the
# screen stayed black). Story shopkeepers wait to be talked to (playertalkingtome); a Showdown player can not talk.


def _shop_files(mode):
    p = _prefix(mode)
    cue = "who1(0).command == %s" % _ftext(u32(CUE))
    leave = "who1(0).command == %s" % _ftext(u32(name_hash(LEAVE)))
    opened = "who1(0).command == %s" % _ftext(u32(name_hash(OPEN)))
    shut = "who1(0).command != %s" % _ftext(u32(name_hash(OPEN)))
    calm = [(1, None), (0, "detectonly")]
    st = _stateb([
        {"name": "reset", "items": [_ev(0), _go("arrive", _all([cue, "call5(who1(11), 1, 2, 2, who7(0,%d)) != 0"
                                                               % u32(name_hash(GROUND_GROUP))]))]},
        {"name": "arrive", "items": [_ev(1, calm), _go("idle", "1 != 0")]},
        {"name": "idle", "items": [_ev(1, calm), _do("Brim_PlayIdle_GunPolish", "1 != 0"),
                                   _go("open", opened), _go("reset", leave)]},
        # EVENT 6: the store (shop_ingame_<level>_<var>.csv), as Tombstone's shopkeepers open theirs
        {"name": "open", "items": [_ev(6, calm), _do("%s_shop_open" % p, "1 != 0"), _go("served", "time > 1")]},
        {"name": "served", "items": [_ev(1, calm), _do("Brim_PlayIdle_GunPolish", "1 != 0"),
                                     _go("idle", shut), _go("reset", leave)]},
        {"name": "dead", "items": [_ev(0), _go("reset", "time > 3")]},
    ])
    tbl = ("\r\n".join("%s:        %s_shop_start" % (k, p) for k in (
        "StartState", "AttackState", "DodgeState", "SearchState", "PartnerState", "EndState", "SpecialState",
        "DontMoveState")) + "\r\n").encode("latin-1")
    return {"%s_shop.tbl" % p: tbl, "%s_shop_start.stateb" % p: st}


def shop_open_actb(done_actb):
    """The gun shop owner's own Gunshop_Shop action out of brim_shopkeeper_done.actb, as it is."""
    ed = AF.to_edit(AF.parse(done_actb))
    acts = ed["actions"]
    i = next(k for k, a in enumerate(acts) if a.get("name") == "Gunshop_Shop")
    r = AF.from_edit({"actions": [dict(acts[i], name=None), acts[i + 1]]})
    return AF.write(r[0] if isinstance(r, tuple) else r)


def num_heads(read, code):
    """How many heads a character's model has to pick from (its .cr NumHeads; 0: its head is part of the body)."""
    cr = read("SWAT.DAT", str(code).lower() + ".cr") if code else None
    m = re.search(rb"NumHeads\s+(\d+)", cr or b"")
    return int(m.group(1)) if m else 0


def slot_head(e, slot, read):
    """The head (1..NumHeads) a slot's enemy wears, or None for a model without heads. 2026-12-21, the user: "Sev spawns
    in with no head" -- a roster entry with no WhichHead gets none; the kind's ticked heads, one picked for each slot."""
    n = num_heads(read, e.get("type"))
    if n <= 0:
        return None
    heads = [int(h) for h in (e.get("heads") or []) if str(h).isdigit() and 1 <= int(h) <= n] or list(range(1, n + 1))
    return heads[zlib.crc32(slot.encode()) % len(heads)]


def _enemy_block(table, typ, name, align, group, point, weapons, start, head=None):
    x, y, z, ang = point
    if head is not None:
        name = "%s\r\n\tWhichHead\t\t%d " % (name, head)
    return ("Enemy\r\n{\r\n\tTable\t\t%s\r\n\tType\t\t%s\r\n\tName\t\t%s\r\n\tComment\t\t---\r\n\tAlignment\t\t%d \r\n"
            "\tGroup\t\t%s\r\n\tPopFreq\t100 \r\n\tWeaponList\t%s\r\n\tStartWeapon\t%d \r\n\tBossType\t2 \r\n"
            "\tMyBoss\tnull\r\n\tPowerUp\t0 \t0.000000 \r\n\tThrownWeaponAmmo\t0 \r\n\tCullable\t0 \r\n\tPushable\t1 \r\n"
            "\tSpawn\t\t1 \r\n\t{\r\n\t\tPoint\t%.6f\t%.6f\t%.6f \t\tAngle\t%.6f \r\n\t}\r\n\tInventory\tnone\r\n}\r\n"
            % (table, typ, name, align, group, "\t".join(weapons.split()), start, x, y, z, ang))


def carried(e, read):
    """(StartWeapon, WeaponList) of a kind: its weapon's place in its character's own list. The game reads as many numbers
    as the character knows weapons and loses its place in the roster with more."""
    cls = weapon_class(e["weapon"]) or "pistol"
    usual, names, count = WEAPON_CLASSES[cls]
    w = str(e["weapon"]).lower()
    if w not in WEAPON_CLASSES:                 # one weapon named: it, before the others of its class
        names = (w,) + tuple(n for n in names if n != w)
    base = str(e.get("type") or "").lower()
    ars = _ars_of(e, read)
    if ars:
        rows = [ln.split() for ln in ars.decode("latin-1").splitlines() if ln.strip()]
        knows = [r[0].lower() for r in rows if r[0].lower() != "numtypes"]
        at = next((knows.index(n) for n in names if n in knows), -1)
        size = min(len(knows), 9)
    else:
        knows, at, size = [], usual, USUAL_WEAPONS
    if usual >= 0 and not 0 <= at < size:
        raise ModeError("%s: the character %s does not know a %s (it knows %s). Pick another weapon or character."
                        % (e.get("name") or e["id"], base, e["weapon"], ", ".join(knows) or "none"))
    return at, " ".join(str(count if i == at else 0) for i in range(size))


def _ars_of(e, read):
    """A kind's weapon list (.ars bytes): its character's (else npc.ars, as the game looks for it), with a weapon the list
    has not put in its class's place (the kind's own type carries it: _type_files)."""
    base = str(e.get("type") or "").lower()
    ars = read("SWAT.DAT", base + ".ars") or read("SWAT.DAT", "npc.ars")
    w = str(e.get("weapon") or "").lower()
    cls = weapon_class(w)
    if not ars or w in WEAPON_CLASSES or cls is None:
        return ars
    lines = ars.decode("latin-1").split("\n")
    rows = [k for k, ln in enumerate(lines) if ln.strip() and ln.split()[0].lower() != "numtypes"]
    if any(lines[k].split()[0].lower() == w for k in rows):
        return ars
    usual = WEAPON_CLASSES[cls][0]
    place = next((k for k in rows if lines[k].split()[0].lower() in WEAPON_CLASSES[cls][1]), None)
    if place is None and 0 <= usual < len(rows):
        place = rows[usual]
    if place is None:
        return ars
    old = lines[place].split()[0]
    lines[place] = lines[place].replace(old, weapon_label(w), 1)
    return "\n".join(lines).encode("latin-1")


def _spwn_points(text):
    pts, pos = [], None
    for ln in text.splitlines():
        w = ln.split()
        if w[:1] == ["Position"]:
            pos = tuple(float(v) for v in w[1:4])
        elif w[:1] == ["Heading"] and pos:
            pts.append(pos + (math.degrees(float(w[1])),))
            pos = None
    return pts


OPEN_SPAWNS_MAX = 128   # (48 until 2026-12-24, the user: "spread button only does up to 45")


def spread_spawns(obj_text, spacing=7.0, cap=OPEN_SPAWNS_MAX, keep=()):
    """[(x, y, z, heading)] zombie spawns over a level's open ground from its collision (game-space OBJ): a grid of
    points `spacing` m apart, each kept where the collision under it is walkable (slope under ~32 degrees) and nothing
    stands more than 2.5 m over that floor (no roof, no upper floor: not inside a building); then `cap` of them picked
    as far apart as can be (the points in `keep` first). 2026-12-24, the user: random zombie spawns throughout the map,
    "no spawns inside of closed off buildings just yet"."""
    import numpy as np
    vs, tris = [], []
    for line in obj_text.splitlines():
        if line.startswith("v "):
            p = line.split()
            vs.append((float(p[1]), float(p[2]), float(p[3])))
        elif line.startswith("f "):
            ids = [int(t.split("/")[0]) for t in line.split()[1:]]
            ids = [i - 1 if i > 0 else len(vs) + i for i in ids]
            for k in range(1, len(ids) - 1):
                tris.append((ids[0], ids[k], ids[k + 1]))
    if not tris:
        return []
    V = np.asarray(vs, np.float64)
    T = np.asarray(tris, np.int64)
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    n = np.cross(B - A, C - A)
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-9
    A, B, C, n, ln = A[ok], B[ok], C[ok], n[ok], ln[ok]
    ny = np.abs(n[:, 1]) / ln
    lo = np.minimum(np.minimum(A, B), C)
    hi = np.maximum(np.maximum(A, B), C)
    x0, z0 = lo[:, 0].min(), lo[:, 2].min()
    x1, z1 = hi[:, 0].max(), hi[:, 2].max()
    bin_ = spacing
    nx, nz = int((x1 - x0) / bin_) + 1, int((z1 - z0) / bin_) + 1
    if nx * nz > 400000:
        return []
    cells = {}
    bx0 = ((lo[:, 0] - x0) / bin_).astype(int); bx1 = ((hi[:, 0] - x0) / bin_).astype(int)
    bz0 = ((lo[:, 2] - z0) / bin_).astype(int); bz1 = ((hi[:, 2] - z0) / bin_).astype(int)
    for i in range(len(A)):
        if (bx1[i] - bx0[i] + 1) * (bz1[i] - bz0[i] + 1) > 400:
            continue                                            # (a huge sky / skirt triangle)
        for gx in range(bx0[i], bx1[i] + 1):
            for gz in range(bz0[i], bz1[i] + 1):
                cells.setdefault((gx, gz), []).append(i)
    cand = []
    for (gx, gz), ids in cells.items():
        px, pz = x0 + (gx + 0.5) * bin_, z0 + (gz + 0.5) * bin_
        hits = []
        for i in ids:
            a, b, c = A[i], B[i], C[i]
            d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(d) < 1e-12:
                continue
            w0 = ((b[2] - c[2]) * (px - c[0]) + (c[0] - b[0]) * (pz - c[2])) / d
            w1 = ((c[2] - a[2]) * (px - c[0]) + (a[0] - c[0]) * (pz - c[2])) / d
            w2 = 1 - w0 - w1
            if w0 < 0 or w1 < 0 or w2 < 0:
                continue
            hits.append((w0 * a[1] + w1 * b[1] + w2 * c[1], ny[i]))
        floor = [h for h in hits if h[1] > 0.85]
        if not floor:
            continue
        base = min(h[0] for h in floor)
        if any(h[0] > base + 2.5 for h in hits):
            continue                                            # something over it: inside, or under a roof
        top = max(h[0] for h in hits if h[0] <= base + 2.5)
        cand.append((gx, gz, px, top + 0.05, pz))
    if not cand:
        return []
    # only ground a player can walk to: from the points in `keep` (the map's spawns) across neighbours no wall stands
    # between (a steep triangle crossing the line 1 m up) and no more than 1.5 m apart in height -- the far ground past
    # the map's fences and cliffs left out
    steep = {}
    for key, ids in cells.items():
        st_ids = [i for i in ids if ny[i] < 0.5]
        if st_ids:
            steep[key] = st_ids

    def blocked(p, q, keys):
        o = np.array([p[0], p[1] + 1.0, p[2]])
        dvec = np.array([q[0], q[1] + 1.0, q[2]]) - o
        for key in keys:
            for i in steep.get(key, ()):
                e1, e2 = B[i] - A[i], C[i] - A[i]
                h = np.cross(dvec, e2)
                a = e1.dot(h)
                if abs(a) < 1e-9:
                    continue
                f = 1.0 / a
                sv = o - A[i]
                u = f * sv.dot(h)
                if u < 0 or u > 1:
                    continue
                qv = np.cross(sv, e1)
                v = f * dvec.dot(qv)
                if v < 0 or u + v > 1:
                    continue
                t = f * e2.dot(qv)
                if 0 <= t <= 1:
                    return True
        return False
    at = {(c[0], c[1]): c[2:] for c in cand}
    seeds = set()
    for k in keep or []:
        best = min(at, key=lambda g: (at[g][0] - k[0]) ** 2 + (at[g][2] - k[2]) ** 2)
        if (at[best][0] - k[0]) ** 2 + (at[best][2] - k[2]) ** 2 < (spacing * 1.5) ** 2:
            seeds.add(best)
    if seeds:
        seen, todo = set(seeds), list(seeds)
        while todo:
            g = todo.pop()
            p = at[g]
            for dg in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                h = (g[0] + dg[0], g[1] + dg[1])
                if h in seen or h not in at:
                    continue
                q = at[h]
                if abs(p[1] - q[1]) > 1.5 or blocked(p, q, (g, h)):
                    continue
                seen.add(h)
                todo.append(h)
        cand = [c for c in cand if (c[0], c[1]) in seen]
    # (two cells in from the walkable ground's outer edge: the map's rim -- hills, the tracks' far ends -- left out;
    # the Mansion map's first spread put zombies on its fan of hills, 2026-12-24)
    have = {(c[0], c[1]) for c in cand}
    for _ in range(2):
        edge = {g for g in have if any((g[0] + a, g[1] + b) not in have for a in (-1, 0, 1) for b in (-1, 0, 1))}
        if len(have) - len(edge) < 8:
            break
        have -= edge
    cand = [tuple(c[2:]) for c in cand if (c[0], c[1]) in have]
    keep = ()   # (they were the seeds: the spawns picked are all new ones)
    picked = []
    pool = list(cand)
    if not picked:
        cx = sum(q[0] for q in pool) / len(pool); cz = sum(q[2] for q in pool) / len(pool)
        picked.append(min(pool, key=lambda q: (q[0] - cx) ** 2 + (q[2] - cz) ** 2))
    P = np.asarray(pool)
    dmin = np.full(len(P), np.inf)
    for q in picked:
        dmin = np.minimum(dmin, (P[:, 0] - q[0]) ** 2 + (P[:, 2] - q[2]) ** 2)
    out = [q for q in picked if q not in keep]
    while len(out) + len(keep) < cap and np.isfinite(dmin).any() and dmin.max() > (spacing * 0.9) ** 2:
        j = int(dmin.argmax())
        q = tuple(P[j])
        out.append(q)
        dmin = np.minimum(dmin, (P[:, 0] - q[0]) ** 2 + (P[:, 2] - q[2]) ** 2)
        dmin[j] = -1
    return [(round(float(q[0]), 3), round(float(q[1]), 3), round(float(q[2]), 3), 0.0) for q in out]


def post_zm_spread_spawns(handler, s, body):
    """Zombie spawns spread over a map's open ground (its zombie_maps entry's open_spawns)."""
    from . import api, collcreate as CC
    from .studio import _coll_store
    mp = str(body.get("map") or "").lower()
    if not re.fullmatch(r"[a-z0-9_]{1,12}", mp):
        return api.ok(ok=False, error_text="no map")
    arc = "LVLS_M2/%s2.DAT" % mp.upper()
    store, why = _coll_store(s, arc)
    if store is None:
        return api.ok(ok=False, error_text=str(why))
    text, _st = CC.export_obj(store, name=mp, space="game")
    seeds, _mid = map_points(_reader(s), mp)
    cap = max(4, min(OPEN_SPAWNS_MAX, int(body.get("cap") or 64)))
    spacing = max(3.0, min(30.0, float(body.get("spacing") or 6.0)))
    pts = spread_spawns(text, spacing, cap, keep=seeds)
    if not pts:
        return api.ok(ok=False, error_text="no open ground found in the map's collision")
    de = _de(s)
    path = os.path.join(de.home, ZOMBIE_MAPS_FILE)
    zm = zombie_maps(de)
    zm.setdefault(mp, {})["open_spawns"] = [list(q) for q in pts]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(zm, f, indent=1)
    os.replace(tmp, path)
    return api.ok(ok=True, count=len(pts), points=[list(q) for q in pts])


def _main_floor(pts, height=2.5):
    """The spawn points of the map's main floor: the 2.5 m of height with the most of them (the lowest such). Roofs and
    rocks left out: the gun AIs jump down from those, a zombie or the shopkeeper stays up there for good (2026-12-19)."""
    best = []
    for low in sorted(q[1] for q in pts):
        here = [q for q in pts if low <= q[1] <= low + height]
        if len(here) > len(best):
            best = here
    return best


def _with_groups(aisp, groups):
    """An .aisp text with these {group: [points]} put in (any of the name already there replaced)."""
    for g in groups:
        aisp = re.sub(r"\n\s*%s\s*\{[^}]*\}\s*" % re.escape(g), "\n", aisp)
    add = "".join("\t%s\r\n\t{\r\n%s\t}\r\n" % (g, "".join("\t\tWorld\t%.6f\t%.6f\t%.6f \t%.6f \r\n" % p for p in pts))
                  for g, pts in groups.items())
    cut = aisp.rstrip().rfind("}")
    return aisp[:cut] + add + aisp[cut:]


def _shop_csv(mode):
    rows = ["ItemName,Shop Movie Name (2nd row only),Bundle Size,Bundles On Hand"]
    for k, it in enumerate(mode["survival"]["shop"]):
        rows.append("%s,%s,%s,%s" % (it["item"], "shop_gun" if k == 0 else "", int(it.get("ammo") or 0) or "",
                                     max(1, int(it.get("stock") or 1))))
    return ("\r\n".join(rows) + "\r\n").encode("latin-1")


def mpmode_swui(d, stock):
    """The options page (the game's own mpmode.swui) with every mode in Game Modes, the rows' values, and the Keep
    Inventory row."""
    src = stock.decode("latin-1")
    nl = "\r\n"
    combo = re.search(r"(<COMBO:[^>]*:Game Modes:[^>]*>\s*)((?:<COMBODATA:[^>]*>\s*)+)", src)
    if not combo:
        raise ModeError("mpmode.swui has no Game Modes list")
    rows = "".join("<COMBODATA:%s:%d>%s" % (m["name"], i, nl) for i, m in enumerate(d["modes"]))
    src = src[:combo.start(2)] + rows + src[combo.end(2):]
    for _base, rowset in (d.get("options") or {}).items():
        for label, values in rowset.items():
            m = re.search(r"(<COMBO:[^>]*:%s:[^>]*>\s*)((?:<COMBODATA:[^>]*>\s*)+)" % re.escape(label), src)
            if m and values:
                src = src[:m.start(2)] + "".join("<COMBODATA:%s:%s>%s" % (a, b, nl) for a, b in values) + src[m.end(2):]
    pu = d.get("power_ups")
    m = re.search(r"(<COMBO:[^>]*:Power ups:[^>]*>\s*)((?:<COMBODATA:[^>]*>\s*)+)", src)
    if m and pu:
        src = src[:m.start(2)] + "".join("<COMBODATA:%s:%s>%s" % (a, b, nl) for a, b in pu) + src[m.end(2):]
    if "Keep Inventory" not in src:
        at = src.find("; duel rules")
        if at < 0:
            at = src.find("<COMBO:")
        keep = ("; Survival: Keep Inventory (the recomp shows it for a Survival-based mode only)" + nl
                + "<COMBO:85,113,0:Keep Inventory:346,114:150,15:8>" + nl + "<COMBODATA:On:1>" + nl
                + "<COMBODATA:Off:0>" + nl + nl)
        src = src[:at] + keep + src[at:]
    m = re.search(r"(<COMBO:[^>]*:Lives:[^>]*>\s*)((?:<COMBODATA:[^>]*>\s*)+)", src)
    if m:   # (an older Lives list -- 100 rows crashed the page, 2026-12-24: the choices put right)
        src = src[:m.start(2)] + "<COMBODATA:Unlimited:0>" + nl + "".join("<COMBODATA:%d:%d>%s" % (i, i, nl) for i in LIVES_CHOICES[1:]) \
            + nl + src[m.end(2):]
    if ":Lives:" not in src:
        # Lives (2026-12-24, the user: lives "strictly in the in game settings", 1-99 or unlimited): the row's index is
        # the number (game/survival.cpp LivesRow), where Power ups sits (hidden in a Survival mode)
        # after Keep Inventory in the file (the page steps through its rows in file order: before it, Down went to
        # Lives below and then back up to Keep Inventory -- 2026-12-25, the user: "Showdown options controls are
        # inverted, up is down")
        at = src.find("; duel rules")
        if at < 0:
            at = src.find("<COMBO:")
        lives = ("; Survival: Lives" + nl + "<COMBO:105,132,0:Lives:346,133:150,15:8>" + nl + "<COMBODATA:Unlimited:0>" + nl
                 + "".join("<COMBODATA:%d:%d>%s" % (i, i, nl) for i in LIVES_CHOICES[1:]) + nl)
        src = src[:at] + lives + src[at:]
    return src.encode("latin-1")


def map_points(read, mp):
    """(spawn points, the shopkeeper's spot) of a map's 2-player level, or ([], None)."""
    arc, lvl = "LVLS_M2/%s2.DAT" % mp.upper(), "lvl_%s2" % mp
    try:            # a map the game being read has not (a new level of the mod's, on the stock disc): no points
        spwn = read(arc, lvl + ".spwn") if read else None
    except Exception:                                           # noqa: BLE001
        spwn = None
    pts = _spwn_points(spwn.decode("latin-1")) if spwn else []
    if not pts:
        return [], None
    cx = sum(q[0] for q in pts) / len(pts); cz = sum(q[2] for q in pts) / len(pts)
    return pts, min(pts, key=lambda q: (q[0] - cx) ** 2 + (q[2] - cz) ** 2)


# what a perk does, how strongly (its machine's settings, 2026-12-21, the user: "a settings button for each perk to edit
# the effects"): Double Tap's damage, Juggernog's health, Quick Revive's health back (as fast, and as much sooner),
# Stamina Up's run speed -- times this
PERK_MULT = {"doubletap": 2.0, "juggernog": 2.0, "quickrevive": 2.0, "staminup": 1.35, "speedcola": 2.0, "phdflopper": 1.0,
             "deadshot": 1.0, "mulekick": 1.0, "widowswine": 1.0, "phdslider": 1.0}
# (Stamina Up 1.5 until 2026-12-29, the user: "Yes, lower it 10%")
STAMIN_WAS = 1.5
PERK_EFFECT = {"doubletap": "damage", "juggernog": "health", "quickrevive": "health back (as fast, and as much sooner)",
               "staminup": "run speed", "speedcola": "reload speed",
               "deadshot": "Dead Eye refill (its own two settings)"}


# ---- Pack-a-Punch: the weapon a player holds there swapped for its upgraded one (the game's own <name>_u), made
# stronger in each of the mode's maps' own copy of swat.guns (every map archive has one) -- only the weapons that have
# an upgraded one can be Pack-a-Punched (their store "upgrades" on those maps are the Pack-a-Punched ones too)
PAP_DEFAULT = dict(damage=2.0, clip=2.0, auto=False, rate=1.5, special="", melee="", name="", perm=False, constant="",
                   dismember=False, pierce=False, dismember_pct=-1, dismember_arm=-1, dismember_leg=-1,
                   dismember_head=-1, speed=1.0, hud_icon="", stun=None, max_ammo=0, endless=False, kind="", model="", bullets=0)
# bullets (2026-12-28, the user: "Add bullets per shot option for PAP weapons"): how many one shot sends (swat.guns BulletsPerShot,
# each with the full damage, one cartridge for all), 0: as many as the weapon itself. Guns only: the game's loop is theirs
# kind / model (2026-12-28, the user: "I just meant to make it able to turn a single pistol to dual wield or into a rifle. It's
# 'Look like' should just be an option to upload a model or use existing models"): how it is held (swat.guns WeaponType "0" single
# pistol, "1" dual wield, "2" sawn-off, "3" rifle; "": as it is), the weapon whose model it has ("": its own; "own": the uploaded
# one, gun_models) -- each weapon's own settings only, the Xbox only
# (2026-12-23, the user: "two deadeye options. One that is a constant, and one that would override what the player has.
# That way we can do things like explosive rounds with lockblast"): special = the Dead Eye button's move while it is in
# hand (the override), constant = a timed upgrade always on with it in hand (no meter). dismember / pierce: what its
# shots gain with the upgrade (the Weapons tab has them per weapon)
# special moves a Pack-a-Punched weapon can give (2026-12-22, the user: "award weapons different spmoves"): while it is in
# hand the player's own special (the type's NormalSpecialMove, +0x2B4) / melee special (MeleeSpecialMove, +0x274) is
# this one -- the game looks it up by that name each time (Xbox 0x139780 -> 0x58FA0)
PAP_SPECIALS = ("spmove_deadeye", "spmove_lockblast", "spmove_ricochet", "spmove_countershoot", "spmove_explosiveround",
                "spmove_crazyshoot", "spmove_gunsmoke", "spmove_crouchshoot", "spmove_rollshoot", "spmove_firearrow",
                "spmove_poisonarrow", "spmove_flarerifle", "spmove_8knives", "spmove_ghosteffect", "spmove_armor",
                "spmove_tackle", "spmove_grab", "spmove_whip", "spmove_lasso", "spmove_firebreath", "spmove_poisonbreath",
                "spmove_rocktoss", "spmove_cannon", "spmove_dynamitebarrier", "spmove_firebarrier", "spmove_ringoffire",
                "spmove_timeupgrade_cr_shotgun_ignite", "spmove_timeupgrade_cr_shotgun_explode",
                "spmove_timeupgrade_cr_pistol_poison", "spmove_timeupgrade_cr_pistol_ignite",
                "spmove_timeupgrade_cr_rifle_piercing", "spmove_timeupgrade_cr_fastbullet",
                "spmove_timeupgrade_cr_arrow_poison", "spmove_timeupgrade_cr_arrow_explode",
                "spmove_timeupgrade_cr_dynamite_explode", "spmove_timeupgrade_cr_molotov_explode",
                "spmove_timeupgrade_cr_molotov_ice", "spmove_timeupgrade_cr_stickybomb", "spmove_timeupgrade_cr_burningrage",
                "spmove_timeupgrade_cr_ghost", "spmove_timeupgrade_cr_regen_health",
                # every other timed upgrade the game has (its cr_<name>.arfx; 2026-12-23) -- the PS2 table takes the
                # first 47 names
                "spmove_timeupgrade_cr_pistol_knockdown", "spmove_timeupgrade_cr_dblgun_ignite",
                "spmove_timeupgrade_cr_dblgun_poison", "spmove_timeupgrade_cr_dblgun_knockdown",
                "spmove_timeupgrade_cr_rifle_ice", "spmove_timeupgrade_cr_arrow_ignite",
                "spmove_timeupgrade_cr_arrow_piercing", "spmove_timeupgrade_cr_fast_reload",
                "spmove_timeupgrade_cr_speed_up", "spmove_timeupgrade_cr_invulnerable",
                "spmove_timeupgrade_cr_dblgun_cannon_call", "spmove_timeupgrade_cr_knife_boomerang",
                "spmove_timeupgrade_cr_knife_vampire", "spmove_timeupgrade_cr_knife_southpaw",
                "spmove_timeupgrade_cr_molotov_hotcoffee", "spmove_timeupgrade_cr_retrib",
                "spmove_timeupgrade_cr_backfire", "spmove_timeupgrade_cr_triplecash")


# an ability that takes out a weapon of its own (Fire Arrow draws the bow) as the timed upgrade doing the same on the
# Pack-a-Punched weapon's own kind (2026-12-23, the user: "is there a way to just apply the effect on the weapon
# instead ... My current Widowmaker just auto switches to the bow"): by its swat.guns WeaponType -- 0 pistol, 1 twin
# guns, 2 / 3 shotgun or rifle, 4 bow
ON_WEAPON = {
    "spmove_firearrow": {0: "cr_pistol_ignite", 1: "cr_dblgun_ignite", 2: "cr_shotgun_ignite", 3: "cr_shotgun_ignite",
                         4: "cr_arrow_ignite"},
    "spmove_poisonarrow": {0: "cr_pistol_poison", 1: "cr_dblgun_poison", 2: "cr_pistol_poison", 3: "cr_pistol_poison",
                           4: "cr_arrow_poison"},
    "spmove_flarerifle": {0: "cr_pistol_ignite", 1: "cr_dblgun_ignite", 2: "cr_shotgun_explode", 3: "cr_shotgun_explode",
                          4: "cr_arrow_explode"},
}


def on_weapon(o, wtype):
    """The PaP options with a weapon-drawing ability (Fire Arrow ...) as its timed upgrade on this weapon's kind: the
    always-on one (no Dead Eye meter), the button left as the character's own."""
    o = dict(o)
    for key in ("constant", "special"):
        mv = o.get(key) or ""
        if mv in ON_WEAPON and wtype in ON_WEAPON[mv]:
            o["constant"] = "spmove_timeupgrade_" + ON_WEAPON[mv][wtype]
            if key == "special":
                o["special"] = ""
            break
    return o


# abilities whose move takes out a weapon of its own kind, in the game's code (2026-12-23: Fire Arrow / Poison Arrow
# draw the bow -- the Widowmaker "auto switches to the bow"; checked: no weapon name in the code, it goes by the kind):
# they cannot act on another gun -- the timed upgrades (Pistol Ignite, Shotgun Explode, Rifle Piercing ...) do
OWN_WEAPON_SPECIALS = {"spmove_firearrow", "spmove_poisonarrow", "spmove_flarerifle", "spmove_8knives",
                       "spmove_rocktoss", "spmove_cannon", "spmove_dynamitebarrier", "spmove_firebarrier",
                       "spmove_lasso", "spmove_whip"}


# rounds of any weapon (2026-12-24, the user: "Timed deadeye abilities seem to only want to apply to certain weapons,
# make ones that can be applied to any weapon type. Like how I have Explosive shotgun on Old Pistol, it should just be
# Explosive rounds"): "round:<kind>" in place of the game's timed upgrade of one weapon class (cr_pistol_ignite,
# cr_shotgun_explode ...) -- the Xbox game code picks the one of the weapon's own class; the PS2 table gets it from
# round_upgrade (below)
PAP_ROUNDS = (("explode", "Explosive rounds"), ("ignite", "Fire rounds"), ("poison", "Poison rounds"),
              ("knockdown", "Knockdown rounds"), ("ice", "Ice rounds"), ("piercing", "Piercing rounds"))
ROUND_TOKENS = tuple("round:" + k for k, _l in PAP_ROUNDS)
_ROUND_CLASSES = ("pistol", "shotgun", "dblgun", "rifle", "arrow", "molotov", "dynamite")
_ROUND_RE = re.compile(r"^spmove_timeupgrade_cr_(%s)_(%s)$" % ("|".join(_ROUND_CLASSES), "|".join(k for k, _l in PAP_ROUNDS)))
# the classes tried for a weapon kind (swat.guns WeaponType: 0 pistol, 1 twin guns, 2 / 3 shotgun or rifle, 4 bow,
# 5 knife, 6 dynamite, 7 molotov), its own first
_ROUND_ORDER = {0: ("pistol", "dblgun"), 1: ("dblgun", "pistol"), 2: ("shotgun", "rifle"), 3: ("shotgun", "rifle"),
                4: ("arrow",), 6: ("dynamite", "molotov"), 7: ("molotov", "dynamite")}


def round_kind(name):
    """'explode' for round:explode and for a weapon class's own timed upgrade of it (cr_shotgun_explode), else None."""
    n = str(name or "")
    if n in ROUND_TOKENS:
        return n[6:]
    m = _ROUND_RE.match(n)
    return m.group(2) if m else None


def round_upgrade(token, wtype):
    """round:<kind> as the game's timed upgrade for a weapon of this WeaponType (its own class's, else the nearest
    one the game has); any other name as it is."""
    kind = round_kind(token) if str(token or "").startswith("round:") else None
    if not kind:
        return token
    order = _ROUND_ORDER.get(wtype, ()) + _ROUND_CLASSES
    for c in order:
        nm = "spmove_timeupgrade_cr_%s_%s" % (c, kind)
        if nm in PAP_SPECIALS:
            return nm
    return ""


def special_label(name):
    if str(name) in ROUND_TOKENS:
        return dict(PAP_ROUNDS)[str(name)[6:]]
    n = str(name).replace("spmove_timeupgrade_cr_", "").replace("spmove_", "").replace("_", " ")
    return (("timed: " if "timeupgrade" in str(name) else "") + n
            + (" (on the gun itself: its kind's timed effect)" if str(name) in ON_WEAPON else
               " (switches to its own weapon)" if str(name) in OWN_WEAPON_SPECIALS else ""))
PAP_PRICE = 5000

# timed upgrades that cannot be "always on" (2026-12-29, the user's High Calibre: with Backfire always on the player could not change
# weapons): the game keeps a timed upgrade running only when it is in its own list (the Xbox's 0x6774F8..0x677748, 38 of them);
# Backfire is a one-shot move that is not, so it was begun again twice a second and put its gun back in the hand each time
NOT_ALWAYS = {"spmove_timeupgrade_cr_backfire": "a one-shot move, the game can't keep it running"}


def pap_pairs(read):
    """[(base, upgraded, base index, upgraded index)] every weapon with an upgraded one, in swat.guns' order."""
    idx = gun_index(read)
    return [(n, n + "_u", i, idx[n + "_u"]) for n, i in idx.items() if not n.endswith("_u") and n + "_u" in idx]


# weapons with no upgraded twin added to Pack-a-Punch (2026-12-24, the user: "In pack a punch settings there's no button
# to add a new weapon"): sv.pap.extra = [swat.guns names] -- upgraded "in place" (its zpap line's upgraded weapon is its
# own: the game makes that player's copy the upgraded one; its clip and name stay the game's)
# (2026-12-28, the user: "I still don't have the option to add any weapon to the PAP settings": knives, dynamite, bottles and the
# story's own guns too -- all but the gatling guns on their mounts, which nobody can carry)
PAP_EXTRA_SKIP = ("gatlinggun",)


def pap_extra(sv, read):
    """[(name, name, index, index)] the mode's added weapons (no upgraded twin), in the order added."""
    idx = gun_index(read)
    pap = sv.get("pap") if isinstance(sv.get("pap"), dict) else {}
    out, seen = [], set()
    for n in pap.get("extra") or []:
        n = str(n or "").lower()
        if n in idx and n not in seen and not n.endswith("_u") and n + "_u" not in idx and not n.startswith(PAP_EXTRA_SKIP):
            seen.add(n)
            out.append((n, n, idx[n], idx[n]))
    return out


def pap_rows(sv, read):
    """Every weapon the mode's Pack-a-Punch upgrades: those with an upgraded twin, then the ones added (in place)."""
    return pap_pairs(read) + pap_extra(sv, read)


def _pap_move(v):
    """A Pack-a-Punch ability as written: round:<kind> for any weapon's rounds (a weapon class's own timed upgrade of
    one -- Shotgun Explode, Pistol Poison ... saved before 2026-12-24 -- as that kind's), a name of PAP_SPECIALS, else ""."""
    v = str(v or "")
    kind = round_kind(v)
    if kind:
        return "round:" + kind
    return v if v in PAP_SPECIALS else ""


def pap_options(sv, base):
    """A weapon's Pack-a-Punch: the mode's all-weapons settings with its own on top."""
    pap = sv.get("pap") or {}
    o = dict(PAP_DEFAULT)
    for src in (pap.get("all") or {}, (pap.get("weapons") or {}).get(base) or {}):
        for k in PAP_DEFAULT:
            if k in src and src[k] is not None:
                if k in ("auto", "perm", "dismember", "pierce", "endless"):
                    o[k] = bool(src[k])
                elif k == "melee":
                    o[k] = str(src[k]) if str(src[k]) in PAP_SPECIALS else ""
                elif k == "special":   # (a weapon class's timed upgrade of a round kind: that kind's round:<kind>)
                    o[k] = _pap_move(src[k])
                elif k.startswith("dismember_"):   # its limb-off chance, each limb's (-1: the weapon's / the mode's)
                    try:
                        o[k] = -1 if src[k] in ("", None) or int(float(src[k])) < 0 else min(100, int(float(src[k])))
                    except (TypeError, ValueError):
                        o[k] = -1
                elif k == "constant":   # (a timed upgrade runs all the time; any other: the button's, its meter kept full)
                    o[k] = _pap_move(src[k])
                elif k == "hud_icon":   # (2026-12-23: its own HUD picture -- invmasterlist's Hud Icon, the map's copy)
                    o[k] = str(src[k]) if re.match(r"^hud_w_\w{1,40}$", str(src[k] or "")) else ""
                elif k == "stun":   # (its stun % by body part, 2026-12-24: [head, body, arms, legs], -1 not set)
                    o[k] = [x if isinstance(x, (int, float)) else -1 for x in (list(src[k]) + [-1] * 4)[:4]] \
                        if isinstance(src[k], (list, tuple)) else None
                elif k == "max_ammo":   # (2026-12-24: the most cartridges in all, 0 no limit)
                    try:
                        o[k] = max(0, min(9999, int(float(src[k] or 0))))
                    except (TypeError, ValueError):
                        o[k] = 0
                elif k == "bullets":
                    try:
                        o[k] = max(0, min(PAP_BULLETS_MAX, int(round(float(src[k] or 0)))))
                    except (TypeError, ValueError):
                        o[k] = 0
                elif k == "speed":
                    try:
                        o[k] = max(0.5, min(3.0, float(src[k])))
                    except (TypeError, ValueError):
                        o[k] = 1.0
                elif k == "kind":
                    o[k] = str(src[k]) if src is not pap.get("all") and str(src[k]) in ("0", "1", "2", "3") else ""
                elif k == "model":
                    v = str(src[k] or "").strip().lower()
                    o[k] = v if src is not pap.get("all") and re.match(r"^\w{1,40}$", v) and not v.startswith("gatlinggun") else ""
                elif k == "name":   # the Pack-a-Punched one's own name (its weapon's only, not "all weapons")
                    o[k] = str(src[k]).strip()[:30] if src is not pap.get("all") else ""
                else:
                    o[k] = max(1.0, min(10.0, float(src[k])))
    # the older "Permanent deadeye" (its special itself always on, the button the character's own): its always-on one
    if o.get("perm") and not o.get("constant") and str(o.get("special")).startswith("spmove_timeupgrade_"):
        o["constant"], o["special"] = o["special"], ""
    if o.get("constant") in NOT_ALWAYS:
        o["constant"] = ""
    o["perm"] = bool(o.get("constant"))
    # (BOZ Weapon Balancing leaves these alone: 2026-12-29, the user: "Make sure it only affects the base weapon stats")
    return o


def _pap_cartridges(read, up, o):
    """What a Pack-a-Punched weapon is given with: its StartTotalCartridges (made bigger), else 60."""
    from . import guns
    try:
        w = next(x for x in guns.parse(read("SWAT.DAT", "swat.guns")) if x.name.lower() == up)
        v = w.fields.get("StartTotalCartridges", {}).get("value")
        return max(1, int(round(float(v) * o["clip"]))) if isinstance(v, (int, float)) else 60
    except Exception:                                           # noqa: BLE001
        return 60


def reload_times(read):
    """[ReloadTime] every weapon of swat.guns, in its order (0 where it has none)."""
    from . import guns
    try:
        raw = read("SWAT.DAT", "swat.guns")
    except Exception:                                           # noqa: BLE001
        raw = None
    if not raw:
        return []
    out = []
    for w in guns.parse(raw):
        f = w.fields.get("ReloadTime") or {}
        out.append(float(f["value"]) if f.get("numeric") else 0.0)
    return out


def _boz_lines(sv, read, index):
    """The "bozgun" lines (boz_guns): what a bullet of each plain gun takes off a zombie. (The upgraded ones keep the user's own
    Pack-a-Punch numbers: 2026-12-29.)"""
    from . import boz_guns, guns
    if not boz_guns.on(sv):
        return []
    f = {w.name.lower(): w.fields for w in guns.parse(read("SWAT.DAT", "swat.guns"))}
    own = {k.lower(): v for k, v in weapon_stats(sv).items()}

    def damage(n, of=None):
        g = f.get(n) or {}
        v = [float(g[k]["value"]) for k in ("Damage", "MinDamage") if (g.get(k) or {}).get("numeric")]
        for k in ("Damage", "MinDamage"):
            if k in own.get(of or n, {}):
                v.append(float(own[of or n][k]))
        return max(v or [0.0])
    L = []
    for n in boz_guns.LIKE:
        if n in index:
            L.append(boz_guns.line(sv, n, index[n], False, damage(n)))
    return [x for x in L if x]


def has_pap(sv):
    return any(k.get("kind") == "packapunch" for k in sv.get("perks") or [])


PAP_CLIP_MAX = 60   # the most rounds a Pack-a-Punched clip holds: the ammo display draws a round each -- it ran across the
                    # screen past 12 (2026-12-22, the cap was 8); since 2026-12-23 the game code stacks them in rows of 12


# a mode's weapons' own base stats (2026-12-22, the user: "a weapon settings option to edit the weapons base stats,
# including the maxium amount of ammo, damage, ect."): swat.guns fields, written in the mode's maps' own list
# (ReloadTime is left out: Speed Cola finds that field by the game's own value)
WEAPON_STATS = [("Damage", "Damage", 0.1), ("MinDamage", "Least damage (far off)", 0.01), ("FullLoad", "Clip", 1),
                ("StartTotalCartridges", "Ammo (cartridges)", 10), ("CyclicRate", "Shots a second", 0.5),
                ("BulletsPerShot", "Bullets a shot", 1), ("Range", "Range (m)", 1), ("Spread", "Spread", 0.01),
                ("MaxAccuracy", "Best accuracy", 0.05), ("MinAccuracy", "Worst accuracy", 0.05),
                ("BlastRadius", "Blast radius (m)", 0.5)]
_WEAPON_STAT_KEYS = {k for k, _l, _s in WEAPON_STATS}


def weapon_stats(sv, boz=True):
    """{weapon name: {field: value}} the mode's own (only known fields, numbers). boz: BOZ Weapon Balancing's over them."""
    out = {}
    for name, f in (sv.get("weapon_stats") or {}).items():
        ch = {}
        for k, v in (f or {}).items():
            if k in _WEAPON_STAT_KEYS:
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    continue
                ch[k] = max(1, int(round(v))) if k in ("FullLoad", "StartTotalCartridges", "BulletsPerShot") else max(0.0, v)
        if ch:
            out[name] = ch
    from . import boz_guns                                      # (BOZ Weapon Balancing's clip, ammo and pellets over them)
    if boz and boz_guns.on(sv):
        low = {n.lower(): n for n in out}
        for name, ch in boz_guns.stats(sv, boz_guns.LIKE).items():
            out[low.get(name, name)] = dict(out.get(low.get(name, name), {}), **ch)
    return out


def mode_weapon_extras(sv):
    """{weapon name: {max_ammo?, rate?, stun?}} a mode's own (its "Zombie base weapon settings", 2026-12-25, the user: "a
    Zombie's Weapons option that's separate from the regular weapon settings for regular modes"), over the Weapons tab's."""
    out = {}
    for name, f in (sv.get("weapon_extras") or {}).items():
        e = {}
        try:
            if f.get("max_ammo") not in (None, ""):
                e["max_ammo"] = max(1, min(99999, int(float(f["max_ammo"]))))
            if f.get("rate") not in (None, ""):
                e["rate"] = max(0.1, min(20.0, float(f["rate"])))
            if f.get("stun") not in (None, ""):
                e["stun"] = max(0, min(100, int(float(f["stun"]))))
            like = str(f.get("model") or "").strip().lower()    # (it looks like that weapon -- 2026-12-28)
            if re.match(r"^\w{1,40}$", like) and not like.startswith("gatlinggun") and like != str(name).lower():
                e["model"] = like
        except (TypeError, ValueError, AttributeError):
            continue
        if e:
            out[name] = e
    from . import boz_guns                                      # (BOZ Weapon Balancing: the most it holds is Black Ops')
    if boz_guns.on(sv):
        low = {n.lower(): n for n in out}
        for name, ch in boz_guns.stats(sv, boz_guns.LIKE).items():
            out[low.get(name, name)] = dict(out.get(low.get(name, name), {}), max_ammo=ch["StartTotalCartridges"])
    return out


def _stat_guns(raw, sv, own=None, boz=True):
    """swat.guns with the mode's own base stats in it (boz: BOZ Weapon Balancing's too). own: gun_models.files' names of the uploaded models."""
    from . import guns
    names = {w.name.lower(): w.name for w in guns.parse(raw)}
    for name, ch in weapon_stats(sv, boz).items():
        if name.lower() in names:
            raw = guns.set_fields(raw, names[name.lower()], ch)
    looks = {w.name.lower(): w for w in guns.parse(raw)}
    for name, ex in mode_weapon_extras(sv).items():             # (another weapon's look -- 2026-12-28)
        ch = gun_look(looks, ex.get("model"), name, (own or {}).get("gun_" + name.lower())) if ex.get("model") else {}
        if ch:
            raw = guns.set_fields(raw, names[name.lower()], ch)
    return raw


PAP_BULLETS_MAX = 64      # (12 until 2026-12-29, the user: "I changed the sawed off to have 32 bullets per shot": cut to 12 without a word)
PAP_BULLET_SPREAD = 0.08  # a pistol's or rifle's Spread is 0: all its bullets would fly as one (the shotguns' 0.3 to 1.0)


def pap_bullets(f, o):
    """{field: value} for a gun's bullets a shot (`f`: its swat.guns fields, `o`: pap_options); {} for none asked, or no gun."""
    n = int(o.get("bullets") or 0)
    val = lambda k: (f.get(k) or {}).get("value") if (f.get(k) or {}).get("numeric") else None
    if n < 1 or val("BulletsPerShot") is None or val("WeaponType") not in (0, 1, 2, 3):
        return {}
    ch = {"BulletsPerShot": n}
    if n > 1 and (val("Spread") or 0) < PAP_BULLET_SPREAD and "Spread" in f:
        ch["Spread"] = PAP_BULLET_SPREAD
    return ch


def _pap_guns(raw, sv, pairs, base_raw=None):
    """swat.guns with each upgraded weapon made the Pack-a-Punched one: Damage / MinDamage times damage, FullLoad and
    StartTotalCartridges times clip, CyclicRate times rate (its FireDelay / PullDelay that much shorter)."""
    from . import guns
    # the values multiplied are the game's own (base_raw: SWAT.DAT's list, which Pack-a-Punch never writes): the
    # map's copy is the one written last time -- multiplied again at every build, the Old Pistol+ had a 10,368-round
    # clip, 13,078 damage and a fire rate of billions (2026-12-22)
    by = {w.name.lower(): w for w in guns.parse(base_raw or raw)}
    for base, up, _bi, _ui in pairs:
        w = by.get(up)
        if w is None:
            continue
        o = pap_options(sv, base)
        f = w.fields
        ch = {}
        for k in ("Damage", "MinDamage"):
            if k in f and f[k]["numeric"]:
                ch[k] = f[k]["value"] * o["damage"]
        for k in ("FullLoad", "StartTotalCartridges"):
            if k in f and f[k]["numeric"]:
                ch[k] = max(1, int(round(f[k]["value"] * o["clip"])))
        if "FullLoad" in ch:   # (the ammo display draws a round each: past 12 it slides right, 2026-12-22)
            ch["FullLoad"] = min(ch["FullLoad"], max(PAP_CLIP_MAX, int(f["FullLoad"]["value"])))
        if "CyclicRate" in f and f["CyclicRate"]["numeric"]:
            ch["CyclicRate"] = f["CyclicRate"]["value"] * o["rate"]
        for k in ("FireDelay", "PullDelay"):
            if k in f and f[k]["numeric"] and f[k]["value"] > 0:
                ch[k] = f[k]["value"] / o["rate"]
        ch.update(pap_bullets(f, o))
        raw = guns.set_fields(raw, w.name, ch)
    return raw


# ---- each Pack-a-Punched weapon a weapon of its own on the Xbox (2026-12-25, the user: "A pack a punch upgrade shouldn't
# be the same as the games default +Old Pistol+ type of upgrade. it should be it's own unique weapon"; "Newly added weapons
# to Pack a punch arent able to be renamed and can't change their HUD icons"): a copy of its upgraded twin (or of itself,
# one with none) added at the end of the mode's maps' swat.guns as <Name>_Z -- its own stats, name (swat.strtbl) and HUD
# picture (invmasterlist.csv) -- the game's own <name>_u left as it is. Proven on the recomp 2026-12-25: the weapon table
# and every player's owned list are as long as swat.guns' Num_GenericWeapon; the HUD looks a weapon up in SWAT.DAT's
# invmasterlist (a row with no weapon on another map does no harm). The PS2 keeps upgrading its _u (fixed tables there).
PAP_CLONE = "_Z"


def pap_clones(sv, read):
    """[(base, source, clone name, clone index)] the mode's Pack-a-Punched weapons, in pap_rows' order: the clone's
    number is past SWAT.DAT's list (the maps' own copies are made from it)."""
    from . import guns
    try:
        raw = read("SWAT.DAT", "swat.guns") if read is not None else None
    except Exception:                                           # noqa: BLE001
        raw = None
    if not raw:
        return []
    ws = [w for w in guns.parse(raw) if not w.name.endswith(PAP_CLONE)]
    names = {w.name.lower(): w.name for w in ws}
    out = []
    for base, up, _bi, _ui in pap_rows(sv, read):
        src = names.get(up) or names.get(base)
        if not src:
            continue
        out.append((base, src, names.get(base, base)[:31 - len(PAP_CLONE)] + PAP_CLONE, len(ws) + len(out)))
    return out


def pap_clones_in_map(sv, read):
    """pap_clones with each clone's number as the mode's first map's own swat.guns has it (the list the game reads there
    -- counted from SWAT.DAT, a weapon added to one side's list alone would have put them one off)."""
    from . import guns
    clones = pap_clones(sv, read)
    for mp in sv.get("maps") or []:
        try:
            raw = read("LVLS_M2/%s2.DAT" % str(mp).upper(), "swat.guns")
        except Exception:                                       # noqa: BLE001
            raw = None
        if not raw:
            continue
        at = {w.name: i for i, w in enumerate(guns.parse(raw))}
        if all(c in at for _b, _s, c, _i in clones):
            return [(b, src, c, at[c]) for b, src, c, _i in clones]
    return clones


def _pap_changes(w, o):
    """{field: value} a Pack-a-Punched weapon's stats from its source weapon `w` (guns.Weapon) and options `o`."""
    f = w.fields
    ch = {}
    for k in ("Damage", "MinDamage"):
        if k in f and f[k]["numeric"]:
            ch[k] = f[k]["value"] * o["damage"]
    for k in ("FullLoad", "StartTotalCartridges"):
        if k in f and f[k]["numeric"]:
            ch[k] = max(1, int(round(f[k]["value"] * o["clip"])))
    if "FullLoad" in ch:
        ch["FullLoad"] = min(ch["FullLoad"], max(PAP_CLIP_MAX, int(f["FullLoad"]["value"])))
    if "CyclicRate" in f and f["CyclicRate"]["numeric"]:
        ch["CyclicRate"] = f["CyclicRate"]["value"] * o["rate"]
    for k in ("FireDelay", "PullDelay"):
        if k in f and f[k]["numeric"] and f[k]["value"] > 0:
            ch[k] = f[k]["value"] / o["rate"]
    ch.update(pap_bullets(f, o))
    return ch


# what a weapon looks like in the hand, on the hip or the back (swat.guns): its models, its other texture, how it is held
LOOK_FIELDS = ("ModelName", "SecondaryModelName", "HolsterModelName", "HolsterBoneName", "AlternateTextureName", "SkelData",
               "MuzzleOffset", "GripOffset", "GripEulers")


def gun_look(ws, like, of, own=None):
    """{field: value} that make the weapon `of` look like `like` ({name in lower case: guns.Weapon} the game's own). like "own":
    the uploaded model `own` (none: as it is)."""
    if like == "own":
        from . import gun_models
        w = ws.get(str(of).lower())
        return gun_models.look_fields(ws, w, own) if own and w is not None else {}
    a, b = ws.get(str(like or "").lower()), ws.get(str(of).lower())
    if a is None or b is None:
        return {}
    return {k: str(a.fields[k]["value"]) for k in LOOK_FIELDS if k in a.fields and k in b.fields and not a.fields[k]["numeric"]}


def _pap_guns_own(raw, sv, clones, game_raw=None, own=None, plain=None):
    """swat.guns (the map's, made from SWAT.DAT's) with each Pack-a-Punched weapon added as its own copy, made stronger.
    game_raw: SWAT.DAT's list, the looks picked are its weapons'. own: gun_models.files' names of the uploaded models. plain: the
    list before BOZ Weapon Balancing (what the upgrades multiply), when that is on."""
    from . import guns, gun_models
    own = own or {}
    by = {w.name.lower(): w for w in guns.parse(plain or raw)}
    looks = {w.name.lower(): w for w in guns.parse(game_raw or raw)}
    worn = {k.lower(): v.get("model") for k, v in mode_weapon_extras(sv).items() if v.get("model")}
    for base, src, cname, _ci in clones:
        w = by.get(src.lower())
        if w is None:
            continue
        try:
            raw = guns.clone(raw, src, cname)
        except (ValueError, KeyError):
            continue
        o = pap_options(sv, base)
        ch = _pap_changes(w, o)
        if plain:   # (made from a weapon Black Ops' numbers are in: its own back first)
            ch = {**{k: w.fields[k]["value"] for k in ("BulletsPerShot", "FullLoad", "StartTotalCartridges")
                     if (w.fields.get(k) or {}).get("numeric")}, **ch}
        # (no look of its own picked: the plain weapon's, where the mode's weapon settings gave that one another's)
        ch.update(gun_look(looks, o["model"], src, own.get("pgun_" + base)) if o.get("model")
                  else gun_look(looks, worn.get(base), src, own.get("gun_" + base)))
        ch.update(gun_models.held_fields(w, o))                 # (one gun, two, or in both hands)
        if ch:
            raw = guns.set_fields(raw, cname, ch)
    return raw


def _inv_clones(raw, rows_for):
    """invmasterlist.csv with our clones' rows (any of an earlier build first taken out): rows_for = [(clone, source,
    icon or "")] -- each a copy of its source's row, all of them right after the last weapon's.
    (The game counts the weapon rows and takes the first that many as the weapons, so a new one has to stand in that
    block; a story save keeps the weapons it owns and their wear BY ROW. Beside its source each one moved every weapon
    after it, and a story save owned the wrong ones -- 2026-12-27.)"""
    if not raw:
        return raw
    nl = "\r\n" if b"\r\n" in raw else "\n"
    rows = [r for r in raw.decode("latin-1").split(nl)
            if not (r.split(",", 1)[0].strip().endswith(PAP_CLONE) and len(r.split(",")) > 2)]
    names = {}
    end = 0
    for i, r in enumerate(rows):
        c = r.split(",")
        names.setdefault(c[0].strip().lower(), i)
        if len(c) > 2 and c[1].strip().lower() == "weapon":
            end = i + 1
    add = []
    for clone, src, icon in rows_for:
        at = names.get(src.lower())
        if at is None:
            continue
        cells = rows[at].split(",")
        cells[0] = clone
        if len(cells) > 9 and cells[9].strip().lower() == src.lower():
            cells[9] = clone
        if icon and len(cells) > 2:
            cells[2] = icon
        add.append(",".join(cells))
    rows[end:end] = add
    return nl.join(rows).encode("latin-1")


def _inv_restore_u(raw):
    """SWAT.DAT's invmasterlist with the upgraded twins' rows' pictures made here (hud_w_pap_...) back to their plain
    weapon's (the HUD picture now goes on our own weapon's row)."""
    if not raw:
        return raw
    nl = "\r\n" if b"\r\n" in raw else "\n"
    rows = raw.decode("latin-1").split(nl)
    plain = {}
    for r in rows:
        c = r.split(",")
        if len(c) > 2:
            plain[c[0].strip().lower()] = c[2]
    for i, r in enumerate(rows):
        c = r.split(",")
        if len(c) > 2 and c[0].strip().lower().endswith("_u") and c[2].strip().lower().startswith("hud_w_pap_"):
            c[2] = plain.get(c[0].strip().lower()[:-2], c[2])
            rows[i] = ",".join(c)
    return nl.join(rows).encode("latin-1")


def _all_clone_rows(d, read, first):
    """Every Zombies mode's clones' rows for SWAT.DAT's list (the first mode naming a clone gives its picture)."""
    out, seen = [], set()
    for row in first:
        if row[0] not in seen:
            seen.add(row[0]); out.append(row)
    for m in d.get("modes") or []:
        if m.get("base") == "survival" and isinstance(m.get("survival"), dict) and has_pap(m["survival"]):
            for b, src, c, _ci in pap_clones(m["survival"], read):
                if c not in seen:
                    seen.add(c); out.append((c, src, pap_options(m["survival"], b).get("hud_icon") or ""))
    return out


def game_weapon_names(read):
    """{swat.guns name (lower case): its name in the game} -- SWAT.DAT's swat.strtbl as the mod has it, a weapon renamed
    in the Weapons tab or by hand included."""
    from . import guns, strtbl as _ST
    try:
        t = _ST.parse(read("SWAT.DAT", "swat.strtbl"))
        ws = guns.parse(read("SWAT.DAT", "swat.guns"))
    except Exception:                                           # noqa: BLE001
        return {}
    keys = {k.lower(): k for k in t.keys}
    out = {}
    for w in ws:
        _i, r = t.find(w.name)
        if r is None and w.name.lower() in keys:                # (the table's own spelling: ShowStoppers)
            _i, r = t.find(keys[w.name.lower()])
        text = (r.text if r is not None else "") or ""
        if text.strip():
            out[w.name.lower()] = text.strip()
    if out.get("showstopper") == "Showstoppers":                # (the single one: _pap_strtbl writes it so)
        out["showstopper"] = "Showstopper"
    return out


def _pap_names_own(sv, read, clones):
    """{clone: its name in the game} -- the user's own, else "+<the plain weapon's name>+" (never the clone's own key)."""
    out, shown = {}, None
    for base, src, cname, _ci in clones:
        nm = (pap_options(sv, base).get("name") or "").strip()
        if not nm:
            shown = game_weapon_names(read) if shown is None else shown
            plain = shown.get(base.lower()) or weapon_label(base).replace("_", " ")
            nm = STOCK_U_NAMES.get(src.lower()) if plain.lower() == \
                (STOCK_U_NAMES.get(src.lower()) or "").strip("+").lower() else None
            nm = nm or "+%s+" % plain.strip("+")
        out[cname] = nm
    return out


def _prompt_word(text):
    """A name as one word of a rule line (the game turns "_" back into a space)."""
    return "_".join(str(text).replace("_", " ").split()).encode("latin-1", "replace").decode("latin-1")


# what the game's rules read out of a weapon's name (game/survival.cpp: a shotgun, a throwable's kind, the knife's place)
_NAME_MARKS = ("Guage", "Escopeta", "Hunting", "nife", "Bottle", "Dynamite", "Molotov", "Snake")


def _wtype_line(index, kind, label, shown=""):
    """wtype <index> <type> <name> [<name in the game>] -- the third word is what an older game shows in its prompts: the
    name in the game too, unless the rules read something out of the plain one that it has not."""
    shown = _prompt_word(shown)
    lost = [m for m in _NAME_MARKS if m in label and m not in shown]
    return "wtype %d %d %s%s" % (index, kind, _prompt_word(label) if lost or not shown else shown,
                                 " " + shown if shown else "")


def perk_percent(k):
    """A perk's strength in percent (200: twice), 100-1000."""
    try:
        v = float(k.get("mult") if k.get("mult") is not None else PERK_MULT.get(k.get("kind"), 2.0))
    except (TypeError, ValueError):
        v = PERK_MULT.get(k.get("kind"), 2.0)
    return max(100, min(1000, int(round(v * 100))))


def perk_spots(sv, mp, read):
    """[(x, y, z)] where each perk machine of the mode stands on map mp: its own spot for that map, else one of the main
    floor's spawn points, as far from the shopkeeper and the other machines as can be."""
    # (picked for you only on a Zombies mode's maps, or with "Place chosen for you" ticked -- 2026-12-24, the user: "only
    # put perk machines on Zombies maps automatically, still let the user place them and have a 'Place chosen for you'
    # option to add them to other levels": a Survival mode's machines stood on Fort Diego in a plain Showdown match)
    auto = bool(sv.get("perks_auto", bool(sv.get("zombies"))))
    pts, mid = map_points(read, mp) if auto else ([], None)
    floor = _main_floor(pts) if pts else []
    taken = [mid] if mid else []
    out = []
    for k in sv.get("perks") or []:
        own = (k.get("at") or {}).get(mp)
        if isinstance(own, (list, tuple)) and len(own) >= 3:
            out.append(tuple(float(v) for v in own[:3]))
            continue
        if not auto:
            out.append(None)
            continue
        free = [q for q in floor if q not in taken]
        if not free:
            # no spawn point left (a map of the user's own has few): beside the machines placed, 2.5 m on, so it is
            # still bought (2026-12-23: PHD Flopper, added with no spot on Zombie Test, could not be bought at all)
            placed = [o for o in out if o]
            if not placed:
                out.append(tuple(mid[:3]) if mid else None)
                continue
            bx, by, bz = placed[-1]
            for step in range(1, 12):
                q = (bx + 2.5 * step, by, bz)
                if all((q[0] - t[0]) ** 2 + (q[2] - t[2]) ** 2 > 4.0 for t in placed + taken):
                    break
            taken.append(q)
            out.append(q)
            continue
        best = max(free, key=lambda q: min(((q[0] - t[0]) ** 2 + (q[2] - t[2]) ** 2) for t in taken) if taken else 0)
        taken.append(best)
        out.append(tuple(best[:3]))
    return out


def _crawl_copies_on(sv):
    """Each zombie kind gets a crawling copy of itself (crawl_twins below): Black Ops' crawl clips there (personal
    builds), crawlers on (Rules: "blast_crawl"), and the mode's "crawl_copies" not turned off."""
    return _has_clip("zmb_crawl") and sv.get("blast_crawl", True) and sv.get("crawl_copies", True)


CRAWL_COPY_AT_ONCE = 2   # each crawling copy's slots (how many of that kind can be crawling at once)


def run_twins(d):
    """The modes as a build sees them: a walking zombie kind with "run_from" N (2026-12-22, the user: "have it so the
    zombies start off walking and start running in later rounds") gets a running twin (<id>_run: the same character,
    look, health and voice, the running AI), and from round N on the rounds call the twin in its place. And each zombie
    kind a crawling copy (crawl_twins)."""
    return boss_twin(crawl_twins(_run_twins(d)))


def crawl_twins(d):
    """(2026-12-23, the user: "Make crawler zombies that are halved speed version of themselves. Make it so a crawler is
    made by dismembering a zombies leg(s) or blown up with an explosive"): each walking / running zombie kind gets a
    crawling copy <id>_crawl -- the same character, look, health and voice, the crawling AI, half its speed -- in no
    round: the game code calls it in where that kind lost its legs or lived through a blast ("crawlfor" lines)."""
    if not any(m.get("base") == "survival" and isinstance(m.get("survival"), dict) and _crawl_copies_on(m["survival"])
               for m in d.get("modes") or []):
        return d
    d = copy.deepcopy(d)
    for m in d.get("modes") or []:
        sv = m.get("survival")
        if m.get("base") != "survival" or not isinstance(sv, dict) or not _crawl_copies_on(sv):
            continue
        ids = {e.get("id") for e in sv.get("enemies") or []}
        for e in list(sv.get("enemies") or []):
            if e.get("ai") not in ("zombie", "zombie_run") or e.get("crawl_of") or str(e["id"]).endswith("_run"):
                continue
            if e.get("can_crawl") is False:   # (its "Crawler" box unticked: never one)
                continue
            tid = e["id"] + "_crawl"
            if tid in ids:
                continue
            try:
                sp = float(e.get("speed") or 100)
            except (TypeError, ValueError):
                sp = 100.0
            cai = "zombie_crawl_run" if e.get("ai") == "zombie_run" and "zombie_crawl_run" in AI else "zombie_crawl"
            twin = dict(copy.deepcopy(e), id=tid, name="%s (crawling)" % e.get("name", e["id"]), ai=cai,
                        run_from=0, speed=max(5, round(sp / 2)), crawl_of=e["id"],
                        at_once=min(CRAWL_COPY_AT_ONCE, max(1, int(e.get("at_once") or 1))))
            sv["enemies"].append(twin)
            ids.add(tid)
    return d


def _run_twins(d):
    if not any(int((e or {}).get("run_from") or 0) > 1 for m in d.get("modes") or []
               for e in ((m.get("survival") or {}).get("enemies") or [])):
        return d
    d = copy.deepcopy(d)
    for m in d.get("modes") or []:
        sv = m.get("survival")
        if m.get("base") != "survival" or not isinstance(sv, dict):
            continue
        ids = {e.get("id") for e in sv.get("enemies") or []}
        for e in list(sv.get("enemies") or []):
            rf = int(e.get("run_from") or 0)
            if rf <= 1 or e.get("ai") != "zombie" or e["id"] + "_run" in ids:
                continue
            twin = dict(copy.deepcopy(e), id=e["id"] + "_run", name="%s (running)" % e.get("name", e["id"]),
                        ai="zombie_run", run_from=0)
            sv["enemies"].append(twin)
            for n, r in enumerate(sv.get("rounds") or [], 1):
                if n < rf:
                    continue
                for part in ("fixed", "pool"):
                    tab = r.get(part) or {}
                    if e["id"] in tab:
                        tab[twin["id"]] = tab.get(twin["id"], 0) + tab.pop(e["id"])
    return d


def _with_amb(d, zmaps, boss=True):
    """The modes with their maps' ambience zones' sounds listed (sv["_amb_names"]): their stream rows and codes; and the boss of
    their maps' endings (sv["_boss"], the Xbox's only)."""
    import copy as _copy
    d = _copy.deepcopy(d)
    for m in d.get("modes") or []:
        sv = m.get("survival") if m.get("base") == "survival" else None
        if isinstance(sv, dict):
            names = []
            for mp in sv.get("maps") or []:
                for az in ((zmaps or {}).get(mp) or {}).get("ambience") or []:
                    nm = str((az or {}).get("sound") or "")
                    if nm and nm.lower() not in [x.lower() for x in names]:
                        names.append(nm)
            sv["_amb_names"] = names
            fights = map_bosses(sv, zmaps) if boss else []
            if fights:
                sv["_boss"] = fights[0][1]
    return d


def recomp_files(d, read=None, zmaps=None):
    """{file name: text} for the recomp's mods\\RDR Modding Studio folder."""
    d = run_twins(_with_amb(d, zmaps))
    out = {}
    lines = ["# the RDR Modding Studio's Showdown > Gamemodes: mode <menu index> <base> <name>"]
    for i, m in enumerate(d["modes"]):
        if i >= 3:
            lines.append("mode %d %s %s" % (i, m["base"], m["name"]))
    out["showdown_modes.txt"] = "\n".join(lines) + "\n"
    for mode_no, m in enumerate(d["modes"]):
        if m["base"] != "survival":
            continue
        sv = m["survival"]
        L = ["# %s (Showdown > Gamemodes)" % m["name"], "var %d" % sv["var"], "opening %g" % float(sv["opening"]),
             "break %g" % float(sv["brk"]),
             # (no "keep" / "lives" lines: 2026-12-24, the user: "Remove lives and keep inventory settings from Studio and
             # have it strictly in the in game settings" -- the game's own options page decides them)
             "endless %d %d" % (int(sv.get("endless") or 0), int(_num(sv.get("endless_limit"), 0, 0, 999))),
             "boz %d %d" % (int(bool(sv.get("boz"))), boz_most(sv)), "bozpace %d" % boz_pace(sv),
             *("upmost %d %d %d" % r for r in up_rounds(sv)),
             # its maps: a player alone put in another mode on one of these is moved into this one (2026-12-22)
             "maps %s" % ",".join(str(x).lower() for x in sv.get("maps") or [])]
        if sv.get("shopkeeper"):
            L.append("shop %08x %08x %08x" % (u32(name_hash("G%s_shop" % _prefix(m))), u32(name_hash(LEAVE)),
                                             u32(name_hash(OPEN))))
        if sv.get("weapon_limit", bool(sv.get("zombies"))):   # guns, throwables, guns with Mule Kick
            L.append("wlimit %d %d %d" % (_lim(sv.get("gun_limit"), 2, 1), _lim(sv.get("throw_limit"), 1, 0),
                                          _lim(sv.get("mule_guns"), 3, 1)))
            wts0 = weapon_types(read)
            shown0 = game_weapon_names(read)
            by_ix = {i: n for n, i in gun_index(read).items()}
            for wi, (wt, wn) in sorted(wts0.items()):   # (third word: the plain label, the rules' own; fourth: as shown)
                sh = _prompt_word(shown0.get(by_ix.get(wi, ""), ""))
                L.append("wtype %d %d %s%s" % (wi, wt, wn.replace(" ", "_"), " " + sh if sh else ""))
            if has_pap(sv):   # (our own Pack-a-Punched weapons: their source's kind)
                # (their names in the game, not their keys: the prompts read "Old Pistol Z" -- 2026-12-27, the user: "Weapon
                # names still don't update from the PAP settings")
                from . import gun_models
                gi = gun_index(read)
                mine = pap_clones_in_map(sv, read)
                nms = _pap_names_own(sv, read, mine)
                for base, src, c, ci in mine:
                    wt = wts0.get(gi.get(src.lower(), -1))
                    if wt:
                        plain = base if src.lower() in (base, base + "_u") else src.lower()
                        L.append(_wtype_line(ci, gun_models.held(pap_options(sv, base), wt[0]), zweapon_label(plain[:-2] if plain.endswith("_u") else plain) + "+", nms.get(c) or ""))
        L.append("regen %g %g" % (float(sv.get("regen_delay") or 0), float(sv.get("regen_rate") or 0)))
        L.append("dtrate %g" % dt_rate(sv))
        nc, kpay, hpay, mpay, bpay, fpay = flat_pay(sv)
        if nc:
            L.append("nocombo %d %d %d %d %d" % (kpay, hpay, mpay, bpay, fpay))
            kinds0 = weapon_kinds(read)
            for w, kind in kinds0.items():   # explosive / fire weapons, for their kills' pay
                L.append("wkind %d %s" % (w, kind))
            if has_pap(sv) and read is not None:   # (and the Pack-a-Punched ones made from them)
                gi0 = gun_index(read)
                L += ["wkind %d %s" % (ci, kinds0[gi0[src.lower()]]) for _b, src, _c, ci in pap_clones_in_map(sv, read)
                      if gi0.get(src.lower()) in kinds0]
        sp = special_round(sv)
        if sp:
            L.append("special %s %s %d %d %s" % (",".join(sp["kinds"]), ",".join(str(x) for x in sp["first"]),
                                                 sp["every"], sp["count"], sp["text"] or "-"))
        step, kind, cap = hp_growth(sv)
        if step > 0:
            L.append("hpgrow %g %d %d" % (step, kind, cap))
        codes = {}

        def codes_of():   # (each stream's number in the maps' lists)
            try:
                return codes or (voice_codes(d, read) if read is not None else {})
            except Exception:                                   # noqa: BLE001
                return {}
        if (any(sv.get(mk) for mk, _mid in MUSIC_SLOTS) or _music_maps(sv) or sv.get("ambience") or sv.get("_amb_names")) \
                and read is not None:
            try:
                codes = voice_codes(d, read)
            except Exception:                                   # noqa: BLE001
                codes = {}
        L.append("endscreen %d %g" % (codes.get(str(sv.get("end_music") or "").lower(), -1), float(sv.get("end_secs") or 18)))
        mus = music_codes(sv, codes, read)
        if mus[0] >= 0 or mus[2] >= 0 or mus[3] >= 0 or mus[4]:
            L.append("music %d %d %d %d %d" % mus)
        for mp, own in sorted(_music_maps(sv).items()):   # a map's own (2026-12-24): in place of the mode's there
            # (its game over track last -- 2026-12-24, the user: "Make Game Over Screen music apart of the Music tab so
            # it can also be per level"; -1: the mode's)
            end = codes.get(str(own.get("end_music") or "").lower(), -1) if own.get("end_music") else -1
            L.append("musicmap %s %d %d %d %d %d %d" % ((mp.lower(),) + tuple(music_codes(own, codes, read)) + (end,)))
            # (the game over screen after an escape: this map's own, 2027-01-01)
            if own.get("win_music") and codes.get(str(own["win_music"]).lower(), -1) >= 0:
                L.append("winmusicmap %s %d" % (mp.lower(), codes[str(own["win_music"]).lower()]))
        # (2027-01-01, the user: "Add another Music option for Game Over (escaped)": the buyable ending paid and won; not
        # set: the game over track plays there too)
        if sv.get("win_music") and codes.get(str(sv["win_music"]).lower(), -1) >= 0:
            L.append("winmusic %d" % codes[str(sv["win_music"]).lower()])
        # ambience (2026-12-24): the mode's own sound, and each zone of its maps (its sound while a player is inside)
        if sv.get("ambience") and codes.get(str(sv["ambience"]).lower(), -1) >= 0:
            L.append("ambience %d" % codes[str(sv["ambience"]).lower()])
        for mp in sv.get("maps") or []:
            for az in ((zmaps or {}).get(mp) or {}).get("ambience") or []:
                c = codes.get(str(az.get("sound") or "").lower(), -1)
                if c >= 0 and len(az.get("at") or []) == 3:
                    ln = "zamb %s %.3f %.3f %.3f %.2f %d" % (mp.lower(), az["at"][0], az["at"][1], az["at"][2],
                                                             float(az.get("radius") or 8), c)
                    # a box zone (2026-12-24): its full sizes and turn after (the radius half its largest size, for an
                    # older reader)
                    if az.get("shape") == "box" and len(az.get("size") or []) == 3:
                        ln += " box %.3f %.3f %.3f %.1f" % (tuple(float(v) for v in az["size"]) + (float(az.get("turn") or 0),))
                    L.append(ln)
        # the climbs (2026-12-24): a zombie that can't reach a player on another floor goes to the bottom of one whose
        # top is on the player's floor and jumps up to the top
        for mp in sv.get("maps") or []:
            for cl in ((zmaps or {}).get(mp) or {}).get("climbs") or []:
                if len(cl.get("at") or []) == 3 and len(cl.get("to") or []) == 3:
                    # (a vault, 2026-12-25: its outside, then its inside -- hopped over toward the players)
                    L.append("%s %s %.3f %.3f %.3f %.3f %.3f %.3f" % (("zvault" if cl.get("vault") else "zclimb", mp.lower())
                                                                     + tuple(float(v) for v in cl["at"])
                                                                     + tuple(float(v) for v in cl["to"])))
        # the ladders (2026-12-27): "zladder <map> <price> <n> x y z yaw ... <name>": paid at any spot but the last, the
        # player stands at the last (the roof); paid there, at the first
        for mp in sv.get("maps") or []:
            for ld in ((zmaps or {}).get(mp) or {}).get("ladders") or []:
                sp = ld.get("spots") or []
                if len(sp) > 1:
                    L.append("zladder %s %d %d %s %s" % (
                        mp.lower(), int(ld.get("price") or 0), len(sp),
                        " ".join("%.3f %.3f %.3f %.1f" % (tuple(q["at"]) + (float(q.get("turn") or 0),)) for q in sp),
                        re.sub(r"\s+", "_", str(ld.get("name") or "").strip()) or "the_roof"))
                    # (its rest after each use, the line right after its own: 2026-12-29, the user: "Give the ladder a cooldown option,
                    # set it to 10 seconds")
                    L.append("zladdercool %s %g" % (mp.lower(), ladder_cool(ld)))
        for mp in sv.get("maps") or []:
            for k, at in zip(sv.get("perks") or [], perk_spots(sv, mp, read)):
                if at:
                    L.append("perk %s %d %d %s %.3f %.3f %.3f %.2f" % (k["kind"], int(k.get("price") or 0), int(k.get("round") or 1),
                                                                      mp, at[0], at[1], at[2], perk_percent(k) / 100.0))
        # each perk's HUD picture (2026-12-24): "perkicon <the game's perk number> hud_perk_<kind>" (SWAT.DAT's
        # hud_perk_<kind>.tex, 64 x 64); a perk with none keeps its text badge
        for k in d.get("_perk_icons") or []:
            if k in PERK_IDS and k != "packapunch":
                L.append("perkicon %d hud_perk_%s" % (PERK_IDS.index(k), k))
        ds = deadshot_rates(sv)   # Deadshot's two settings (2026-12-23): tanks a second by itself, tanks a kill
        if ds:
            L.append("deadshot %.5f %.4f" % ds)
        # kinds that never crawl / never lose a limb (each kind's "Crawler" / "Dismemberment" box, 2026-12-23): their
        # runner twins with them
        nocrawl = [e["id"] for e in sv["enemies"] if e.get("can_crawl") is False]
        nocut = [e["id"] for e in sv["enemies"] if e.get("can_dismember") is False]
        # kinds Insta-Kill does not kill at once (2026-12-28, the user: "add the option for Insta kill to not instantly kill certain
        # enemies. Add the option to the enemies tab as "Insta killed\"")
        noinsta = [e["id"] for e in sv["enemies"] if e.get("insta_killed") is False]
        if noinsta:
            L.append("noinsta %s" % ",".join(dict.fromkeys(noinsta + [x + "_run" for x in noinsta] + [x + "_crawl" for x in noinsta])))
        if nocrawl:
            L.append("nocrawl %s" % ",".join(nocrawl + [x + "_run" for x in nocrawl]))
        if nocut:
            L.append("nocut %s" % ",".join(nocut + [x + "_run" for x in nocut] + [x + "_crawl" for x in nocut]))
        for e in sv["enemies"]:   # each zombie kind's own crawling copy (crawl_twins): its runner's too
            if e.get("crawl_of"):
                L.append("crawlfor %s %s" % (e["crawl_of"], e["id"]))
                L.append("crawlfor %s_run %s" % (e["crawl_of"], e["id"]))
        if sv.get("blast_crawl", True):   # crawlers: a zombie an explosion leaves alive becomes the first crawling kind
            cr = next((e["id"] for e in sv["enemies"] if (AI.get(e.get("ai")) or {}).get("crawl")), None)
            if cr:
                L.append("crawler %s" % cr)
        if sv.get("zombies"):   # (some of the running crawlers slow: 2026-12-29)
            L.append("crawlslow %g %g" % crawl_slow(sv))
            runs = [e["id"] for e in sv["enemies"] if e.get("ai") == "zombie_run" and e["id"] != BOSS_ID]
            if runs and run_pace(sv)[0] < 1:
                L.append("runpace %g %d %s" % (run_pace(sv) + (",".join(runs),)))
        for e in sv.get("enemies") or []:   # (which of them are on the crawl sprint: the game's code draws their bodies)
            if e.get("ai") == "zombie_crawl_run":
                L.append("crawlruns %s" % e["id"])
        arm = dismember_pct(sv)   # limbs off (2026-12-23): on (0: each weapon's own chances) in every Zombies mode
        if arm >= 0:
            L.append("dismember %d" % arm)
        by_kind = {}
        for slot, e in slots_of(m):
            by_kind.setdefault(e["id"], []).append("%08x" % u32(name_hash(_group(slot))))
        for e in sv["enemies"]:
            L.append("tier %s %d %s" % (e["id"], int(e.get("reward") or 0), ",".join(by_kind.get(e["id"], []))))
        for e in sv["enemies"]:      # its looks: 0 the model's own, 1-3 <model>02..04, one at random as each comes in
            looks = kind_looks(sv, e)
            if any(looks):
                L.append("looks %s %s %s" % (e["id"], str(e.get("type") or "").lower(), ",".join(str(x) for x in looks)))
        for n, r in enumerate(sv["rounds"], 1):
            fixed = " ".join("%s:%d" % (k, int(v)) for k, v in (r.get("fixed") or {}).items() if int(v) > 0)
            pool = " ".join("%s:%d" % (k, int(v)) for k, v in (r.get("pool") or {}).items() if int(v) > 0)
            L.append("round %d gap %g fixed %s pool %s picks %d" % (n, float(r.get("gap") or 3), fixed, pool,
                                                                    int(r.get("picks") or 0)))
        # the special rounds' own curve (2026-12-25, the user: "a section under rounds as 'Special Rounds' to let you have a
        # custom difficulty curve for special rounds"): a row per special round, past the last "sgrow" more picks each
        if special_round(sv):
            ids_ok = {e.get("id") for e in sv["enemies"]}
            srows = [r for r in ((sv.get("special") or {}).get("rows") or []) if isinstance(r, dict)]
            for n, r in enumerate(srows, 1):
                fixed = " ".join("%s:%d" % (k, int(v)) for k, v in (r.get("fixed") or {}).items() if k in ids_ok and int(v) > 0)
                pool = " ".join("%s:%d" % (k, int(v)) for k, v in (r.get("pool") or {}).items() if k in ids_ok and int(v) > 0)
                L.append("sround %d gap %g fixed %s pool %s picks %d" % (n, float(r.get("gap") or 3), fixed, pool,
                                                                         int(r.get("picks") or 0)))
            if srows or special_start(sv.get("special") or {}):
                L.append("sgrow %d %d %d %d" % (max(0, min(99, int((sv.get("special") or {}).get("grow") or 0))),
                                             int(_num((sv.get("special") or {}).get("limit"), 0, 0, 999)),
                                             special_more(sv.get("special") or {}), special_start(sv.get("special") or {})))
            sd = special_drops(sv)
            if sd["last"] or sd["perfect"]:
                L.append("srdrop %d %s %d %s" % (int(sd["last"]), sd["card"], int(sd["perfect"]), sd["perfect_card"]))
        for it in sv["shop"]:
            L.append("item %s %d %d %d" % (it["item"], int(it["price"]), int(it.get("rebuy", -1)), int(it.get("round") or 1)))
        zwins = zombie_windows(m, zmaps)
        zdoors = zombie_doors(m, zmaps)
        far_m = sv.get("far_m")
        far_m = FAR_M if far_m is None else float(far_m or 0)   # (on unless switched off, 2026-12-24)
        if sv.get("zombies") and far_m > 0:   # far zombies back near a player (2026-12-24)
            L.append("farrespawn %g %g" % (far_m, max(1.0, float(sv.get("far_secs") or 10))))
        near_m = sv.get("spawn_near_m")
        near_m = SPAWN_NEAR_M if near_m is None else float(near_m or 0)
        if sv.get("zombies") and near_m > 0:   # open-ground spawns only this near a player (2026-12-24)
            L.append("zspawnnear %g" % near_m)
        if sv.get("zombies") and sv.get("knife_ammo") not in (None, ""):   # the always-carried knife's count (2026-12-25)
            L.append("zknife %d" % max(1, min(99, int(sv.get("knife_ammo") or 1))))
        if sv.get("start_loadout_on"):   # the players' start weapons (2026-12-24)
            gi = gun_index(read)
            pairs = ["%d %d" % (gi[str(w.get("weapon")).lower()], max(0, min(1020, int(w.get("cartridges") or 0))))
                     for w in sv.get("start_loadout") or [] if str(w.get("weapon") or "").lower() in gi]
            L.append(("startload " + " ".join(pairs)).rstrip())
        if sv.get("zombies"):   # a hit's flinch / stun % by body part (2026-12-24): each kind's, each weapon's over it
            def _pcts(v):
                v = list(v or [])[:4] + [-1] * 4
                out = []
                for x in v[:4]:
                    try:
                        out.append(-1 if x in (None, "") or int(float(x)) < 0 else min(100, int(float(x))))
                    except (TypeError, ValueError):
                        out.append(-1)
                return out
            for e in sv.get("enemies") or []:
                f = _pcts(e.get("flinch"))
                if any(x >= 0 for x in f) and e.get("id"):
                    L.append("zflinch %s %d %d %d %d" % (e["id"], *f))
                if e.get("ignore_weapon_stun") and e.get("id"):   # its own flinch / stun only (2026-12-25)
                    L.append("zignorewstun %s" % e["id"])
            gi = gun_index(read)
            wst = {}
            for wname, ex in (d.get("_wextras") or {}).items():
                f = _pcts([ex.get(k) for k in ("stun_head", "stun_body", "stun_arms", "stun_legs")])
                if any(x >= 0 for x in f) and str(wname).lower() in gi:
                    wst[gi[str(wname).lower()]] = f
            for wname, ex in mode_weapon_extras(sv).items():   # (the mode's own, over the Weapons tab's -- 2026-12-25)
                if "stun" in ex and str(wname).lower() in gi:
                    wst[gi[str(wname).lower()]] = [int(ex["stun"])] * 4
            for base, up, _bi, ui in pap_pairs(read):   # (a Pack-a-Punched one's own, over its weapon's)
                f = _pcts(pap_options(sv, base).get("stun"))
                if any(x >= 0 for x in f):
                    wst[ui] = f
            for wi, f in sorted(wst.items()):
                L.append("wstun %d %d %d %d %d" % (wi, *f))
        # each weapon's Max ammo (2026-12-24): the Weapons tab's, a Pack-a-Punched one's own over it
        gi2 = gun_index(read)
        wmx = {}
        for wname, ex in (d.get("_wextras") or {}).items():
            try:
                n = int(ex.get("max_ammo") or 0)
            except (TypeError, ValueError):
                n = 0
            if n > 0 and str(wname).lower() in gi2:
                wmx[gi2[str(wname).lower()]] = n
        for wname, ex in mode_weapon_extras(sv).items():   # (the mode's own Max ammo, over the Weapons tab's)
            if ex.get("max_ammo") and str(wname).lower() in gi2:
                wmx[gi2[str(wname).lower()]] = int(ex["max_ammo"])
        for wname, ex in mode_weapon_extras(sv).items():   # the mode's own fire rate (2026-12-25)
            if ex.get("rate") and str(wname).lower() in gi2:
                L.append("wrate %d %.3f" % (gi2[str(wname).lower()], ex["rate"]))
        for base, up, _bi, ui in pap_pairs(read):
            try:
                n = int(pap_options(sv, base).get("max_ammo") or 0)
            except (TypeError, ValueError):
                n = 0
            if n > 0:
                wmx[ui] = n
        for wi, n in sorted(wmx.items()):
            L.append("wmax %d %d" % (wi, n))
        L += _boz_lines(sv, read, gi2)
        if sv.get("zombies"):   # the chase's lines played by the game code (2026-12-24, the user: "Zombies aren't taunting"):
            # "zvoice <kind> <moment> <bank> <code>" -- walking, running, idle, near and taunts (GAME_VOICE)
            # (and the coming-in ones, "spawn": the game asks for a character set's first line every time, its code deals these out instead)
            for e in sv.get("enemies") or []:
                for ev in GAME_VOICE + ("spawn",):
                    for v in (e.get("voice") or {}).get(ev) or []:
                        if isinstance(v, dict) and v.get("bank") not in (None, "") and e.get("id"):
                            try:
                                L.append("zvoice %s %s %d %d" % (e["id"], ev, int(v["bank"]), int(v["code"])))
                            except (TypeError, ValueError):
                                pass
            # a bank for each moment (2026-12-30, the user: "Make me banks for all of the Zombie voice lines"): a character brings
            # one bank with it, the game loads the others itself ("zbank"); the cries the game picks by number out of a kind's one
            # set would be any of its lines, so such a kind has only its picked ones ("zmute")
            every = []
            for e in [x for x in sv.get("enemies") or [] if x.get("id") != BOSS_ID] + [dict(voice=boss_voice(sv))]:
                bs = kind_banks(e)
                every += [b for b in bs if b not in every]
                if len(bs) > 1 and e.get("id"):
                    L.append("zmute %s" % e["id"])
            L += ["zbank %d" % b for b in every]
        try:   # the money each player starts with (2026-12-24)
            smn = max(0, min(1000000, int(sv.get("start_money") or 0)))
        except (TypeError, ValueError):
            smn = 0
        if smn:
            L.append("startmoney %d" % smn)
        # downed and revived, the banks, the computer's players (2026-12-26): always written
        dn = down_rules(sv)
        L.append("down %d %g %g %g %g %g %g %d %d" % (int(dn["on"]), dn["bleed"], dn["hold"], dn["quick"], dn["crawl"], dn["health"],
                                                   dn["lose"], int(dn["losemax"]), int(dn["perks"])))
        L.append("downgun %d" % int(dn["gun"]))
        # the shield (2026-12-27): on and its health, then each map's build tables and the spots of its three parts
        sh = shield_rules(sv)
        L.append("shield %d %d" % (int(sh["on"]), sh["health"]))
        if sh["on"] and sh["show_worn"] and any(sh["worn"]):
            L.append("shieldworn " + " ".join("%g" % w for w in sh["worn"]))
        # the power-up cards, the gatling traps, the zombies' lines' rest (2026-12-28)
        pw = power_rules(sv)
        L.append("powerups %d %g %d" % (int(pw["on"]), pw["chance"], pw["most"]))
        for k, c in pw["cards"].items() if pw["on"] else []:
            L.append("powerup %s %d %d %g %d" % (k, int(c["on"]), c["weight"], c["secs"], c["points"]))
            if k in (d.get("_card_sounds") or ()) and c["loud"] > 0:   # (its own sound, card_<k>.wav beside this file)
                L.append("cardsound %s %g" % (k, c["loud"] / 100.0))
        for mp in (sv.get("maps") or []) if sv.get("zombies") else []:
            for q in ((zmaps or {}).get(mp) or {}).get("traps") or []:
                q = trap_of(q)
                L.append("ztrap %s %.3f %.3f %.3f %.1f %d %g %g %g %g %d %d" % ((mp.lower(),) + tuple(q["at"]) + (
                    q["turn"], q["price"], q["secs"], q["cool"], q["range"], q["arc"], q["hits"], q["damage"])))
            q = ending_of(((zmaps or {}).get(mp) or {}).get("ending"))   # (the buyable ending, its words last)
            if q:
                L.append("zend %s %.3f %.3f %.3f %.1f %d %g %s" % ((mp.lower(),) + tuple(q["at"]) + (
                    q["turn"], q["price"], q["reach"], q["label"])))
                # the doors that shut on the boss fight (2026-12-29, the user: "I would rather it just close the doors to the boss fight
                # instead"): the zdoor lines' own numbers
                n_doors = len(zombie_doors(m, zmaps).get(mp) or [])
                shut_ = [i for i in q.get("doors") or [] if i < n_doors]
                if shut_:
                    L.append("zyarddoors %s %s" % (mp.lower(), " ".join(str(i) for i in shut_)))
        for mp, b in map_bosses(sv, zmaps) if sv.get("_boss") else []:
            # "zboss <map> <kind> x y z turn health a_round a_player% barrier_rest barrier_damage barrier_reach helper most rest_from
            # rest_to <name>"; "ztrain <map> way_x way_z <zones> <n> x y z ...": what leaves with the players on it
            L.append("zboss %s %s %.3f %.3f %.3f %.1f %d %d %d %d %d %g %s %d %d %d %s" % ((mp.lower(), BOSS_ID) + tuple(b["at"]) + (
                b["turn"], b["health"], b["per_round"], b["per_player"], b["cool"], b["blast"], b["reach"], boss_helper(sv, b) or "-",
                b["helpers"], b["every"], b["every_to"], BOSS_NAME)))
            if b["cap"]:   # (2026-12-28: the last round his health grows)
                L.append("zbosscap %s %d" % (mp.lower(), b["cap"]))
            if b["ammo"]:   # (2026-12-29, the user: "he's lying on a perk machine ... called, Ammomatic")
                L.append("zammo %s %d" % (mp.lower(), b["ammo_price"]))
            t = (d.get("_trains") or {}).get(mp)
            if t:
                L.append("ztrain %s %.4f %.4f %s %d %s" % (mp.lower(), t["way"][0], t["way"][1], ",".join(t["zones"]), len(t["seats"]),
                                                          " ".join("%.3f %.3f %.3f" % tuple(q) for q in t["seats"])))
            if t and t.get("yard"):   # "zyard <map> x0 z0 x1 z1 <n> x y z ...": where he keeps the players, their places at the start
                y, on = yard_of(t["yard"], ((zmaps or {}).get(mp) or {}).get("doors") or []), t.get("stand") or []
                L.append(("zyard %s %.2f %.2f %.2f %.2f %d " % ((mp.lower(),) + tuple(y) + (len(on),)) +
                          " ".join("%.3f %.3f %.3f" % tuple(q) for q in on)).rstrip())
            if d.get("_boss_secs"):   # (when the yell begins, the whole get-up, the barrier's move)
                L.append("zbosssecs %.2f %.2f %.2f" % tuple(d["_boss_secs"][k] for k in ("up", "rise", "barrier")) +
                         " %.2f %.2f %.2f" % tuple(d["_boss_secs"].get(k, 0.0) for k in ("crawl", "crawled", "way")))
        if sv.get("_boss"):   # (what he shouts in his scene: 2026-12-29, the user: "Have a special line for his shout in the cutscene")
            sl = boss_shout(sv, codes_of)
            if sl:
                L.append("zbossvoice %d %d" % sl)
        L.append("zvoicerest %g" % voice_rest(sv))
        for mp in (sv.get("maps") or []) if sh["on"] else []:
            zm = (zmaps or {}).get(mp) or {}
            for q in zm.get("shield_tables") or []:
                L.append("shieldtable %s %.3f %.3f %.3f %.1f" % ((mp.lower(),) + tuple(q["at"]) + (float(q.get("turn") or 0),)))
            for n, q in enumerate(zm.get("shield_parts") or [], 1):
                L.append("shieldpart %s %d %.3f %.3f %.3f %.1f" % ((mp.lower(), n) + tuple(q["at"]) + (float(q.get("turn") or 0),)))
        for mp in (sv.get("maps") or []) if sv.get("zombies") else []:
            L += fire_rules(mp, (zmaps or {}).get(mp) or {})
        if sv.get("zombies"):
            L.append("loosechange %d" % loose_change(sv))
        L.append("banks %s" % banks_rule(sv))
        L.append("allybots %d" % int(ally_bots(sv)))
        if sv.get("zombies"):   # each hit that does not kill pays (2026-12-24)
            L.append("hitpay %d" % max(0, min(1000, int(sv.get("hit_pay", 10) or 0))))
        if sv.get("zombies"):   # stuns (2026-12-24): a zombie's hit staggers the player / a shot staggers a zombie
            # (the mode-wide "Zombies stun player" / "Player stuns zombies" boxes are gone -- 2026-12-24, the user: "redundant
            # now with our new settings": each kind's own and its flinch %; the mode's is their old default, both off)
            L.append("stun 0 0")
            for e in sv.get("enemies") or []:   # a kind's own (2026-12-24; -1: the default above)
                a = -1 if e.get("stun_player") is None else int(bool(e["stun_player"]))
                b = -1 if e.get("stunned") is None else int(bool(e["stunned"]))
                if (a, b) != (-1, -1) and e.get("id"):
                    L.append("zstun %s %d %d" % (e["id"], a, b))
            # its hit's chance to stagger the player (2026-12-24, the user: "Add a Stun% chance on the player for the
            # enemies tab"): "zstunp <kind> <0-100>", over zstun's player part; not set: no line
            for e in sv.get("enemies") or []:
                pc = stun_player_pct(e)
                if pc >= 0 and e.get("id"):
                    L.append("zstunp %s %d" % (e["id"], pc))
        if sv.get("zombies"):   # which kinds are zombies -- whatever the maps have (2026-12-24: a mode on the mansion alone,
            # no windows yet, wrote none: no zombie's hit was known -- no double hits, the player stunned, no crawlers)
            L.append("ztiers %s" % ",".join(e["id"] for e in sv["enemies"] if AI[e["ai"]].get("melee")))
            fen = [n for n in FENCE_CLIPS if n in window_clips()]
            if fen:
                L.append("zfence %s" % " ".join(fen))
        if zwins or zdoors:   # the Zombies map: the keeper, the crawl command, each window (this level's only), each board
            p = _prefix(m)
            L.append("zkeeper %08x %08x" % (u32(name_hash("G%s_zk" % p)), u32(name_hash(ZCRAWL))))
            have = window_clips()
            for pace, names in WINDOW_CLIPS.items():
                line = "zwinclips %s %s" % (pace, " ".join(n for n in names if n in have))
                if any(n in have for n in names) and line not in L:
                    L.append(line)
            nb = 0
            for mp, bars in sorted(zwins.items()):
                for b, bar in enumerate(bars):
                    o, inn = zw_points(bar)
                    n = max(1, min(8, int(bar.get("boards") or 5)))
                    nb = max(nb, n)
                    L.append("zwin %s %d %.3f %.3f %.3f %.3f %.3f %.3f %d %08x %d" % (
                        mp, b, o[0], o[1], o[2], inn[0], inn[1], inn[2], n, u32(name_hash(ZCUE % (mp, b))),
                        int(bar.get("door", -1) if bar.get("door") is not None else -1)))
            for b in range(max([len(v) for v in zwins.values()] or [0])):
                for k in range(nb):
                    L.append("zboard %d %d %08x %08x" % (b, k, u32(name_hash(ZTEAR % (b, k))), u32(name_hash(ZFIX % (b, k)))))
            for mp, drs in sorted(zdoors.items()):
                for di, dr in enumerate(drs):   # (not i: the mode's own number names its file below)
                    L.append("zdoor %s %d %.3f %.3f %.3f %d %08x %08x %s" % (
                        mp, di, dr["at"][0], dr["at"][1], dr["at"][2], int(dr.get("price") or 0),
                        u32(name_hash(ZOPEN % di)), u32(name_hash(ZSHUT % di)), dr.get("kind") or "door"))
                for di, dr in enumerate(drs):   # a piece gone with its door: "zhide <map> <door> <name>"
                    if dr.get("hides"):
                        L.append("zhide %s %d %s" % (mp, di, dr["hides"]))
                # its linked doors (2026-12-26): "zlink <map> <group> <door> <door> ..." -- the zdoor lines' own numbers
                # (from 0); one of them bought opens them all
                for g, v in sorted(link_groups([dict(link=x.get("link")) for x in drs]).items()):
                    L.append("zlink %s %d %s" % (mp, g, " ".join(str(i) for i in v)))
                # a door dynamite blows open (2026-12-27): "zblast <map> <door> x y z", where the stick goes on -- its number
                # the zdoor line's, on its front at chest height
                for di, dr in enumerate(drs):
                    if dr.get("blast"):
                        L.append("zblast %s %d %.3f %.3f %.3f" % ((mp, di) + tuple(blast_point(dr))))
                    # a low opening gone through ducked (2026-12-27): "zcrouch <map> <door> x y z yaw width depth" -- the middle
                    # of it on the floor, the way through it, the wall's thickness; the game holds a standing player there
                    if dr.get("crouch"):
                        L.append("zcrouch %s %d %.3f %.3f %.3f %.1f %.3f %.3f" % (
                            (mp, di) + tuple(float(v) for v in dr["at"]) + (float(dr.get("turn") or 0.0),
                             float(dr.get("width") or 2.0), float(dr.get("depth") or 0.3))))
        for line in _zbuy_lines(m, zmaps, read):
            L.append(line)
        if any(k.get("kind") == "speedcola" for k in sv.get("perks") or []) and read is not None:
            # Speed Cola: each weapon's ReloadTime (the game code finds that field in its weapon table by these)
            rts = reload_times(read)
            for wi, t in enumerate(rts):   # (not i: the mode's own number names its file)
                L.append("zreload %d %.6f" % (wi, t))
            if has_pap(sv):   # (our own Pack-a-Punched weapons: their source's)
                gi = gun_index(read)
                for _b, src, _c, ci in pap_clones_in_map(sv, read):
                    si = gi.get(src.lower())
                    if si is not None and si < len(rts):
                        L.append("zreload %d %.6f" % (ci, rts[si]))
        if has_pap(sv) and read is not None:   # Pack-a-Punch: each weapon -> its upgraded one, fully automatic or not
            wts = weapon_types(read)
            # (and the weapons added with no upgraded twin, 2026-12-24: upgraded weapon = its own -- "in place")
            own = {b: (src, ci) for b, src, _c, ci in pap_clones_in_map(sv, read)}   # (the Xbox: our own weapons)
            from . import gun_models
            for base, up, bi, ui in pap_rows(sv, read):
                o = pap_options(sv, base)
                o = on_weapon(o, gun_models.held(o, (wts.get(bi) or (-1, ""))[0]))   # (its rounds: of the kind it is made)
                if base in own:   # its own weapon: given with its own (bigger) cartridges
                    up, ui = own[base][0].lower(), own[base][1]
                    if up == base:
                        up = base   # (no twin: made from itself, its clip made bigger too)
                elif ui == bi:   # (in place: its clip is the game's -- given with its own cartridges)
                    o["clip"] = 1.0
                # (its flags: 1 fully automatic, 4 its shots dismember, 8 pierce -- 2 was "Permanent deadeye", now the
                # always-on timed upgrade written last)
                flags = (1 if o["auto"] else 0) | (4 if o.get("dismember") else 0) | (8 if o.get("pierce") else 0)
                # (then its fire rate -- the game speeds the player's fire clip by it while the weapon is in hand)
                try: rate = max(0.1, float(o.get("rate") or 1.0))
                except (TypeError, ValueError): rate = 1.0
                # (its special / always-on one may be "round:<kind>": the game picks its weapon class's timed upgrade)
                # (last, 2026-12-24: its Max ammo (0 no limit) and Stun % head / body / arms / legs (-1 not set) -- the
                # upgraded copy's own: an in-place one shares its weapon number with the plain weapon, so its wmax /
                # wstun lines cannot be told apart)
                st = [int(x) if isinstance(x, (int, float)) and x >= 0 else -1 for x in (list(o.get("stun") or []) + [-1] * 4)[:4]]
                L.append("zpap %d %d %d %d %s %s %s %.3f %s %d" % (bi, ui, flags, _pap_cartridges(read, up, o),
                                                                   o["special"] or "-", o["melee"] or "-",
                                                                   zweapon_label(base).replace(" ", "_"), rate,
                                                                   o.get("constant") or "-", int(o.get("dismember_pct", -1)))
                         + " %d %d %d %.3f" % (int(o.get("dismember_arm", -1)), int(o.get("dismember_leg", -1)),
                                              int(o.get("dismember_head", -1)), _pap_speed(o))
                         + " %d %d %d %d %d %d" % (int(o.get("max_ammo") or 0), st[0], st[1], st[2], st[3], int(bool(o.get("endless")))))
        out["survival_mode%d.txt" % mode_no] = "\n".join(L) + "\n"
    return out


def ps2_config(d, read=None, zmaps=None, abil=None, wx=None):
    """The PS2 code's table (ps2code/survival/survival.h Config): every mode's base, and each Survival-based mode's
    rules, as recomp_files writes them for the Xbox. read(archive, name) -> bytes (the game's files) picks the horde's
    one sound set (voice_set); without it the first horde type the level reads gives its own."""
    d = run_twins(_with_amb(d, zmaps, boss=False))
    modes = (d.get("modes") or [])[:8]
    base = bytes([BASES.index(m["base"]) if m.get("base") in BASES else 0xFF for m in modes] + [0xFF] * (8 - len(modes)))
    survs = [(i, m) for i, m in enumerate(modes) if m.get("base") == "survival" and isinstance(m.get("survival"), dict)]
    survs = survs[:PS2_MAX["modes"]]
    out = struct.pack("<II", PS2_MAGIC, len(modes)) + base + struct.pack("<II", survs[0][0] if survs else 3, len(survs))
    codes = {}
    if read is not None and any((m.get("survival") or {}).get(mk) or _music_maps(m["survival"]) or m["survival"].get("ambience")
                                or m["survival"].get("_amb_names") for _i, m in survs for mk, _mid in MUSIC_SLOTS):
        try:
            codes = voice_codes(d, read)
        except Exception:                                       # noqa: BLE001
            codes = {}
    for i, m in survs:
        out += _ps2_mode(i, m, read, codes, zmaps)
    out += bytes(PS2_MODE_SIZE * (PS2_MAX["modes"] - len(survs)))   # (Config's fixed size: the reload table after)
    rt = (reload_times(read) if read is not None and any(k.get("kind") in ("speedcola", "doubletap") for _i, m in survs
                                                         for k in m["survival"].get("perks") or []) else [])[:64]
    out += struct.pack("<64f", *(rt + [0.0] * (64 - len(rt))))
    for k in range(48):                                         # the special moves Pack-a-Punch can give, by number
        nm = PS2_SPECIALS[k].encode("latin-1")[:39] if k < len(PS2_SPECIALS) else b""
        out += nm + bytes(40 - len(nm))
    grow = [hp_growth(m["survival"]) for _i, m in survs] + [(0.0, 0, 0)] * (PS2_MAX["modes"] - len(survs))
    rates = [dt_rate(m["survival"]) for _i, m in survs] + [1.0] * (PS2_MAX["modes"] - len(survs))
    pays = [flat_pay(m["survival"]) for _i, m in survs] + [(False, 0, 0, 0, 0, 0)] * (PS2_MAX["modes"] - len(survs))
    sps = [_ps2_special(m) for _i, m in survs] + [bytes(16 + 24)] * (PS2_MAX["modes"] - len(survs))
    dss = [deadshot_rates(m["survival"]) or (0.0, 0.0) for _i, m in survs] + [(0.0, 0.0)] * (PS2_MAX["modes"] - len(survs))
    for (step, kind, cap), rate, (nc, kp, hp, mp, bp, fp), spb, ds in zip(grow, rates, pays, sps, dss):   # Config.grow
        out += struct.pack("<fIIfIIIIII", step, kind, cap, rate, int(nc), kp, hp, mp, bp, fp) + spb   # growth, DT, pay
        out += struct.pack("<ff", *ds)                                                                # Deadshot
    kinds = weapon_kinds(read) if read is not None else {}
    wtp = weapon_types(read) if read is not None else {}   # (+4 a gun, +8 thrown: the weapon limit)
    out += bytes((2 if kinds.get(i) == "fire" else 1 if kinds.get(i) == "explosive" else 0)
                 | (4 if 0 <= (wtp.get(i) or (-1, ""))[0] <= 4 else 8 if 5 <= (wtp.get(i) or (-1, ""))[0] <= 7 else 0)
                 for i in range(64))
    out += abil if abil and len(abil) == 456 else bytes(456)   # the user's own abilities + Lock Blast (abilities.ps2_table)
    dm = [dismember_pct(m["survival"], ps2=True) for _i, m in survs] + [-1] * (PS2_MAX["modes"] - len(survs))
    out += bytes(0xFF if v < 0 else v for v in dm[:4])          # each mode's limbs-off chance
    cr = [_ps2_crawler(m["survival"]) for _i, m in survs] + [-1] * (PS2_MAX["modes"] - len(survs))
    out += bytes(0xFF if v < 0 else v for v in cr[:4])          # each mode's crawling kind (its tier)
    out += (wx or b"")[:256] + bytes(256 - len((wx or b"")[:256]))   # the Weapons tab's extras (weaponx.ps2_table)
    mus = [music_codes(m["survival"], codes, read) for _i, m in survs] + [(-1, 0, -1, -1, 0)] * (PS2_MAX["modes"] - len(survs))
    for intro, ims, loop, rnd, off in mus[:4]:                  # each mode's music (Config.music)
        out += struct.pack("<iIiiI", intro, ims, loop, rnd, off)
    for _i, m in (survs + [(None, None)] * 4)[:4]:              # each mode's weapon limit (Config.wlimit)
        sv = m["survival"] if m else {}
        on = bool(m) and sv.get("weapon_limit", bool(sv.get("zombies")))
        out += bytes((_lim(sv.get("gun_limit"), 2, 1), _lim(sv.get("throw_limit"), 1, 0), _lim(sv.get("mule_guns"), 3, 1))
                     if on else (0, 0, 0))
    for _i, m in (survs + [(None, None)] * 4)[:4]:              # each mode's maps' own music (Config.mapmusic, 2026-12-24)
        sv = m["survival"] if m else {}
        own = _music_maps(sv) if m else {}
        maps = [str(x).lower() for x in (sv.get("maps") or [])][:16]
        for j in range(16):
            mine = own.get(maps[j]) if j < len(maps) else None
            if mine is None:
                out += struct.pack("<iIiiI", -1, 0, -1, -1, 0)
            else:
                intro, ims, loop, rnd, off = music_codes(mine, codes, read)
                out += struct.pack("<iIiiI", intro, ims, loop, rnd, (1 if off else 0) | 2)
    # ambience (2026-12-24, survival.h Config.amb_default / amb): each mode's own sound, then the maps' zones (32 at most)
    for _i, m in (survs + [(None, None)] * 4)[:4]:
        sv = m["survival"] if m else {}
        out += struct.pack("<i", codes.get(str(sv.get("ambience") or "").lower(), -1) if m and sv.get("ambience") else -1)
    zones = []
    for _i, m in survs:
        for mp in m["survival"].get("maps") or []:
            for az in ((zmaps or {}).get(mp) or {}).get("ambience") or []:
                c = codes.get(str(az.get("sound") or "").lower(), -1)
                if c >= 0 and len(az.get("at") or []) == 3 and (mp.lower(), tuple(az["at"])) not in [(z[0], tuple(z[1])) for z in zones]:
                    zones.append((mp.lower(), az["at"], float(az.get("radius") or 8), c))
    zones = zones[:32]
    for mp, at, r, c in zones:
        nm = mp.encode("latin-1", "replace")[:7]
        out += nm + bytes(8 - len(nm)) + struct.pack("<ffffi", at[0], at[1], at[2], r, c)
    out += bytes(28 * (32 - len(zones)))
    return out


def _ps2_crawler(sv):
    """The mode's crawling kind as the PS2 table's tier (its place in the kinds), -1 without one (or crawlers off)."""
    if not sv.get("blast_crawl", True):
        return -1
    for k, e in enumerate((sv.get("enemies") or [])[:PS2_MAX["kinds"]]):
        if (AI.get(e.get("ai")) or {}).get("crawl"):
            return k
    return -1


def stun_player_pct(e):
    """An enemy kind's "Stun % on the player": 0-100, -1 not set (its stun_player yes / no, else the default)."""
    v = e.get("stun_player_pct")
    if v in (None, ""):
        return -1
    try:
        v = int(round(float(v)))
    except (TypeError, ValueError):
        return -1
    return -1 if v < 0 else min(100, v)


def dismember_pct(sv, ps2=False):
    """A Zombies mode's limbs-off: an arm shot's chance in % when the weapon has none of its own (-1: limbs never come
    off). (2026-12-24, the user: the mode-wide Dismemberment box is gone -- "we have it per enemy and per weapon": on in
    every Zombies mode where a kind can lose limbs (each kind's Dismember box); the Xbox weapons have their own chances
    (arm 15 / leg 5 / head 50 by default), so the mode's is 0 there; the PS2 code has no weapon defaults: their arm 15.)"""
    if not sv.get("zombies"):
        return -1
    if not any(e.get("can_dismember") is not False for e in sv.get("enemies") or []):
        return -1
    if ps2:
        from . import weaponx as _wx
        return int(_wx.DEFAULT.get("arm", 15))
    return 0


def deadshot_rates(sv):
    """(Dead Eye tanks a second by itself, tanks a kill) of the mode's Deadshot machine, or None without one."""
    for k in sv.get("perks") or []:
        if k.get("kind") == "deadshot":
            m0 = perk_percent(k) / 100.0
            def _f(key, dv):
                try:
                    return max(0.0, min(10.0, float(k[key])))
                except (KeyError, TypeError, ValueError):
                    return dv * m0
            return _f("ds_refill", 1.2) / 60.0, _f("ds_kill", 0.25)
    return None


PS2_MODE_SIZE = 7332


def weapon_kinds(read):
    """{swat.guns index: "explosive" / "fire"}: dynamite (ProjectileDamageType 2), the Molotov and Snake Oil (fire
    bottles, ProjectileType 6) -- a kill made with one pays the mode's explosive / fire amount."""
    from . import guns
    try:
        raw = read("SWAT.DAT", "swat.guns")
    except Exception:                                           # noqa: BLE001
        raw = None
    out = {}
    for i, w in enumerate(guns.parse(raw) if raw else []):
        f = w.fields
        v = lambda k: (f.get(k) or {}).get("value")             # noqa: E731
        if v("ProjectileType") == 6:
            out[i] = "fire"
        elif v("ProjectileDamageType") == 2:
            out[i] = "explosive"
    return out


def special_round(sv):
    """The mode's special rounds (2026-12-22, the user: "a unique type of round that will only spawn specifically selected
    zombies at what ever selected round(s) ... start the 5th, 6th, or 7th round, and from then on, be every 5th round"):
    {kinds: [enemy ids], first: [rounds, one picked at random each match], every: n, count: enemies (0: the round's
    own)} or None."""
    sp = sv.get("special") or {}
    ids = {e.get("id") for e in sv.get("enemies") or []}
    kinds = [k for k in sp.get("kinds") or [] if k in ids]
    if not sp.get("on") or not kinds:
        return None
    first = sorted({max(1, min(99, int(x))) for x in sp.get("first") or [] if str(x).strip().lstrip("-").isdigit()}) or [5]
    text = sp.get("text")
    text = "Special Round" if text is None else re.sub(r"[^\x20-\x7e]", "", str(text)).strip()[:23]
    return dict(kinds=kinds, first=first[:4], every=max(1, min(50, int(sp.get("every") or 5))),
                count=max(0, min(99, int(sp.get("count") or 0))), text=text)


def _ps2_special(m):
    """survival.h Grow's special round: u32 kinds (bit = kind index), u8 first[4], u32 every, u32 count."""
    sv = m["survival"]
    sp = special_round(sv)
    if not sp:
        return bytes(16 + 24)
    ids = [e.get("id") for e in sv.get("enemies") or []][:PS2_MAX["kinds"]]
    mask = 0
    for k in sp["kinds"]:
        if k in ids:
            mask |= 1 << ids.index(k)
    first = (sp["first"] + [0, 0, 0, 0])[:4]
    t = sp["text"].encode("latin-1")[:23]
    return struct.pack("<I4BII", mask, *first, sp["every"], sp["count"]) + t + bytes(24 - len(t))


def flat_pay(sv):
    """(on, kill, headshot): no combo multiplier -- each horde kill pays this much (a headshot that), the game's kill
    bounty and its combo left out; hits still pay (2026-12-22, the user: "For Zombies mode, have the option to get rid
    of the combo multiplier and have enemies reward a specified amount. Still keep the hits awarding money")."""
    def money(k, dflt):
        try:
            return max(0, min(99999, int(sv.get(k) if sv.get(k) is not None else dflt)))
        except (TypeError, ValueError):
            return dflt
    return (bool(sv.get("no_combo")), money("kill_pay", 60), money("head_pay", 100), money("melee_pay", 130),
            money("blast_pay", 60), money("fire_pay", 60))


def dt_rate(sv):
    """Double Tap's fire rate: its machine's "rate" (1-5), the usual 1.33."""
    for k in sv.get("perks") or []:
        if k.get("kind") == "doubletap":
            try:
                return max(1.0, min(5.0, float(k.get("rate") if k.get("rate") is not None else 1.33)))
            except (TypeError, ValueError):
                return 1.33
    return 1.0


HEALTH_ROUNDS = 40   # a Zombies mode's health never grows past this round (the game has the same limit)


def hp_growth(sv):
    """(step, kind, cap): the enemies' health grows each round (2026-12-22, the user: "zombies healths to incremently
    get stronger as rounds progress ... an option to set how it increments and the round cap"). kind 0: step percent
    of its own health more each round after the first; 1: step health more each round. cap: the last round it grows
    (0: no end; in a Zombies mode round 40 at the latest). A Zombies mode with nothing set: 10 % a round up to round 20."""
    if sv.get("bo_health") or sv.get("boz"):   # (BOZ rounds: that health too)
        # Black Ops' zombie health (2026-12-23): kind 2, every enemy 150 + 100 a round, then x1.1
        # -- step its strength in percent (the user: "a bit too extreme ... about half of the BO formula": 50 by default)
        try:
            pct = float(sv.get("bo_pct", 50) or 50)
        except (TypeError, ValueError):
            pct = 50.0
        # (2026-12-28, the user: "Zombie health increasing should cap at round 40")
        try:
            cap = int(sv.get("bo_cap", HEALTH_ROUNDS) or HEALTH_ROUNDS)
        except (TypeError, ValueError):
            cap = HEALTH_ROUNDS
        return max(5.0, min(500.0, pct)), 2, max(1, min(HEALTH_ROUNDS, cap))
    z = bool(sv.get("zombies"))
    try:
        step = float(sv.get("hp_step", 10 if z else 0) or 0)
    except (TypeError, ValueError):
        step = 0.0
    kind = 1 if sv.get("hp_kind") == "add" else 0
    try:
        cap = max(0, int(sv.get("hp_cap", 20 if z else 0) or 0))
    except (TypeError, ValueError):
        cap = 0
    if z:
        cap = min(cap or HEALTH_ROUNDS, HEALTH_ROUNDS)
    return max(0.0, min(step, 1000.0)), kind, cap


def horde_types(m, own=True):
    """The character types a Survival mode's level holds for the horde: its enemies' and the shopkeeper's. own False:
    the game's characters they are copies of."""
    sv = m["survival"]
    out = []
    for t in [type_code(m, e) if own else e.get("type") for e in sv.get("enemies") or []] + [sv.get("shopkeeper")]:
        t = str(t or "").lower()
        if t and t not in out:
            out.append(t)
    return out


def voice_set(types, read):
    """The sound set (a character type's .swt CreatureSoundSet) with the smallest bank (BANKS.DAT snd_<n>.bd) among
    the horde's types: on the PS2 every horde type uses that one (sound memory, 2026-12-18). 0: none known."""
    best = None
    for t in types:
        try:
            m = re.search(r"CreatureSoundSet\s+(-?\d+)", read("SWAT.DAT", t + ".swt").decode("latin-1"))
        except Exception:                                       # noqa: BLE001
            continue
        if not m or int(m.group(1)) <= 0:
            continue
        n = int(m.group(1))
        size = None
        for name in ("snd_%d.bd" % n, "snd_%02d.bd" % n):
            try:
                size = len(read("BANKS.DAT", name))
                break
            except Exception:                                   # noqa: BLE001
                continue
        if size is not None and (best is None or size < best[0]):
            best = (size, n)
    return best[1] if best else 0


def _ms(v, default):
    try:
        return max(0, int(round(float(v) * 1000)))
    except (TypeError, ValueError):
        return int(default * 1000)


PS2_MAPS, PS2_PERKS, PS2_MAP_LEN = 16, 6, 8


def _ps2_more(m, read, codes, kinds):
    """survival.h More: the store's Square, lives, health back, the game over, perk machines (their spot on each map),
    each kind's looks."""
    sv = m["survival"]
    maps = (sv.get("maps") or [])[:PS2_MAPS]
    perks = (sv.get("perks") or [])[:PS2_PERKS]
    # (lives 0 = no limit: the Studio no longer sets them -- 2026-12-24, the game's own options page does)
    out = struct.pack("<IiIfiIII", u32(name_hash(OPEN)) if sv.get("shopkeeper") else 0, 0,
                      _ms(sv.get("regen_delay"), 5), float(sv.get("regen_rate") or 0),
                      codes.get(str(sv.get("end_music") or "").lower(), -1), _ms(sv.get("end_secs"), 18),
                      len(perks), len(maps))
    for k in range(PS2_MAPS):
        name = maps[k].lower().encode("latin-1")[:PS2_MAP_LEN] if k < len(maps) else b""
        out += name + bytes(PS2_MAP_LEN - len(name))
    spots = {mp: (perk_spots(sv, mp, read) if read is not None else []) for mp in maps}
    for i in range(PS2_PERKS):
        if i >= len(perks):
            out += bytes(12 + 12 * PS2_MAPS)
            continue
        k = perks[i]
        if k.get("kind") in XBOX_ONLY_PERKS:   # (the PS2 code knows the first 9 kinds: a newer one is an empty row there)
            out += bytes(12 + 12 * PS2_MAPS)
            continue
        # its kind, its strength in percent above (kind | percent << 16: the table keeps its size)
        out += struct.pack("<III", (PERK_IDS.index(k["kind"]) if k.get("kind") in PERK_IDS else 0) | (perk_percent(k) << 16),
                           max(0, int(k.get("price") or 0)), max(1, int(k.get("round") or 1)))
        for mi in range(PS2_MAPS):
            at = spots[maps[mi]][i] if mi < len(maps) and i < len(spots[maps[mi]]) else None
            out += struct.pack("<fff", *at) if at else bytes(12)
    enemies = (sv.get("enemies") or [])[:PS2_MAX["kinds"]]
    masks, models = [], b""
    for t in range(PS2_MAX["kinds"]):
        e = enemies[t] if t < len(enemies) else {}
        mask = 0
        for x in kind_looks(sv, e) if e else []:
            mask |= 1 << x
        masks.append(mask if mask & 0xFE else 0)
        code = str(e.get("type") or "").lower().encode("latin-1")[:8]
        models += code + bytes(8 - len(code))
    out += struct.pack("<12I", *masks) + models
    assert len(out) == 1528, len(out)
    return out


PS2_ZWIN, PS2_BOARDS = 8, 8


def _ps2_zomb(m, zmaps, read=None):
    """survival.h Zomb: the Zombies map's windows, doors, wall buys and mystery boxes on the PS2 (recomp_files' zkeeper /
    ztiers / zwin / zboard / zdoor / zwall / zbox lines)."""
    sv = m["survival"]
    zwins, zdoors = zombie_windows(m, zmaps), zombie_doors(m, zmaps)
    maps = [x.lower() for x in (sv.get("maps") or [])[:PS2_MAPS]]
    wins = [(maps.index(mp.lower()), mp, b, bar) for mp, bars in sorted(zwins.items()) if mp.lower() in maps
            for b, bar in enumerate(bars)][:PS2_ZWIN]
    doors = [(maps.index(mp.lower()), i, dr) for mp, drs in sorted(zdoors.items()) if mp.lower() in maps
             for i, dr in enumerate(drs)][:PS2_ZDOOR]
    walls, boxes, box_price, box_weapons = _zbuy(m, zmaps, read)
    walls = [w for w in walls if w[0].lower() in maps][:PS2_ZWALL]
    boxes = [b for b in boxes if b[0].lower() in maps][:PS2_ZBOX]
    tiers = 0
    for t, e in enumerate((sv.get("enemies") or [])[:PS2_MAX["kinds"]]):
        if AI.get(e.get("ai"), {}).get("melee"):
            tiers |= 1 << t
    # (survival.h ZSTUN_PLAYER / ZNO_STUN_ZOMBIE, 2026-12-24): the mode's default now always "no stuns" -- bit 30 clear
    # (a zombie's hit does not stagger the player), bit 31 set (a shot does not stagger a zombie); the mode-wide boxes
    # are gone (each kind's own stun choice and flinch % instead)
    tiers |= 1 << 31
    if not wins and not doors and not walls and not boxes:   # (its zombie kinds still: 2026-12-24, see recomp_files)
        return (struct.pack("<4I", 0, 0, tiers, 0) + bytes(ZOMB_SIZE))[:ZOMB_SIZE]
    out = struct.pack("<4I", u32(name_hash("G%s_zk" % _prefix(m))), u32(name_hash(ZCRAWL)), tiers, len(wins))
    for mi, mp, b, bar in wins:   # (the cue named as recomp_files names it: the Studio's own SWAT states answer it)
        o, inn = zw_points(bar)
        n = max(1, min(PS2_BOARDS, int(bar.get("boards") or 5)))
        out += struct.pack("<I3f3fII", mi, o[0], o[1], o[2], inn[0], inn[1], inn[2], n,
                           u32(name_hash(ZCUE % (mp, b))))
        out += struct.pack("<8I", *[u32(name_hash(ZTEAR % (b, k))) if k < n else 0 for k in range(PS2_BOARDS)])
        out += struct.pack("<8I", *[u32(name_hash(ZFIX % (b, k))) if k < n else 0 for k in range(PS2_BOARDS)])
        k = int(bar.get("door", -1) if bar.get("door") is not None else -1)
        out += struct.pack("<i", next((j for j, (dm, di, _d) in enumerate(doors) if dm == mi and di == k), -1) if k >= 0 else -1)
    out += bytes(104 * (PS2_ZWIN - len(wins)))
    out += struct.pack("<5I", len(doors), len(walls), len(boxes), max(0, box_price), min(16, len(box_weapons)) if boxes else 0)
    for mi, i, dr in doors:
        out += struct.pack("<I3fIIII", mi, dr["at"][0], dr["at"][1], dr["at"][2], int(dr.get("price") or 0),
                           u32(name_hash(ZOPEN % i)), u32(name_hash(ZSHUT % i)), 1 if dr.get("kind") == "debris" else 0)
    out += bytes(32 * (PS2_ZDOOR - len(doors)))
    for mp, wb, idx, label in walls:
        lb = label.encode("latin-1", "replace")[:15]
        out += struct.pack("<I3fiIII", maps.index(mp.lower()), wb["at"][0], wb["at"][1], wb["at"][2], idx,
                           int(wb.get("price") or 0), int(wb.get("ammo") or 0), int(wb.get("cartridges") or 40))
        out += lb + bytes(16 - len(lb))
    out += bytes(48 * (PS2_ZWALL - len(walls)))
    for mp, bx in boxes:
        out += struct.pack("<I3f", maps.index(mp.lower()), bx["at"][0], bx["at"][1], bx["at"][2])
    out += bytes(16 * (PS2_ZBOX - len(boxes)))
    bw = box_weapons[:16]
    # each (survival.h BOXW_*): swat.guns index (8 bits) | weight << 8 (10) | from round << 18 (6) | cartridges / 4 << 24
    out += struct.pack("<16I", *([(i & 0xFF) | (min(wt, 1023) << 8) | (min(fr, 63) << 18) | (min(255, (ca + 3) // 4) << 24)
                                  for i, _l, wt, ca, fr in bw] + [0xFFFFFFFF] * (16 - len(bw))))
    for k in range(16):
        lb = bw[k][1].encode("latin-1", "replace")[:15] if k < len(bw) else b""
        out += lb + bytes(16 - len(lb))
    assert len(out) == ZOMB_SIZE, len(out)
    return out


def _ps2_pap(m, read):
    """survival.h Pap: each weapon Pack-a-Punch can upgrade (recomp_files' zpap lines)."""
    sv = m["survival"]
    rows = []
    if has_pap(sv) and read is not None:
        wts = weapon_types(read)
        for base, up, bi, ui in pap_pairs(read)[:16]:
            o = on_weapon(pap_options(sv, base), (wts.get(bi) or (-1, ""))[0])
            for key in ("special", "constant"):   # (round:<kind>: its weapon class's timed upgrade -- the PS2 table's names)
                o[key] = round_upgrade(o.get(key) or "", (wts.get(bi) or (-1, ""))[0])
            lb = zweapon_label(base).encode("latin-1", "replace")[:15]
            sp = PS2_SPECIALS.index(o["special"]) + 1 if o["special"] in PS2_SPECIALS else 0
            ml = PS2_SPECIALS.index(o["melee"]) + 1 if o["melee"] in PS2_SPECIALS else 0
            try: r10 = max(1, min(255, int(round(float(o.get("rate") or 1.0) * 10))))   # fire rate in tenths
            except (TypeError, ValueError): r10 = 10
            cn = PS2_SPECIALS.index(o["constant"]) + 1 if o.get("constant") in PS2_SPECIALS else 0
            flags = (1 if o["auto"] else 0) | (4 if o.get("dismember") else 0) | (8 if o.get("pierce") else 0)
            if cn and "timeupgrade" not in o["constant"]:   # (any other ability: the button's, flag 16 its meter kept full)
                sp, cn, flags = cn, 0, flags | 16
            # (byte 6: its always-on timed upgrade, the special names' number -- survival.h PapW.constant)
            dp = int(o.get("dismember_pct", -1))   # (byte 7: its limb-off chance + 1, 0 the weapon's / mode's)
            # (cartridges' top byte: its move speed in tenths, 0 / 10 as it is -- survival.h PapW.cartridges)
            sp10 = max(0, min(255, int(round(_pap_speed(o) * 10))))
            rows.append(struct.pack("<BBBBBBBBI", bi, ui, flags, sp, ml, r10, cn, dp + 1 if dp >= 0 else 0,
                                    (min(_pap_cartridges(read, up, o), 0xFFFFFF) | (sp10 << 24)))
                        + lb + bytes(16 - len(lb)))
    out = struct.pack("<I", len(rows)) + b"".join(rows) + bytes(28 * (16 - len(rows)))
    assert len(out) == 452, len(out)
    return out


def _pap_speed(o):
    """A Pack-a-Punched weapon's move speed times (0.5 to 3; 1 as it is)."""
    try:
        return max(0.5, min(3.0, float(o.get("speed") or 1.0)))
    except (TypeError, ValueError):
        return 1.0


PS2_SPECIALS = PAP_SPECIALS[:47]   # the PS2 table's names (Config.spnames; 0: none) -- set per build: set_ps2_specials


def set_ps2_specials(d, more=()):
    """The PS2 table's 48 names for this build (2026-12-24, "PS2 ability list" -- it held the first 47 of the 59): the
    abilities the modes' Pack-a-Punch rows and the Abilities tab (`more`) use first, then the rest in the list's order --
    any of them can be picked, up to 48 different ones in a game."""
    global PS2_SPECIALS
    used = []
    for m in (d or {}).get("modes") or []:
        sv = m.get("survival") if m.get("base") == "survival" else None
        if not isinstance(sv, dict) or not has_pap(sv):
            continue
        pap = sv.get("pap") if isinstance(sv.get("pap"), dict) else {}
        rows = [pap.get("all")] + list((pap.get("weapons") or {}).values() if isinstance(pap.get("weapons"), dict) else [])
        for row in rows:
            if isinstance(row, dict):
                names = [row.get(k) for k in ("special", "melee", "constant")]
                for mv in list(names):   # (Fire Arrow ...: the timed upgrade of the weapon's kind -- on_weapon)
                    names += ["spmove_timeupgrade_" + v for v in (ON_WEAPON.get(mv) or {}).values()]
                for mv in list(names):   # (round:<kind> / a class's own: the kind's upgrade of every class -- round_upgrade)
                    kind = round_kind(mv)
                    if kind:
                        names += ["spmove_timeupgrade_cr_%s_%s" % (c, kind) for c in _ROUND_CLASSES]
                for nm in names:
                    if nm in PAP_SPECIALS and nm not in used:
                        used.append(nm)
    for name in more:
        if name in PAP_SPECIALS and name not in used:
            used.append(name)
    PS2_SPECIALS = (used + [n for n in PAP_SPECIALS if n not in used])[:48]
    return PS2_SPECIALS


PS2_ZDOOR, PS2_ZWALL, PS2_ZBOX = 4, 8, 4
ZOMB_SIZE = 1764


def _ps2_mode(index, m, read=None, codes=None, zmaps=None):
    sv = m["survival"]
    enemies = (sv.get("enemies") or [])[:PS2_MAX["kinds"]]
    kinds = [e["id"] for e in enemies]
    by_kind = {}
    for slot, e in slots_of(m, ps2=True):
        by_kind.setdefault(e["id"], []).append(u32(name_hash(_group(slot))))
    shop = sv.get("shopkeeper")
    rounds = (sv.get("rounds") or [])[:PS2_MAX["rounds"]]
    items = (sv.get("shop") or [])[:PS2_MAX["items"]]
    out = struct.pack("<11I", index, int(sv.get("var") or 1), _ms(sv.get("opening"), 8), _ms(sv.get("brk"), 25),
                      1, max(0, int(sv.get("endless") or 0)),   # (Keep Inventory's default on: the game's options page decides)
                      u32(name_hash("G%s_shop" % _prefix(m))) if shop else 0, u32(name_hash(LEAVE)) if shop else 0,
                      len(enemies), len(rounds), len(items))
    for k in range(PS2_MAX["kinds"]):
        if k < len(enemies):
            groups = by_kind.get(enemies[k]["id"], [])[:14]
            # (its kill pay, and in the top bits what it may not do -- 2026-12-23, the user: per zombie type a
            # "Crawler" and a "Dismemberment" tick box: bit 31 never a crawler, bit 30 never loses a limb)
            ek = enemies[k]
            no = (0x80000000 if ek.get("can_crawl") is False else 0) | (0x40000000 if ek.get("can_dismember") is False else 0)
            out += struct.pack("<II", min(0x3FFFFFFF, max(0, int(ek.get("reward") or 0))) | no, len(groups))
            out += struct.pack("<14I", *(groups + [0] * (14 - len(groups))))
        else:
            out += bytes(64)
    parts = PS2_MAX["parts"]
    for k in range(PS2_MAX["rounds"]):
        if k < len(rounds):
            r = rounds[k]
            fixed = [(kinds.index(a) << 16) | min(int(b), 0xFFFF) for a, b in (r.get("fixed") or {}).items()
                     if a in kinds and int(b) > 0][:parts]
            pool = [(kinds.index(a) << 16) | min(int(b), 0xFFFF) for a, b in (r.get("pool") or {}).items()
                    if a in kinds and int(b) > 0][:parts]
            out += struct.pack("<4I", _ms(r.get("gap"), 3), max(0, int(r.get("picks") or 0)), len(fixed), len(pool))
            out += struct.pack("<%dI" % parts, *(fixed + [0] * (parts - len(fixed))))
            out += struct.pack("<%dI" % parts, *(pool + [0] * (parts - len(pool))))
        else:
            out += bytes(16 + 8 * parts)
    for k in range(PS2_MAX["items"]):
        if k < len(items):
            it = items[k]
            name = str(it["item"]).lower().encode("latin-1")[:23]
            out += name + bytes(24 - len(name))
            out += struct.pack("<iiI", int(it.get("price", -1)), int(it.get("rebuy", -1)), max(1, int(it.get("round") or 1)))
        else:
            out += bytes(36)
    types = horde_types(m)[:14]
    picked = next((kind_bank(e) for e in enemies if kind_bank(e) is not None), None)
    out += struct.pack("<II", picked if picked is not None else (voice_set(horde_types(m, own=False), read) if read else 0), len(types))
    for k in range(14):
        name = types[k].encode("latin-1")[:8] if k < len(types) else b""
        out += name + bytes(8 - len(name))
    out += _ps2_more(m, read, codes or {}, kinds)
    out += _ps2_zomb(m, zmaps, read)
    out += _ps2_pap(m, read)
    assert len(out) == 7332, len(out)
    return out


def ps2_wanted(de):
    """The Data Editor's build: the Survival code on the PS2 when the modes have been saved with a Survival one."""
    try:   # (2026-12-23: the user's own abilities and Lock Blast's most marks ride in the same code)
        from . import abilities as _ab
        if _ab.ps2_wanted(de):
            return True
        from . import weaponx as _wx   # (and the Weapons tab's extras: fire rate, pierce, dismember)
        if _wx.ps2_wanted(de):
            return True
    except Exception:                                           # noqa: BLE001
        pass
    if not os.path.exists(_path(de)):
        return False
    return any(m.get("base") == "survival" for m in (load(de).get("modes") or []))


ZOMBIE_LOOK = 4   # looks 4-7: <model>05..08.tex, the Studio's zombified textures (altlooks.zombified styles 0-3:
ZOMBIE_LOOKS = (4, 5, 6, 7)   # rotting, pale, bloody, charred; 2026-12-22/23)


def kind_looks(sv, e):
    """The looks a kind's enemies come in (0 its own, 1-3 the game's <model>02..04, 4 zombified): its ticked ones;
    a Zombies mode's kind never set wears the zombified one."""
    lk = e.get("looks")
    if lk is None and sv.get("zombies") and AI.get(e.get("ai"), {}).get("melee"):
        lk = list(ZOMBIE_LOOKS)
    return sorted({int(x) for x in (lk or []) if str(x).isdigit() and 0 <= int(x) <= ZOMBIE_LOOKS[-1]})


_ZTEX = {}


def zombified_tex(read, code, look=ZOMBIE_LOOK):
    """<code>05..08.tex: the character's own texture (the first of <code>_lods.rsc) rotted in style look - 4, at most
    128 x 128 (video memory, as the alternates), or None."""
    from . import altlooks as AL
    try:
        bundle = read("SWAT.DAT", "%s_lods.rsc" % code)
    except Exception:                                           # noqa: BLE001
        bundle = None
    from .modeladd import _lib
    _lib()                                                      # (the writer's folder: not on the path before that)
    if not bundle:   # (the Xbox game's files have none: its own first picture. 2026-12-28, the user: "Zombify his texture" -- Pig Josh, new
        # to the mode since the last PS2 build, came in with his own skin)
        from . import shield_models as SH
        a = SH.game_picture(read, "%s01" % code)
        if a is None:
            return None
        import numpy as np
        from PIL import Image
        most = 256 if code == BOSS_TYPE else 128
        im = Image.fromarray(np.ascontiguousarray(a), "RGBA")
        if max(im.size) > 256:
            im = im.resize((im.size[0] * 256 // max(im.size), im.size[1] * 256 // max(im.size)), Image.LANCZOS)
        w, h = im.size
        s = min(1.0, most / max(w, h))
        return AL.encode_alt(AL.zombified(im.tobytes(), w, h, style=look - ZOMBIE_LOOK, soft=code == BOSS_TYPE), w, h, int(w * s), int(h * s))
    import hashlib
    key = hashlib.md5(bundle).hexdigest() + str(look)
    if key not in _ZTEX:
        try:
            t = AL.textures(bundle)[0]
            w, h, px = AL.texture_rgba(bundle, t)
            _ZTEX[key] = AL.encode_alt(AL.zombified(px, w, h, style=look - ZOMBIE_LOOK), w, h, *AL.alt_size(w, h))
        except Exception:                                       # noqa: BLE001
            _ZTEX[key] = None
    return _ZTEX[key]


def game_files(d, read, zmaps=None, ps2=False, own_guns=None):
    """{(archive, file): bytes} every game file the modes need. read(archive, file) -> bytes or None (the map's own).
    ps2: for the PS2 game (fewer slots: slots_of)."""
    d = run_twins(_with_amb(d, zmaps, boss=not ps2))
    out = dict(voice_lists(d, read))
    out.update(bank_files(d, read))
    codes = voice_codes(d, read)
    for m in d["modes"]:
        if m["base"] != "survival":
            continue
        sv = m["survival"]
        p = _prefix(m)
        zwins = zombie_windows(m, zmaps)
        nwin = max([len(v) for v in zwins.values()] or [0])
        ndoors = max([len(v) for v in zombie_doors(m, zmaps).values()] or [0])
        if ps2:   # (its code knows the first PS2_ZDOOR doors; the keeper there as it was with 12 at most)
            ndoors = min(ndoors, 12)
        for slot, e in slots_of(m, ps2):
            for f, b in _slot_files(m, slot, e, zwins if AI[e["ai"]].get("melee") else {}).items():
                out[("SWAT.DAT", f)] = b
        if nwin or ndoors:
            pace = max([float(AI[e["ai"]].get("pace") or 0.5) for e in sv["enemies"] if AI[e["ai"]].get("melee")] or [0.5])
            for f, b in _zw_files(zwins, pace).items():
                out[("SWAT.DAT", f)] = b
            nboards = max([max(1, min(8, int(bar.get("boards") or 5))) for v in zwins.values() for bar in v] or [0])
            for f, b in _zkeeper_files(m, nwin, nboards, ndoors, 2 if ps2 else DOOR_STATES).items():
                out[("SWAT.DAT", f)] = b
        for f, b in _hunt_files().items():
            out[("SWAT.DAT", f)] = b
        if ally_bots(sv) and not ps2:
            for f, b in _ally_files(read).items():
                out[("SWAT.DAT", f)] = b
        for e in sv["enemies"]:   # zombified looks of its character's texture (<model>05..08.tex)
            code = str(e.get("type") or "").lower()
            for lk in kind_looks(sv, e):
                if lk in ZOMBIE_LOOKS and ("SWAT.DAT", "%s%02d.tex" % (code, lk + 1)) not in out:
                    tex = zombified_tex(read, code, lk)
                    if tex:
                        out[("SWAT.DAT", "%s%02d.tex" % (code, lk + 1))] = tex
        for e in sv["enemies"]:
            files = _type_files(m, e, read, ps2)
            if AI[e["ai"]].get("melee"):
                files.update(_zombie_files(AI[e["ai"]]))
                files.update(_zombie_clips(read))
            elif any(str(c).startswith("zmb_") for c in kind_anims(e).values()):   # a zombie clip picked for a gunman
                files.update(_zombie_clips(read))
            if AI[e["ai"]].get("gun"):
                files.update(_gun_files(read))
            for f, b in files.items():
                out[("SWAT.DAT", f)] = b
            for f, b in _voice_files(m, e, codes).items():
                out[("SWAT.DAT", f)] = b
        if sv.get("shopkeeper"):
            for f, b in _shop_files(m).items():
                out[("SWAT.DAT", f)] = b
            done = read("SWAT.DAT", "brim_shopkeeper_done.actb")
            if done:
                out[("SWAT.DAT", "%s_shop_open.actb" % p)] = shop_open_actb(done)
        for mp in sv["maps"]:
            for n in ("2", "4"):
                arc = "LVLS_M%s/%s%s.DAT" % (n, mp.upper(), n)
                lvl = "lvl_%s%s" % (mp, n)
                spwn = read(arc, lvl + ".spwn")
                aisp = read(arc, lvl + ".aisp")
                if spwn is None or aisp is None:
                    continue
                pts = _spwn_points(spwn.decode("latin-1"))
                if not pts:
                    continue
                cx = sum(q[0] for q in pts) / len(pts); cz = sum(q[2] for q in pts) / len(pts)
                mid = min(pts, key=lambda q: (q[0] - cx) ** 2 + (q[2] - cz) ** 2)
                groups = {SPAWN_GROUP: pts, GROUND_GROUP: _main_floor(pts), SHOP_GROUP_POINTS: [mid]}
                # the map's open ground spread with zombie spawns (3D editor > Zombies > Spread zombie spawns, 2026-12-24:
                # "Add random zombie spawns throughout ... no spawns inside of closed off buildings just yet")
                opens = [tuple(q[:3]) + (float(q[3]) if len(q) > 3 else 0.0,)
                         for q in (((zmaps or {}).get(mp) or {}).get("open_spawns") or []) if len(q) >= 3]
                if opens:
                    groups[GROUND_GROUP] = opens[:OPEN_SPAWNS_MAX]
                bars = zwins.get(mp) or []
                zsp = ((zmaps or {}).get(mp) or {}).get("spawns") or []
                for b in range(len(bars)):   # each window's zombie spawns (out of bounds); none: its outside point
                    mine = [tuple(sp["at"]) + (0.0,) for sp in zsp if sp.get("window") == b]
                    mine = mine or [tuple(zw_points(bars[b])[0]) + (0.0,)]
                    # two more for each (with one point the next zombie for that window "found no place" while the last
                    # one still stood on it -- 4 s lost each time; 2026-12-23, the user: "the gap ... is too much")
                    # (between the spawn and the window, a third and two thirds of the way: inside the hallway --
                    # beyond the spawn they stood outside the map, 2026-12-23)
                    o = zw_points(bars[b])[0]
                    more = [(p[0] + (o[0] - p[0]) * k, p[1], p[2] + (o[2] - p[2]) * k, 0.0) for p in mine for k in (0.33, 0.66)
                            if ((o[0] - p[0]) ** 2 + (o[2] - p[2]) ** 2) > 2.0]
                    groups[ZSPAWN % b] = mine + more
                if bars:   # the keeper's own spot: 4 m past window 1's spawn, away from its window (2026-12-22: it stood
                    # ON window 1's spawn point, so that window's zombies "found no place" and its boards never broke)
                    sx, sy, sz = groups[ZSPAWN % 0][0][:3]
                    ox, _oy, oz = zw_points(bars[0])[0]
                    dx, dz = sx - ox, sz - oz
                    ln = (dx * dx + dz * dz) ** 0.5
                    dx, dz = (dx / ln, dz / ln) if ln > 0.1 else (1.0, 0.0)
                    groups[ZKEEP] = [(sx + 4 * dx, sy, sz + 4 * dz, 0.0)]
                else:   # no window (its doors' keeper alone): out of the way at the point furthest from the middle (it
                    # stood in the middle of the map, 2026-12-26)
                    far = max(pts, key=lambda q: (q[0] - cx) ** 2 + (q[2] - cz) ** 2)
                    groups[ZKEEP] = [tuple(far[:3]) + (0.0,)]
                # a map with a hidden place of its own for it (a group of that name in its .aisp): there
                spot = re.search(r"\bSvKeeperSpot\s*\{\s*World\s+([-\d.eE]+)\s+([-\d.eE]+)\s+([-\d.eE]+)", aisp.decode("latin-1"))
                if spot:
                    groups[ZKEEP] = [tuple(float(v) for v in spot.groups()) + (0.0,)]
                kx, ky, kz = groups[ZKEEP][0][:3]   # crawlers' way in: 2.5 m beside the keeper (it stands on its own)
                groups[ZCRAWLIN] = [(kx + 2.5, ky, kz, 0.0), (kx - 2.5, ky, kz, 0.0)]
                out[(arc, lvl + ".aisp")] = _with_groups(aisp.decode("latin-1"), groups).encode("latin-1")
                roster = []
                for k, (slot, e) in enumerate(slots_of(m, ps2)):
                    start, wl = carried(e, read)
                    roster.append(_enemy_block(slot, type_code(m, e), slot, 1, _group(slot), pts[k % len(pts)], wl, start,
                                               slot_head(e, slot, read)))
                if sv.get("shopkeeper"):
                    roster.append(_enemy_block("%s_shop" % p, sv["shopkeeper"], "%s_keeper" % p, 4, "G%s_shop" % p, mid,
                                               "0 0 0 0 0 0 0 0", -1))
                if bars or zombie_doors(m, zmaps).get(mp):   # the keeper: out of sight, sets the boards' / doors' states
                    roster.append(_enemy_block("%s_zk" % p, sv.get("shopkeeper") or "own01", "%s_zkeeper" % p, 4,
                                               "G%s_zk" % p, (groups.get(ZKEEP) or [mid])[0], "0 0 0 0 0 0 0 0", -1))
                out[(arc, "%s_var_%d.enm" % (lvl, sv["var"]))] = "".join(roster).encode("latin-1")
                out[(arc, "shop_ingame_%s_%d.csv" % (lvl, sv["var"]))] = _shop_csv(m)
                # the map's own swat.guns (the game reads the level's copy): SWAT.DAT's as it is now -- the Weapons
                # tab writes every copy ON THE DISC, and a map of the user's own is not on it (2026-12-23, the user:
                # the Old Pistol's damage and clip changed in Weapons, nothing changed on Zombie Test) -- then the
                # mode's own weapon settings, then Pack-a-Punch's upgraded weapons stronger than those
                map_guns = read(arc, "swat.guns")
                main_guns = read("SWAT.DAT", "swat.guns")
                clones = pap_clones(sv, read) if has_pap(sv) and not ps2 else []
                if map_guns and main_guns:
                    base_raw = _stat_guns(main_guns, sv, own_guns)
                    # (BOZ Weapon Balancing's numbers are the plain guns' only: the upgrades multiply the user's own, 2026-12-29)
                    from . import boz_guns
                    plain = _stat_guns(main_guns, sv, own_guns, boz=False) if boz_guns.on(sv) else None
                    guns_raw = (_pap_guns_own(base_raw, sv, clones, main_guns, own_guns, plain) if clones else
                                _pap_guns(base_raw, sv, pap_pairs(read), plain or base_raw) if has_pap(sv) else base_raw)
                    if guns_raw != map_guns:
                        out[(arc, "swat.guns")] = guns_raw
                if clones:   # (the Xbox: each Pack-a-Punched weapon its own -- its name, its row)
                    st_raw = read(arc, "swat.strtbl")
                    new_st = _pap_strtbl(st_raw, {}, _pap_names_own(sv, read, clones),
                                         {c: src + "_u" if (src.lower() + "_u") in STOCK_U_NAMES else src
                                          for _b, src, c, _ci in clones}) if st_raw else None
                    if new_st or st_raw:   # (always: apply() puts it in the mods folder's copy too)
                        out[(arc, "swat.strtbl")] = new_st or st_raw
                    rows_for = [(c, src, pap_options(sv, b).get("hud_icon") or "") for b, src, c, _ci in clones]
                    inv_raw = read(arc, "invmasterlist.csv") or read("SWAT.DAT", "invmasterlist.csv")
                    new_inv = _inv_clones(inv_raw, rows_for)
                    if new_inv and new_inv != inv_raw:
                        out[(arc, "invmasterlist.csv")] = new_inv
                    sw_raw = out.get(("SWAT.DAT", "invmasterlist.csv")) or read("SWAT.DAT", "invmasterlist.csv")
                    new_sw = _inv_clones(_inv_restore_u(sw_raw), _all_clone_rows(d, read, rows_for))
                    if new_sw and new_sw != read("SWAT.DAT", "invmasterlist.csv"):
                        out[("SWAT.DAT", "invmasterlist.csv")] = new_sw
                elif has_pap(sv):
                    # their names of the user's own (2026-12-22): the map's own swat.strtbl ("Widowmaker_u" ->
                    # "+Widowmaker+" stock)
                    # (a name taken away: the game's own back -- pap_names / _pap_strtbl; the HUD and the pickup prompt
                    # read SWAT.DAT's / FRONT.DAT's table too: after the modes, below)
                    names = pap_names(sv, read)
                    st_raw = read(arc, "swat.strtbl")
                    new_st = _pap_strtbl(st_raw, names) if st_raw else None
                    if new_st or st_raw:   # (always: apply() puts it in the mods folder's copy too)
                        out[(arc, "swat.strtbl")] = new_st or st_raw
                    # their HUD pictures of the user's own (2026-12-23, the user: "the option for a changed HUD Icon for
                    # weapons when they're pack a punched"): the map's invmasterlist.csv, the Hud Icon column
                    icons = {up: pap_options(sv, base).get("hud_icon") for base, up, _bi, _ui in pap_pairs(read)}
                    icons = {k: v for k, v in icons.items() if v}
                    inv_raw = (read(arc, "invmasterlist.csv") or read("SWAT.DAT", "invmasterlist.csv")) if icons else None
                    if inv_raw:   # (a map without its own copy gets one: the level's files are read before SWAT.DAT's)
                        rows = inv_raw.decode("latin-1").split("\n")
                        for ri, row in enumerate(rows):
                            cells = row.split(",")
                            if len(cells) > 2 and cells[0].strip().lower() in icons:
                                cells[2] = icons[cells[0].strip().lower()]
                                rows[ri] = ",".join(cells)
                        new_inv = "\n".join(rows).encode("latin-1")
                        if new_inv != inv_raw:
                            out[(arc, "invmasterlist.csv")] = new_inv
                    # (2026-12-24, the user: "Gold hud icon didn't show for Old Pistol or Widowmaker" -- the HUD reads
                    # SWAT.DAT's list, not the level's copy: the upgraded weapons' rows (Pack-a-Punch's alone) there too)
                    # (one made here and no longer picked: back to its plain weapon's)
                    sw_raw = read("SWAT.DAT", "invmasterlist.csv")
                    if sw_raw and ("SWAT.DAT", "invmasterlist.csv") not in out:
                        rows = sw_raw.decode("latin-1").split("\n")
                        plain = {}
                        for row in rows:
                            cells = row.split(",")
                            if len(cells) > 2:
                                plain[cells[0].strip().lower()] = cells[2]
                        for ri, row in enumerate(rows):
                            cells = row.split(",")
                            if len(cells) <= 2:
                                continue
                            key = cells[0].strip().lower()
                            if key in icons:
                                cells[2] = icons[key]
                            elif cells[2].strip().lower().startswith("hud_w_pap_") and key.endswith("_u"):
                                cells[2] = plain.get(key[:-2], cells[2])
                            else:
                                continue
                            rows[ri] = ",".join(cells)
                        new_sw = "\n".join(rows).encode("latin-1")
                        if new_sw != sw_raw:
                            out[("SWAT.DAT", "invmasterlist.csv")] = new_sw
    # the Pack-a-Punched weapons' names in the game's main text tables too (2026-12-24, the user: "Renaming a pack a
    # punched weapon doesn't show the change in game" -- the map's copy was written, but the HUD and the pickup prompt
    # read the table loaded first: SWAT.DAT's (FRONT.DAT's in the menus), on both consoles); the first mode with
    # Pack-a-Punch that names a weapon gives it; one no mode names gets the game's own name back
    allnames, adds, srcs = {}, {}, {}
    for m in d["modes"]:
        if m["base"] == "survival" and has_pap(m["survival"]):
            if not ps2:   # (the Xbox: our own weapons' names; the game's _u ones back to its own)
                for b, src, c, _ci in pap_clones(m["survival"], read):
                    adds.setdefault(c, _pap_names_own(m["survival"], read, [(b, src, c, _ci)])[c])
                    srcs.setdefault(c, src + "_u" if (src.lower() + "_u") in STOCK_U_NAMES else src)
                continue
            for up, nm in pap_names(m["survival"], read).items():
                allnames.setdefault(up, nm)
    for arc in ("SWAT.DAT", "FRONT.DAT"):
        if (arc, "swat.strtbl") in out:
            continue
        st_raw = read(arc, "swat.strtbl")
        new_st = _pap_strtbl(st_raw, allnames, adds, srcs) if st_raw else None
        if new_st:
            out[(arc, "swat.strtbl")] = new_st
    return out


# the game's own names of the upgraded weapons (swat.strtbl, the same on both consoles): put back where a Pack-a-Punch
# name is taken away
STOCK_U_NAMES = {"bayonet_rifle_u": "+Bayonet Rifle+", "breech_loader_u": "+Breech Loader+", "escopeta_u": "+Escopeta+",
                 "halcon_rifle_u": "+Halcon Rifle+", "high_calibre_u": "+High Calibre+", "inquisitor_u": "+Inquisitor+",
                 "old_pistol_u": "+Old Pistol+", "oppressor_u": "+Oppressor+", "owl_rifle_u": "+Owl Rifle+",
                 "pacificador_u": "+Pacificador+", "repeater_rifle_u": "+Repeater Rifle+", "revolver_u": "+Revolver+",
                 "sawn_off_u": "+Sawn-Off+", "scorpion_u": "+Scorpion Pistol+", "six_shooter_u": "+Six-Shooter+",
                 "the_lion_u": "+The Lion+", "twelve_guage_u": "+12 Gauge+", "twin_revolvers_u": "+Twin Revolvers+",
                 "widowmaker_u": "+Widowmaker+"}


def pap_names(sv, read):
    """{upgraded weapon (lower case): the name of the user's own} a mode's Pack-a-Punch gives (its weapons with an
    upgraded twin -- one upgraded in place keeps the game's name)."""
    names = {up: pap_options(sv, base)["name"] for base, up, _bi, _ui in pap_pairs(read)}
    return {k: v for k, v in names.items() if v}


def _pap_strtbl(raw, names, adds=None, sources=None):
    """A swat.strtbl with the upgraded weapons' names: names' (lower-case key: text), every other one the game's own
    -> bytes, or None when nothing changes (or it cannot be read). adds: {new key: text} (our own Pack-a-Punched
    weapons' -- each language's record copied from sources[key]'s, the font and size kept)."""
    from . import strtbl as _ST
    try:
        t = _ST.parse(raw)
    except Exception:                                           # noqa: BLE001
        return None
    changed = False
    # (the game's own table calls the single one "Showstoppers" too: 2026-12-29, the user: "Showstopper is also named, Showstoppers, the
    # same as the dual wield version")
    for r in (r for recs in t.blocks.values() for r in recs if r.id == _ST.name_hash("ShowStopper") and r.text == "Showstoppers"):
        r.text = "Showstopper"
        changed = True
    for key, text in (adds or {}).items():
        hc = _ST.name_hash(key)
        if key not in t.keys:
            t.keys.append(key)
            t.by_hash[hc] = key
            changed = True
        ref_key = (sources or {}).get(key) or ""
        hs = _ST.name_hash(ref_key)
        for slot, recs in t.blocks.items():
            mine = next((r for r in recs if r.id == hc), None)
            if mine is not None:
                if mine.text != text:
                    mine.text = text
                    changed = True
                continue
            ref = next((r for r in recs if r.id == hs), None) or (recs[0] if recs else None)
            if ref is not None:
                recs.append(_ST.Record(hc, ref.flags, ref.font, text, ref.sx, ref.sy, ref.tail))
                changed = True
    for k in t.keys:
        want = names.get(k.lower()) or STOCK_U_NAMES.get(k.lower())
        if not want:
            continue
        _i, r = t.find(k)   # (English, the language the game shows)
        if r is not None and r.text != want:
            r.text = want
            changed = True
    return t.encode() if changed else None


# ---------------------------------------------------------------- the Studio's side
def _hud_icons(s):
    """The weapon pictures the HUD can show (SWAT.DAT's hud_w_*.tex), by name."""
    try:
        return sorted({e.name[:-4] for e in s.game.archive("SWAT.DAT") if e.name.lower().startswith("hud_w_")
                       and e.name.lower().endswith(".tex")})
    except Exception:                                           # noqa: BLE001
        return []


_CHAR_INFO = {}


def char_info(s):
    """{character: {heads: n, looks: [1..3]}} -- how many heads its model has to pick from (.cr NumHeads) and which of
    the alternate looks it has (<code>02..04.tex, drawn over the whole model as a Showdown player's)."""
    key = id(s.game)
    if key in _CHAR_INFO:
        return _CHAR_INFO[key]
    out = {}
    try:
        names = {e.name.lower() for e in s.game.archive("SWAT.DAT")}
        for n in sorted(names):
            if not n.endswith(".cr"):
                continue
            code = n[:-3]
            m = re.search(rb"NumHeads\s+(\d+)", s.game.read("SWAT.DAT", n) or b"")
            heads = int(m.group(1)) if m else 0
            looks = [k for k in (1, 2, 3) if "%s%02d.tex" % (code, k + 1) in names]
            if heads or looks:
                out[code] = dict(heads=heads, looks=looks)
    except Exception:                                           # noqa: BLE001
        pass
    _CHAR_INFO.clear()
    _CHAR_INFO[key] = out
    return out


def _own_maps(s):
    """[[map, name]] the mod's own Showdown maps (New level: lvls_m2/<map>2.dat and lvls_m4/<map>4.dat in the mods
    folder, not one of the game's): a Survival / Zombies mode can be played on them too."""
    out = []
    try:
        de = _de(s)
        base = os.path.join(de.mods, "lvls_m2")
        for f in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            m = re.match(r"(?i)^([a-z0-9_]+)2\.dat$", f)
            if not m or m.group(1).lower() in MAPS:
                continue
            mp = m.group(1).lower()
            if os.path.isfile(os.path.join(base, f, "lvl_%s2.rsc" % mp)) and \
                    os.path.isdir(os.path.join(de.mods, "lvls_m4", mp + "4.dat")):
                out.append([mp, mp])
    except Exception:                                           # noqa: BLE001
        pass
    return out


def catalog(s):
    """What the editor offers: characters, weapons/items, the AI and table presets, maps."""
    chars = []
    try:
        for e in s.game.archive("SWAT.DAT"):
            if e.ext == "cr":
                chars.append(e.name[:-3].lower())
    except Exception:                                           # noqa: BLE001
        pass
    items = []
    try:
        from . import campaign
        rows = campaign.parse_csv(s.game.read("SWAT.DAT", "invmasterlist.csv"))
        for r in rows[1:]:
            if len(r) > 3 and r[0].text.lower() in _SELLABLE_LOW:
                items.append(dict(item=r[0].text, kind=r[1].text, price=int(r[3].text or 0)))
    except Exception:                                           # noqa: BLE001
        pass
    return dict(characters=sorted(set(chars)), items=items, ai={k: v["label"] for k, v in AI.items()},
                ai_melee=[k for k, v in AI.items() if v.get("melee")],
                char_info=char_info(s), perks=[list(p) for p in PERKS], perk_mult=PERK_MULT, perk_effect=PERK_EFFECT,
                power_cards={k: dict(secs=s_, points=p_, weight=w_) for k, (_n, s_, p_, w_) in POWER_CARDS.items()},
                maps_own=_own_maps(s),
                weapons=[[n, "%s (%s)" % (weapon_label(n).replace("_", " "), c)] for c, (_u, names, _n) in
                         WEAPON_CLASSES.items() for n in names] + [["none", "none (bare hands)"]], fire=FIRE, accuracy=ACCURACY, maps=[[m, MAP_NAMES[m]] for m in MAPS],
                bases=[[b, BASE_NAMES[b]] for b in BASES], voice_events=list(VOICE_EVENTS), zombie=zombie_survival(),
                survival=default_survival(),
                melee=[k for k, v in AI.items() if v.get("melee")],
                zguns=_zguns(s), pap_default=PAP_DEFAULT, pap_price=PAP_PRICE, pap_weapons=_pap_list(s),
                pap_specials=[[n, special_label(n)] for n in PAP_SPECIALS], weapon_stats=_stat_list(s),
                # (2026-12-24: rounds of any weapon in place of one class's timed upgrades; the class ones they stand for)
                pap_rounds=[["round:" + k, lb] for k, lb in PAP_ROUNDS],
                pap_round_of={n: "round:" + round_kind(n) for n in PAP_SPECIALS if _ROUND_RE.match(n)},
                pap_more=_pap_more(s), gun_types=_gun_types(s), weapon_looks=_weapon_looks(s),
                hud_icons=_hud_icons(s), boz_guns=_boz_catalogue(), pap_never=NOT_ALWAYS, pap_bullets_max=PAP_BULLETS_MAX, boss=[BOSS_ID, BOSS_NAME, BOSS_TYPE],
                weapon_stat_fields=[list(x) for x in WEAPON_STATS])


def _boz_catalogue():
    from . import boz_guns
    return boz_guns.catalogue()


def _stat_list(s):
    """[[name, label, {field: the game's value}]] every weapon of swat.guns, for the mode's weapon settings."""
    from . import guns
    try:
        ws = guns.parse(s.game.read("SWAT.DAT", "swat.guns"))
    except Exception:                                           # noqa: BLE001
        return []
    out = []
    for w in ws:
        v = {k: w.fields[k]["value"] for k in _WEAPON_STAT_KEYS if k in w.fields and w.fields[k]["numeric"]}
        out.append([w.name, zweapon_label(w.name), v])
    return out


def _pap_list(s):
    """[[name, label]] the weapons Pack-a-Punch can upgrade (those with an upgraded one)."""
    try:
        return [[b, zweapon_label(b)] for b, _u, _bi, _ui in pap_pairs(lambda a, n: s.game.read(a, n))]
    except Exception:                                           # noqa: BLE001
        return []


def _pap_more(s):
    """[[name, label]] every weapon with no upgraded twin Pack-a-Punch can be given ("Add a weapon…"): all but the gatling guns."""
    try:
        idx = gun_index(lambda a, n: s.game.read(a, n))
    except Exception:                                           # noqa: BLE001
        return []
    return [[n, zweapon_label(n)] for n, i in idx.items()
            if not n.endswith("_u") and n + "_u" not in idx and not n.startswith(PAP_EXTRA_SKIP)]


def _gun_types(s):
    """{name in lower case: its WeaponType} (gun_models.HELD: the ones Pack-a-Punch can hold another way)."""
    from . import guns
    try:
        ws = guns.parse(s.game.read("SWAT.DAT", "swat.guns"))
    except Exception:                                           # noqa: BLE001
        return {}
    return {w.name.lower(): int(w.fields["WeaponType"]["value"]) for w in ws
            if (w.fields.get("WeaponType") or {}).get("numeric")}


def _weapon_looks(s):
    """[[name, label]] the looks a weapon can have: one weapon for each different model (many share one), the others with the
    same named beside it."""
    from . import guns
    try:
        ws = guns.parse(s.game.read("SWAT.DAT", "swat.guns"))
    except Exception:                                           # noqa: BLE001
        return []
    by = {}
    for w in ws:
        n = w.name.lower()
        if n.endswith("_u") or n.startswith(PAP_EXTRA_SKIP) or n in ("rifle_testudine", "carlos_rifle", "dynamite_02"):
            continue
        by.setdefault(tuple(str((w.fields.get(k) or {}).get("value")) for k in ("ModelName", "AlternateTextureName")), []).append(n)
    out = []
    for names in by.values():
        lb = [zweapon_label(n) for n in names]
        out.append([names[0], lb[0] + (" (also %s%s)" % (", ".join(lb[1:4]), " ..." if len(lb) > 4 else "") if len(lb) > 1 else "")])
    return out


def _zguns(s):
    """[[name, label]] every weapon of swat.guns the Zombies wall buys and box can sell (the gatling guns and the
    dynamite_02 of the story left out)."""
    try:
        names = list(gun_index(lambda a, n: s.game.read(a, n)))
    except Exception:                                           # noqa: BLE001
        return []
    skip = ("gatlinggun", "carlos_rifle", "dynamite_02", "rifle_testudine", "snakeoil")   # (the bottle: 2026-12-28)
    return [[n, zweapon_label(n)] for n in names if not n.startswith(skip)]


def apply_for_build(s, de, log):
    """The saved game modes put into the mod's files as a Build starts (2026-12-21, the user: "Save and apply" only
    saves now; "All changes should be applied once you build"). Nothing when the modes were never saved."""
    if not os.path.isfile(_path(de)):
        return
    d = load(de)
    try:   # (the zombie voice's newer moments' sounds, 2026-12-24)
        from . import zombievoice
        b = zombievoice.ensure_repoint(s)
        if b is not None:
            log("Zombie voice: bank %d's walking, running and idle lines pointed at its own sounds" % b)
    except Exception as ex:                                     # noqa: BLE001
        log("Zombie voice: its list not updated (%s)" % ex)
    log("Showdown game modes: applying the saved modes...")
    try:
        written = apply(s, de, d)
    except ModeError as ex:
        log("  Showdown game modes were NOT applied: %s" % ex)
        return
    files = [w for w in written if not w.startswith("(")]
    log("  %d file(s) written for the game modes" % len(files))
    for w in written:
        if w.startswith("("):
            log("  " + w.strip("()"))


def apply(s, de, d, label="Showdown game modes"):
    """Every file the modes need written (the mods folder / working disc, as the Studio's other editors do), and the
    recomp's files -> [written]."""
    from . import doorwork as DW
    written = []

    def read(arc, name):
        try:
            return DW._read(s, arc, name)
        except Exception:                                       # noqa: BLE001
            return None

    if not DW._xbox(s):
        for keeper in sorted({m["survival"].get("shopkeeper") for m in d["modes"]
                              if m["base"] == "survival" and m["survival"].get("shopkeeper")}):
            written += _bring_keeper(s, keeper, label)
    # (2026-12-22, the user: Cancel build never found a safe point -- this step, the levels with machines first among
    # them, ran a minute and more with none)
    stop = getattr(de, "_stop_point", None) or (lambda where="": None)
    stop("before the game modes' files")
    gun_files, own_guns, notes = {}, {}, []                      # (the uploaded weapon models, the Xbox's -- 2026-12-28)
    if DW._xbox(s):
        from . import gun_models
        gun_files, own_guns = gun_models.files(d["modes"], read, perk_models(de), notes)
        written += ["(%s)" % n for n in notes]
    files = game_files(d, read, zombie_maps(de), ps2=not DW._xbox(s), own_guns=own_guns)
    files.update({("SWAT.DAT", n): b for n, b in gun_files.items()})
    stop("before the game modes' files were written")
    for k, ((arc, f), b) in enumerate(sorted(files.items())):
        if k % 25 == 0:
            stop("while writing the game modes' files")
        if read(arc, f) != b:
            DW._put(s, arc, f, b, label, "showdown_modes")
            written.append("%s/%s" % (arc, f))
        if f.lower() == "swat.strtbl" and arc.upper().startswith("LVLS_") and DW._xbox(s):
            # a map's names in the mods folder's own copy as well (2026-12-25, the user: "I renamed +Old Pistol+ to +New
            # Pistol+ and it still says +Old Pistol+" -- the Xbox's copy had the name, the Mansion's built archive the
            # mods folder's: the names are the same on both consoles)
            try:
                md = DW._mods_dir(s, arc)
                mp = os.path.join(md, "swat.strtbl") if md else None
                if mp and os.path.isfile(mp) and open(mp, "rb").read() != b:
                    with open(mp, "wb") as fh:
                        fh.write(b)
                    written.append("%s/%s (mods folder copy)" % (arc, f))
            except Exception:                                   # noqa: BLE001
                pass
    written += _perk_icon_files(s, de, read, label)   # the perks' HUD pictures (2026-12-24)
    written += _shield_files(s, d, read, label)
    written += _power_files(s, d, zombie_maps(de), read, label)   # the cards, the trap, the box's light and bear
    written += _xbox_banks(s, d, label)
    stop("before the perk machines and Zombies pieces")
    try:
        notes = perk_props(s, de, d, read, label)
    except Exception as ex:                                     # noqa: BLE001
        notes = ["the perk machines were not put in (%s)" % ex]
    written += ["(%s)" % n for n in notes]
    stock = _stock_of(s, "FRONT.DAT") or read("FRONT.DAT", "mpmode.swui")
    if stock:
        ui = mpmode_swui(d, stock)
        for arc in ("FRONT.DAT", "SWAT.DAT"):
            if read(arc, "mpmode.swui") != ui:
                DW._put(s, arc, "mpmode.swui", ui, label, "showdown_modes")
                written.append("%s/mpmode.swui" % arc)
    try:
        from . import hookmods
        hookmods.write_xbox(de)
    except Exception:                                           # noqa: BLE001
        pass
    return written


# ---- the perk machines' models (2026-12-21, the user: "For the perk machines I have custom models I'd like to use. For
# now for testing, we can use some random props as placeholders"; the same on both consoles). Each machine is a model of
# the map's levels (lvl_<map>2 and lvl_<map>4) at its spot, with collision, put in as Import a model does
# (modeladd.add_to_level: the level's bundles on both consoles). What is there is kept in data_editor/
# survival_perk_props.json: a level is touched only when its machines change (its old ones deleted first).
PERK_PROPS = {"juggernog": "barrel_comp.mod", "doubletap": "crate1_comp.mod", "quickrevive": "crate2_comp.mod",
              "staminup": "barrelweapon.mod", "packapunch": "crate1_comp.mod", "speedcola": "crate2_comp.mod",
              "phdflopper": "barrel_comp.mod", "deadshot": "crate1_comp.mod", "mulekick": "barrelweapon.mod",
              "widowswine": "crate2_comp.mod", "phdslider": "barrel_comp.mod"}
PERK_PROPS_FILE = "survival_perk_props.json"
# the placeholder each kind of machine uses until a model of your own is uploaded (2026-12-23, the user: "Add placeholder
# object options for all perks. Make it so if you upload a model in it's place it overrides the placeholder instead"):
# SWAT.DAT props (their textures there too), picked per kind -- data_editor/survival_perk_placeholders.json {kind: file}
PERK_PLACEHOLDERS = [("barrel_comp.mod", "Barrel"), ("barrelweapon.mod", "Barrel of guns"), ("crate1_comp.mod", "Crate"),
                     ("crate2_comp.mod", "Crate (2)"), ("haybale15m_comp.mod", "Hay bale"), ("haybale2m_comp.mod",
                     "Hay bale (big)"), ("pillar2_comp.mod", "Pillar"), ("pillarnew_comp.mod", "Pillar (2)"),
                     ("table_comp.mod", "Table"), ("table2_comp.mod", "Table (2)"), ("resttable_comp.mod", "Rest table"),
                     ("sofa_comp.mod", "Sofa"), ("rock004_comp.mod", "Rock"), ("saguaro_comp.mod", "Cactus"),
                     ("jimstand_comp.mod", "Target stand"), ("door_comp.mod", "Door"), ("deerhead_comp.mod", "Deer head"),
                     ("cone_comp.mod", "Cone"), ("microprop_comp.mod", "Small prop"), ("lowshelter_comp.mod", "Low shelter")]
PERK_PLACEHOLDER_FILE = "survival_perk_placeholders.json"


def perk_placeholders(de):
    """{kind: placeholder file} as picked (a kind not in it: PERK_PROPS's)."""
    try:
        with open(os.path.join(de.home, PERK_PLACEHOLDER_FILE), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    ok = {f for f, _l in PERK_PLACEHOLDERS}
    return {k: v for k, v in (d.items() if isinstance(d, dict) else []) if k in PERK_IDS and v in ok}
# 2026-12-21, the user: "For the perk machines I want to take the models from Black Ops 3 which I have on my PC": a
# model of your own for each kind of machine ({kind: {file, payload: {mesh} | {native}, scale, turn, saved}}), the
# browser's reading of an .obj / .glb (as Import a model) -- used in place of the placeholder at every machine of it
PERK_MODELS_FILE = "survival_perk_models.json"


_PERK_MODELS_CACHE = {}


def perk_models(de):
    """{kind: model} the machines' own models -- read once while the file is unchanged (a whole Blender scene saved as
    one was 335 MB, read again for every level of a build)."""
    p = os.path.join(de.home, PERK_MODELS_FILE)
    try:
        st = os.stat(p)
    except OSError:
        return {}
    key = (p, st.st_mtime_ns, st.st_size)
    if key in _PERK_MODELS_CACHE:
        return copy.deepcopy(_PERK_MODELS_CACHE[key]) if st.st_size < (8 << 20) else _PERK_MODELS_CACHE[key]
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    d = d if isinstance(d, dict) else {}
    _PERK_MODELS_CACHE.clear()
    _PERK_MODELS_CACHE[key] = d
    return copy.deepcopy(d) if st.st_size < (8 << 20) else d


def perk_models_info(de):
    """{kind: {file, scale, turn, triangles}} for the editor."""
    out = {}
    for k, v in perk_models(de).items():
        mesh = (v.get("payload") or {}).get("mesh") or {}
        out[k] = dict(file=v.get("file"), scale=v.get("scale", 1.0), turn=v.get("turn", 0.0), lean=v.get("lean", 0.0),
                      up=v.get("up", 0.0), ahead=v.get("ahead", 0.0),
                      triangles=len(mesh.get("positions") or []) // 9 if mesh else None)
    return out


def post_sd_perk_model(handler, s, body):
    """Set (payload given), change (scale / turn) or take away (remove) a kind's own machine model."""
    import time as _time
    de = _de(s)
    kind = str(body.get("kind") or "")
    # (a Zombies map's door / debris has a model of the user's own too: "door_<map>_<n>" -- 2026-12-23, the user:
    # "door/debris ... have an attached model that plays an animation of floating up and disappearing or ... swing open")
    # (and a wall buy: "wall_<map>_<n>" -- 2026-12-24, the user: "the option ... to swap the model")
    # (and the shield, its build table and its three parts -- 2026-12-27, the user: "Each shield part added should allow for
    # an obj model to be used, as well as the full shield and build table")
    from . import shield_models as SH, gun_models as GM
    # (and a weapon, as it is or Pack-a-Punched: "gun_<weapon>" / "pgun_<weapon>" -- 2026-12-28)
    gun = GM.is_kind(kind)
    if gun and not body.get("remove"):
        try:
            if not GM.can(_reader(s), GM.weapon_of(kind)):
                return dict(ok=False, error_text="this weapon can't have a model of your own")
        except Exception as ex:                                 # noqa: BLE001
            return dict(ok=False, error_text="the game's weapons could not be read: %s" % ex)
    shield = kind in SH.OWN or gun
    if kind not in PERK_IDS and not shield and not re.match(r"^(door|wall)_[a-z0-9]{1,12}_\d{1,2}$", kind):
        return dict(ok=False, error_text="no perk %r" % kind)
    most = SH.OWN_MOST if shield else 100000
    d = perk_models(de)
    report = None
    if body.get("path"):   # an .obj on this PC: its objects listed, then the ones picked read with their pictures
        from . import objpath as OP
        try:
            if not body.get("objects"):
                return dict(ok=True, objects=[dict(name=n, triangles=t) for n, t in OP.objects(str(body["path"]))])
            mesh, report = OP.read(str(body["path"]), body["objects"])
        except OP.ObjError as ex:
            return dict(ok=False, error_text=str(ex))
        OP.centre_base(mesh)
        h = report["size"][1] or 1.0
        # a model drawn in inches / centimetres (Black Ops' are inches): made machine-sized (2.4 m) unless set
        scale = float(body["scale"]) if body.get("scale") is not None else (1.0 if 0.8 <= h <= 4.0 else 2.4 / h)
        if shield and body.get("scale") is None:
            scale = None                         # (the built-in one's size: below)
        body = dict(body, scale=scale, payload={"mesh": mesh},
                    file="%s (%s)" % (os.path.basename(str(body["path"])), ", ".join(body["objects"])[:80]))
    if body.get("payload") and (body["payload"].get("mesh") or {}).get("positions") is not None:
        n = len(body["payload"]["mesh"]["positions"]) // 9
        if body["payload"]["mesh"].get("indices"):
            n = max(n, len(body["payload"]["mesh"]["indices"]) // 3)
        if n > most:
            return dict(ok=False, error_text="%s triangles: too many for the game (at most %s for %s) -- "
                                             "use %s and pick only its own object"
                                             % ("{:,}".format(n), "{:,}".format(most), "a weapon" if gun else "a shield model" if shield else "a machine",
                                                "By path" if gun else "From a file on this PC"))
        if shield and not gun and n and body.get("scale") is None:
            p = body["payload"]["mesh"]["positions"]
            sc, lean = SH.own_start(kind, [max(p[k::3]) - min(p[k::3]) for k in range(3)])
            body = dict(body, scale=sc, lean=lean)
    if gun and body.get("payload"):              # (as big as the game's gun of its kind, its barrel ahead)
        try:
            t = int(body["fit"]) if str(body.get("fit")) in ("0", "1", "2", "3") else GM.own_type(_reader(s), GM.weapon_of(kind))
            sc, turn, lean = GM.start(body["payload"], _reader(s), t)
        except Exception as ex:                                 # noqa: BLE001
            return dict(ok=False, error_text="this model can't be used: %s" % ex)
        body = dict(body, scale=sc, turn=turn, lean=lean, fit=t)
    if body.get("placeholder") is not None:   # the placeholder prop picked (an uploaded model still goes first)
        ph = perk_placeholders(de)
        v = str(body["placeholder"])
        if v and v not in {f for f, _l in PERK_PLACEHOLDERS}:
            return dict(ok=False, error_text="no placeholder %r" % v)
        if v:
            ph[kind] = v
        else:
            ph.pop(kind, None)
        with open(os.path.join(de.home, PERK_PLACEHOLDER_FILE), "w", encoding="utf-8") as f:
            json.dump(ph, f, indent=1)
        return dict(ok=True, models=perk_models_info(de), placeholders=ph)
    if body.get("remove"):
        d.pop(kind, None)
    else:
        cur = d.get(kind) or {}
        if body.get("payload"):
            cur = dict(file=str(body.get("file") or "model"), payload=body["payload"])
            if gun:
                cur["fit"] = body["fit"]
            mats = (body["payload"].get("mesh") or {}).get("materials") or body["payload"].get("materials") or []
            bare = [str(m.get("name") or "?") for m in mats if isinstance(m, dict) and not (m.get("tex") or {}).get("rgba")]
            if bare:   # (2026-12-22: juggernogRev.mtl named a picture packed in the .blend -- no picture, said nothing)
                report = dict(report or {}, missing=bare)
        if not cur:
            return dict(ok=False, error_text="upload a model first")
        for key, low, high in (("scale", 0.0001 if shield else 0.01, 100.0), ("turn", -360.0, 360.0), ("lean", -360.0, 360.0),
                               ("up", -100.0, 100.0), ("ahead", -100.0, 100.0)):
            if body.get(key) is not None:
                cur[key] = max(low, min(high, float(body[key])))
        if shield:                              # (made once here: a model that can't be used is said now, not by a Build)
            try:
                SH.own_files(kind, cur, _reader(s))
            except Exception as ex:             # noqa: BLE001
                return dict(ok=False, error_text="%s: this model can't be used: %s" % ("The weapon" if gun else SH.OWN[kind][1], ex))
        cur["saved"] = _time.time()
        d[kind] = cur
    with open(os.path.join(de.home, PERK_MODELS_FILE), "w", encoding="utf-8") as f:
        json.dump(d, f)
    return dict(ok=True, models=perk_models_info(de), report=report)


# ---- Zombies maps (2026-12-21, the user: "zombies spawn in their own out of bounds areas and the zombies break down
# rebuildable barricades that award the player $10 for each board"). A map's barricades: data_editor/zombie_maps.json
# {map: {"barricades": [{"at": [x, y, z], "turn": degrees, "width": m, "boards": n}], "spawns": [[x, y, z] ...]}}.
# Each board is a CRACK of two states, as the game's breakable roofs and doors are: zone_crack01zb<b>k<k>_01 (the plank
# across the window, solid) and zone_crack02zb<b>k<k>_01 (the plank on the ground outside), with zb<b>k<k>.crk in the
# level; the AI sets a state by name (op1544(name, state)) and reads it (who0(37, name hash).crackstate).
ZOMBIE_MAPS_FILE = "zombie_maps.json"
PLANK_H, PLANK_T, PLANK_GAP, PLANK_LOW = 0.16, 0.04, 0.24, 0.35
WINDOW_SILL = 0.9   # a window barricade's sill (2026-12-23): a wall to this height under its boards, drawn, not solid --
                    # its zombies climb over it (zmb_wintrav), the AI walking them through
BOARD_CRK = ("NumLerpFrames\t10 \r\nNumSettleFrames\t0 \r\nSettleParticlesPerPoint\t0\r\nIsDynamicallyLit\t0 \r\n"
             "IsInfiniteRepeat\t1 \r\nStaysOpen\t0 \r\nState_1 {\r\nParticlesPerPoint\t0 \r\n}\r\n\r\n"
             "State_2 {\r\nParticlesPerPoint\t6 \r\n}\r\n\r\n")


def zombie_maps(de):
    try:
        with open(os.path.join(de.home, ZOMBIE_MAPS_FILE), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def zmap_key(archive):
    """The map a Showdown level is of: LVLS_M2/HNG2.DAT -> hng (None: not a Showdown level)."""
    m = re.match(r"(?i)^LVLS_M[24]/([A-Z0-9_]+?)[24]\.DAT$", str(archive or ""))
    return m.group(1).lower() if m else None


def link_groups(doors):
    """Linked doors / debris (2026-12-26, the user: "a single purchase on any 2 or more doors to also open a linked
    debris"): each door's "link" is its group's number, kept on the door itself -- so a door taken out or renumbered
    leaves the others' links right, and a link goes both ways and through every door of its group. Groups of one door
    are no group; the rest are numbered 1, 2, ... in the doors' order. -> {group: [door index, ...]}"""
    out = {}
    for i, dr in enumerate(doors):
        n = dr.get("link")
        if n:
            out.setdefault(n, []).append(i)
    groups = [v for v in out.values() if len(v) > 1]
    for dr in doors:
        dr.pop("link", None)
    for n, v in enumerate(groups, 1):
        for i in v:
            doors[i]["link"] = n
    return dict(enumerate(groups, 1))


def _zmap_clean(d):
    """A map's zombie objects as the editor sent them, checked: windows (barricades) and spawns."""
    def pt(v):
        if not isinstance(v, (list, tuple)) or len(v) != 3:
            raise ModeError("a point needs x, y and z")
        return [round(float(x), 3) for x in v]
    bars = []
    for b in (d.get("barricades") or [])[:16]:
        bars.append(dict(at=pt(b.get("at")), turn=round(float(b.get("turn") or 0.0), 1) % 360,
                         width=max(0.6, min(4.0, float(b.get("width") or 1.6))),
                         boards=max(1, min(8, int(b.get("boards") or 5))), window=bool(b.get("window")),
                         door=int(b["door"]) if str(b.get("door", "")).lstrip("-").isdigit() else -1,
                         # (no sill of ours: the map has its own broken door / wall drawn there, 2026-12-27)
                         **({"sill": False} if b.get("sill") is False else {}),
                         # (the opening's own size, metres from the window's point, how far onto the wall, and the floor the
                         # boards torn off lie on: 2026-12-27)
                         **{q: round(max(lo, min(hi, float(b[q]))), 3) for q, lo, hi in (("low", -2.0, 4.0), ("high", -1.0, 5.0),
                            ("out", -1.0, 1.0), ("over", 0.0, 0.5), ("floor", -3.0, 1.0)) if isinstance(b.get(q), (int, float))}))
    doors = []
    for dr in (d.get("doors") or [])[:ZMAX_DOORS]:
        doors.append(dict(at=pt(dr.get("at")), turn=round(float(dr.get("turn") or 0.0), 1) % 360,
                          kind="debris" if dr.get("kind") == "debris" else "door",
                          width=max(0.6, min(6.0, float(dr.get("width") or 2.0))),
                          height=max(0.6, min(4.0, float(dr.get("height") or 2.4))),
                          depth=max(0.05, min(3.0, float(dr.get("depth") or 0.3))),   # (its collision box, with a model)
                          **({"double": True} if dr.get("double") and dr.get("kind") != "debris" else {}),   # (two halves)
                          **({"inward": True} if dr.get("inward") and dr.get("kind") != "debris" else {}),   # (swings to its back)
                          # (2026-12-27) flip: the other way than it would; blast: dynamite blows it over, no swing;
                          # crouch: a low opening, gone through ducked
                          **{k: True for k in ("flip", "blast", "crouch") if dr.get(k) and dr.get("kind") != "debris"},
                          # (2026-12-27, the user: "the sun rays from the door need to go away when the door opens"): the level's
                          # own piece of that name is not drawn once this door is open
                          **({"hides": re.sub(r"[^A-Za-z0-9_]", "", str(dr["hides"]))[:60]} if dr.get("hides") else {}),
                          **({"link": int(dr["link"])} if str(dr.get("link") or "").isdigit() and int(dr["link"]) > 0 else {}),
                          price=max(0, min(99999, int(dr.get("price") if dr.get("price") is not None else 750)))))
    link_groups(doors)
    for b, raw in zip(bars, (d.get("barricades") or [])[:16]):   # a window behind a door: its zombies once it is open
        k = int(raw.get("door", -1)) if raw.get("door") is not None else -1
        b["door"] = k if 0 <= k < len(doors) else -1
    spawns = []
    for sp in (d.get("spawns") or [])[:32]:
        w = int(sp.get("window", -1)) if sp.get("window") is not None else -1
        spawns.append(dict(at=pt(sp.get("at")), window=w if 0 <= w < len(bars) else -1))
    walls = []
    for wb in (d.get("walls") or [])[:ZMAX_WALLS]:
        w = dict(at=pt(wb.get("at")), turn=round(float(wb.get("turn") or 0.0), 1) % 360,
                 weapon=str(wb.get("weapon") or "six_shooter").lower()[:40],
                 price=max(0, min(99999, int(wb.get("price") if wb.get("price") is not None else 500))),
                 ammo=max(0, min(99999, int(wb.get("ammo") if wb.get("ammo") is not None else 250))),
                 cartridges=max(1, min(999, int(wb.get("cartridges") or 40))))
        # what ammo for its Pack-a-Punched one costs there (2026-12-28; $2,500 unless set)
        if wb.get("pap") is not None and int(wb["pap"]) != WALL_PAP:
            w["pap"] = max(0, min(99999, int(wb["pap"])))
        # its board's size (2026-12-24: a model of the user's own is fitted to it) -- kept only when set, so a wall buy
        # saved before is the same piece to the build (not made again)
        for k, dflt, hi in (("width", WALL_W, 4.0), ("height", WALL_H, 3.0)):
            if wb.get(k) is not None and abs(float(wb[k]) - dflt) > 1e-3:
                w[k] = round(max(0.2, min(hi, float(wb[k]))), 3)
        walls.append(w)
    # (start: a match can begin with it there -- 2026-12-28, several boxes, one in use at a time)
    boxes = [dict(at=pt(bx.get("at")), turn=round(float(bx.get("turn") or 0.0), 1) % 360, **({"start": True} if bx.get("start") else {}))
             for bx in (d.get("boxes") or [])[:ZMAX_BOXES]]
    # the shield's build table and its three parts (2026-12-27): drawn by the game itself, nothing of them in the level
    shield = {k: [dict(at=pt(q.get("at")), turn=round(float(q.get("turn") or 0.0), 1) % 360) for q in (d.get(k) or [])[:most]]
              for k, most in (("shield_tables", ZMAX_SHIELD_TABLES), ("shield_parts", 3))}
    traps = [trap_of(dict(q, at=pt(q.get("at")))) for q in (d.get("traps") or [])[:ZMAX_TRAPS] if isinstance(q, dict)]
    amb = []
    for az in (d.get("ambience") or [])[:ZMAX_AMB]:   # (ambience zones, 2026-12-24)
        a = dict(at=pt(az.get("at")), radius=max(0.5, min(200.0, float(az.get("radius") or 8.0))),
                 sound=re.sub(r"[^\w\-]", "", str(az.get("sound") or ""))[:40])
        # a box zone (2026-12-24, the user: "I want to be able to make them be cubes"): its full sizes x, y, z in metres
        # and its turn about the up axis; its radius half the largest size (for a reader of balls only)
        if az.get("shape") == "box":
            sz = az.get("size") if isinstance(az.get("size"), (list, tuple)) and len(az.get("size")) == 3 \
                else [a["radius"] * 2] * 3
            a["shape"] = "box"
            a["size"] = [round(max(0.5, min(400.0, float(v or 0.5))), 3) for v in sz]
            a["turn"] = round(float(az.get("turn") or 0.0), 1) % 360
            a["radius"] = round(max(0.5, min(200.0, max(a["size"]) / 2)), 3)
        # (a ball: no shape key -- the zones saved before stay the same)
        amb.append(a)
    # the climbs (2026-12-24, the user: "if they can't pathfind to the player, pathfind to a spline that goes from the
    # ground up to the floor the player is on ... a quick jump ... that perfectly lands them on the platform"): a bottom
    # point on the lower floor, a top point on the upper one
    climbs = [dict(at=pt(c.get("at")), to=pt(c.get("to")), **({"vault": True} if c.get("vault") else {}))
              for c in (d.get("climbs") or [])[:ZMAX_CLIMBS]
              if isinstance(c, dict)]
    # the ladders (2026-12-27, the user: "make the ladder climbable to the roof ... make it an instant teleport, for $500 to
    # climb"): the spots at its foot first, the roof's last, one price, the name its prompt says
    ladders = []
    for ld in (d.get("ladders") or [])[:ZMAX_LADDERS]:
        sp = [dict(at=pt(q.get("at")), turn=round(float(q.get("turn") or 0.0), 1) % 360)
              for q in (ld.get("spots") or [])[:ZMAX_LADDER_SPOTS] if isinstance(q, dict)]
        if len(sp) > 1:
            ladders.append(dict(name=" ".join(re.sub(r"[^\w \-'.]", "", str(ld.get("name") or "").replace("_", " ")).split())[:30] or "the roof",
                                price=max(0, min(99999, int(ld.get("price") if ld.get("price") is not None else 500))),
                                spots=sp, **({"cool": ladder_cool(ld)} if ladder_cool(ld) != LADDER_COOL else {})))
    # [x, y, z, facing] and, behind a door (2026-12-25, the user: "some spawns not being active until you've opened a
    # debris or door"), that door's number fifth
    # -- and, not just popping in, how a zombie comes in there sixth ("ground" / "clip:<clip>"; the fifth -1 with no door):
    # see spawn_way
    opens = [[round(float(x), 3) for x in q[:4]] + ([0.0] if len(q) == 3 else [])
             + ([int(q[4])] if len(q) > 4 and isinstance(q[4], (int, float)) and int(q[4]) >= 0 else [-1] if spawn_way(q) else [])
             + ([spawn_way(q)] if spawn_way(q) else [])
             for q in (d.get("open_spawns") or [])[:OPEN_SPAWNS_MAX]
             if isinstance(q, (list, tuple)) and len(q) >= 3]   # (spread over the open ground, 2026-12-24)
    # its windows' glows [x, y, z, outdoors x, outdoors z] (2026-12-26, the user: "The glow effect in the windows ... should
    # only be seen inside"): not drawn by the Xbox game from outdoors
    glow = [[round(float(x), 3) for x in q] for q in (d.get("glow") or [])[:64] if isinstance(q, (list, tuple)) and len(q) == 5]
    return dict(barricades=bars, spawns=spawns, doors=doors, walls=walls, boxes=boxes, ambience=amb, open_spawns=opens,
                climbs=climbs, **({"ladders": ladders} if ladders else {}), **({"traps": traps} if traps else {}),
                **({"ending": ending_of(d.get("ending"))} if ending_of(d.get("ending")) else {}),
                **{k: v for k, v in shield.items() if v}, **({"glow": glow} if glow else {}))


# (doors 12 until 2026-12-26, the user: "Most doors will be buyable")
# (wall buys 8, boxes 4, climbs and vaults 32 until 2026-12-28, the user: "Increase cap of wall buys, mystery box weapons, and
# climb/vault trigger amounts")
ZMAX_DOORS, ZMAX_WALLS, ZMAX_BOXES, ZMAX_AMB, ZMAX_CLIMBS = 32, 32, 16, 16, 128
ZMAX_BOX_WEAPONS = 96   # (as many weapons as the Xbox game's table can hold)
WALL_PAP = 2500
ZMAX_SHIELD_TABLES = 4
ZMAX_LADDERS, ZMAX_LADDER_SPOTS = 8, 8
LADDER_COOL = 10.0   # seconds a ladder rests after a use (2026-12-29)
WALL_W, WALL_H = 1.1, 0.55   # a wall buy's chalk board (the Zombie Test map's), width x height
ZPIECES = ("barricades", "spawns", "doors", "walls", "boxes", "ambience", "open_spawns", "climbs",
           "shield_tables", "shield_parts", "ladders", "traps", "ending")
AMB_ID = 123   # an ambience sound's music ID in the stream lists: no stream of the game has it (used: 0-77, 124-126)


# a gatling trap (2026-12-28, the user: "place a gatling gun on the balcony ... that is considered a "Trap", when bought ...
# automatically shoot zombies in the courtyard for 60 seconds and has a cooldown timer of 2 minutes"): its foot, where it faces,
# what it costs, how long it shoots, how long it then rests, how far (m) and how far to each side (degrees), the health each of its
# bullets takes (2026-12-28, the user: "it should shoot real bullets with a set damage output"; hits, the shots a zombie took: before that)
ZMAX_TRAPS = 4
TRAP_DEFAULT = dict(price=(1000, 0, 99999), secs=(60, 1, 600), cool=(120, 0, 3600), range=(45, 3, 150), arc=(80, 5, 180), hits=(8, 1, 30),
                    damage=(75, 1, 100000))


# the buyable ending (2026-12-28, the user: "I want to add a buyable ending option for Zombies. I want to set the train engine as
# the point where you can pay $250,000 to escape and win the game"): one a map
ENDING_PRICE, ENDING_REACH, ENDING_LABEL = 250000, 3.5, "Escape on the Train"


def ending_of(q):
    """A map's buyable ending as kept and as the game's line has it ({at, turn, price, reach, label}), or None."""
    if not isinstance(q, dict) or not isinstance(q.get("at"), (list, tuple)) or len(q["at"]) < 3:
        return None
    label = " ".join(re.sub(r"[^\w \-'!.,&]", "", str(q.get("label") or "").replace("_", " ")).split())[:40]
    # (the doors shut for the boss fight, from 0 -- none: no key)
    doors = sorted({int(x) for x in q.get("doors") or [] if isinstance(x, (int, float)) and 0 <= x < ZMAX_DOORS}) \
        if isinstance(q.get("doors"), (list, tuple)) else []
    return dict(at=[round(float(v), 3) for v in q["at"][:3]], turn=round(float(q.get("turn") or 0.0), 1) % 360,
                price=int(round(_num(q.get("price"), ENDING_PRICE, 0, 9999999))), reach=_num(q.get("reach"), ENDING_REACH, 1, 15),
                label=label.encode("latin-1", "ignore").decode("latin-1") or ENDING_LABEL, boss=boss_of(q),
                **({"doors": doors} if doors else {}))


# the boss fight before the escape (2026-12-28, the user: "add a dead Pig Josh model by the train, and when you buy the ending I want it
# to trigger a bossfight ... his dynamite barrier to be on a cooldown of 5 seconds ... summon fidgets as well (up to 20 per spawn) ...
# a cooldown of around 30 seconds to 1 and a half minutes"): {key: (default, least, most)}
BOSS_DEFAULT = dict(health=(4000, 1, 9999999), per_round=(1000, 0, 999999), cap=(40, 0, 999), per_player=(50, 0, 500), speed=(110, 20, 300), hit=(15, 0, 9999),
                    cool=(5, 1, 120), blast=(30, 0, 9999), reach=(4.5, 1, 15), helpers=(20, 0, 20), every=(30, 5, 600), every_to=(90, 5, 600),
                    ammo_price=(10000, 1, 9999999))   # (the Ammomatic he lies on: every weapon filled)
BOSS_ID, BOSS_TYPE, BOSS_NAME, BOSS_AWAY = "bossfight", "pgj", "Pig Josh", 4.5


def boss_of(q):
    """An ending's boss fight as kept: {on, at, turn, helper, health ...} (on with nothing set; at: the body's place, in front of the
    ending's sign when it has none of its own)."""
    b = q.get("boss") if isinstance(q.get("boss"), dict) else {}
    out = dict(on=b.get("on") is not False, ammo=b.get("ammo") is not False)
    for k, (dflt, low, high) in BOSS_DEFAULT.items():
        v = _num(b.get(k), dflt, low, high)
        out[k] = round(v, 2) if k == "reach" else int(round(v))
    out["every_to"] = max(out["every"], out["every_to"])
    out["helper"] = re.sub(r"[^\w\-]", "", str(b.get("helper") or ""))[:24]
    at, turn = b.get("at"), float(q.get("turn") or 0.0)
    if isinstance(at, (list, tuple)) and len(at) >= 3:
        out["at"] = [round(float(v), 3) for v in at[:3]]
    else:
        a = math.radians(turn)
        out["at"] = [round(float(q["at"][0]) + BOSS_AWAY * math.sin(a), 3), round(float(q["at"][1]), 3), round(float(q["at"][2]) + BOSS_AWAY * math.cos(a), 3)]
    out["turn"] = round(float(b.get("turn") if b.get("turn") not in (None, "") else turn + 90), 1) % 360
    return out


def boss_voice(sv):
    """The boss's voice lines as the mode keeps them: sv["boss_kind"]["voice"] = {event: [line]} as an enemy kind's, and "shout", his
    shout in his scene (2026-12-29, the user: "Add him to the list of enemies in the Showdown settings so I can change his voice lines
    there") -- apart from sv["enemies"], so no round can call him."""
    k = sv.get("boss_kind") if isinstance(sv.get("boss_kind"), dict) else {}
    return k.get("voice") if isinstance(k.get("voice"), dict) else {}


BOSS_SETS = dict(health=(1, 9999999), speed=(20, 300), hit=(0, 9999))   # (set on the Enemies page: over the ending's own)


def boss_sets(sv):
    """What is set for the boss on the Enemies page (2026-12-31, the user: "show the rest of the settings that the rest of the enemies
    have"), as an enemy kind's keys; only what was set. No crawler, no limb off: a shot that takes his head would end the fight."""
    k = sv.get("boss_kind") if isinstance(sv.get("boss_kind"), dict) else {}
    out = {}
    for q, (low, high) in dict(BOSS_SETS, reward=(0, 9999999)).items():
        v = _num(k.get(q), None, low, high)
        if v is not None:
            out[q] = int(round(v))
    for q in ("stunned", "stun_player", "ignore_weapon_stun", "insta_killed"):
        if isinstance(k.get(q), bool):
            out[q] = k[q]
    if stun_player_pct(k) >= 0:
        out["stun_player_pct"] = stun_player_pct(k)
    if isinstance(k.get("flinch"), (list, tuple)) and len(k["flinch"]) == 4:
        out["flinch"] = list(k["flinch"])
    looks = [int(x) for x in (k.get("looks") or []) if str(x).isdigit() and 0 <= int(x) <= ZOMBIE_LOOKS[-1]] if isinstance(k.get("looks"), (list, tuple)) else []
    if looks:
        out["looks"] = looks
    if isinstance(k.get("anims"), dict) and any(k["anims"].values()):
        out["anims"] = {g: c for g, c in k["anims"].items() if c}
    return out


def boss_shout(sv, codes_of):
    """(bank, line) of his shout, None for none picked. codes_of(): {stream: its code}."""
    for v in boss_voice(sv).get(BOSS_SHOUT) or []:
        if not isinstance(v, dict):
            continue
        if v.get("bank") not in (None, ""):
            try:
                return int(v["bank"]), int(v["code"])
            except (KeyError, TypeError, ValueError):
                continue
        c = codes_of().get(str(v.get("name") or "").lower())
        if c is not None:
            return VOICE_BANK, c
    return None


def map_bosses(sv, zmaps):
    """[(map, its ending's boss)] of a Zombies mode's maps that have one switched on."""
    out = []
    for mp in (sv.get("maps") or []) if sv.get("zombies") else []:
        q = ending_of(((zmaps or {}).get(mp) or {}).get("ending"))
        if q and q["boss"]["on"]:
            out.append((mp, dict(q["boss"], **{k: v for k, v in boss_sets(sv).items() if k in BOSS_SETS})))
    return out


def boss_helper(sv, b):
    """The kind he calls in: the ending's own pick, else the special rounds', else a fidget (mdg), else the first running one."""
    kinds = [e for e in sv.get("enemies") or [] if (AI.get(e.get("ai")) or {}).get("melee") and e.get("id") != BOSS_ID]
    ids = [e["id"] for e in kinds]
    sp = special_round(sv)
    picks = [b.get("helper")] + list((sp or {}).get("kinds") or []) + [e["id"] for e in kinds if str(e.get("type")).lower() == "mdg"]
    return next((k for k in picks if k in ids), ids[0] if ids else "")


def _twin_voice(sv):
    """The boss's voice as his kind's own. A shout from a bank the mode's other kinds bring with them is left to the game's line
    (zbossvoice): as a pick of his kind it would make that bank his whole sound set, his grunts and steps too (2026-12-30)."""
    v = copy.deepcopy(boss_voice(sv))
    b = [x.get("bank") for x in v.get(BOSS_SHOUT) or [] if isinstance(x, dict)]
    if b and b[0] not in (None, "") and int(b[0]) in {x for e in sv.get("enemies") or [] if e.get("id") != BOSS_ID for x in kind_banks(e)}:
        v.pop(BOSS_SHOUT)
    return {k: x for k, x in v.items() if x}


def boss_twin(d):
    """The boss of each mode's endings as one more kind of enemy, in no round (the game code calls him in): his own character, run, punches
    and voice, never a crawler, no limb off; no stagger and not killed at once by Insta-Kill unless the Enemies page says so."""
    if not any((m.get("survival") or {}).get("_boss") for m in d.get("modes") or [] if m.get("base") == "survival"):
        return d
    d = copy.deepcopy(d)
    for m in d["modes"]:
        sv = m.get("survival") if m.get("base") == "survival" else None
        b = (sv or {}).get("_boss")
        if not b or any(e.get("id") == BOSS_ID for e in sv["enemies"]):
            continue
        own = boss_sets(sv)
        e = dict(id=BOSS_ID, name=BOSS_NAME, type=BOSS_TYPE, ai="zombie_run", weapon="none", fire="nofire",
                 accuracy="AccuracyTbl_med", reward=0, at_once=1, health=b["health"], speed=b["speed"], hit=b["hit"],
                 looks=[ZOMBIE_LOOK], can_crawl=False, can_dismember=False, stunned=False, stun_player=False,
                 flinch=[0, 0, 0, 0], ignore_weapon_stun=True, insta_killed=False, own_moves=True,
                 **({"voice": _twin_voice(sv)} if _twin_voice(sv) else {}))
        if own.get("stunned") and "flinch" not in own:
            e.pop("flinch")                                              # ("a shot staggers him": not held at 0 % by the default)
        e.update({k: v for k, v in own.items() if k != "anims"})
        e["anims"] = dict({"run": "pgj_for_run", "walk": "pgj_for_wlk"}, **own.get("anims", {}))
        sv["enemies"].append(e)
    return d


def ladder_cool(ld):
    return round(_num(ld.get("cool"), LADDER_COOL, 0, 3600), 1)


def trap_of(q):
    """A trap as kept and as the game's line has it."""
    at = [round(float(v), 3) for v in (q.get("at") or (0, 0, 0))[:3]]
    out = dict(at=at, turn=round(float(q.get("turn") or 0.0), 1) % 360)
    for k, (dflt, low, high) in TRAP_DEFAULT.items():
        out[k] = int(round(_num(q.get(k), dflt, low, high)))
    return out


def fire_rules(mp, zm):
    """A map's burning places (zombie_maps.json "fires": [x, y, z, size, kind]) as the game's lines, one a fire; the
    effects' own files are in the map's archive."""
    out = []
    for q in zm.get("fires") or []:
        try:
            x, y, z = (float(v) for v in q[:3])
            size = float(q[3]) if len(q) > 3 and q[3] is not None else 1.0
        except (TypeError, ValueError):
            continue
        out.append("zfire %s %.3f %.3f %.3f sv_wreck_fire%d" % (mp.lower(), x, y, z, 2 if size >= 1.2 else 1))
    return out


def post_zmap_get(handler, s, body):
    key = zmap_key(body.get("archive"))
    if not key:
        return dict(ok=False, error_text="not a Showdown level")
    de = _de(s)
    zm = zombie_maps(de).get(key) or {}
    # which doors / wall buys have a model of the user's own ("door_<map>_<n>", "wall_<map>_<n>")
    own = sorted(k for k in perk_models(de) if re.match(r"^(door|wall)_%s_\d{1,2}$" % re.escape(key), k))
    return dict(ok=True, key=key, map={k: zm.get(k) or (None if k == "ending" else []) for k in ZPIECES}, own=own)


def post_sd_perk_spots(handler, s, body):
    """{archive}: every Zombies mode's perk machines on that map -- [{mode, i, kind, label, at, own}] (own: a spot set
    for this map; else the one the build picks) -- for the 3D editor (2026-12-23, the user: "Show in 3D Editor" for
    the perks and the mystery box)."""
    key = zmap_key(body.get("archive"))
    if not key:
        return dict(ok=False, error_text="not a Showdown level")
    de = _de(s)
    d = load(de)
    read = _reader(s)
    names = {p[0]: p[1] for p in PERKS}
    # where each machine's model was last put by a Build (survival_perk_props.json): the 3D editor moves and turns the
    # model from there to the spot as it is now, so it stays with its machine until the next Build (2026-12-23)
    try:
        built = json.load(open(os.path.join(de.home, PERK_PROPS_FILE), encoding="utf-8"))
        built = (built.get(str(body.get("archive") or "").upper()) or {}).get("want") or {}
    except (OSError, ValueError, AttributeError):
        built = {}
    out = []
    for mi, m in enumerate(d.get("modes") or []):
        sv = m.get("survival") or {}
        if m.get("base") != "survival" or not sv.get("zombies") or key not in (sv.get("maps") or []):
            continue
        for i, (k, at) in enumerate(zip(sv.get("perks") or [], perk_spots(sv, key, read))):
            own = (k.get("at") or {}).get(key)
            b = built.get("%s_%s_%d" % (_prefix(m), k.get("kind"), i))
            baked = None
            if isinstance(b, list) and len(b) >= 4:
                baked = [float(b[1]), float(b[2]), float(b[3]),
                         float(b[4]) if len(b) > 4 and isinstance(b[4], (int, float)) else 0.0]
            out.append(dict(mode=mi, mode_name=m.get("name"), i=i, kind=k.get("kind"),
                            label=names.get(k.get("kind"), k.get("kind")), at=list(at) if at else None,
                            own=isinstance(own, (list, tuple)), turn=float((k.get("turn") or {}).get(key) or 0.0),
                            baked=baked))
    return dict(ok=True, key=key, perks=out)


def post_sd_perk_spot_set(handler, s, body):
    """{archive, mode, i, at ([x, y, z] or None: back to a picked one)}: a perk machine's spot on that map."""
    key = zmap_key(body.get("archive"))
    de = _de(s)
    d = load(de)
    try:
        k = d["modes"][int(body.get("mode"))]["survival"]["perks"][int(body.get("i"))]
    except (KeyError, IndexError, TypeError, ValueError):
        return dict(ok=False, error_text="no such perk machine")
    at = body.get("at")
    k["at"] = dict(k.get("at") or {})
    if body.get("turn") is not None:   # its turn on this map (the 3D editor's Rotate, 2026-12-23)
        k["turn"] = dict(k.get("turn") or {})
        k["turn"][key] = round(float(body["turn"]) % 360.0, 1)
        if at is None and key in k["at"]:
            at = k["at"][key]
    if at is None:
        k["at"].pop(key, None)
    else:
        k["at"][key] = [round(float(v), 3) for v in at[:3]]
    try:
        save(de, d)
    except ModeError as ex:
        return dict(ok=False, error_text=str(ex))
    return post_sd_perk_spots(handler, s, body)


def post_sd_anim_names(handler, s, body):
    """{clips: [name], own: [name], rise: [the climbs out of the ground, for a spawn's own clip], slots: [[group, label, [slot]]], rep: {slot: clip}}: the animations a kind can be
    given (SWAT.DAT's .anim files and the Studio's own zombie clips) and, for body.type, its character's own picks."""
    from . import zombie_swing_blob as _ZS
    names = set()
    try:
        names = {e.name[:-5] for e in s.disc.archive("SWAT.DAT").entries if e.name.lower().endswith(".anim")}
    except Exception:                                           # noqa: BLE001
        pass
    own = sorted(n[:-5] for n in _ZS.clips() if n.endswith(".anim"))
    rep = {}
    t = str(body.get("type") or "").lower()
    if re.fullmatch(r"[\w\-]+", t):
        try:
            text = s.disc.archive("SWAT.DAT").read(t + ".rep").decode("latin-1")
            want = {x for _g, _l, sl in ANIM_SLOTS for x in sl}
            for m in re.finditer(r"(?m)^(_\w+)[ \t]+(\S+)", text):
                if m.group(1) in want:
                    rep[m.group(1)] = m.group(2)
        except Exception:                                       # noqa: BLE001
            pass
    return dict(ok=True, clips=sorted(names - set(own)), own=own, rise=sorted(n[:-5] for n in rise_clips()),
                slots=[[g, l, list(sl)] for g, l, sl in ANIM_SLOTS], rep=rep)


def post_sd_perk_remove(handler, s, body):
    """{archive, mode, i}: a perk machine taken out of its mode (the 3D editor's Delete, 2026-12-23); the next Build
    takes it out of the levels."""
    de = _de(s)
    d = load(de)
    try:
        perks = d["modes"][int(body.get("mode"))]["survival"]["perks"]
        perks.pop(int(body.get("i")))
    except (KeyError, IndexError, TypeError, ValueError):
        return dict(ok=False, error_text="no such perk machine")
    try:
        save(de, d)
    except ModeError as ex:
        return dict(ok=False, error_text=str(ex))
    return post_sd_perk_spots(handler, s, body)


def post_zmap_set(handler, s, body):
    """A Showdown map's zombie windows and spawns saved (data_editor/zombie_maps.json); the next Build puts the
    windows' boards in (Zombies modes only)."""
    de = _de(s)
    key = zmap_key(body.get("archive"))
    if not key:
        return dict(ok=False, error_text="not a Showdown level")
    try:
        clean = _zmap_clean(body.get("map") or {})
    except (ModeError, TypeError, ValueError) as ex:
        return dict(ok=False, error_text=str(ex))
    # doors / wall buys taken out since the last save (2026-12-26): the models of the user's own are named by number
    # ("door_<map>_<n>"), so those of the later ones move down with them
    gone = [(str(g[0]), int(g[1])) for g in body.get("gone") or []
            if isinstance(g, (list, tuple)) and len(g) == 2 and g[0] in ("door", "wall") and str(g[1]).isdigit()]
    if gone:
        _own_models_shift(de, key, gone)
    d = zombie_maps(de)
    if "glow" not in (body.get("map") or {}) and (d.get(key) or {}).get("glow"):   # (the editor does not send them)
        clean["glow"] = d[key]["glow"]
    if (d.get(key) or {}).get("fires"):   # (its burning places: no editor for them, kept as they are, 2026-12-27)
        clean["fires"] = d[key]["fires"]
    if clean.get("fires") or any(clean.get(k) for k in ZPIECES):
        d[key] = clean
    else:
        d.pop(key, None)
    with open(os.path.join(de.home, ZOMBIE_MAPS_FILE), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    own = sorted(k for k in perk_models(de) if re.match(r"^(door|wall)_%s_\d{1,2}$" % re.escape(key), k))
    return dict(ok=True, key=key, map=clean, own=own)


def _own_models_shift(de, key, gone):
    """The own models of map key's doors / wall buys after the pieces `gone` [(kind, number), ...] (in that order) went."""
    d = perk_models(de)
    new = dict(d)
    for kind, n in gone:
        moved = {}
        for k, v in new.items():
            m = re.match(r"^%s_%s_(\d{1,2})$" % (kind, re.escape(key)), k)
            i = int(m.group(1)) if m else -1
            if i == n:
                continue
            moved["%s_%s_%d" % (kind, key, i - 1) if i > n else k] = v
        new = moved
    if list(new) != list(d):
        with open(os.path.join(de.home, PERK_MODELS_FILE), "w", encoding="utf-8") as f:
            json.dump(new, f)


def board_zone(b, k, state=1):
    return "zone_crack%02dzb%dk%d_01" % (state, b, k)


def door_zone(i, state=1):
    return "zone_crack%02dzd%02d_01" % (state, i)


# the zombies at the windows (game code: src/game/survival.cpp, the PS2's survival.c): a zombie of a Zombies mode is
# called in with its window's cue (ZCUE % b) at that window's spawns (aisp group ZSPAWN % b), walks to the window's
# outside, swings at the boards while the director tears them off one by one (its keeper does the crack's state), and on
# ZCRAWL goes through to the inside and attacks. A player inside holds X / Square to put a board back ($10).
ZCUE, ZSPAWN, ZCRAWL = "SvZCue_%s_%d", "SvZSpawn%d", "SvZCrawl"   # ZCUE % (map, window)
ZKEEP = "SvZKeep"   # the keeper's own spawn spot (not on a window's)
ZCRAWLIN = "SvZCrawlIn"   # crawlers' way in: out of sight beside the keeper's (the game code moves them where they go)
ZOUT, ZIN = "SvZOut%d", "SvZIn%d"               # a window's outside / inside point: a one-point group of the map's .aisp
ZTEAR, ZFIX = "SvZTear%d_%d", "SvZFix%d_%d"
ZOPEN, ZSHUT = "SvZOpen%d", "SvZShut%d"          # a door / debris cleared, put back (Restart Level)
ZW_OUT, ZW_IN = 1.3, 1.5                         # the window's outside / inside points, metres from it


def zw_points(bar):
    """(outside, inside) points of a window: along its facing (outside = where its zombies come from)."""
    import math as _m
    a = _m.radians(float(bar.get("turn") or 0.0))
    x, y, z = (float(v) for v in bar["at"])
    return ((x + _m.sin(a) * ZW_OUT, y, z + _m.cos(a) * ZW_OUT), (x - _m.sin(a) * ZW_IN, y, z - _m.cos(a) * ZW_IN))


def zombie_windows(m, zmaps):
    """{map: [window, ...]} a Zombies mode's windows on each of its maps (none for another mode)."""
    sv = m.get("survival") if m.get("base") == "survival" else None
    if not isinstance(sv, dict) or not sv.get("zombies"):
        return {}
    out = {}
    for mp in sv.get("maps") or []:
        bars = [b for b in ((zmaps or {}).get(mp) or {}).get("barricades") or [] if isinstance(b, dict) and b.get("at")]
        if bars:
            out[mp] = bars
    return out


def gun_index(read):
    """{swat.guns name (lower case): its index} -- a weapon's number as the game gives it (a player's owned flags)."""
    from . import guns
    try:
        raw = read("SWAT.DAT", "swat.guns") if read is not None else None
    except Exception:                                           # noqa: BLE001
        raw = None
    return {w.name.lower(): i for i, w in enumerate(guns.parse(raw))} if raw else {}


def zweapon_label(name):
    """A weapon's name for the Zombies prompts: Widowmaker, Twelve Guage+ (the upgraded one), at most 16 letters."""
    n = str(name).lower()
    up = n.endswith("_u")
    lb = weapon_label(n[:-2] if up else n).replace("_", " ")
    return (lb[:15] + "+") if up else lb[:16]


def _zbuy(m, zmaps, read):
    """(walls [(map, wall, index, label)], boxes [(map, box)], box price, box weapons [(index, label)]) of a Zombies
    mode: the wall buys and mystery boxes on its maps, with the weapons' numbers."""
    sv = m.get("survival") if m.get("base") == "survival" else None
    if not isinstance(sv, dict) or not sv.get("zombies"):
        return [], [], 0, []
    idx = gun_index(read)
    walls, boxes = [], []
    for mp in sv.get("maps") or []:
        zm = (zmaps or {}).get(mp) or {}
        for wb in (zm.get("walls") or [])[:ZMAX_WALLS]:
            if isinstance(wb, dict) and wb.get("at") and wb.get("weapon", "").lower() in idx:
                walls.append((mp, wb, idx[wb["weapon"].lower()], zweapon_label(wb["weapon"])))
        for bx in (zm.get("boxes") or [])[:ZMAX_BOXES]:
            if isinstance(bx, dict) and bx.get("at"):
                boxes.append((mp, bx))
    wts = sv.get("box_weights") or {}

    def weight(w):
        try:
            return max(0, min(999, int(wts.get(w, 10))))
        except (TypeError, ValueError):
            return 10
    def per(key, w, dflt, lo, hi):   # (2026-12-24, the user: the box's "Cartridges and 'From Round' settings")
        try:
            return max(lo, min(hi, int((sv.get(key) or {}).get(w, dflt))))
        except (TypeError, ValueError):
            return dflt
    weapons = [(idx[w.lower()], zweapon_label(w), weight(w), per("box_cartridges", w, BOX_CARTRIDGES, 1, 1020),
                per("box_from", w, 1, 1, 63))
               for w in (sv.get("box_weapons") or BOX_WEAPONS) if str(w).lower() in idx and weight(w) > 0][:ZMAX_BOX_WEAPONS]   # (96 on the Xbox -- the user wants ~50, 2026-12-23;
    # the PS2's table holds 16: _ps2_zomb takes the first 16)
    return walls, boxes, int(sv.get("box_price") if sv.get("box_price") is not None else BOX_PRICE), weapons


def box_rules(sv):
    """(the chance in % that a spin sends the mystery box to another of its places, its light 0 / 1) -- 2026-12-28."""
    return int(_num(sv.get("box_move"), 15, 0, 100)), int(sv.get("box_beam") is not False)


def _zbuy_lines(m, zmaps, read):
    walls, boxes, price, weapons = _zbuy(m, zmaps, read)
    # the prompts' names as the game shows the weapon in the HUD (a renamed one's too, 2026-12-27), else the plain one
    shown = game_weapon_names(read) if walls or weapons else {}
    by_index = {i: n for n, i in gun_index(read).items()} if shown else {}

    def named(i, label):
        return re.sub(r"[:,]", "", _prompt_word(shown.get(by_index.get(i, ""), "")))[:28] or label.replace(" ", "_")
    out = []   # (zboxcfg's weapons: index:name:weight:cartridges:from round)
    for mp, wb, i, label in walls:
        out.append("zwall %s %.3f %.3f %.3f %d %d %d %d %s %d" % (mp, wb["at"][0], wb["at"][1], wb["at"][2], i,
                                                             int(wb.get("price") or 0), int(wb.get("ammo") or 0),
                                                             int(wb.get("cartridges") or 40), named(i, label),
                                                             int(wb["pap"]) if wb.get("pap") is not None else WALL_PAP))
    for mp, bx in boxes:
        out.append("zbox %s %.3f %.3f %.3f %d %.1f" % (mp, bx["at"][0], bx["at"][1], bx["at"][2], int(bool(bx.get("start"))),
                                                       float(bx.get("turn") or 0)))
    if boxes:
        out.append("zboxmove %d %d" % box_rules(m["survival"]))
        out.append("zboxsure %d %d" % box_sure(m["survival"]))
    if boxes and weapons:
        out.append("zboxcfg %d %s" % (price, ",".join("%d:%s:%d:%d:%d" % (i, named(i, lb), wt, ca, fr)
                                                       for i, lb, wt, ca, fr in weapons)))
    # the maps' open-ground zombie spawns (a far zombie sent back comes in at the one nearest a player, 2026-12-24)
    sv = m.get("survival") if m.get("base") == "survival" else None
    if isinstance(sv, dict) and sv.get("zombies"):
        for mp in sv.get("maps") or []:
            for q in ((zmaps or {}).get(mp) or {}).get("glow") or []:
                out.append("zglow %s %.3f %.3f %.3f %g %g" % (mp, *q))
            for q in (((zmaps or {}).get(mp) or {}).get("open_spawns") or [])[:OPEN_SPAWNS_MAX]:
                if isinstance(q, (list, tuple)) and len(q) >= 3:
                    door = int(q[4]) if len(q) > 4 and isinstance(q[4], (int, float)) and int(q[4]) >= 0 else -1
                    way = spawn_way(q)
                    out.append("zopen %s %.3f %.3f %.3f" % (mp, float(q[0]), float(q[1]), float(q[2]))
                               + (" %d %.1f %s" % (door, float(q[3]), way) if way else " %d" % door if door >= 0 else ""))
                    if way == "ground" and rise_out() and not any(x.startswith("zriseclips ") for x in out):
                        out.append("zriseclips " + " ".join(rise_out()))
    return out


def zombie_doors(m, zmaps):
    """{map: [door / debris, ...]} a Zombies mode's buyable doors on each of its maps (none for another mode)."""
    sv = m.get("survival") if m.get("base") == "survival" else None
    if not isinstance(sv, dict) or not sv.get("zombies"):
        return {}
    out = {}
    for mp in sv.get("maps") or []:
        drs = [x for x in ((zmaps or {}).get(mp) or {}).get("doors") or [] if isinstance(x, dict) and x.get("at")]
        if drs:
            out[mp] = drs[:ZMAX_DOORS]
    return out


def _zw_cmd(name):
    return _ftext(u32(name_hash(name)))


def blast_point(dr):
    """Where the dynamite goes on a blast door: the middle of the side the player comes from (it falls away from it),
    chest height."""
    import math as _m
    a = _m.radians(float(dr.get("turn") or 0.0))
    out = -_zback(dr) * 0.12
    x, y, z = (float(v) for v in dr["at"])
    return x + _m.sin(a) * out, y + min(1.1, float(dr.get("height") or 2.4) * 0.6), z + _m.cos(a) * out


def _zkeeper_files(mode, nwin, nboards, ndoors=0, door_states=2):
    """The keeper's character files: it stands out of sight and puts each board (and door / debris) in the state the
    director asks for."""
    p = _prefix(mode)
    calm = [(0, "nofire"), (6, "bodyregiontbl_25")]
    items = [_ev(1, calm)]
    for b in range(nwin):
        for k in range(nboards):
            items.append(_do("sv_zbt_%d_%d" % (b, k), "who1(0).command == %s" % _zw_cmd(ZTEAR % (b, k)), 1))
            items.append(_do("sv_zbf_%d_%d" % (b, k), "who1(0).command == %s" % _zw_cmd(ZFIX % (b, k)), 1))
    for i in range(ndoors):
        items.append(_do("sv_zdo_%d" % i, "who1(0).command == %s" % _zw_cmd(ZOPEN % i), 1))
        items.append(_do("sv_zds_%d" % i, "who1(0).command == %s" % _zw_cmd(ZSHUT % i), 1))
    cue = "who1(0).command == %s" % _ftext(u32(CUE))
    sp = u32(name_hash(ZKEEP))   # (12-26: a map with doors and no window had it come in at window 1's spawn, which
    # was not there: it never came in and no bought door opened)
    states = [{"name": "reset", "items": [_ev(0), _go("keep", _all([cue, "call5(who1(11), 1, 2, 2, who7(0,%d)) != 0" % sp]))]},
              {"name": "keep", "items": items},
              {"name": "dead", "items": [_ev(0), _go("reset", "time > 3")]}]
    files = {"%s_zk_start.stateb" % p: _stateb(states)}
    files["%s_zk.tbl" % p] = ("\r\n".join("%s:        %s_zk_start" % (k, p) for k in (
        "StartState", "AttackState", "DodgeState", "SearchState", "PartnerState", "EndState", "SpecialState",
        "DontMoveState")) + "\r\n").encode("latin-1")
    for b in range(nwin):
        for k in range(nboards):
            for name, state in (("sv_zbt_%d_%d", 2), ("sv_zbf_%d_%d", 1)):
                files[(name % (b, k)) + ".actb"] = _actb([{"op": 1544, "args": [
                    {"k": "str", "v": '"%s"' % board_zone(b, k)}, {"k": "int", "v": str(state)}]}])
    def crack(i, state):
        return [{"op": 1544, "args": [{"k": "str", "v": '"%s"' % door_zone(i)}, {"k": "int", "v": str(state)}]}]
    for i in range(ndoors):
        files["sv_zds_%d.actb" % i] = _actb(crack(i, 1))
        if door_states <= 2:
            files["sv_zdo_%d.actb" % i] = _actb(crack(i, 2))
            continue
        # one state after the other (DOOR_STATES), DOOR_STEP_S each (acttime starts over with every step); the last stays
        # (2026-12-27, the user: "Door opening animation plays twice": the director holds the command 0.6 s, the action was
        # done after 0.3 and began again -- its last step now lasts until the command is gone)
        steps = [(crack(i, n), "acttime < %g" % (DOOR_LAST_S if n == door_states else DOOR_STEP_S))
                 for n in range(2, door_states + 1)]
        files["sv_zdo_%d.actb" % i] = _actb(steps[0][0], steps[0][1], *steps[1:])
    return files


def _zw_files(zwins, pace):
    """{file: bytes} the window actions, a set for each map (SWAT.DAT: a map's own .actb did not reach the Xbox game,
    2026-12-21 "could not find 'sv_zw_0_go'"; nor does a spawn group's point make a walk target): walk to window b's
    outside (op1032 a point, op1170 go, while the move goal is further than 0.6 m -- the game's archers' way), swing
    at it, walk through to its inside."""
    out = {}
    for mp, bars in sorted(zwins.items()):
        for b, bar in enumerate(bars):
            o, i = zw_points(bar)

            def go(pt, near, duck=False):
                # straight at the point, facing it and walking ahead (2026-12-22, the user: "Zombies get stuck on the
                # wall at the windows" -- the game's Go (1170) follows the AI paths, and the windows' hallways have
                # none: they walked into the walls)
                face = [{"op": op, "args": [{"k": "SUBJECT", "v": "who0(17)"}]} for op in (1019, 1018)]
                # (a window: ducked, op 1477 -- its duck walk is the climb through, zmb_wintrav)
                return _actb([{"op": 1032, "args": [{"k": "float", "v": "%.3f" % v} for v in pt]}] + face +
                             ([{"op": 1477, "args": []}] if duck else []) +
                             [{"op": 1005, "args": [{"k": "float", "v": "%g" % pace}, {"k": "int", "v": "0"}]}],
                             "who0(17).dist > %g" % near)
            out["sv_zw_%s_%d_go.actb" % (mp, b)] = go(o, 0.6)
            out["sv_zw_%s_%d_in.actb" % (mp, b)] = go(i, 0.8, bool(bar.get("window")))
            out["sv_zw_%s_%d_swing.actb" % (mp, b)] = _actb(
                [{"op": 1032, "args": [{"k": "float", "v": "%.3f" % v} for v in i]},
                 {"op": 1019, "args": [{"k": "SUBJECT", "v": "who0(17)"}]}, {"op": 1016, "args": []}, {"op": 1122, "args": []}],
                "acttime < 1.6")
    return out


def _board_tex():
    """(w, h, rgba) one weathered board, made here (2026-12-27, the user: "retexture the boards to look like boards"): long
    grain that bends round two knots, cracks, two nails at each end, dark worn edges. Drawn along its length."""
    global _BOARD_TEX
    if _BOARD_TEX is None:
        import numpy as np
        W, H = 256, 64
        r = np.random.RandomState(7)
        x, y = np.meshgrid(np.arange(W, dtype=float), np.arange(H, dtype=float))
        bend = 2.2 * np.sin(x / 41.0) + 1.1 * np.sin(x / 17.0 + 1.3)
        for kx, ky, kr in ((78, 22, 9.0), (181, 43, 7.0)):                # the grain goes round a knot
            d = np.hypot((x - kx) / 2.2, y - ky)
            bend += np.sign(y - ky) * kr * np.exp(-(d / kr) ** 2) * -0.9
        v = y + bend
        lines = np.interp(v % 64, np.arange(65), np.append(r.rand(64), 0.5))      # each fibre its own shade
        fine = np.interp((v * 3.1) % 64, np.arange(65), np.append(r.rand(64), 0.5))
        streak = np.stack([np.interp(np.arange(W), np.linspace(0, W - 1, 9), q) for q in np.repeat(r.rand(H // 2, 9), 2, 0)])
        g = 0.62 + 0.26 * lines + 0.12 * fine + 0.10 * (streak - 0.5)
        for kx, ky, kr in ((78, 22, 5.0), (181, 43, 4.0)):
            d = np.hypot((x - kx) / 1.5, y - ky)
            g *= 1 - 0.55 * np.exp(-(d / kr) ** 2)
            g *= 1 - 0.18 * np.exp(-((d - kr * 1.5) / 1.1) ** 2)
        for cy, x0, x1 in ((13, 0, 60), (37, 150, 256), (51, 0, 95), (28, 215, 256)):   # cracks, from the ends in
            on = (x >= x0) & (x <= x1)
            g = np.where(on, g * (1 - 0.6 * np.exp(-((v - cy) / 0.8) ** 2)), g)
        edge = np.minimum(y, H - 1 - y)
        g *= 0.55 + 0.45 * np.clip(edge / 5.0, 0, 1)
        g *= 0.7 + 0.3 * np.clip(np.minimum(x, W - 1 - x) / 7.0, 0, 1)
        rgb = np.stack([150 * g + 14 * streak, 112 * g + 12 * streak, 74 * g + 11 * streak], -1)
        for nx in (13, W - 14):                                           # its nails, a rust stain under each
            for ny in (18, 45):
                d = np.hypot((x - nx) * 0.75, y - ny)
                rgb *= (1 - 0.35 * np.exp(-(d / 6.0) ** 2))[..., None]
                rgb = np.where((d < 2.6)[..., None], np.array([62.0, 58, 55]) + 40 * ((x - nx) + (y - ny) < -1)[..., None], rgb)
        px = np.dstack([np.clip(rgb, 0, 255), np.full((H, W), 255.0)]).astype(np.uint8)
        _BOARD_TEX = (W, H, px.tobytes())
    return _BOARD_TEX


_BOARD_TEX = None


def _plank_rows(bar):
    """(the middle of each board over the floor, a board's height), bottom first: over the opening's own height when the
    window says it (low / high, metres over the floor), else as before: from the sill or the ground up."""
    n = max(1, min(8, int(bar.get("boards") or 5)))
    low, high = bar.get("low"), bar.get("high")
    if low is None or high is None or float(high) - float(low) < 0.3:
        y0 = WINDOW_SILL + 0.1 if bar.get("window") else PLANK_LOW
        return [y0 + k * PLANK_GAP for k in range(n)], PLANK_H
    low, high = float(low), float(high)
    each = (high - low) / n
    h = max(0.12, min(0.26, each * 0.78))
    return [low + each * (k + 0.5) for k in range(n)], h


def _plank_mesh(bar, k, state):
    """A plank of barricade bar (its k-th from the bottom) as a plain mesh in level space: across the window (state 1,
    each a little askew), or lying on the ground 0.7 m outside (state 2)."""
    import base64
    import math as _m
    rows, ph = _plank_rows(bar)
    fits = bar.get("low") is not None and bar.get("high") is not None      # (the opening's own size is known)
    # over the opening and onto its frame at both ends, no two the same length; "over": how far onto the frame
    w = float(bar.get("width") or 1.6) + (2 * float(bar.get("over", 0.12)) + 0.05 * ((k * 3) % 4 - 1.5) / 1.5 if fits else 0.2)
    x0, y0, z0 = (float(v) for v in bar["at"])
    a = _m.radians(float(bar.get("turn") or 0.0))
    ca, sa = _m.cos(a), _m.sin(a)
    tilt = (7, -6, 5, -8, 6, -5, 8, -7)[k % 8]
    if fits:      # (no more askew than keeps its ends inside the opening's height)
        room = max(0.02, (rows[1] - rows[0] - ph) if len(rows) > 1 else 0.1) + 0.05
        most = _m.degrees(_m.atan2(room, w / 2))
        tilt = max(-most, min(most, tilt * 0.6))
    tilt = _m.radians(tilt)
    out = float(bar.get("out") or 0.0) if state == 1 else 0.0              # onto the wall's outside face
    hw, hh, ht = w / 2, ph / 2, PLANK_T / 2
    corners = [(sx * hw, sy * hh, sz * ht) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]

    def turned(p):
        x, y, z = p
        if state == 1:            # askew round the window's facing, at its height
            return x * _m.cos(tilt) - y * _m.sin(tilt), x * _m.sin(tilt) + y * _m.cos(tilt), z
        return x, z, -y           # flat on the ground

    def world(p):
        x, y, z = turned(p)
        if state == 1:
            y += rows[k % len(rows)]
            z += out + 0.012 * (k % 2)          # (two that touch are not in one plane)
        else:                     # outside, one beside the other
            y += ht + 0.01 + 0.005 * k + float(bar.get("floor") or 0.0)
            z += 0.7 + k * (ph + 0.06)
        return (x0 + x * ca + z * sa, y0 + y, z0 - x * sa + z * ca)
    faces = [((0, 1, 3, 2), (-1, 0, 0)), ((4, 6, 7, 5), (1, 0, 0)), ((0, 4, 5, 1), (0, -1, 0)),
             ((2, 3, 7, 6), (0, 1, 0)), ((0, 2, 6, 4), (0, 0, -1)), ((1, 5, 7, 3), (0, 0, 1))]
    flip, up = k % 2, (k // 2) % 2        # (the same picture turned about: no two boards beside each other look alike)
    P, N, U = [], [], []
    for quad, n in faces:
        q = [world(corners[i]) for i in quad]
        nx, ny, nz = turned(n)
        nw = (nx * ca + nz * sa, ny, -nx * sa + nz * ca)
        for i in (0, 1, 2, 0, 2, 3):
            cx, cy, cz = corners[quad[i]]
            if n[0]:              # an end: across the grain, dark
                u, v = 0.004 + 0.012 * (cz > 0), 0.5 + cy / ph
            elif n[1]:            # the long edges: a thin strip of the grain
                u, v = 0.5 + cx / w, 0.10 + 0.12 * (cz > 0)
            else:                 # a broad side: the whole board, along its length
                u, v = 0.5 + cx / w, 0.5 - cy / ph
            P.extend(q[i])
            N.extend(nw)
            U.extend([1 - u if flip else u, 1 - v if up else v])
    W, H, px = _board_tex()
    return dict(positions=P, normals=N, uvs=U, indices=list(range(len(P) // 3)),
                groups=[dict(start=0, count=len(P) // 3, material=0)],
                materials=[dict(name="svboard", tex=dict(w=W, h=H, rgba=base64.b64encode(px).decode()))])


def _ztex(kind):
    """(w, h, rgba bytes) a Zombies piece's picture, made here: wood boards, a chalk outline, the box's dark wood."""
    import math as _m
    W, H = (64, 64) if kind != "wood" else (64, 16)
    px = bytearray()
    for yy in range(H):
        for xx in range(W):
            if kind == "chalk":           # a dark board with a chalk frame and a gun's shape
                edge = xx < 3 or xx >= W - 3 or yy < 3 or yy >= H - 3
                gun = (26 <= yy <= 31 and 10 <= xx <= 52) or (31 <= yy <= 44 and 12 <= xx <= 19)
                c = (225, 225, 215) if edge or (gun and (yy in (26, 31) or xx in (10, 52, 12, 19) or yy == 44)) else (40, 38, 34)
            elif kind == "box":           # dark wood, gold bands
                g = 0.8 + 0.2 * _m.sin(xx * 0.3 + 2 * _m.sin(yy * 0.5))
                band = yy < 5 or yy >= H - 5 or xx < 4 or xx >= W - 4
                c = (200, 160, 60) if band else (int(70 * g), int(45 * g), int(30 * g))
            else:
                g = 0.75 + 0.25 * _m.sin(xx * 0.35 + 3 * _m.sin(yy * 0.9))
                c = (int(120 * g), int(82 * g), int(48 * g))
            px += bytes(c + (255,))
    return W, H, bytes(px)


# a bought door / debris on the Xbox: shut, then six steps of its opening, each a state of its crack (the Xbox game swaps a
# crack's states in one frame: with the PS2's two a bought door snapped open, 2026-12-27, the user: "Add a quick animation
# of the door swinging open"); the last one is what stays. The keeper's sv_zdo_<i> runs through them (_zkeeper_files).
DOOR_STATES = 7
DOOR_STEP_S = 0.05
DOOR_LAST_S = 0.4      # (with the steps before it longer than the game holds the command, 0.6 s: kq_secs, survival.cpp)
_SWING = (20.0, 42.0, 60.0, 74.0, 84.0, 90.0)
_RISE = ((0.3, 0.95), (0.8, 0.8), (1.4, 0.6), (2.0, 0.4), (2.6, 0.15), (3.0, 0.001))


# a door blown open (blast, 2026-12-27): it falls over on its foot and lies there, nothing solid left of it
_FALL = (7.0, 24.0, 48.0, 74.0, 90.0, 90.0)


def _zback(spec):
    """Which side a door opens to: 1 its front (+z), -1 its back. "inward": the back; "flip": the other way round."""
    return -1.0 if bool(spec.get("inward")) != bool(spec.get("flip")) else 1.0


def _zfall(spec):
    """Degrees a blast door has fallen in the spec's state (0: not one, or still standing)."""
    state, n = int(spec.get("state") or 1), int(spec.get("states") or 2)
    if spec.get("kind") != "door" or not spec.get("blast") or state <= 1:
        return 0.0
    return _FALL[min(state - 2, len(_FALL) - 1)] if n > 2 else _FALL[-1]


def _zfallen(y, z, deg, b, thick):
    """(y, z) of a door's point, fallen deg over its foot to the side b; flat it lies on the ground, half its
    thickness (and a finger) up."""
    import math as _m
    c, s = _m.cos(_m.radians(deg)), _m.sin(_m.radians(deg))
    return y * c - b * z * s + (thick + 0.02) * s, z * c + b * y * s


def _zopen(spec):
    """(degrees a door has swung, metres a debris has risen, its size left, 0..1 of the way) in the spec's state."""
    state, n = int(spec.get("state") or 1), int(spec.get("states") or 2)
    if state <= 1:
        return 0.0, 0.0, 1.0, 0.0
    k = min(state - 2, len(_SWING) - 1) if n > 2 else len(_SWING) - 1
    return _SWING[k], _RISE[k][0], _RISE[k][1], (k + 1) / len(_SWING)


def _zpiece_boxes(spec):
    """[(centre, size, tilt degrees, material)] in the piece's own frame (x across, y up, z its outside) -- a door's
    planks, a debris pile, a wall-buy's chalk board, the box; state 2 and up of a door / debris: opening (_zopen)."""
    import random as _r
    import math as _m
    kind, state = spec["kind"], spec.get("state", 1)
    w, h = float(spec.get("width") or 2.0), float(spec.get("height") or 2.4)
    rnd = _r.Random(int(abs(spec["at"][0] * 1000 + spec["at"][2] * 7)))
    out = []
    if kind in ("door", "debris") and state >= 2 and not (kind == "door" and spec.get("blast")):   # (blast: _zfall)
        deg, rise, left, part = _zopen(spec)
        ct, st = _m.cos(_m.radians(deg)), _m.sin(_m.radians(deg))
        # the same pieces where the crack's blend takes them (its NumLerpFrames, DOOR_CRK): debris up 4 m and shrunk
        # to nothing ("float up and fade out quickly"), a door swung open on its hinge (its left edge) -- the user,
        # 2026-12-21
        for (cx, cy, cz), (sx, sy, sz), tilt, mat in _zpiece_boxes(dict(spec, state=1)):
            if kind == "debris":   # (to nothing: at 4 % a crumb stayed above the doorway -- 2026-12-23, the user:
                # "the model just shrinks and goes slightly above the doorway. Make it fully disappear")
                out.append(((cx, cy + rise, cz), (sx * left, sy * left, sz * left), tilt + 40 * part, mat))
            else:
                # a double door's right half swings on the right edge (2026-12-26, the Mansion's front door)
                s = -1.0 if spec.get("double") and cx > 0 else 1.0
                hx = s * cx + w / 2
                # "opens inward" (2026-12-26, the Mansion's porch doors): the same hinge, to its back instead
                b = _zback(spec)
                out.append(((s * (-w / 2 + hx * ct - b * cz * st), cy, b * hx * st + cz * ct), (sx, sy, sz),
                            tilt + s * b * deg, mat))
    elif kind == "door":
        n = max(2, int(round(w / 0.26)))
        for k in range(n):
            out.append(((-w / 2 + (k + 0.5) * w / n, h / 2, 0), (w / n - 0.02, h, 0.08), 0, 0))
        for y in (0.35 * h, 0.8 * h):
            for cx, bw in (((-w / 4, w / 2), (w / 4, w / 2)) if spec.get("double") else ((0, w),)):
                out.append(((cx, y, 0.07), (bw, 0.18, 0.05), 0, 0))
    elif kind == "debris":
        y = 0.0
        while y < h - 0.1:
            for k in range(max(2, int(w / 0.7))):
                sx, sy = rnd.uniform(0.5, 0.9), rnd.uniform(0.35, 0.6)
                out.append(((-w / 2 + (k + 0.5) * w / max(2, int(w / 0.7)) + rnd.uniform(-0.1, 0.1), y + sy / 2,
                             rnd.uniform(-0.2, 0.2)), (sx, sy, rnd.uniform(0.4, 0.8)), rnd.uniform(-20, 20), 0))
            y += 0.45
    elif kind == "sill":   # a window's wall under its boards
        out.append(((0, WINDOW_SILL / 2, 0), (w, WINDOW_SILL, 0.3), 0, 0))
    elif kind == "wall":   # (its size: the editor's width / height, the chalk board's by default)
        out.append(((0, 0, 0.02), (float(spec.get("width") or WALL_W), float(spec.get("height") or WALL_H), 0.03), 0, 1))
    elif kind == "box" and spec.get("drawn"):   # (the game draws it, there or not there: box_models.py -- a crumb inside it here)
        out.append(((0, 0.3, 0), (0.02, 0.02, 0.02), 0, 2))
    elif kind == "box":
        out.append(((0, 0.3, 0), (1.3, 0.6, 0.6), 0, 2))
        out.append(((0, 0.63, 0), (1.34, 0.06, 0.64), 0, 2))
    return out


_ZOWN = {}   # the own models (perk_models) while a build puts the pieces in -- a door's model of the user's own


def _zdoor_own_mesh(spec):
    """A door / debris drawn with a model of the user's own: fitted to the door's width and height, standing on its
    spot; from state 2 on opening (_zopen) -- debris up 3 m and shrunk to nothing, a door swung 90 degrees on its left
    edge. The same corners in each state. None without one.
    A wall buy's (2026-12-24) the same: fitted to its board's width and height, its middle at the wall buy's spot, its
    back against the wall (the board's front, the wall buy's +z, out of the wall)."""
    import math as _m
    key = str(spec.get("own") or "").split(":")[0]
    mine = _ZOWN.get(key) if key else None
    mesh = ((mine or {}).get("payload") or {}).get("mesh")
    if not mesh or not mesh.get("positions"):
        return None
    P = [float(v) for v in mesh["positions"]]
    if not P:
        return None
    kind = spec.get("kind")
    wall = kind == "wall"
    xs, ys, zs = P[0::3], P[1::3], P[2::3]
    mw, mh = (max(xs) - min(xs)) or 1.0, (max(ys) - min(ys)) or 1.0
    cx, cz, by = (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2, min(ys)
    if wall:   # (its middle on the spot, its back on the wall)
        by, cz = (max(ys) + min(ys)) / 2, min(zs)
        w, h = float(spec.get("width") or WALL_W), float(spec.get("height") or WALL_H)
    else:
        w, h = float(spec.get("width") or 2.0), float(spec.get("height") or 2.4)
    # fitted to the box: its width x height ARE its size (the saved "scale" is not applied -- a model in inches or cm
    # read with From a file got scale 2.4 / its height, which made a fitted door a few centimetres tall)
    sc = min(w / mw, h / mh)
    x0, y0, z0 = (float(v) for v in spec["at"])
    a = _m.radians(float(spec.get("turn") or 0.0) + float(mine.get("turn") or 0.0))
    ca, sa = _m.cos(a), _m.sin(a)
    st2 = int(spec.get("state") or 1) >= 2
    deg, rise, left, _part = _zopen(spec)
    ct, st = _m.cos(_m.radians(deg)), _m.sin(_m.radians(deg))
    out_p, out_n = [], []
    N = [float(v) for v in (mesh.get("normals") or [])]
    right = set()   # a double door's corners of its right half (by each triangle's middle): on the right edge's hinge
    if st2 and kind == "door" and spec.get("double"):
        idx = mesh.get("indices") or range(len(P) // 3)
        for t in range(0, len(idx) - 2, 3):
            if sum(P[3 * j] for j in idx[t:t + 3]) / 3 > cx:
                right.update(idx[t:t + 3])
    b = _zback(spec)   # (inward: the same hinge, to the door's back)
    fall = _zfall(spec)
    thick = (max(zs) - min(zs)) * sc / 2
    fc, fs = _m.cos(_m.radians(fall)), _m.sin(_m.radians(fall))
    for i in range(0, len(P), 3):
        x, y, z = (P[i] - cx) * sc, (P[i + 1] - by) * sc, (P[i + 2] - cz) * sc + (0.005 if wall else 0.0)
        nx, ny, nz = (N[i], N[i + 1], N[i + 2]) if len(N) >= i + 3 else (0.0, 1.0, 0.0)
        if st2 and kind == "debris":
            x, y, z = x * left, (y - h / 2) * left + h / 2 + rise, z * left
        elif fall:   # blown over on its foot
            y, z = _zfallen(y, z, fall, b, thick)
            ny, nz = ny * fc - b * nz * fs, nz * fc + b * ny * fs
        elif spec.get("blast"):
            pass
        elif st2 and i // 3 in right:   # on its right edge, the other way round: both halves open to the same side
            x, z = w / 2 - (w / 2 - x) * ct + b * z * st, b * (w / 2 - x) * st + z * ct
            nx, nz = nx * ct + b * nz * st, nz * ct - b * nx * st
        elif st2:   # on its left edge (x = -w/2)
            x, z = -w / 2 + (x + w / 2) * ct - b * z * st, b * (x + w / 2) * st + z * ct
            nx, nz = nx * ct - b * nz * st, nz * ct + b * nx * st
        out_p += [x0 + x * ca + z * sa, y0 + y, z0 - x * sa + z * ca]
        out_n += [nx * ca + nz * sa, ny, -nx * sa + nz * ca]
    return dict(mesh, positions=out_p, normals=out_n)


def _zdoor_box_tris(spec):
    """The door / debris's collision: a box its width x height x depth (default 0.3 m) on its spot, world triangles.
    A low one gone through ducked (crouch): as high as a person at least -- the map leaves the wall over its opening
    without collision (the game holds a standing player there), so shut it is this box that closes it."""
    import math as _m
    w, h = float(spec.get("width") or 2.0), float(spec.get("height") or 2.4)
    if spec.get("crouch"):
        h = max(h, 2.3)
    dp = max(0.05, float(spec.get("depth") or 0.3))
    x0, y0, z0 = (float(v) for v in spec["at"])
    a = _m.radians(float(spec.get("turn") or 0.0))
    ca, sa = _m.cos(a), _m.sin(a)
    c = [(px * w / 2, (py + 1) * h / 2, pz * dp / 2) for px in (-1, 1) for py in (-1, 1) for pz in (-1, 1)]
    W = [(x0 + x * ca + z * sa, y0 + y, z0 - x * sa + z * ca) for x, y, z in c]
    quads = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
    out = []
    for q in quads:
        out.append((W[q[0]], W[q[1]], W[q[2]]))
        out.append((W[q[0]], W[q[2]], W[q[3]]))
    return out


def _zpiece_mesh(spec):
    """A Zombies piece as a plain mesh in level space (see _zpiece_boxes)."""
    if spec.get("own") and spec.get("kind") in ("door", "debris", "wall"):
        m = _zdoor_own_mesh(spec)
        if m is not None:
            return m
    import base64
    import math as _m
    x0, y0, z0 = (float(v) for v in spec["at"])
    a = _m.radians(float(spec.get("turn") or 0.0))
    ca, sa = _m.cos(a), _m.sin(a)
    faces = [((0, 1, 3, 2), (-1, 0, 0)), ((4, 6, 7, 5), (1, 0, 0)), ((0, 4, 5, 1), (0, -1, 0)),
             ((2, 3, 7, 6), (0, 1, 0)), ((0, 2, 6, 4), (0, 0, -1)), ((1, 5, 7, 3), (0, 0, 1))]
    by_mat = {}
    fall, side = _zfall(spec), _zback(spec)
    for (cx, cy, cz), (sx, sy, sz), tilt, mat in _zpiece_boxes(spec):
        t = _m.radians(tilt)
        corners = [(px * sx / 2, py * sy / 2, pz * sz / 2) for px in (-1, 1) for py in (-1, 1) for pz in (-1, 1)]
        P, N, U = by_mat.setdefault(mat, ([], [], []))

        def world(p, _t=t, _c=(cx, cy, cz)):
            x, y, z = p
            x, z = x * _m.cos(_t) - z * _m.sin(_t), x * _m.sin(_t) + z * _m.cos(_t)   # its own turn on the ground
            x, y, z = x + _c[0], y + _c[1], z + _c[2]
            if fall:
                y, z = _zfallen(y, z, fall, side, 0.1)
            return (x0 + x * ca + z * sa, y0 + y, z0 - x * sa + z * ca)
        for quad, n in faces:
            q = [world(corners[i]) for i in quad]
            nx, ny, nz = n
            nx, nz = nx * _m.cos(t) - nz * _m.sin(t), nx * _m.sin(t) + nz * _m.cos(t)
            if fall:
                ny, nz = _zfallen(ny, nz, fall, side, -0.02)
            wn = (nx * ca + nz * sa, ny, -nx * sa + nz * ca)
            for i in (0, 1, 2, 0, 2, 3):
                P.extend(q[i]); N.extend(wn)
            U.extend([0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1])
    P, N, U, groups, mats = [], [], [], [], []
    names = {0: ("svzwood", "wood"), 1: ("svzchalk", "chalk"), 2: ("svzbox", "box")}
    for mat in sorted(by_mat):
        p, n, u = by_mat[mat]
        groups.append(dict(start=len(P) // 3, count=len(p) // 3, material=len(mats)))
        P.extend(p); N.extend(n); U.extend(u)
        W, H, px = _ztex(names[mat][1])
        mats.append(dict(name=names[mat][0], tex=dict(w=W, h=H, rgba=base64.b64encode(px).decode())))
    return dict(positions=P, normals=N, uvs=U, indices=list(range(len(P) // 3)), groups=groups, materials=mats)


def _perk_wanted(d, read, own=None, zmaps=None, ph=None, states=2):
    """{archive: {"<kind>_<n>": [model, x, y, z]}} every machine of every Survival mode on every map's two levels.
    own: perk_models() -- a kind with a model of its own is "own:<kind>:<when saved>" (a new one puts the machines in
    again)."""
    own = own or {}
    zmaps = zmaps or {}
    out = {}
    for m in d.get("modes") or []:
        sv = m.get("survival") if m.get("base") == "survival" else None
        if not isinstance(sv, dict) or not sv.get("perks"):
            continue
        for mp in sv.get("maps") or []:
            spots = perk_spots(sv, mp, read)
            for n in ("2", "4"):
                arc = "LVLS_M%s/%s%s.DAT" % (n, mp.upper(), n)
                for i, (k, at) in enumerate(zip(sv["perks"], spots)):
                    if at:
                        mine = own.get(k.get("kind"))
                        model = ("own:%s:%s" % (k.get("kind"), mine.get("saved")) if mine else
                                 str(k.get("model") or (ph or {}).get(k.get("kind")) or
                                     PERK_PROPS.get(k.get("kind"), "barrel_comp.mod")))
                        turn = float(((k.get("turn") or {}).get(mp)) or 0.0)   # its spot's own turn (2026-12-23)
                        out.setdefault(arc, {})["%s_%s_%d" % (_prefix(m), k.get("kind"), i)] = [model,
                            round(at[0], 3), round(at[1], 3), round(at[2], 3)] + ([round(turn, 1)] if turn else [])
    # the Zombies maps' barricades: every plank in both its states, on every map a ZOMBIES mode is played on (the user,
    # 2026-12-21: "barricades is going to be for zombies and only in windows")
    played = {mp for m in d.get("modes") or [] if m.get("base") == "survival" and isinstance(m.get("survival"), dict)
              and m["survival"].get("zombies") for mp in m["survival"].get("maps") or []}
    for mp, zm in sorted(zmaps.items()):
        if mp not in played or not isinstance(zm, dict):
            continue
        for b, bar in enumerate(zm.get("barricades") or []):
            if not isinstance(bar, dict) or len(bar.get("at") or []) != 3:
                continue
            if bar.get("window") and bar.get("sill") is not False:   # its sill (no collision: the climb goes over it)
                for n in ("2", "4"):
                    arc = "LVLS_M%s/%s%s.DAT" % (n, mp.upper(), n)
                    out.setdefault(arc, {})["zs%d" % b] = [
                        "zpiece:" + json.dumps(dict(kind="sill", at=bar["at"], turn=bar.get("turn") or 0.0,
                                                    width=float(bar.get("width") or 1.6) + 0.3), sort_keys=True),
                        0.0, 0.0, 0.0, "svperk_zs%d" % b]
            for k in range(max(1, min(8, int(bar.get("boards") or 5)))):
                for state in (1, 2):
                    spec = json.dumps(dict(bar, k=k, state=state), sort_keys=True)
                    for n in ("2", "4"):
                        arc = "LVLS_M%s/%s%s.DAT" % (n, mp.upper(), n)
                        out.setdefault(arc, {})["zb%dk%ds%d" % (b, k, state)] = [
                            "plank:" + spec, 0.0, 0.0, 0.0, "crack%02dzb%dk%d" % (state, b, k)]
        # doors / debris (a crack: in place with collision, then its remains), wall buys' chalk boards, the box
        pieces = []
        for i, dr in enumerate((zm.get("doors") or [])[:ZMAX_DOORS]):
            mine = own.get("door_%s_%d" % (mp, i)) if isinstance(own, dict) else None
            for state in range(1, states + 1):
                spec = dict(dr, state=state)
                if states > 2:
                    spec["states"] = states   # (the PS2 keeps its two, blended by the game: NumLerpFrames)
                spec.pop("link", None)   # (a rule, not a look: linking doors makes no level again)
                spec.pop("hides", None)
                if mine:   # its own model (the box round it its collision): changed, made again
                    spec["own"] = "door_%s_%d:%s" % (mp, i, mine.get("saved"))
                pieces.append(("zd%ds%d" % (i, state), spec, "crack%02dzd%02d" % (state, i)))
        for i, wb in enumerate((zm.get("walls") or [])[:ZMAX_WALLS]):
            spec = dict(wb, kind="wall")
            spec.pop("pap", None)   # (a price, not a look)
            mine = own.get("wall_%s_%d" % (mp, i)) if isinstance(own, dict) else None
            if mine:   # a model of the user's own in the chalk board's place (2026-12-24): changed, made again
                spec["own"] = "wall_%s_%d:%s" % (mp, i, mine.get("saved"))
            pieces.append(("zw%d" % i, spec, "svperk_zw%d" % i))
        for i, bx in enumerate((zm.get("boxes") or [])[:ZMAX_BOXES]):
            spec = {k: v for k, v in dict(bx, kind="box").items() if k != "start"}
            if states > 2:   # (the Xbox game draws the boxes itself: the level has their collision)
                spec["drawn"] = 1
            pieces.append(("zx%d" % i, spec, "svperk_zx%d" % i))
        for key, spec, name in pieces:
            if len(spec.get("at") or []) != 3:
                continue
            for n in ("2", "4"):
                arc = "LVLS_M%s/%s%s.DAT" % (n, mp.upper(), n)
                out.setdefault(arc, {})[key] = ["zpiece:" + json.dumps(spec, sort_keys=True), 0.0, 0.0, 0.0, name]
    return out


def _machine_mesh(model, key, arc, own, read, MA, notes, at, turn=0.0):
    """A perk machine's model placed at `at` -> (tris, mats, textures) or None (the note says why): the user's own
    (an .obj / .glb read in the browser) or the game's placeholder prop."""
    x, y, z = at
    if model.startswith("own:"):
        mine = own.get(model.split(":")[1]) or {}
        pay = mine.get("payload") or {}
        big = len((pay.get("mesh") or {}).get("positions") or []) // 9
        if big > 100000:   # (looked at before it is read: 1.28 million triangles held a Build for minutes a level)
            notes.append("%s: the %s machine's own model has %d triangles -- too many for the game (100,000 at most): "
                         "left out (its spot still sells the perk); pick the machine alone with From a file on this PC"
                         % (arc, key, big))
            return None
        try:
            if pay.get("mesh"):
                tris, mats, textures = MA.from_mesh(pay["mesh"])
            else:
                import base64
                nat = pay.get("native") or {}
                tris, mats, textures = MA.from_native(nat.get("filename", "model.mod"), base64.b64decode(nat.get("data", "")))
        except Exception as ex:                             # noqa: BLE001
            notes.append("%s: the %s machine's own model could not be read (%s): left out" % (arc, key, ex))
            return None
        if len(tris) > 100000:   # (2026-12-22: a whole Blender scene, 1.28 million triangles, was saved as Juggernog's)
            notes.append("%s: the %s machine's own model has %d triangles -- too many for the game (100,000 at most): "
                         "left out (its spot still sells the perk); pick the machine alone with From a file on this PC"
                         % (arc, key, len(tris)))
            return None
        return MA.place(tris, (x, y, z), float(mine.get("turn") or 0.0) + turn, float(mine.get("scale") or 1.0)), mats, textures
    data = (read("SWAT.DAT", model) or read(arc, model)) if read is not None else None
    if not data:
        notes.append("%s: no model %s for the %s machine" % (arc, model, key))
        return None
    tris, mats, textures = MA.from_native(model, data)
    # a .mod names its textures and has none: the level seldom has them (the barrel drew as nothing on Twin Rocks,
    # 2026-12-21) -- each one SWAT.DAT has as a .tex goes in with the model
    for mt in mats:
        for tn in mt.textures or []:
            if tn in textures:
                continue
            raw = read("SWAT.DAT", tn.lower() + ".tex")
            dec = _tex_rgba(raw) if raw else None
            if dec is not None:
                textures[tn] = dec
    return MA.place(tris, (x, y, z), turn), mats, textures


# a door / debris: 12 frames from shut to open (0.4 s), dust as it goes
DOOR_CRK = ("NumLerpFrames\t12 \r\nNumSettleFrames\t0 \r\nSettleParticlesPerPoint\t0\r\nIsDynamicallyLit\t0 \r\n"
            "IsInfiniteRepeat\t1 \r\nStaysOpen\t0 \r\nState_1 {\r\nParticlesPerPoint\t0 \r\n}\r\n\r\n"
            "State_2 {\r\nParticlesPerPoint\t8 \r\n}\r\n\r\n")


def _door_crk(states=2):
    """A door's / debris's .crk: DOOR_CRK with a block for each state of it (dust as it starts to go, once). Of more than
    two, no 12 frames from one to the next: each stands DOOR_STEP_S only."""
    return (DOOR_CRK if states <= 2 else DOOR_CRK.replace("NumLerpFrames\t12", "NumLerpFrames\t2")) + "".join("State_%d {\r\nParticlesPerPoint\t0 \r\n}\r\n\r\n" % n for n in range(3, states + 1))


def _zpiece_add(store, lvl, MA, model, zname, folder, shared=None):
    """A "zpiece:" one put in -> its crack's .crk file name (a door / debris) or None."""
    spec = json.loads(model[7:])
    tris, mats, textures = MA.from_mesh(_zpiece_mesh(spec))
    collide = spec["kind"] == "box" or (spec["kind"] in ("door", "debris") and spec.get("state", 1) == 1)
    if collide and spec.get("own") and spec["kind"] in ("door", "debris"):
        collide = _zdoor_box_tris(spec)   # (a box round the user's model: its own faces would be a poor wall)
    elif spec["kind"] == "box" and spec.get("drawn"):
        collide = _zdoor_box_tris(dict(at=spec["at"], turn=spec.get("turn"), width=1.34, height=0.66, depth=0.64))
    MA.add(store, lvl, tris, mats, textures, name=zname, collision=collide, shared=shared)
    if not zname.startswith("crack"):
        return None
    crk = zname[7:] + ".crk"
    with open(os.path.join(folder, crk), "wb") as f:
        f.write(_door_crk(int(spec.get("states") or 2)).encode("latin-1"))
    return crk


def perk_props(s, de, d, read, label):
    """The machines' models put in the levels where they changed -> [notes].

    Each level that has machines is the mod's own copy (mods/<group>/<map>.dat): its PS2 bundle (.rsc, the working
    disc's), its Xbox bundle (.xrsc, the Xbox game's) and its zone (.znes) and collision (.bnds) lists, made again from
    those whenever its machines change, the machines then added as Import a model does (modeladd.add: each bundle at
    its own chunk numbers). 2026-12-21: put into the disc's level instead, the Xbox got the PS2's numbers for the
    machines' collision and stopped loading the map ("Expected BND0, got PMT0"). A level the mod already has a copy of
    of its own (not made here) is left as it is."""
    from . import modeladd as MA
    path = os.path.join(de.home, PERK_PROPS_FILE)
    try:
        have = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        have = {}
    own = perk_models(de)
    _ZOWN.clear()
    _ZOWN.update(own)
    from . import doorwork as DW
    want = _perk_wanted(d, read, own, zombie_maps(de), perk_placeholders(de), DOOR_STATES if DW._xbox(s) else 2)
    notes = []
    stop = getattr(de, "_stop_point", None) or (lambda where="": None)
    # the 2- / 4-player mirror off meanwhile (2026-12-22: Zombie Test's 4-player level cleared piece by piece after the
    # 2-player one was made again, and the mirror cleared the 2-player one's too -- window 2's boards, window 3, the
    # debris, wall buy and box gone from it, and the game crashed on the first board torn there)
    sync_was = getattr(s, "sync_mp", None)
    if sync_was is not None:
        s.sync_mp = False
    try:
        _perk_props_run(s, de, want, have, read, MA, notes, stop)
        _ai_rooms_all(s, de, want, notes, stop)
    finally:
        if sync_was is not None:
            s.sync_mp = sync_was
    with open(path, "w", encoding="utf-8") as f:
        json.dump(have, f, indent=1)
    return notes


def _doubled(s, de, arc):
    """True when a mods-folder level has a machine or board of ours twice (zone_<name>_02 beside its _01): an older
    build left its set in and added another (2026-12-23: the user's Zombie Test had three of each -- stacked models,
    and a board or the debris the keeper took out still stood as its copy, the zombies and the player kept out)."""
    from . import collcreate as CC
    folder = CC.mods_folder(de, arc)
    if not folder or not os.path.isdir(folder):
        return False
    for f in os.listdir(folder):
        if f.lower().endswith((".znes", ".xznes")):
            try:
                text = open(os.path.join(folder, f), encoding="latin-1").read()
            except OSError:
                continue
            if re.search(r"(?mi)^node\s+zone_(svperk_|crack0\dz[bd])\S*_0[2-9]\s*\{", text):
                return True
    return False


def _pieces_in(de, arc):
    """How many of our machines, boards and doors stand in a mods-folder level (their nodes in its zone lists)."""
    from . import collcreate as CC
    folder = CC.mods_folder(de, arc)
    if not folder or not os.path.isdir(folder):
        return 0
    found = set()
    for f in os.listdir(folder):
        if f.lower().endswith(".znes"):
            try:
                text = open(os.path.join(folder, f), encoding="latin-1").read()
            except OSError:
                continue
            found.update(n.lower() for n in re.findall(r"(?mi)^node\s+(zone_(?:svperk_|crack0\dz[bd])\S*)\s*\{", text))
    return len(found)


def _pieces_lost(de, arc, rec):
    """True when the note says a level has our pieces and the level does not (2026-12-29: a new copy of the map put over
    the old one, the machines and doors in it unchanged: nothing was put in again, no door or board was there, and the
    game crashed on the first board it was to move)."""
    if not rec or not rec.get("want"):
        return False
    n = _pieces_in(de, arc)
    return n < rec["pieces"] if isinstance(rec.get("pieces"), int) else n == 0


def _perk_props_run(s, de, want, have, read, MA, notes, stop):
    for arc in sorted(set(want) | set(have)):
        w = want.get(arc, {})
        rec = have.get(arc) or {}
        if w == rec.get("want") and not _doubled(s, de, arc) and not _pieces_lost(de, arc, rec):
            continue
        stop("before the machines of " + arc)
        try:
            made = _perk_level(s, de, arc, w, read, MA, notes)
        except _XboxOnlyMap:
            # (the Coliseum: the Xbox game's own map, no PS2 copy to build the level from -- 2026-12-21 its machines
            # stood nowhere and the build said KeyError 'not on disc')
            if w and arc[:8].upper() == "LVLS_M2/":
                notes.append("%s: an Xbox-only map: its machines can be bought at their spots, but no machine model "
                             "stands there yet" % arc)
            continue
        except Exception as ex:                                 # noqa: BLE001
            notes.append("%s: the perk machines were not put in (%s: %s)" % (arc, type(ex).__name__, ex))
            continue
        if made is None:
            have.pop(arc, None)
        else:
            have[arc] = dict(want=w, files=made, pieces=_pieces_in(de, arc))
        try:
            s._drop_level(arc)
            s._side_cache_clear()
        except Exception:                                       # noqa: BLE001
            pass


def _tex_rgba(raw):
    """A loose .tex as an (h, w, 4) picture, or None."""
    import numpy as np
    from . import texture as T
    try:
        r = T.decode_tex_file(raw)
    except Exception:                                           # noqa: BLE001
        return None
    if not r:
        return None
    w, h, px = r
    return np.frombuffer(bytes(px), np.uint8).reshape(h, w, 4).copy()


PERK_MARK = "survival_perks.txt"      # in a level's mods folder copy made here


class _XboxOnlyMap(Exception):
    """A map the PS2 disc does not have (the Xbox game's own Coliseum)."""


def _perk_level(s, de, arc, machines, read, MA, notes):
    """The level's mods folder copy made again with these machines (none: the copy taken away) -> its files or None."""
    from . import collcreate as CC
    group, fname = arc.split("/", 1)
    folder = CC.mods_folder(de, arc) or os.path.join(de.mods, group.lower(), fname.lower())
    mark = os.path.join(folder, PERK_MARK)
    stem = CC.level_stem(arc)
    ours = os.path.exists(mark)
    # the level's own model files only: Survival's spawn files (.aisp, .enm, shop .csv) sit in this folder too
    if os.path.isdir(folder) and not ours and any(
            f.lower().startswith(stem) and f.lower().endswith((".rsc", ".xrsc", ".znes", ".xznes", ".bnds", ".xbnds"))
            for f in os.listdir(folder)):
        return _perk_level_own(s, de, arc, machines, MA, notes, folder, read)
    if ours:                                    # the copy made before: gone, the level as the game has it again
        for f in open(mark, encoding="utf-8").read().split():
            try:
                os.remove(os.path.join(folder, f))
            except OSError:
                pass
        os.remove(mark)
    if not machines:
        return None
    # the stock level's files: the working disc's PS2 ones, the Xbox game's .xrsc
    try:
        names = [e.name for e in s.disc.archive(arc)]
    except KeyError:
        raise _XboxOnlyMap(arc)
    take = [n for n in names if n.lower() == stem + ".rsc" or (n.lower().startswith(stem + "_")
                                                               and n.lower().endswith((".znes", ".bnds")))]
    xbox = _xbox_game(de)
    files = {}
    for n in take:
        b = s.disc.read(arc, n)
        if n.lower().endswith((".znes", ".bnds")):
            # each console's disc has its own copy of these lists, right for its own bundle only (the PS2's names
            # Xbox chunks the Xbox's .xrsc does not have where they are: the fence's collision 59-69 for 65-75):
            # the PS2's, with each node's Xbox number from the Xbox's own list
            xb = xbox(arc, n)
            if xb:
                xnum = dict(re.findall(r"node\s+(\S+)\s*\{[^{}]*?resourceIndexXbox\s+(-?\d+)",
                                       xb.decode("latin-1")))
                text = b.decode("latin-1")

                def fix(m, _x=xnum):
                    body = m.group(0)
                    if m.group(1) in _x:
                        body = re.sub(r"(resourceIndexXbox\s+)-?\d+", lambda q: q.group(1) + _x[m.group(1)], body, count=1)
                    return body
                b = re.sub(r"node\s+(\S+)\s*\{[^{}]*?resourceIndexXbox\s+-?\d+", fix, text).encode("latin-1")
        files[n.lower()] = b
    xr = xbox(arc, stem + ".xrsc")
    if xr is None:
        raise ModeError("the Xbox game files are not set, or have no %s" % (stem + ".xrsc"))
    files[stem + ".xrsc"] = xr
    os.makedirs(folder, exist_ok=True)
    for n, b in files.items():
        with open(os.path.join(folder, n), "wb") as f:
            f.write(b)
    with open(mark, "w", encoding="utf-8") as f:
        f.write(" ".join(sorted(files)))
    s._drop_level(arc)
    store = CC.folder_store(de, arc)
    if store is None:
        raise ModeError("the level copy could not be read")
    lvl = s.level(arc)
    own = perk_models(de)
    cracks = {}
    shared = {}   # (the pictures put in by now: the same one is stored once, 25 doors of 7 states have one wood)
    store.hold()                                # (written once, after the last piece)
    for key, (model, x, y, z, *zname) in sorted(machines.items()):
        if model.startswith("plank:"):           # a barricade's plank, in one of its two states (a crack's)
            spec = json.loads(model[6:])
            tris, mats, textures = MA.from_mesh(_plank_mesh(spec, spec["k"], spec["state"]))
            MA.add(store, lvl, tris, mats, textures, name=zname[0], collision=spec["state"] == 1, shared=shared)
            cracks[zname[0][7:]] = BOARD_CRK          # crack01zb0k1 -> zb0k1 (its .crk: zb0k1.crk)
            continue
        if model.startswith("zpiece:"):         # a Zombies map's door / debris, wall buy, box
            crk = _zpiece_add(store, lvl, MA, model, zname[0], folder, shared)
            if crk:
                cracks[crk[:-4]] = _door_crk(int(json.loads(model[7:]).get("states") or 2))
            continue
        got = _machine_mesh(model, key, arc, own, read, MA, notes, (x, y, z),
                            float(zname[0]) if zname and isinstance(zname[0], (int, float)) else 0.0)
        if got:
            tris, mats, textures = got
            MA.add(store, lvl, tris, mats, textures, name="svperk_" + key.split("_", 1)[1][:12], collision=True, shared=shared)
    store.release()
    for c, text in sorted(cracks.items()):     # each plank's / door's crack file
        with open(os.path.join(folder, c + ".crk"), "wb") as f:
            f.write(text.encode("latin-1"))
        files[c + ".crk"] = b""
    if cracks:
        with open(mark, "w", encoding="utf-8") as f:
            f.write(" ".join(sorted(files)))
    # the Xbox reads its own zone files (.xznes, the Xbox bundle's numbers in resourceIndexXbox): the Xbox game's,
    # with the machines' nodes -- from the .znes the Xbox build made them with 0s for a map the game has (2026-12-21:
    # no machine to be seen on the Xbox)
    for zn in [f for f in os.listdir(folder) if f.lower().endswith(".znes")]:
        text = open(os.path.join(folder, zn), "rb").read().decode("latin-1")
        blocks = re.findall(r"(?ms)^node zone_(?:svperk|crack0\dz[bd])\S* \{.*?^\}", text)
        if not blocks:
            continue
        xs = xbox(arc, zn[:-5] + ".xznes")
        if xs is None:
            notes.append("%s: no %s in the Xbox game: its machines are not seen there" % (arc, zn[:-5] + ".xznes"))
            continue
        xt = xs.decode("latin-1")
        nl = "\r\n" if "\r\n" in xt else "\n"
        add = [re.sub(r"(resourceIndex\s+)-?\d+", r"\g<1>0", b, count=1).replace("\r\n", "\n").replace("\n", nl)
               for b in blocks]
        xt = re.sub(r"NumInstNodes\s+(\d+)", lambda m: "NumInstNodes %d" % (int(m.group(1)) + len(add)), xt, count=1)
        xt = xt.rstrip() + nl + nl.join(add) + nl
        name = zn[:-5].lower() + ".xznes"
        with open(os.path.join(folder, name), "wb") as f:
            f.write(xt.encode("latin-1"))
        files[name] = b""
        with open(mark, "w", encoding="utf-8") as f:
            f.write(" ".join(sorted(files)))
    return sorted(files)


_OWN_MARK = "survival_extras.txt"
_OURS = re.compile(r"(?i)^(zone|bound)_(svperk_|crack0\dz[bd])")


def _xbox_only_aside(de, arc, notes):
    """A mods-folder level's own .znes / .bnds kept for the Xbox alone (data_editor/xbox_only): the machines and boards go
    into the level's files, and a stale Xbox copy beside them shipped the old ones (2026-12-23: three of every machine,
    boards left in the windows, nothing solid) -- set aside into the cache, said so."""
    import shutil as _sh
    from . import collcreate as CC
    stem = CC.level_stem(arc)
    xo = os.path.join(de.home, "xbox_only", *[x.lower() for x in arc.split("/")])
    if not os.path.isdir(xo):
        return
    from .sideonly import XboxLayer
    layer = XboxLayer(de)
    for f in sorted(os.listdir(xo)):
        lf = f.lower()
        if lf.startswith(stem) and lf.endswith((".znes", ".xznes", ".bnds", ".xbnds")):
            dest = os.path.join(getattr(de, "cache", None) or os.path.join(de.home, "cache"), "xbox_only_aside",
                                *[x.lower() for x in arc.split("/")])
            os.makedirs(dest, exist_ok=True)
            _sh.copyfile(os.path.join(xo, f), os.path.join(dest, f))
            layer.drop(archive=arc, name=f)   # (its entry in xbox_only.json with it: the build looks the file up there)
            if os.path.exists(os.path.join(xo, f)):
                os.remove(os.path.join(xo, f))
            notes.append("%s: its Xbox-only %s set aside (the Zombies pieces go in the level's own files; kept in %s)"
                         % (arc, f, dest))


def _strip_ours(de, arc, folder):
    """Our machines' and boards' nodes (_OURS) out of a mods-folder level's .znes / .xznes / .bnds / .xbnds; their
    collision chunks emptied. -> how many nodes went."""
    from . import collcreate as CC
    stem = CC.level_stem(arc)
    gone = 0
    store = CC.folder_store(de, arc)
    if store is not None:
        names = set()
        for f in store.bnds:
            names |= {n for n in re.findall(r"(?m)^node\s+(\S+)\s*\{", store.read(f).decode("latin-1")) if _OURS.match(n)}
        if names:
            gone += CC.remove_many(store, sorted(names))
    for f in sorted(os.listdir(folder)):
        if not (f.lower().startswith(stem) and f.lower().endswith((".znes", ".xznes"))):
            continue
        p = os.path.join(folder, f)
        text = open(p, encoding="latin-1").read()
        names = [n for n in re.findall(r"(?m)^node\s+(\S+)\s*\{", text) if _OURS.match(n)]
        hit = 0
        for n in names:
            span = CC._find_node(text, n)
            if not span:
                continue
            a, b = span
            while b < len(text) and text[b] in "\r\n":
                b += 1
            text = text[:a] + text[b:]
            hit += 1
        if hit:
            with open(p, "w", encoding="latin-1", newline="") as fh:
                fh.write(CC._bump(text, -hit))
            gone += hit
    _sweep_orphans(de, arc)
    return gone


def _sweep_orphans(de, arc):
    """The models of machines and boards taken out before (their zone nodes gone, the model left in the bundle) made a
    speck far under the level, as the editor's Delete does (2026-12-25, the user: "no model or collision draws chunk
    991" moving a machine -- the Mansion's bundle kept eleven old machines, drawn in the editor where they had stood).
    Only ours: a model chunk no zone uses whose materials carry our names (svperk_..., crack0..z.. -- MA.add names them
    after the node); the Zombie Test map has hundreds of the level's own models drawn from other files."""
    from . import collcreate as CC, modeladd as MA
    store = CC.folder_store(de, arc)
    if store is None:
        return 0
    users = MA.chunk_users(store)
    R = MA._lib()[4]
    ours = re.compile(rb"svperk_|crack0\dz[bd]")
    nums = []
    for plat in ("ps2", "xbox"):
        fname = MA._bundle(store, plat)
        if not fname:
            continue
        data = store.read(fname)
        for i, c in enumerate(R.read_chunks(data), 1):
            if c.tag != "MOD0" or ("zone", plat, i) in users or len(c.data) <= 1000:
                continue
            try:
                mats = MA._decode(data, i, plat == "xbox")[1]
            except Exception:                                   # noqa: BLE001
                continue
            if mats and all(ours.match((m.name or "").encode("latin-1", "replace")) for m in mats):
                nums.append({plat: i})
    if nums:
        MA.empty_model_chunks(store, nums)
    return len(nums)


def _perk_level_own(s, de, arc, machines, MA, notes, folder, read=None):
    """A level that is the mod's own (a new map, one exported over a map): its machines and boards put in where it is --
    the ones put in last time deleted first (their nodes and collision, by name), then the wanted ones added."""
    from . import collcreate as CC
    import hashlib as _h
    import shutil as _sh
    # its clean copy (2026-12-22): the level's model files with none of ours, kept in _svbase -- each time made again
    # from it (taking ours out one by one left every old model's pictures in the bundle: Zombie Test's .xrsc grew to
    # 6.8 MB). Taken again whenever the files are not as the last time left them (the user edited the level).
    stem = CC.level_stem(arc)
    # (outside the level's folder: what is in that folder goes into the game's archive -- a sub-folder too, flattened
    # over the level's own files, 2026-12-22)
    base = os.path.join(getattr(de, "cache", None) or os.path.join(de.home, "cache"), "svbase",
                        *[x.lower() for x in arc.split("/")])
    model_files = sorted(f for f in os.listdir(folder) if f.lower().startswith(stem)
                         and f.lower().endswith((".rsc", ".xrsc", ".znes", ".xznes", ".bnds", ".xbnds"))
                         and "_nav." not in f.lower() and "_view." not in f.lower())

    def digests():
        out = {}
        for f in model_files:
            with open(os.path.join(folder, f), "rb") as fh:
                out[f] = _h.sha1(fh.read()).hexdigest()
        return out
    after_path = os.path.join(base, "after.json")
    try:
        after = json.load(open(after_path, encoding="utf-8"))
    except (OSError, ValueError):
        after = None
    if after and after == digests() and all(os.path.isfile(os.path.join(base, f)) for f in model_files):
        for f in model_files:                   # as we left it: back to the clean copy
            _sh.copyfile(os.path.join(base, f), os.path.join(folder, f))
        s._drop_level(arc)
        clean = True
    else:
        clean = False
    # every machine and board of ours there now taken out of the level's OWN files (the mods folder: s.level reads the
    # working disc's copy when the disc has the map, and the deletes went there -- 2026-12-23: the user's Zombie Test
    # kept three of every machine, stacked, and a cleared board or debris still stood as its copy): their nodes out of
    # the zone and collision files (as the editor's Delete does), their collision chunks made to stop nothing
    try:
        _xbox_only_aside(de, arc, notes)
        n_gone = _strip_ours(de, arc, folder)
        if n_gone:
            s._drop_level(arc)
    except Exception as ex:                                     # noqa: BLE001
        notes.append("%s: the old machines and boards could not be taken out (%s)" % (arc, ex))
        return None
    mark = os.path.join(folder, _OWN_MARK)
    if os.path.exists(mark):
        for f in open(mark, encoding="utf-8").read().split():
            try:
                os.remove(os.path.join(folder, f))
            except OSError:
                pass
        os.remove(mark)
    if not clean:                               # the clean copy taken now
        os.makedirs(base, exist_ok=True)
        for f in model_files:
            _sh.copyfile(os.path.join(folder, f), os.path.join(base, f))
        try:
            os.remove(after_path)
        except OSError:
            pass
    if not machines:
        return []
    store = CC.folder_store(de, arc)
    if store is None:
        notes.append("%s: the level's own copy could not be read" % arc)
        return None
    lvl = s.level(arc)
    made = []
    shared = {}
    store.hold()                                # (written once, after the last piece)
    own = perk_models(de)
    for key, (model, x, y, z, *zname) in sorted(machines.items()):
        if model.startswith("plank:"):
            spec = json.loads(model[6:])
            tris, mats, textures = MA.from_mesh(_plank_mesh(spec, spec["k"], spec["state"]))
            MA.add(store, lvl, tris, mats, textures, name=zname[0], collision=spec["state"] == 1, shared=shared)
            crk = zname[0][7:] + ".crk"
            with open(os.path.join(folder, crk), "wb") as f:
                f.write(BOARD_CRK.encode("latin-1"))
            made.append(crk)
            continue
        if model.startswith("zpiece:"):
            crk = _zpiece_add(store, lvl, MA, model, zname[0], folder, shared)
            if crk:
                made.append(crk)
            continue
        # a perk machine (2026-12-21: on the mod's own maps too -- the Zombie Test map had none)
        got = _machine_mesh(model, key, arc, own, read, MA, notes, (x, y, z),
                            float(zname[0]) if zname and isinstance(zname[0], (int, float)) else 0.0)
        if got:
            tris, mats, textures = got
            MA.add(store, lvl, tris, mats, textures, name="svperk_" + key.split("_", 1)[1][:12], collision=True, shared=shared)
    store.release()
    with open(mark, "w", encoding="utf-8") as f:
        f.write(" ".join(sorted(set(made))))
    s._drop_level(arc)
    try:
        _regen_nav(s, arc, notes, *_nav_box(machines))
    except Exception as ex:                                     # noqa: BLE001
        notes.append("%s: the AI paths were not made again (%s)" % (arc, ex))
    with open(after_path, "w", encoding="utf-8") as f:   # how we left it
        json.dump(digests(), f)
    return sorted(set(made))


NAV_SPACING = 1.5
NAV_SPACING_DOOR = 2.3                  # (the spacing a map's network ends up at: kept, so the rows stay on the door)


def _nav_box(machines):
    """(the ground the paths are made over, x0 z0 x1 z1 or None; their spacing; the height no ground is over, or None)
    for a level with these pieces."""
    pts, ys = [], []                        # the pieces' places: the paths made fine round them (8 m more)
    for model, x, y, z, *_r in machines.values():
        if model.startswith(("plank:", "zpiece:")):
            x, y, z = json.loads(model.split(":", 1)[1]).get("at") or [0, 0, 0]
        pts.append((x, z))
        ys.append(y)
    box = (min(p[0] for p in pts) - 8, min(p[1] for p in pts) - 8, max(p[0] for p in pts) + 8,
           max(p[1] for p in pts) + 8) if pts else None
    # the grid lined up on the first door / debris: a row of points through its middle, so the paths go through
    # the doorway (2026-12-22, the user's video: a zombie stuck in the cleared doorway -- 2.6 m wide, between
    # two rows of a 2.3 m grid)
    doors = [json.loads(m.split(":", 1)[1]).get("at") for m, *_r in machines.values()
             if m.startswith("zpiece:") and json.loads(m.split(":", 1)[1]).get("kind") in ("door", "debris")]
    if box and doors:
        dx, dz = doors[0][0], doors[0][2]
        box = (dx - NAV_SPACING_DOOR * math.ceil((dx - box[0]) / NAV_SPACING_DOOR), dz - NAV_SPACING_DOOR *
               math.ceil((dz - box[1]) / NAV_SPACING_DOOR), box[2], box[3])
    return box, NAV_SPACING_DOOR if doors else NAV_SPACING, max(ys) + 50.0 if ys else None


def _walk_tris(g, only=None, top=None):
    """The triangles of a level's collision (its geometry()) a character walks on or into: not the windows' boards, the
    doors, old pieces' leftovers, or the sky (2026-12-27: Zombie Test's paths were all on its sky dome, 340 m up).
    only: a pattern the shells' names must match instead. top: nothing wholly over this height (the old Mansion's sky, 160 m
    up in the same shells as its walls)."""
    tris = []
    for m in g.get("meshes", []):
        name = str(m.get("name") or "")
        # (not the windows' boards: with them the hallways were cut off from the rest and dropped, and the zombies
        # in them stuck on the walls -- 2026-12-22)
        # (nor the doors' / debris: bought open there is a way through, which the paths had not -- the zombies stuck in
        # the doorway, 2026-12-22; shut, the piece itself keeps them out)
        # (nor a shell no node places -- "bound_1146": old pieces' leftovers in the bundle, not in the game -- which
        # walled the cleared doorway in for the paths)
        if only is not None and not re.match(only, name) or re.match(r"(?i)^bound_(crack0\dz[bd]|\d+$|sky)", name):
            continue
        P, I = m["positions"], m["indices"]
        vs = [tuple(P[k:k + 3]) for k in range(0, len(P), 3)]
        tris += [(vs[I[k]], vs[I[k + 1]], vs[I[k + 2]]) for k in range(0, len(I), 3)]
    if top is not None:
        tris = [t for t in tris if min(p[1] for p in t) <= top]
    return tris


def _regen_nav(s, arc, notes, box=None, spacing=None, top=None):
    """The level's AI paths made again over its collision now that the machines and boards stand in it (as the Collision
    editor's Generate AI paths does, every 1.5 m, round cliffs): 2026-12-22, the user: "zombies not pathfinding to the
    player correctly and getting stuck on walls and objects" -- Zombie Test's were made before any of them stood there,
    every 3 m, which left the 2.4 m hallways without a point."""
    from . import navgen
    s._drop_level(arc)
    lvl = s.level(arc)
    lnes = [n.source for n in lvl.nodes if n.kind == "line" and "navpath" in n.name.lower()]
    target = lnes[0] if lnes else None
    if not target:
        return                                  # (a level whose paths were never generated: as they are)
    g = lvl.geometry()
    text = lvl._read(target).decode("latin-1")
    keep = "navpath_keep" in text.lower()       # (a level whose own paths are to stay: only cut round our pieces)
    tris = _walk_tris(g, r"(?i)^bound_svperk" if keep else None, None if keep else top)
    if not tris:
        return
    if keep:
        # 2026-12-26: the Mansion made of the real levels: its 900-point network (stairs, both floors, the town) was
        # thrown away for a 265-point grid over the whole map, with no way upstairs -- zombies stood still 25 m off
        new, cut = navgen.cut_paths(text, tris)
        if not cut:
            return                              # (nothing of ours stands on a path: as it is)
    else:
        lines = navgen.generate(tris, spacing=spacing or NAV_SPACING, cliffs=35.0, bounds=box)
        if not lines:
            return
        new, _removed, _added = navgen.rewrite_paths(text, lines, replace=True)
    s.write(arc, target, new.encode("latin-1"), "Showdown game modes: AI paths round the machines", None,
            _mirror_mp=False)
    nav_name = re.sub(r"_path\.lnes$", "_nav.rsc", target, flags=re.I)
    nav = navgen.build_nav(new)
    have = {e.name.lower() for e in lvl.dave}
    folder = s._mods_folder_of(arc)
    if folder:
        have |= {f.lower() for f in os.listdir(folder)}
    if nav_name.lower() in have:
        s.write(arc, nav_name, nav, "Showdown game modes: AI paths round the machines", None, _mirror_mp=False)
    xname = nav_name[:-4] + ".xrsc"
    if folder and xname.lower() in have:
        s.write(arc, xname, navgen.xbox_nav(nav), "Showdown game modes: AI paths round the machines", None,
                _mirror_mp=False)
    if keep:                                    # its view names the paths' points by number: the new numbers
        from . import doorwork as DW
        was = navgen.build_nav(text)
        for vname in (nav_name[:-8] + "_view.rsc", nav_name[:-8] + "_view.xrsc"):
            view = DW._read(s, arc, vname) if vname.lower() in have else None
            top = navgen.view_rooms(view) if view else None
            if top and top[1] < len(navgen.nav_points(was)):
                DW._put(s, arc, vname, navgen.move_view(view, was, nav), "Showdown game modes: AI rooms", "showdown_modes")
    s._drop_level(arc)


ROOM_STAMPS = "survival_ai_rooms.json"          # (in the cache) {side/level: {path, view: their sha1}} as last seen right


def _ai_rooms_all(s, de, want, notes, stop):
    """Every Showdown map of the mod's own given what the AI finds its way with (2026-12-27): AI rooms and the view file
    that belongs to its paths, where it has none that fit; its paths made again where they are not on its ground."""
    from . import collcreate as CC
    for group in ("lvls_m2", "lvls_m4"):
        top = os.path.join(de.mods, group)
        for f in sorted(os.listdir(top)) if os.path.isdir(top) else []:
            arc = ("%s/%s" % (group, f)).upper()
            folder = os.path.join(top, f)
            stem = CC.level_stem(arc)
            if not f.lower().endswith(".dat") or not os.path.isfile(os.path.join(folder, stem + ".lvl")) or \
                    os.path.exists(os.path.join(folder, PERK_MARK)):
                continue
            stop("before the AI rooms of " + arc)
            try:
                _ai_rooms(s, de, arc, folder, want.get(arc) or {}, notes)
            except Exception as ex:                             # noqa: BLE001
                notes.append("%s: its AI rooms were not checked (%s: %s)" % (arc, type(ex).__name__, ex))


def _ai_rooms(s, de, arc, folder, machines, notes):
    from . import collcreate as CC, doorwork as DW, navgen
    import hashlib as _h
    label, stem, xbox = "Showdown game modes: AI rooms", CC.level_stem(arc), DW._xbox(s)
    here = {f.lower(): f for f in os.listdir(folder)}

    def read(name):
        try:
            return DW._read(s, arc, here.get(name.lower(), name))
        except Exception:                                       # noqa: BLE001
            return None

    def put(name, data):
        name = here.get(name.lower(), name)
        if read(name) != data:
            DW._put(s, arc, name, data, label, "showdown_modes")
    sha = lambda b: _h.sha1(b or b"").hexdigest()               # noqa: E731
    path = read(stem + "_path.lnes")
    lvl_text = (read(stem + ".lvl") or b"").decode("latin-1")
    if not path or not re.search(r"(?m)^node\s", path.decode("latin-1")):
        return                                                  # (no paths: a map its maker has not given any)
    views = [stem + "_view.xrsc", stem + "_view.rsc"]
    mine = views[0] if xbox else views[1]
    stamp_path = os.path.join(de.cache, ROOM_STAMPS)
    try:
        with open(stamp_path, encoding="utf-8") as fh:
            stamps = json.load(fh)
    except (OSError, ValueError):
        stamps = {}
    key = ("xbox/" if xbox else "ps2/") + arc
    was = stamps.get(key) or {}
    listed = list(dict.fromkeys(x.lower() for x in re.findall(r"(\S+\.bxes)", lvl_text)))
    files = {f: (read(f) or b"").decode("latin-1") for f in listed}
    rooms = [(f, r) for f in listed for r in navgen.room_boxes(files[f])]
    ours = all(re.match(r"box_AIROOM_High_svroom\d+_01$", r[0]) for _f, r in rooms)

    def fits(view, points):
        v = navgen.view_rooms(view) if view else None
        return bool(v and rooms and v[0] == len(rooms) and v[1] < points)

    def seen(view):
        stamps[key] = {"path": sha(path), "view": sha(view)}
        os.makedirs(de.cache, exist_ok=True)
        with open(stamp_path, "w", encoding="utf-8") as fh:
            json.dump(stamps, fh, indent=1)
    view = read(mine)
    if was.get("path") == sha(path) and was.get("view") == sha(view) and rooms:
        return
    nav = navgen.build_nav(path.decode("latin-1"))
    points = navgen.nav_points(nav)
    if not points:
        return
    tris, over = None, _nav_box(machines)[2]
    if b"navpath_keep" not in path.lower():
        # its paths on its ground? (made while its sky had collision, they were on the sky)
        tris = _walk_tris(s.level(arc).geometry(), None, over)
        grid = navgen._Grid(tris)
        some = points[::max(1, len(points) // 200)]
        off = sum(1 for p in some if not any(abs(h - p[1]) < 1.0 for h, _n in grid.column(p[0], p[2])))
        if tris and off * 2 > len(some):
            _regen_nav(s, arc, notes, *_nav_box(machines))
            path = read(stem + "_path.lnes")
            nav = navgen.build_nav(path.decode("latin-1"))
            points, was = navgen.nav_points(nav), {}
            notes.append("%s: its AI paths were not on its ground: made again (%d points)" % (arc, len(points)))
            view = None
    if not fits(view, len(points)):             # the other console's, the same but for its padding
        other = read(views[1] if xbox else views[0])
        if fits(other, len(points)) and not was:
            view = navgen.pad_view(other, xbox)
            put(mine, view)
    # (a view that fits is trusted, but for one left as it was while the paths under it were made again)
    if fits(view, len(points)) and not (was and was.get("path") != sha(path) and was.get("view") == sha(view)):
        return seen(view)
    if not ours and not all(r[3] for _f, r in rooms):
        notes.append("%s: its AI rooms do not go with its paths, and some are turned: left as they are" % arc)
        return
    tris = _walk_tris(s.level(arc).geometry(), None, over) if tris is None else tris
    got = navgen.rooms_and_view(tris, nav, None if ours else [r[:3] for _f, r in rooms], None if xbox else PS2_VIEW)
    if not got:
        notes.append("%s: no ground round its AI paths: no AI rooms made" % arc)
        return
    text, view, told = got
    if text is not None:
        target = stem + "_ai_rooms.bxes"
        if re.search(r"(?m)^Box\s", re.sub(r"(?m)^Box\s+box_AIROOM_High_svroom", "", files.get(target, ""))):
            target = stem + "_sv_rooms.bxes"    # (that one has boxes of the map's own)
        put(target, text.encode("latin-1"))
        if target not in listed:
            put(stem + ".lvl", CC.list_boxes(lvl_text, target).encode("latin-1"))
    view = navgen.pad_view(view, xbox)
    put(mine, view)
    seen(view)
    s._drop_level(arc)
    notes.append("%s: %s, so the AI finds its way (%s)" % (
        arc, "%d AI room(s) made over its paths" % len(told) if text is not None else "the view of its AI rooms made again",
        ", ".join("%d%%" % round(100 * v) for _n, v in told)))


PS2_VIEW = 82432                                # (the biggest a shipped map has: the Mansion's)


def _xbox_banks(s, d, label):
    """The Xbox's copies of the made banks: the bank's .xhd / .xbd from the Xbox game, as the mod's own (the Xbox build
    gives them to the game by name, as Media > Audio's edits) -> [written]."""
    from .studio import _xbox_bank_files, _xbox_bank_write, _xbox_mod_bank_data
    out = []
    for new, old in made_banks(d).items():
        if _xbox_mod_bank_data(s, "snd_%d.bd" % new) is not None:
            continue                                   # made already: its sounds may have been changed since
        try:
            xh, xb = _xbox_bank_files(s, "snd_%d.bd" % old)
        except Exception as ex:                                 # noqa: BLE001
            out.append("(the Xbox's copy of bank %d is not made: %s)" % (new, ex))
            continue
        _xbox_bank_write(s, "snd_%d.bd" % new, xh, xb, label)
        out.append("Master/snd_%d.xhd, .xbd" % new)
    return out


def _bring_keeper(s, code, label):
    """The PS2's SWAT.DAT given the shopkeeper's files from a level's archive when it has none (a character only a
    story level has) -> [written]. own01, the game's gun shop owner, is in SWAT.DAT already."""
    from . import cast as cast_mod
    from . import charbring
    from . import doorwork as DW
    code = code.lower()
    if code + ".cr" in DW._names(s, "SWAT.DAT"):
        return []
    for arc in s.disc.archives():
        try:
            a = s.disc.archive(arc)
            names = {e.name.lower(): e.name for e in a}
        except Exception:                                       # noqa: BLE001
            continue
        if code + ".cr" not in names:
            continue
        try:
            info = cast_mod.read_creature(a.read(names[code + ".cr"]))
        except Exception:                                       # noqa: BLE001
            info = {}
        stems = {code, (info.get("render") or code).lower(), (info.get("skel") or code).lower()}
        take = [n for low, n in names.items() if not low.endswith(charbring.SCRIPTS) and
                any(low.startswith(st + ".") or low.startswith(st + "_") or re.fullmatch(re.escape(st) + r"\d\d\.\w+", low)
                    for st in stems)]
        out = []
        for n in sorted(take):
            DW._put(s, "SWAT.DAT", n, a.read(n), label, "showdown_modes")
            out.append("SWAT.DAT/%s (the shopkeeper, from %s)" % (n, arc))
        return out
    return []


def _stock_of(s, arc):
    """The unedited disc's mpmode.swui (the rows are rewritten from it each time)."""
    try:
        return s.vanilla.archive(arc).read("mpmode.swui")
    except Exception:                                           # noqa: BLE001
        return None


# Three maps have another sound list on the Xbox (Sunset Canyon, Fairground, Widows Patch: SndBegin 6100, 6000, 5900; the
# PS2's 1700, 1900, 300). The mode's PS2 files do not name those, so the recomp gets them beside its mode files.
XBOX_VOICE_LISTS = ("snd_6198.csv", "snd_6098.csv", "snd_5998.csv")


def _xbox_game(de):
    """read(archive, file) -> bytes or None, of the Xbox game's own files whichever console the Studio is on."""
    from .xboxdisc import XboxDisc
    from .xboxmode import xbox as _xbox
    st = _xbox(de).state()
    root = st.get("reference") or (st.get("backup") if st.get("backup_exists") else "") or st.get("assets")
    disc = XboxDisc(root) if root and os.path.isdir(root) else None

    def read(arc, name):
        try:
            return disc.read(arc, name) if disc else None
        except Exception:                                       # noqa: BLE001
            return None
    return read


def _parts_up(de, zmaps):
    """The maps with each shield part that lies under the drawn floor lifted onto it (2026-12-29, the user: "The one lower left shield
    part seems to have no model": it had, 31 cm under the ground of the station, kept from before that ground was raised)."""
    from . import boss_models
    out = dict(zmaps)
    for mp, zm in zmaps.items():
        parts = (zm or {}).get("shield_parts") if isinstance(zm, dict) else None
        if not parts:
            continue
        pts = [q["at"] for q in parts]
        for n in ("2", "4"):
            try:
                hs = boss_models.floors(os.path.join(de.mods, "lvls_m" + n, "%s%s.dat" % (mp, n)), "lvl_%s%s" % (mp, n), pts)
            except Exception as ex:                             # noqa: BLE001
                print("The floor under the shield's parts of %s was not read: %s" % (mp, ex))
                hs = None
            if hs:
                break
        if not hs:
            continue
        new = []
        for i, (q, h) in enumerate(zip(parts, hs), 1):
            y = float(q["at"][1])
            up = [v for v in h if y + 0.02 < v <= y + 0.6]
            if up and not any(abs(v - y) <= 0.02 for v in h):
                q = dict(q, at=[q["at"][0], round(max(up), 3), q["at"][2]])
                print("Shield part %d of %s lay %.2f m under the ground: put on it" % (i, mp, max(up) - y))
            new.append(q)
        out[mp] = dict(zm, shield_parts=new)
    return out


def write_xbox(de, folder, read=None):
    """hookmods.write_xbox's part: the recomp's mode files, and the Xbox's own sound lists with the voice lines."""
    d = load(de)
    xg = read or _xbox_game(de)

    def read_maps(arc, name):
        # a map the Xbox game has not (one of the user's own, Zombie Test): read as the Studio has it -- the perk
        # machines' spots worked out from its spawn points as the models were put there (2026-12-23, the user: "the
        # triggers for deadshot and phd aren't at their props": with no points here they went "beside the last machine")
        v = xg(arc, name)
        if v is None and str(arc).upper().startswith("LVLS_"):
            try:
                from . import doorwork as _DW
                v = _DW._read(de.s, arc, name)
            except Exception:                                   # noqa: BLE001
                v = None
        return v
    try:   # (the Weapons tab's stun % for the wstun lines, 2026-12-24)
        from . import weaponx as _WX
        d = dict(d, _wextras=_WX.load(de))
    except Exception:                                           # noqa: BLE001
        pass
    d = dict(d, _perk_icons=sorted(perk_icons(de)))   # (the perks with a HUD picture: perkicon lines, 2026-12-24)
    csnd = card_sounds(de)
    d = dict(d, _card_sounds=sorted(csnd))
    boss_files, zm = {}, zombie_maps(de)
    fights = [mp for m in d.get("modes") or [] if m.get("base") == "survival" for mp, _b in map_bosses(m["survival"], zm)]
    if fights:   # (the boss fight before the escape: his clips, the train they leave on)
        from . import boss_models
        try:
            boss_files, secs = boss_models.clips(xg)
            d = dict(d, _boss_secs=secs)
        except Exception as ex:                                 # noqa: BLE001
            print("The boss's get-up and barrier moves were not made: %s" % ex)
        try:
            from . import train_sound
            boss_files[train_sound.FILE] = train_sound.mix(xg)
        except Exception as ex:                                 # noqa: BLE001
            print("The train's leaving has no sound of its own: %s" % ex)
        trains = {}
        for mp in dict.fromkeys(fights):
            for n in ("2", "4"):
                try:
                    t = boss_models.train_in(os.path.join(de.mods, "lvls_m" + n, "%s%s.dat" % (mp, n)), "lvl_%s%s" % (mp, n))
                except Exception as ex:                         # noqa: BLE001
                    t = None
                    print("The train of %s was not found: %s" % (mp, ex))
                if t:
                    trains[mp] = t
                    break
        d = dict(d, _trains=trains)
    for name, text in recomp_files(d, read_maps, _parts_up(de, zm)).items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)
    files, missing = spawn_clips(d, zm, xg)
    files.update(boss_files)
    files.update(crawl_clips(run_twins(d)))
    with_windows = set()
    for name in os.listdir(folder):   # (the rules just written ask for them)
        if re.fullmatch(r"survival_mode\d+\.txt", name):
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                with_windows.update(x for line in f if line.startswith(("zwinclips ", "zfence ")) for x in line.split()[1:])
    files.update({SPAWN_CLIP_FILE % n: b for n, b in window_clips().items() if n in with_windows})
    if any(m.get("base") == "survival" and power_rules(m["survival"])["on"] for m in d.get("modes") or []):
        for k, p in csnd.items():
            with open(p, "rb") as f:
                files["card_%s.wav" % k] = f.read()
    for name in os.listdir(folder):   # (a spawn's clip no longer used)
        if re.fullmatch(r"zspawn_[\w\-]+\.anim|train_leaves\.wav|card_[a-z]+\.wav", name) and name not in files:
            os.remove(os.path.join(folder, name))
    for name, data in dict(down_clips(), **files).items():
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)
    if missing:
        print("Zombie spawns' clips left out (they pop in): " + "; ".join(missing))
    lists = {}
    if voice_names(d):
        lists = {f: b for (arc, f), b in voice_lists(d, read or _xbox_game(de)).items()
                 if arc == "SWAT.DAT" and f in XBOX_VOICE_LISTS}
    for name in XBOX_VOICE_LISTS:
        p = os.path.join(folder, name)
        if name in lists:
            with open(p, "wb") as f:
                f.write(lists[name])
        elif os.path.exists(p):
            with open(p, "rb") as f:
                ours = VOICE_MARK.encode() in f.read()
            if ours:
                os.remove(p)


# ---------------------------------------------------------------- routes (routes2._POST)
def _de(s):
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    if de is None:
        raise ModeError("the Data Editor folder is not set up")
    return de


def post_sd_modes(handler, s, body):
    de = _de(s)
    return dict(ok=True, data=load(de), catalog=catalog(s), perk_models=perk_models_info(de),
                perk_placeholders=perk_placeholders(de), placeholder_list=PERK_PLACEHOLDERS,
                placeholder_default=PERK_PROPS, perk_icons=perk_icons_info(de), card_sounds=card_sounds_info(de))


def post_sd_modes_save(handler, s, body):
    de = _de(s)
    try:
        d = save(de, body.get("data") or {})
        # (the editor's Save asks for no apply: the Build applies the saved modes, apply_for_build)
        written = apply(s, de, d) if body.get("apply", False) else []
    except ModeError as ex:
        return dict(ok=False, error_text=str(ex), problems=getattr(ex, "problems", []))
    return dict(ok=True, data=d, written=written, notes=ps2_notes(d),
                note_fields=[dict(text=msg, field=f) for msg, f in ps2_note_paths(d)])


def _reader(s):
    from . import doorwork as DW

    def read(arc, name):
        try:
            return DW._read(s, arc, name)
        except Exception:                                       # noqa: BLE001
            return None
    return read


def post_sd_banks(handler, s, body):
    """The characters' sound banks: [{bank, characters, copy_of}] (a made one: copy_of), and the first free number."""
    read = _reader(s)
    by = {}
    try:
        for e in s.game.archive("SWAT.DAT"):
            if e.ext != "swt":
                continue
            m = re.search(rb"CreatureSoundSet\s+(-?\d+)", s.game.read("SWAT.DAT", e.name) or b"")
            if m and int(m.group(1)) > 0:
                by.setdefault(int(m.group(1)), []).append(e.name[:-4].lower())
    except Exception:                                           # noqa: BLE001
        pass
    from . import sndbanks
    banks = [dict(bank=b, characters=sorted(cs)) for b, cs in sorted(by.items()) if read("SWAT.DAT", "snd_%d.csv" % b)]
    made = made_banks(body.get("data") or load(_de(s)))         # the editor's older way: made at Save and apply
    for b, old in sorted(made.items()):
        banks.append(dict(bank=b, characters=by.get(old, []), copy_of=old, name=next(
            (x.get("name") for x in (body.get("data") or {}).get("banks") or [] if int(x.get("bank", -1)) == b), "")))
    for b, v in sorted(sndbanks.made(_de(s)).items()):          # made in Media > Audio or here (files written)
        if b not in made:
            first = sndbanks.source_of(_de(s), b)
            banks.append(dict(bank=b, characters=by.get(first, []), copy_of=v["copy_of"], name=v["name"], made=True))
    return dict(ok=True, banks=banks, free=sndbanks.free(s))


def post_sd_bank_lines(handler, s, body):
    """A bank's codes and their takes: {bank, copy_of (a made bank not built yet reads its source's list)}."""
    read = _reader(s)
    bank = int(body.get("bank"))
    text = read("SWAT.DAT", "snd_%d.csv" % bank)
    if text is None and body.get("copy_of") not in (None, ""):
        text = read("SWAT.DAT", "snd_%d.csv" % int(body["copy_of"]))
    if text is None:
        return dict(ok=False, error_text="Bank %d has no list of sounds." % bank)
    src = bank if read("BANKS.DAT", "snd_%d.hd" % bank) is not None else int(body.get("copy_of") or bank)
    lines = bank_lines(text.decode("latin-1"), read("BANKS.DAT", "snd_%d.hd" % src))
    try:                       # a streamed take the game has no file for plays nothing, there or here
        have = {e.name.lower().rsplit(".", 1)[0] for e in (s.vanilla or s.disc).archive("STREAMS.DAT")}
        for ln in lines:
            for t in ln["takes"]:
                t["missing"] = bool(t["stream"]) and t["name"].lower() not in have
    except Exception:                                           # noqa: BLE001
        pass
    return dict(ok=True, bank=bank, lines=lines)


def post_sd_modes_reset(handler, s, body):
    de = _de(s)
    d = defaults()
    save(de, d)
    return dict(ok=True, data=d)


# ---------------------------------------------------------------- a Pack-a-Punched weapon's own HUD picture
# 2026-12-24, the user: "For HUD Icon for pack a punched weapons, add an option to import a custom image as the
# texture. Also, add a quick option for a gold tinted version of its default HUD Icon." A new loose hud_w_pap_<name>.tex
# in SWAT.DAT, the size and format of the weapon's own (the Xbox build converts it to its .xtex as any other texture);
# its name goes in the weapon's HUD icon column.
def _weapon_hud_icon(read, weapon):
    raw = read("SWAT.DAT", "invmasterlist.csv")
    if not raw:
        return None
    for row in raw.decode("latin-1").split("\n"):
        cells = row.split(",")
        if len(cells) > 2 and cells[0].strip().lower() == str(weapon).lower():
            name = cells[2].strip()
            return name if re.match(r"^hud_w_\w{1,40}$", name) else None
    return None


def _loose_tex(head_from, rgba):
    """A loose .tex (header copied from `head_from`: its size and format, 4 or 8 bits a pixel) of an (h, w, 4) picture."""
    import struct
    import numpy as np
    from PIL import Image
    from . import texture as T
    w, h, fmt, _lv = T.tex_header(head_from)
    n = 16 if fmt in T.TEX_P4 else 256
    if fmt not in T.TEX_P4 + T.TEX_P8:
        raise ValueError("the weapon's HUD picture is not a palette one (format %d)" % fmt)
    im = Image.fromarray(np.ascontiguousarray(rgba), "RGBA")
    q = im.quantize(colors=n, method=Image.Quantize.FASTOCTREE)
    pal = (q.getpalette(rawmode="RGBA") or [])[:4 * n]
    pal += [0] * (4 * n - len(pal))
    idx = np.asarray(q, np.uint8).reshape(-1)
    out = bytearray(head_from[:T.TEX_HEADER])
    for i in range(n):
        r, g, b, a = pal[4 * i:4 * i + 4]
        out += bytes((b, g, r, a))
    if n == 16:
        lo, hi = idx[0::2], idx[1::2]
        out += bytes((lo & 0x0F) | ((hi & 0x0F) << 4))
    else:
        out += idx.tobytes()
    if len(out) < len(head_from):
        out += head_from[len(out):]
    return bytes(out)


def post_sd_pap_icon(handler, s, body):
    """{weapon (the plain one), up (the Pack-a-Punched one), how: gold | image, png (base64, for image)} -> {icon}."""
    import base64
    import io
    import numpy as np
    from PIL import Image
    from . import doorwork as DW
    read = _reader(s)
    base, up = str(body.get("weapon") or "").lower(), str(body.get("up") or "").lower()
    own = _weapon_hud_icon(read, base) or _weapon_hud_icon(read, up)
    if not own:
        return dict(ok=False, error_text="%s has no HUD picture of its own to start from." % base)
    raw = read("SWAT.DAT", own + ".tex") or read("SWAT.DAT", own.lower() + ".tex")
    pic = _tex_rgba(raw) if raw else None
    if pic is None:
        return dict(ok=False, error_text="%s.tex could not be read." % own)
    h, w = pic.shape[:2]
    if body.get("how") == "gold":
        f = pic[..., :3].astype(np.float32) / 255.0
        lum = (0.3 * f[..., 0] + 0.59 * f[..., 1] + 0.11 * f[..., 2])[..., None]
        gold = np.array([1.0, 0.78, 0.25], np.float32)
        out = np.clip((0.25 + 1.1 * lum) * gold * 255.0 + (lum > 0.8) * 40.0, 0, 255).astype(np.uint8)
        rgba = np.dstack([out, pic[..., 3]])
    else:
        try:
            data = str(body.get("png") or "")
            im = Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[-1]))).convert("RGBA")
        except Exception as ex:                                 # noqa: BLE001
            return dict(ok=False, error_text="The picture could not be read: %s" % ex)
        im.thumbnail((w, h), Image.LANCZOS)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
        rgba = np.asarray(canvas)
        # (the file's rows as the game's: decode_tex_file gives them as stored -- written the same way back)
    name = "hud_w_pap_" + re.sub(r"\W", "", up)[:30]
    DW._put(s, "SWAT.DAT", name + ".tex", _loose_tex(raw, rgba), "%s.tex: %s's Pack-a-Punch HUD picture" % (name, up), "pap_icon")
    return dict(ok=True, icon=name, w=w, h=h)


# ---------------------------------------------------------------- the perks' HUD badges as pictures
# 2026-12-24, the user: "I have textures here I'd like to use for the perk icons in game. Also add the option to change
# the Perk icon next to the perk machine models settings." Each perk's picture is kept in data_editor/perk_icons/<kind>.png
# (64 x 64, its shape kept, transparency kept -- the user's own folder is not needed after); a Build writes it into
# SWAT.DAT as hud_perk_<kind>.tex (the game's own 64 x 64 HUD icons' form, hud_icon1.tex: 8 bits a pixel, a 256-colour
# palette with alpha) and the mode file says "perkicon <the game's perk number> hud_perk_<kind>". No picture: the text badge.
PERK_ICON_DIR = "perk_icons"
PERK_ICON_INFO = "perk_icons.json"      # {"files": {kind: the picture's own name}, "folder": the Gold Rush folder last used}
PERK_ICON_SIZE = 64
PERK_ICON_KINDS = [k for k in PERK_IDS if k != "packapunch"]   # (Pack-a-Punch has no badge)
# the power-up cards' own fronts and back (2026-12-28, the user: "The textures are going to be custom ones"): kept beside them, their
# shape and size kept (512 a side at most); power_models.py puts them on the cards and in the HUD
CARD_PIC_KINDS = ["card_" + k for k in POWER_CARDS] + ["card_back"]
CARD_PIC_SIZE = 512
CARD_SOUND_SECS = 10                   # a card's own pickup sound: at most this long
GOLD_RUSH = {"doubletap": "gold_double_tap", "juggernog": "gold_jugg", "quickrevive": "gold_quick_revive",
             "staminup": "gold_staminup", "speedcola": "gold_speed_cola", "phdflopper": "gold_phd",
             "deadshot": "gold_dead_shot", "mulekick": "gold_mule_kick", "widowswine": "gold_widows_wine",
             "phdslider": "gold_phd_slider"}
GOLD_RUSH_FOLDER = os.path.join(os.path.expanduser("~"), "Downloads", "Warpoulpe Gold Rush perk shaders", "texture_assets",
                                "warpoulpe", "perk_shaders", "gold_rush_perk_shaders")   # (where the download unpacks)
# the header of the game's 64 x 64 HUD icons (hud_icon1.tex, hud_super_armor.tex): width, height, format 14, 1 level, flags
_PERK_TEX_HEAD = struct.pack("<7H", PERK_ICON_SIZE, PERK_ICON_SIZE, 14, 1, 1, 0, 0)


def _perk_icon_info(de):
    try:
        with open(os.path.join(de.home, PERK_ICON_INFO), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _perk_icon_info_save(de, info):
    with open(os.path.join(de.home, PERK_ICON_INFO), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)


def perk_icons(de):
    """{kind: the 64 x 64 PNG's path} the perks with a picture of their own."""
    out = {}
    for k in PERK_ICON_KINDS:
        p = os.path.join(de.home, PERK_ICON_DIR, k + ".png")
        if os.path.isfile(p):
            out[k] = p
    return out


def card_pictures(de):
    """{card_<kind> / card_back: the PNG's path} the power-up cards with a picture of the user's own."""
    ps = {k: os.path.join(de.home, PERK_ICON_DIR, k + ".png") for k in CARD_PIC_KINDS}
    return {k: p for k, p in ps.items() if os.path.isfile(p)}


def card_sounds(de):
    """{kind: the kept .wav's path} the power-up cards with a pickup sound of the user's own (2026-12-29: "For powerups, add the
    option to add audio that plays when picking up a card")."""
    ps = {k: os.path.join(de.home, PERK_ICON_DIR, "card_%s.wav" % k) for k in POWER_CARDS}
    return {k: p for k, p in ps.items() if os.path.isfile(p)}


def card_sound_wav(data, name="", most=CARD_SOUND_SECS):
    """Any sound file (WAV, MP3, OGG, FLAC, M4A ...) -> (the mono 16-bit 44.1 kHz WAV the game plays, seconds, cut short?)."""
    import io
    import subprocess
    import tempfile
    import wave
    import numpy as np
    from . import movies, xsound
    if not data:
        raise ValueError("the file is empty")
    ff = movies.find_ffmpeg()
    if not ff:
        raise ValueError("ffmpeg was not found, so the sound can't be read")
    with tempfile.TemporaryDirectory() as t:
        src = os.path.join(t, "in" + (re.sub(r"[^a-z0-9.]", "", os.path.splitext(str(name))[1].lower())[:6] or ".bin"))
        with open(src, "wb") as f:
            f.write(data)
        r = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-t", "%g" % (most + 1), "-i", src, "-vn", "-ac", "1", "-ar", "44100",
                            "-f", "s16le", "-"], capture_output=True, creationflags=movies.NO_WINDOW, timeout=60, env=movies.outside_env())
    a = np.frombuffer(r.stdout[:len(r.stdout) // 2 * 2], "<i2").astype(np.float32)
    if a.size < 441:
        raise ValueError("there is no sound in it that can be read")
    cut = a.size > int(most * 44100)
    a = a[:int(most * 44100)].copy()
    if cut:                                                     # (cut short: faded out over its last half second)
        a[-22050:] *= np.linspace(1, 0, 22050)
    wav = xsound.wav_bytes(a, 44100)
    with wave.open(io.BytesIO(wav)) as w:
        return wav, w.getnframes() / 44100.0, cut


def post_sd_card_sound(handler, s, body):
    """{kind, data (a data URL / base64 of a sound file), file} a card's own pickup sound | {kind, default: true} back to the money's
    ring | {kind, play: true} -> {wav (a data URL)} -> {sounds: {kind: {file, secs}}}."""
    import base64
    de = _de(s)
    kind = str(body.get("kind") or "")
    if kind not in POWER_CARDS:
        return dict(ok=False, error_text="no card %r" % kind)
    p = os.path.join(de.home, PERK_ICON_DIR, "card_%s.wav" % kind)
    if body.get("play"):
        try:
            with open(p, "rb") as f:
                return dict(ok=True, wav="data:audio/wav;base64," + base64.b64encode(f.read()).decode("ascii"))
        except OSError:
            return dict(ok=False, error_text="This card has no sound of its own")
    info, key, cut = _perk_icon_info(de), "sound_" + kind, False
    if body.get("default"):
        try:
            os.remove(p)
        except OSError:
            pass
        (info.get("files") or {}).pop(key, None)
    else:
        try:
            wav, _secs, cut = card_sound_wav(base64.b64decode(str(body.get("data") or "").split(",", 1)[-1]), body.get("file"))
        except Exception as ex:                                 # noqa: BLE001
            return dict(ok=False, error_text="The sound could not be used: %s" % ex)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(wav)
        info.setdefault("files", {})[key] = str(body.get("file") or "card_%s.wav" % kind)[:120]
    _perk_icon_info_save(de, info)
    return dict(ok=True, cut=cut, most=CARD_SOUND_SECS, sounds=card_sounds_info(de))


def card_sounds_info(de):
    names = _perk_icon_info(de).get("files") or {}
    return {k: dict(file=names.get("sound_" + k) or "card_%s.wav" % k, secs=round(max(0, os.path.getsize(p) - 44) / 88200.0, 1))
            for k, p in card_sounds(de).items()}


def perk_icons_info(de):
    """{icons: {kind: {png: data URL, file}}, folder} for the editor."""
    import base64
    info = _perk_icon_info(de)
    icons = {}
    for k, p in {**perk_icons(de), **card_pictures(de)}.items():
        try:
            with open(p, "rb") as f:
                icons[k] = dict(png="data:image/png;base64," + base64.b64encode(f.read()).decode("ascii"),
                                file=(info.get("files") or {}).get(k) or k + ".png")
        except OSError:
            pass
    return dict(icons=icons, folder=info.get("folder") or GOLD_RUSH_FOLDER)


def perk_icon_fit(im):
    """A PIL picture made PERK_ICON_SIZE square: shrunk (or grown) to fit, its shape kept, the rest see-through."""
    from PIL import Image
    im = im.convert("RGBA")
    n = PERK_ICON_SIZE
    sc = min(n / float(im.width or 1), n / float(im.height or 1))
    w, h = max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))
    im = im.resize((w, h), Image.LANCZOS)
    canvas = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    canvas.paste(im, ((n - w) // 2, (n - h) // 2))
    return canvas


def _icon_pixels(im):
    import numpy as np
    rgba = np.asarray(im).copy()
    rgba[rgba[..., 3] == 0, :3] = 0        # (see-through pixels one colour: the palette's 256 go on the picture)
    return rgba


def perk_icon_tex(png_path):
    """The kept PNG as a loose .tex the HUD draws (64 x 64, 8 bits a pixel, alpha kept) -> bytes."""
    from PIL import Image
    rgba = _icon_pixels(perk_icon_fit(Image.open(png_path)))
    n = PERK_ICON_SIZE * PERK_ICON_SIZE
    return _loose_tex(_PERK_TEX_HEAD + bytes(1024 + n), rgba)


def _perk_icon_keep(de, kind, im, name):
    os.makedirs(os.path.join(de.home, PERK_ICON_DIR), exist_ok=True)
    if kind in CARD_PIC_KINDS:
        im = im.convert("RGBA")
        im.thumbnail((CARD_PIC_SIZE, CARD_PIC_SIZE))
    else:
        im = perk_icon_fit(im)
    im.save(os.path.join(de.home, PERK_ICON_DIR, kind + ".png"))
    info = _perk_icon_info(de)
    info.setdefault("files", {})[kind] = str(name or kind + ".png")[:120]
    _perk_icon_info_save(de, info)


def post_sd_perk_icon(handler, s, body):
    """{kind, png (a data URL / base64 of a PNG, JPG, TGA ...), file} a perk's own picture | {kind, default: true} back to
    the text badge | {gold: folder} the Gold Rush pictures by name -> {icons, folder, report}."""
    import base64
    import io
    from PIL import Image
    de = _de(s)
    report = []
    if body.get("gold") is not None:
        folder = str(body.get("gold") or "").strip().strip('"')
        if not os.path.isdir(folder):
            return dict(ok=False, error_text="No folder %s" % folder)
        have = {f.lower(): f for f in os.listdir(folder)}
        for kind, stem in GOLD_RUSH.items():
            f = next((have[stem + ext] for ext in (".png", ".tga", ".jpg", ".jpeg", ".dds") if stem + ext in have), None)
            if not f:
                report.append("%s: no %s.png in the folder" % (kind, stem))
                continue
            try:
                with Image.open(os.path.join(folder, f)) as im:
                    _perk_icon_keep(de, kind, im, f)
            except Exception as ex:                             # noqa: BLE001
                report.append("%s: %s could not be read (%s)" % (kind, f, ex))
        info = _perk_icon_info(de)
        info["folder"] = folder
        _perk_icon_info_save(de, info)
        return dict(ok=True, report=report, **perk_icons_info(de))
    kind = str(body.get("kind") or "")
    if kind not in PERK_ICON_KINDS and kind not in CARD_PIC_KINDS:
        return dict(ok=False, error_text="no perk badge or card %r" % kind)
    if body.get("default"):
        try:
            os.remove(os.path.join(de.home, PERK_ICON_DIR, kind + ".png"))
        except OSError:
            pass
        info = _perk_icon_info(de)
        (info.get("files") or {}).pop(kind, None)
        _perk_icon_info_save(de, info)
        return dict(ok=True, report=report, **perk_icons_info(de))
    try:
        data = str(body.get("png") or "")
        with Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[-1]))) as im:
            _perk_icon_keep(de, kind, im, body.get("file"))
    except Exception as ex:                                     # noqa: BLE001
        return dict(ok=False, error_text="The picture could not be read: %s" % ex)
    return dict(ok=True, report=report, **perk_icons_info(de))


def post_sd_card_picture(handler, s, body):
    """{kind: card_<kind> / card_back} -> {png (a data URL), file}: the picture on that card now, whole -- the user's own, else the
    built-in one (2026-12-28, the user: "Add a preview for the current texture being used", "Add a download current Showdown Card
    image option for an easy time editing it"). {kinds: true}: all of them, small, for the list."""
    import base64
    import io
    from PIL import Image
    from . import power_models
    de = _de(s)
    pics, read = card_pictures(de), _reader(s)

    def shown(k, most):
        if pics.get(k):
            with Image.open(pics[k]) as f:
                im = f.convert("RGBA")
        else:
            im = power_models.back(power_models.CARDS[0], read) if k == "card_back" else power_models.face(k[5:], read)
            # (kept square in the game, drawn on a card that is not: the shape it is seen in)
            im = im.convert("RGBA").resize((int(round(512 * power_models.CARD_W / power_models.CARD_H)), 512), Image.LANCZOS)
        if most:
            im.thumbnail((most, most), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "PNG")
        return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode("ascii")
    try:
        if body.get("kinds"):
            return dict(ok=True, pictures={k: shown(k, 160) for k in CARD_PIC_KINDS}, own=sorted(pics))
        kind = str(body.get("kind") or "")
        if kind not in CARD_PIC_KINDS:
            return dict(ok=False, error_text="no card %r" % kind)
        return dict(ok=True, png=shown(kind, 0), file=kind + ("" if pics.get(kind) else "_showdown") + ".png")
    except Exception as ex:                                     # noqa: BLE001
        return dict(ok=False, error_text="The card's picture could not be made: %s" % ex)


_SHIELD_SHOWN = {}


def post_sd_shield_shown(handler, s, body):
    """The shield's models as the next Build puts them in (the user's own or the built-in ones), for the 3D editor."""
    from . import shield_models
    de = _de(s)
    try:
        st = os.stat(os.path.join(de.home, PERK_MODELS_FILE))
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    pics = card_pictures(de)
    key = (key, tuple((k, os.path.getmtime(p)) for k, p in sorted(pics.items())))
    if _SHIELD_SHOWN.get("key", 0) != key:
        read, notes, own = _reader(s), [], perk_models(de)
        files = shield_models.files(read, own, notes)
        from . import power_models
        files.update(power_models.files(read, own, notes, bolt=False, bear=False, pictures=pics, box=True))
        _SHIELD_SHOWN.update(key=key, notes=notes, models=shield_models.shown(files, read),
                             own=sorted(k for k in own if k in shield_models.OWN))
    return dict(ok=True, models=_SHIELD_SHOWN["models"], own=_SHIELD_SHOWN["own"], notes=_SHIELD_SHOWN["notes"])


def _shield_files(s, d, read, label):
    """Build (Xbox): the shield's, its table's and its parts' models and textures into SWAT.DAT, when a mode has it on; the
    game draws them itself -> [written]."""
    from . import doorwork as DW
    if not DW._xbox(s) or not any(m.get("base") == "survival" and shield_rules(m["survival"])["on"] for m in d["modes"]):
        return []
    try:
        from . import shield_models
    except ImportError:
        return []
    written = []
    try:
        # the game's own Pig Josh body shield, whole and in parts, and the bench -- or models of the user's own
        notes = []
        files = shield_models.files(read, perk_models(_de(s)), notes)
        written += ["(%s)" % n for n in notes]
        im = shield_models.icon(shield_models.game_picture(read, shield_models.GAME_TEXTURE))
        files["hud_shield.tex"] = _loose_tex(_PERK_TEX_HEAD + bytes(1024 + 64 * 64), _icon_pixels(im))   # by the shield's bar
    except Exception as ex:                                     # noqa: BLE001
        return ["(the shield's models were not made: %s)" % ex]
    for name, b in sorted(files.items()):
        if read("SWAT.DAT", name) != b:
            DW._put(s, "SWAT.DAT", name, b, label, "showdown_modes")
            written.append("SWAT.DAT/" + name)
    return written


def _power_files(s, d, zmaps, read, label):
    """Build (Xbox): the power-up cards' and the gatling trap's models and pictures into SWAT.DAT, when a mode has them ->
    [written]."""
    from . import doorwork as DW
    modes = [m["survival"] for m in d["modes"] if m.get("base") == "survival"]
    cards = any(power_rules(sv)["on"] for sv in modes)
    trap = any((zmaps.get(mp) or {}).get("traps") for sv in modes if sv.get("zombies") for mp in sv.get("maps") or [])
    box = [sv for sv in modes if sv.get("zombies") and any((zmaps.get(mp) or {}).get("boxes") for mp in sv.get("maps") or [])]
    bolt, bear = any(box_rules(sv)[1] for sv in box), bool(box)   # (the light over it, the teddy bear when it moves)
    size = next((power_rules(sv)["size"] for sv in modes if power_rules(sv)["on"]), 100) / 100.0   # (one card for every mode)
    fight = any(map_bosses(sv, zmaps) for sv in modes)
    cut = any(sv.get("zombies") for sv in modes)                  # (what is left where a limb came off)
    if not DW._xbox(s) or not (cards or trap or bolt or bear or fight or cut):
        return []
    written, notes = [], []
    try:
        from . import power_models
        files = power_models.files(read, perk_models(_de(s)), notes, cards, trap, bolt, bear, card_pictures(_de(s)), size,
                                   box=bool(box))
    except Exception as ex:                                     # noqa: BLE001
        return ["(the power-up cards', the trap's and the mystery box's models were not made: %s)" % ex]
    if cut or fight:
        try:
            from . import stump_models
            files.update(stump_models.files())
            files.update(stump_models.gibs(read, [str(e.get("type") or "").lower() for sv in modes if sv.get("zombies")
                                                  for e in sv.get("enemies") or [] if (AI.get(e.get("ai")) or {}).get("melee")
                                                  and e.get("can_dismember") is not False]))
            worn = {}
            for sv in modes:
                for e in (sv.get("enemies") or []) if sv.get("zombies") else []:
                    if (AI.get(e.get("ai")) or {}).get("melee") and e.get("can_dismember") is not False and e.get("type"):
                        worn.setdefault(str(e["type"]).lower(), set()).update(kind_looks(sv, e))
            own, bad = stump_models.gibs_of(read, worn)
            files.update(own)
            notes += ["a zombie's own torn-off limbs were not made (the plain ones are used): %s" % b for b in bad]
        except Exception as ex:                                 # noqa: BLE001
            notes.append("the torn-off limbs' ends were not made: %s" % ex)
    if fight:   # the boss's body lying by the ending
        try:
            from . import boss_models
            lk = next((min(q) for q in (boss_sets(sv).get("looks") for sv in modes if map_bosses(sv, zmaps)) if q), ZOMBIE_LOOK)
            files[boss_models.MODEL + ".xmod"] = boss_models.body(read, BOSS_TYPE, boss_models.RISE_CLIPS[0],
                                                                  "%s%02d" % (BOSS_TYPE, lk + 1) if lk else BOSS_TYPE)
            from . import ammo_models
            files.update(ammo_models.files())
        except Exception as ex:                                 # noqa: BLE001
            notes.append("the boss's body by the ending was not made: %s" % ex)
    written += ["(%s)" % n for n in notes]
    for name, b in sorted(files.items()):
        if read("SWAT.DAT", name) != b:
            DW._put(s, "SWAT.DAT", name, b, label, "showdown_modes")
            written.append("SWAT.DAT/" + name)
    return written


def _perk_icon_files(s, de, read, label):
    """Build: each perk's picture into SWAT.DAT as hud_perk_<kind>.tex -> [written]."""
    from . import doorwork as DW
    written = []
    for kind, p in sorted(perk_icons(de).items()):
        try:
            b = perk_icon_tex(p)
        except Exception as ex:                                 # noqa: BLE001
            written.append("(the %s HUD picture was not made: %s)" % (kind, ex))
            continue
        name = "hud_perk_%s.tex" % kind
        if read("SWAT.DAT", name) != b:
            DW._put(s, "SWAT.DAT", name, b, label, "showdown_modes")
            written.append("SWAT.DAT/" + name)
    return written
