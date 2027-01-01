"""Real-time cutscenes: the pre-rendered movies played as the puppet shows they were rendered from.

A level script plays a movie with one command, op1450(1, "<movie>"), under the condition a show is played under too
(acttime < 0.001 or puppetshow_isplaying != 0), and a show with op1522("<show>"). So a movie becomes real time by
swapping that command, and by giving the level the show's two files it was shipped without (<show>.pup and
<show>.csv; the motion is in PUPSHOW.DAT, which every level reads).

The .csv's second column names each actor: a character the level's .enm places (Enemy ... Name), or "Player 1". cast()
and add_actors() give a show performers of its own in the level.

MOVIES was matched by name and checked by length against the Xbox .bik headers (2026-12-16): every pair agrees to
0.2 s except royfi01, whose movie is 39.9 s of a 59.4 s show.
"""

import re
import struct

from . import actbfile as A
from . import pupshow as P
from . import stateb as S

OP_MOVIE = 1450          # (int, "movie")
OP_SHOW = 1522           # ("show")
OP_FADE_IN = 1433        # the screen back from black; the level scripts run it as a show starts
OP_PLAY = 1343           # (sound list, code): a level's list 98 is its voice and ambience streams
VOICES = 98
# op1061(group, command): a command to a group of characters. The brain `Actor` has no body until its group (Actors) is
# sent CUE, spawns at the .aisp's spawn point "actors", and goes again at END
OP_COMMAND = 1061
OP_BLACK = 1432
OP_SCREEN = 1442         # ("JetBlack", 1): a screen effect, at once
OP_HUSH = 1344           # (sound ID, seconds): every stream playing with that ID off -- the ID column of the sound lists
                         # (a sound's byte +0x37, 0x27D450), not its list: 124 every level's music, 125 its voices
MUSIC = 99
MUSIC_ID = 124           # op1344(99, ..) stops nothing: the mansion's music played on over its ending (2026-12-17)
OP_END_LEVEL = 1428
# three the game does not have, and passes over; the PS2's added code (codemods_rtshow) and the recomp do them: the screen
# black but for a show; that and the level standing still, as it did while a movie played; both over
OP_COVER, OP_HOLD, OP_FREE = 1443, 1445, 1447
OP_EFFECT = 1526         # ("kFX_Sequence<name>", x, y, z): starts <name>.fx
ACTORS, CUE, END = 0xFD676097, 0xF60D52E4, 0x9186AA84

# movie: (the level -- sub area -- it plays in, the action script that plays it, show, the set missing from the disc).
# Where the show was filmed on a set of its own that no archive has (a train car, the stagecoach, the camp), it plays in
# the level as it is: the people are right, what is around them is not.
MOVIES = {
    "sher7001": ("lvl_sher70", "lvlsher70_intro.actb", "lvl_sher70_pupshow_01", ""),
    "sher7007": ("lvl_sher70", "sher70_endpuppet_show.actb", "lvl_sher70_pupshow_07", ""),
    "bridge01": ("lvl_bridge", "bridge_opening_cs_camera.actb", "lvl_bridge_pupshow_01", ""),
    "bridge04": ("lvl_bridge", "bridge_ending_cs_camera.actb", "lvl_bridgend_pupshow_02", ""),
    "bridge05": ("lvl_bridge", "bridge_ending_cs_camera.actb", "lvl_bridgend_pupshow_01", ""),
    "coach02": ("lvl_coach", "coach_arcman_openingcs.actb", "lvl_coachmid_pupshow_02", ""),
    "coach03": ("lvl_coach", "coach_red_endingcs.actb", "lvl_coachend_pupshow_03", ""),
    "jailnw01": ("lvl_jailnew", "jailnew_intro.actb", "lvl_jailnew_pupshow_01", ""),
    "saloon06": ("lvl_theater", "barfight_cinematic_ending.actb", "lvl_barfight_pupshow_06", ""),
    "royfi01": ("lvl_royfinal", "dueling_playerwin_d9.actb", "lvl_royfinal_pupshow_02", ""),
    "mans07": ("lvl_mansroof", "mans_pupshow_final.actb", "lvl_mans_pupshow_07", ""),
    "tosher05": ("lvl_theater", "barfight_cinematic_ending.actb", "lvl_tombsher_pupshow_05", ""),
    "tosher06": ("lvl_bridge", "bridge_ending_cs_camera.actb", "lvl_tombsher_pupshow_06", ""),
    "tng01": ("lvl_woods", "woods_playerai_intromovie.actb", "lvl_tng_pupshow_01", "the camp"),
    "station": ("lvl_traingood", "conductor_next_stop.actb", "lvl_station_pupshow_01", ""),
    "stgopn01": ("lvl_msn", "railshooter_intro.actb", "lvl_stageopn_pupshow_01", ""),
    "stgmid01": ("lvl_msncyn", "railshooter_playerbrain_tunnelbegin.actb", "lvl_stagemid_pupshow_01", ""),
    "stgend01": ("lvl_msncyn", "railshooter_playerbrain_tunnelbegin.actb", "lvl_stageend_pupshow_01", ""),
    "diegocar": ("lvl_train", "wartrain_startthetrain.actb", "lvl_diegocar_pupshow_01", ""),
}
# the same movie from a second script of its level (the Governor dies before the duel)
ALSO = {"mans07": ("mansroof_bossdeath_cam.actb",)}
# a movie cut from two shows: in Battle Royale's ending Red remembers his father and the gun, eight seconds of the Bounty
# Hunter level's scene (perfnew) after his face. at: the frame of the show they come before; clips: (from, frames) of the
# other; its place, the ranch, stands under the town (gameset.RANCH)
SPLICE = {"royfi01": {"show": "lvl_perfnew_pupshow_05", "at": 479, "skip": 13, "clips": [(800, 55), (861, 108), (981, 96)],
                      "rename": {"ptl01": "ptl11", "ptl02": "ptl12"}}}
TITLES = {
    "sher7001": "Sheriff 1870: the sheriff and the three outlaws (opening)", "sher7007": "Sheriff 1870: ending",
    "bridge01": "The Bridge: Diego's trench (opening)", "bridge05": "The Bridge: the bridge blows up", "bridge04": "The Bridge: ending", "coach02": "Sunset Canyon: the stagecoach appears (after the first checkpoint)", "coach03": "Sunset Canyon: ending",
    "jailnw01": "Jail: opening", "saloon06": "Saloon: ending", "royfi01": "Battle Royale: ending",
    "mans07": "Mansion roof: the final scene, after the boss", "tosher05": "Sheriff Bartlett's office, after the Saloon",
    "tosher06": "Sheriff Bartlett's office, after the Bridge", "tng01": "Bear Mountain: the camp (opening)",
    "station": "Railroaded: the station", "stgopn01": "Hell Pass: opening", "stgmid01": "Hell Pass: after the level, first part",
    "stgend01": "Hell Pass: the Governor's office (after the level)", "diegocar": "End of the Line: Diego's car",
}
TESTED = tuple(MOVIES)                                  # every one played through in the Xbox game, 2026-12-16


def _bare(v):
    return str(v).strip().strip('"').lower()


def movies_in(data):
    """The movies an action script plays, in order."""
    out = []
    for act in A.parse(data)["actions"]:
        for c in act.get("cmds", []):
            if c["op"] == OP_MOVIE and len(c["args"]) == 2:
                out.append(_bare(c["args"][1][1]))
    return out


def stream_name(movie):
    return "rt_" + movie


def add_sound(csv_text, movie, volume=100, code=None, stream=None):
    """A level's list 98 (snd_<SndBegin + 98>.csv) with a row for the movie's sound -> (text, its code). stream: another
    of the game's streams instead."""
    name = stream or stream_name(movie)
    used, top = set(), 300
    for line in csv_text.splitlines():
        c = line.split(",")
        if c[0].strip() == "MaxCode":
            top = int(c[1])
        elif c[0].strip().lower() == name.lower():
            return csv_text, int(c[1])
        elif len(c) > 16 and c[1].strip().isdigit():
            used.add(int(c[1]))
    if code is None:
        code = next((k for k in range(20, top) if k not in used), None)
    if code is None:
        raise ValueError("the level's sound list has no free code")
    eol = "\r\n" if "\r\n" in csv_text else "\n"
    rows = ["%s,%d,%d,0,0,120,125,0,%d,64,0,0,-1,1,0,0,%s,0,0,Real time cutscene" % (name, code, VOICES, volume, p)
            for p in ("PS2", "XBOX")]
    return csv_text.rstrip("\r\n") + eol + eol.join(rows) + eol, code


def ps2_holds(de):
    """Is there a scene in the PS2 build with people of its own."""
    st = state(de)
    return any(on_ps2(m) for m in st["on"]) or any(e.get(k) for e in st["edits"].values() for k in ("cast", "added", "new"))


def _blacks(act):
    """Does an action leave the screen black (True), show it again (False), neither (None)."""
    out = None
    for c in act.get("cmds", []):
        if c["op"] == OP_BLACK or c["op"] == OP_SCREEN and "black" in str(c["args"][0][1]).lower():
            out = True
        elif c["op"] == OP_FADE_IN:
            out = False
    return out


def convert_script(data, shows, sounds=None, actors=(), effects=None, ready=1, groups=None, own=None, hold=False):
    """The script with each movie of `shows` ({movie: show}) played as its show -> (bytes, [movies swapped]).

    sounds {movie: code}: the show's sound, started with it and stopped after it (a skipped show leaves it playing), the
    way the game's own show scripts do. actors: the shows with performers placed by add_actors -- called on stage
    `ready` seconds before, under a black screen, and sent off after (the PS2 reads them off the disc: a show begun with
    one of them not there yet crashes it). groups {show: its performers' group}: the one group "Actors" without it.
    effects {show: name}: an effect started with the cast. own {show: its sound's code, or None}: shows the script plays
    already, changed by the user (hold: the level stands still meanwhile and the screen is black around the show, as
    around a movie: OP_HOLD .. OP_FREE; left black when the level ends next): their performers are called the same way, the sound started before them is that one."""
    doc, done, acts, own = A.parse(data), [], [], own or {}

    def shown(c):
        """The show an operation plays: a movie's, or one of `own`."""
        if c["op"] == OP_MOVIE and len(c["args"]) == 2:
            return shows.get(_bare(c["args"][1][1]))
        if c["op"] == OP_SHOW and c["args"] and _bare(c["args"][0][1]) in own:
            return _bare(c["args"][0][1])
        return None
    plays = {id(act): [shown(c) for c in act.get("cmds", []) if shown(c)] for act in doc["actions"]}     # before any is changed
    heard = None                                           # the voice code started last, and where
    for act in doc["actions"]:
        for c in act.get("cmds", []):
            if c["op"] == OP_PLAY and str(c["args"][0][1]).strip() == str(VOICES):
                heard = c
            elif c["op"] == OP_SHOW and shown(c) and own[shown(c)] is not None:
                if heard is not None:
                    heard["args"][1] = (heard["args"][1][0], own[shown(c)])
                    heard = None
                else:
                    act.setdefault("sound", own[shown(c)])

    def call(acts_, cue):
        """The command to the groups of the shows played by these actions."""
        names = []
        for act_ in acts_:
            for show in plays[id(act_)]:
                g = (groups or {}).get(show, "Actors")
                if show in actors and g not in names:
                    names.append(g)
        return [(OP_COMMAND, _cue(cue, g)) for g in names or ["Actors"]]

    def on_stage(act):
        return any(show in actors for show in plays[id(act)])
    ends = [any(c["op"] == OP_END_LEVEL for a_ in doc["actions"][n + 1:] for c in a_.get("cmds", [])) for n in range(len(doc["actions"]))]
    was_black, dark = [], None
    for act in doc["actions"]:                             # the screen as the script has it when an action comes
        was_black.append(dark)
        b = _blacks(act)
        dark = dark if b is None else b
    for n, act in enumerate(doc["actions"]):
        # movies in a row: off after the last, or the level is seen between them; people of groups of their own (the PS2,
        # which has no room for two casts) go after each
        staged = on_stage(act)
        last = staged and not (n + 1 < len(doc["actions"]) and on_stage(doc["actions"][n + 1]))
        if staged:
            stop = [(OP_COVER if own else OP_HOLD, [])] + ([] if own else [(OP_HUSH, [MUSIC_ID, 0.0])]) if hold else [(OP_BLACK, [])]
            acts.append(_command("acttime < %g" % ready, stop + call([act] if groups else _run(doc["actions"], n, on_stage), CUE)))
            for m in (_bare(c["args"][1][1]) for c in act["cmds"] if c["op"] == OP_MOVIE):
                if (effects or {}).get(shows.get(m)):
                    acts.append(_command("acttime < 0.01", [(OP_EFFECT, ['"kFX_Sequence%s"' % effects[shows[m]], (0.0, 0.0, 0.0)])]))
        acts.append(act)
        cmds = []
        for c in act.get("cmds", []):
            movie = _bare(c["args"][1][1]) if c["op"] == OP_MOVIE and len(c["args"]) == 2 else None
            if movie in shows:
                kind = c["args"][1][0]
                cmds.append({"op": OP_FADE_IN, "args": []})
                code = (sounds or {}).get(movie)
                if code is not None:
                    cmds.append({"op": OP_PLAY, "args": [("int", VOICES), ("int", code)]})
                    acts.append(_stop_action(code))
                cmds.append({"op": OP_SHOW, "args": [(kind, '"%s"' % shows[movie])]})
                done.append(movie)
            elif shown(c):
                if staged:                              # back from the black its people came on stage under
                    cmds.append({"op": OP_FADE_IN, "args": []})
                if "sound" in act:
                    cmds.append({"op": OP_PLAY, "args": [("int", VOICES), ("int", act["sound"])]})
                if own[shown(c)] is not None:
                    acts.append(_stop_action(own[shown(c)]))
                cmds.append(c)
            else:
                cmds.append(c)
        if "cmds" in act:
            act["cmds"] = cmds
        if staged and not last:                         # the level would be seen until the next one's first picture
            acts.append(_command("acttime < 0.2", ([] if hold else [(OP_BLACK, [])]) + (call([act], END) if groups else [])))
        if last:
            again = [(OP_SCREEN, ['"JetBlack"', 1])] if hold and was_black[n] else []      # black before it: black after
            acts.append(_command("acttime < %g" % (0.2 if hold else 0.5),
                                 again + call([act] if groups else _run(doc["actions"], n, on_stage, -1), END)))
            if hold and not ends[n]:
                acts.append(_command("acttime < 0.05", [(OP_FREE, [])]))
    for act in acts:
        act.pop("sound", None)
    doc["actions"] = acts
    return A.write(doc), done


def _run(actions, n, test, way=1):
    """Action n and those that follow it (or, way -1, come before it) without a break that pass the test."""
    out = []
    while 0 <= n < len(actions) and test(actions[n]):
        out.append(actions[n])
        n += way
    return out[::way]


def _cue(command, group="Actors"):
    from .doorwork import name_hash
    return [{"num": struct.unpack("<f", struct.pack("<I", name_hash(group)))[0]}, command]


def _command(when, cmds):
    """An action: its condition's text and [(op, [values])]."""
    act = {"head": [], "when": S.parse_cond(when), "cmds": []}
    for op, vals in cmds:
        act["cmds"].append({"op": op, "args": list(zip(A.layout(op) or {OP_SCREEN: ["str", "int"]}.get(op, []), vals))})
    return act


def _stop_action(code):
    return _command("(who0(28,%d,%d).isplaying != 0) and (acttime < 0.001)" % (VOICES, code),
                    [(1346, [VOICES, code, 1.0])])


def add_spawn_point(aisp_text):
    """A level's .aisp with the "actors" spawn point performers come in at."""
    if re.search(r"(?mi)^\s*actors\s*$", aisp_text):
        return aisp_text
    eol = "\r\n" if "\r\n" in aisp_text else "\n"
    at = aisp_text.index("{") + 1
    return (aisp_text[:at] + eol + "\tactors" + eol + "\t{" + eol
            + "\t\tWorld\t0.000000\t0.000000\t0.000000 \t0.000000 " + eol + "\t}" + aisp_text[at:])


# NeedsSound 0, as the game's own performers have it (Battle Royale's Jackswift, Saloon's Brim_JCK): the level does not
# look for the character's own sounds. Without it, on the PS2 a character whose sounds the level does not have (Jack Swift
# in Sheriff 1870) stopped the game while the level loaded: a null sound user at 0x27F010 (2026-12-18)
ACTOR = """
Enemy
{
	Table	Actor
	Type	%s
	NeedsSound	0
	Name	%s
	Comment	---
	Alignment	1
	Group	Actors
	PopFreq	100
	WeaponList	0
	StartWeapon	-1
	BossType	1
	MyBoss	null
	PowerUp	0	0.000000
	ThrownWeaponAmmo	0
	Cullable	1
	Pushable	1
	SpawnHorse	<null>
	Spawn	1
	{
		Point	0.000000	0.000000	0.000000		Angle	0.000000
	}
	Inventory	none
}
"""


# read by a class of their own: an entry with a person's weapon lines stops the reading there, no spawn point, a crash
ANIMALS = {"doa", "shr", "bfl", "bul", "hr2", "hrs", "wlf"}     # the seven whose .cr moves like a horse

# an animal brings its own sound bank into the level ("Voice and unique sounds for DOG": snd_139), people do not. On the PS2 a
# level that never had it is left with too little sound memory for the main menu afterwards: Sheriff 1870 with the opening's
# dog (2026-12-17) -- Quit from the reward page loads for ever, snd_50 never fits (the menu waits at 0x2832D8). Measured on
# the levels that have them: dog 139 (Hanging), horses 137, bull 138, buffalo 130 (Ranch); the wolf is in no level, taken
# for a dog. On the PS2 an animal goes only into a level that has its bank already.
ANIMAL_BANKS = {"doa": 139, "wlf": 139, "shr": 137, "hrs": 137, "hr2": 137, "bul": 138, "bfl": 130}


def unheard(names):
    """The animals whose sound bank a level does not load: names, the files of its own .dat (not SWAT.DAT's, which has
    every bank's list)."""
    have = {n.lower() for n in names}
    return {c for c, b in ANIMAL_BANKS.items() if "snd_%d.csv" % b not in have}


# the guns the movies show on their backs and hips, by swat.guns name (the rest have theirs in hand, props of the show). The
# game draws nobody's guns in a show and a character's own list has no shotgun, say, for Red: he gets a name of his own with
# their numbers (RTPlayer1G164224), and the recomp gives them to him and draws them, each where its swat.guns hangs it
GUNS = {"lvl_sher70_pupshow_07": {"RTPlayer1": ("Six_Shooter", "Twelve_Guage", "Dynamite")},
        "lvl_bridgend_pupshow_02": {"RTPlayer1": ("Dios_Martillo", "Dynamite")},
        "lvl_bridge_pupshow_01": {"RTPlayer1": ("Six_Shooter",)},
        "lvl_tng_pupshow_01": {"RTPlayer1": ("Sacred_Bow",)}}


def armed(show, swat_guns):
    """{performer: his name with his guns' numbers} of a show."""
    order = re.findall(r"TypeName\s+(\S+)", swat_guns)
    out = {}
    for name, guns in GUNS.get(show, {}).items():
        nums = "".join("%02d" % order.index(g) for g in guns if g in order)
        if nums:
            out[name] = name + "G" + nums
    return out


def _entry(code, name):
    t = ACTOR % (code, name)
    if code.lower() in ANIMALS:
        t = re.sub(r"(?m)^\t(WeaponList|StartWeapon|SpawnHorse)\t.*\n", "", t)
    return t


def _look(enm_text, code, name):
    """The TextureVariation line of the level's own character of that name (Straw is twg02), or ""."""
    for m in re.finditer(r"(?s)Enemy\s*\{(.*?)\n\}", enm_text.replace("\r\n", "\n")):
        g = {k: v for k, v in re.findall(r"(?m)^\s*(Type|Name|TextureVariation|WhichHead)\s+(\S+)", m.group(1))}
        if g.get("Type", "").lower() == code and "RT" + re.sub(r"[^A-Za-z0-9]", "", g.get("Name", "")) == name:
            return "".join("\t%s\t%s\n" % (k, g[k]) for k in ("WhichHead", "TextureVariation") if k in g)
    return ""


def add_actors(enm_text, actors, heads=(), group="Actors"):
    """The .enm with performers the level does not place: [(character code, name)]. `Actor` is the game's own brain for
    characters that only play in shows (Saloon, Fort Diego's jail ...): it stands still and is moved by the show.
    heads: the characters with several heads, who have none without a WhichHead (the Governor's men)."""
    text = enm_text.replace("\r\n", "\n").rstrip("\n") + "\n"
    have = {m.lower() for m in re.findall(r"(?m)^\s*Name\s+(\S+)", text)}
    for code, name in actors:
        if name.lower() not in have:
            e = _entry(code, name).replace("\tGroup\tActors\n", "\tGroup\t%s\n" % group)
            look = _look(enm_text, code, name)
            if code in heads and "WhichHead" not in look:
                look += "\tWhichHead\t%d\n" % (1 + sum(1 for c, _n in actors[:actors.index((code, name))] if c == code))
            text += re.sub(r"(?m)^(\tName\t.*\n)", lambda m: m.group(1) + look, e, count=1)
            have.add(name.lower())
    return text.replace("\n", "\r\n") if "\r\n" in enm_text else text


def code_of(track, known):
    """The character a track is of: its own name, or that without the copy's number (rsd03 -> rsd). None: none."""
    t = track.lower()
    while t not in known and t[-1:].isdigit():             # own0301: own03's first copy
        t = t[:-1]
    return t if t in known else None


def whole_cast(csv_text, tracks):
    """The .csv with a row for every person of the show: Battle Royale's ending has Red in it and no row for him (his
    stand-in of the first half second has one)."""
    have = {line.split(",")[0].strip().lower() for line in csv_text.splitlines()}
    more = ["%s,%s,Character," % (n, n) for n, c in tracks if c > 100 and n.lower() not in have]
    more += ["%s,%s,Facial," % (n, n[:-6]) for n, c in tracks
             if c in (15, 16) and n.lower().endswith("facial") and n.lower() not in have]
    return csv_text.rstrip("\r\n") + "\r\n" + "\r\n".join(more + [""]) if more else csv_text


def cast(csv_text, known, codes=None, only=None, banned=()):
    """The show's .csv for a level -> (text, [tracks left out], [(code, name) to place: add_actors]).

    Everyone gets a performer of their own, named RT<name>, the player too: a character the level places may not be awake
    when the show starts (the bridge's Russians: a rifle hung in the air), and the player moved by a show stays where it
    ends, the camera with them (Bear Mountain: under the ground) -- a movie moved nobody. The game hides all who are not
    in the cast, so nobody is seen twice. known: the character codes the game has. Shows rendered offline park the
    player as "red", unseen, beside Red's own track under a stand-in's name: that row goes.

    codes {track: character}: who plays it, where the user changed that. only: the tracks to have a performer (a show the
    level plays with its own people: the ones put in); the others stay as they are. banned: characters not to be put in
    (unheard: the PS2's animals of another level) -- their rows go, as for a track nobody plays."""
    rows = [line.split(",") for line in csv_text.replace("\r", "").split("\n") if line.strip()]
    head, rows = rows[0], [[c.strip() for c in r] + [""] * (4 - len(r)) for r in rows[1:]]
    people = [r for r in rows if r[2].lower() == "character"]
    parked = only is None and any(r[0].lower() == "srd" for r in people)
    bodies = {r[0].lower(): r[1].lower() for r in people}
    names, add, out, left = {}, {}, [], []
    for r in people:
        name = r[1].lower()
        if r[0].lower() == "red" and parked or name in names:
            continue
        if only is not None and r[0] not in only:
            names[name] = r[1]
            continue
        code = (codes or {}).get(r[0]) or code_of(r[0], known)
        if code and code.lower() not in banned:
            names[name] = "RT" + re.sub(r"[^A-Za-z0-9]", "", r[1])   # an underscore is read as a space
            add[name] = (code, names[name])
    for r in rows:
        kind, name = r[2].lower(), r[1].lower()
        if kind == "character" and r[0].lower() == "red" and parked:
            continue
        if kind in ("character", "facial"):
            if name not in names and kind == "facial":         # named for another than its character (mans_07's srdFacial)
                body = re.sub("(?i)facial.*", "", r[0]).lower()
                name = bodies.get(body, name)
            if name not in names:
                left.append(r[0])
                continue
            r[1] = names[name]
        elif kind.startswith("fx") and r[3].lower() in names:
            r[3] = names[r[3].lower()]
        out.append(r)
    return ("\r\n".join([",".join(c.strip() for c in head)] + [",".join(r) for r in out]) + "\r\n", left,
            list(add.values()))


# ---------------------------------------------------------------- the user's choices, and the Xbox build

def _state_path(de):
    import os
    return os.path.join(de.home, "cutscenes.json")


def state(de):
    """{on: [movies played in real time], edits: {show: {moves: [...], shots: [[shot, track, shown]]}}}"""
    import json
    import os
    try:
        with open(_state_path(de), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    edits = d.get("edits") or {}
    for e in edits.values():                               # a replaced track: its file, by its whole path from here on
        if e.get("tracks"):
            e["tracks"] = {t: os.path.join(_tracks_dir(de), os.path.basename(f)) for t, f in e["tracks"].items()}
    return {"on": [m for m in d.get("on", []) if m in MOVIES], "edits": edits, "proto": d.get("proto") or ""}


def _tracks_dir(de):
    """Where the tracks brought in from Blender are kept (f32, frames x values)."""
    import os
    return os.path.join(de.home, "cutscene_tracks")


def new_tracks(edit):
    """{track: bytes} of an edit's replaced tracks; one whose file is gone is left as the game has it."""
    out = {}
    for t, f in (edit.get("tracks") or {}).items():
        try:
            with open(f, "rb") as h:
                out[t] = h.read()
        except OSError:
            pass
    return out


def edited_motion(tracks, data, edit):
    """A show's motion with the user's edits: the replaced tracks first, then what was moved."""
    if edit.get("tracks"):
        data = P.put_tracks(tracks, data, new_tracks(edit))
    return P.edit_iani(tracks, data, edit["moves"]) if edit.get("moves") else data


def motion_of(show, edit, pup, iani):
    """A show's motion as it is built. pup, iani: () -> the game's own; a changed cast (put_in) brought its own."""
    tracks = edit.get("tracks_of") or P.parse_pup(pup())
    return tracks, edited_motion(tracks, edit.get("motion") or iani(), edit)


def placed(st):
    """{show or movie: the new cutscene played in its place}"""
    return {e["replaces"]: n for n, e in st["edits"].items() if e.get("new") and e.get("replaces")}


def playing(st):
    """The movies that play in real time: the chosen ones, and those a cutscene of the user's stands in for."""
    mine = placed(st)
    return [m for m, v in MOVIES.items() if m in st["on"] or v[2] in mine]


def made_shows(st, tgt, known, log, read=None):
    """The shows whose cast the user changed, and new ones where they are played: {show: (pup, csv, {track: character},
    is it new)}. Their motion goes to the edit ("motion", "tracks_of"); a new one's edit to the show it stands in for."""
    from . import cutcast as CC
    out, edits = {}, st["edits"]
    for name, e in sorted(edits.items(), key=lambda x: bool(x[1].get("new"))):
        new = CC.is_new(e)
        to = e.get("replaces") if new else name
        if new:
            edits.pop(name)
        if not CC.changed(e):
            continue
        title = (e.get("new") or {}).get("title") or name
        if not to:
            log("  %s: not played yet (pick which cutscene it stands in for, Level > Cutscenes)" % title)
            continue

        def base():
            pup = tgt.get("swat.dat", name + ".pup")
            csv = tgt.get("swat.dat", name + ".csv")
            return pup, csv.decode("latin-1") if csv else P.default_cast(P.parse_pup(pup)), tgt.get("pupshow.dat", name + ".iani")
        try:
            # read: the mod's files first -- a new animation waiting in the mod ("no animation named ...", 2026-12-18)
            pup, csv, iani, codes, left = CC.make(read or (lambda n: tgt.get("swat.dat", n)), name, e, base,
                                                  lambda t: code_of(t, known))
        except Exception as ex:                            # noqa: BLE001
            log("  %s: its new cast was left out (%s)" % (title, ex))
            continue
        for x in left:
            log("  %s: %s" % (title, x))
        if new:
            edits[to] = e
            log("  %s: played in place of %s" % (title, to))
        e["motion"], e["tracks_of"] = iani, P.parse_pup(pup)
        out[to] = (pup, csv, codes, new)
    return out


def keep_track(de, show, track, data):
    """A replaced track written beside the edits -> its file."""
    import os
    os.makedirs(_tracks_dir(de), exist_ok=True)
    path = os.path.join(_tracks_dir(de), "%s__%s.f32" % (show, track))
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return path


def save_state(de, st):
    import json
    import os
    tmp = _state_path(de) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, _state_path(de))


def movie_stm(disc, movie):
    """The movie's sound as a .stm, from the PS2 disc's .PSS; None when it has none (station)."""
    from . import pssaudio as PA
    for f in disc.iso.files():
        if f.path.split("/")[-1].split(";")[0].lower() == movie + ".pss":
            return PA.to_stm(disc.iso.read_at(f.lba * 2048, f.size))
    return None


def movie_stm_xbox(assets, movie):
    """The movie's sound as a .stm from the Xbox game's own .bik (assets: its folder); None when it is not there."""
    import os
    from . import binkaudio, stm
    path = os.path.join(assets, "bik", movie + ".bik")
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        rate, pcm = binkaudio.decode(f.read())
    return stm.encode([pcm[:, c].tolist() for c in range(pcm.shape[1])], rate)


def shift_moves(tracks, csv_text, offset):
    """A whole show moved: edit_iani's moves for its camera, people, props and zones (a face has no place)."""
    cast_ = P.parse_cast(csv_text)
    return [dict(track=n, move=list(offset)) for n, c in tracks if c >= 6 and P.kind_of(n, c, cast_) != "facial"]


def put_set(per, tgt, get, put, holders, movie, area, path, log, xbox=True):
    """The prototype's set for a movie into its level's Xbox files (the PS2's: xbox=False). -> True when it is in."""
    from . import protoset as PT
    try:
        pieces, textures = PT.load(path, movie)
    except Exception as ex:                                # noqa: BLE001
        log("  %s: its place could not be taken from the prototype (%s)" % (movie, ex))
        return False
    done = False
    for a in holders(area + ".xrsc") if xbox else []:
        zfs = sorted(n for n in sorted(set(tgt.archives.get(a, {}).get("names", [])) | set(per.get(a, {})))
                     if re.fullmatch(re.escape(area) + r"_\w+\.xznes", n))
        if not zfs:
            continue
        bundle, zones, extra = PT.into_xbox(get(a, area + ".xrsc"), get(a, zfs[0]).decode("latin-1"), area, pieces, textures)
        put(a, area + ".xrsc", bundle)
        put(a, zfs[0], zones.encode("latin-1"))
        for n, b in list(extra.items()) + list(PT.light_files(movie, MOVIES[movie][2]).items()):
            put(a, n, b)
        done = True
    if not xbox and movie in PT.PS2_SETS:                 # the PS2: what the show's camera sees of it
        show = MOVIES[movie][2]
        try:
            cams = PT.camera_poses(get("swat.dat", show + ".pup") or tgt.get("swat.dat", show + ".pup"),
                                   tgt.get("pupshow.dat", show + ".iani"))
        except Exception as ex:                            # noqa: BLE001
            cams = []
            log("  %s: its camera could not be read (%s)" % (movie, ex))
        if cams:
            seen = PT.seen_only(pieces, cams, PT.OFFSETS.get(movie, PT.OFFSET))
            for a in holders(area + ".rsc"):
                zfs = sorted(n for n in sorted(set(tgt.archives.get(a, {}).get("names", [])) | set(per.get(a, {})))
                             if re.fullmatch(re.escape(area) + r"_\w+\.znes", n))
                if not zfs:
                    continue
                bundle, zones = PT.into_ps2(get(a, area + ".rsc"), get(a, zfs[0]).decode("latin-1"), area, seen, textures)
                put(a, area + ".rsc", bundle)
                put(a, zfs[0], zones.encode("latin-1"))
                done = True
            if done:
                log("  %s: its place put in from the prototype, what the camera sees of it (%d of %d triangles)"
                    % (movie, sum(len(pc[1]) for pc in seen), sum(len(pc[1]) for pc in pieces)))
                return done
    if done:
        log("  %s: its place put in from the prototype (%d models, %d textures)" % (movie, len(pieces), len(textures)))
    return done


def put_game_set(per, tgt, get, put, holders, movie, area, log):
    """A set the game has in another level (gameset.py) into the Xbox files of the level the movie plays in."""
    from . import gameset as GS
    src = GS.SETS[movie][0]
    if src not in tgt.archives:
        log("  %s: its place (%s) is not in this game" % (movie, src))
        return False
    names = set(tgt.archives[src]["names"])
    done = 0
    for a in holders(area + ".xrsc"):
        zfs = sorted(n for n in sorted(set(tgt.archives.get(a, {}).get("names", [])) | set(per.get(a, {})))
                     if re.fullmatch(re.escape(area) + r"_\w+\.xznes", n))
        if not zfs:
            continue
        bundle, zones, extra, done = GS.into_xbox(tgt.get, names, get(a, area + ".xrsc"), get(a, zfs[0]).decode("latin-1"),
                                                  movie, area)
        if movie in GS.MORE and GS.MORE[movie][0] in tgt.archives:
            bundle, zones, more, n2 = GS.into_xbox(tgt.get, set(tgt.archives[GS.MORE[movie][0]]["names"]), bundle, zones, movie, area,
                                                   GS.MORE[movie])
            extra.update(more)
            done += n2
        put(a, area + ".xrsc", bundle)
        put(a, zfs[0], zones.encode("latin-1"))
        for n, b in list(extra.items()) + list(GS.light_files(tgt.get, names, movie, MOVIES[movie][2]).items()):
            put(a, n, b)
    if done:
        log("  %s: its place put in from %s (%d models)" % (movie, GS.SETS[movie][1], done))
    return bool(done)


def put_game_set_ps2(per, tgt, get, put, holders, movie, area, log):
    """gameset.into_ps2: the set into the level's PS2 files, cut to what the show's camera sees. -> True when it is in."""
    from . import gameset as GS
    from . import protoset as PT
    src = GS.SETS[movie][0]
    if src not in tgt.archives:
        log("  %s: its place (%s) is not in this game" % (movie, src))
        return False
    show = MOVIES[movie][2]
    try:
        cams = PT.camera_poses(get("swat.dat", show + ".pup") or tgt.get("swat.dat", show + ".pup"),
                               tgt.get("pupshow.dat", show + ".iani"))
    except Exception:                                      # noqa: BLE001
        cams = []
    names = set(tgt.archives[src]["names"])
    done = False
    for a in holders(area + ".rsc"):
        zfs = sorted(n for n in sorted(set(tgt.archives.get(a, {}).get("names", [])) | set(per.get(a, {})))
                     if re.fullmatch(re.escape(area) + r"_\w+\.znes", n))
        if not zfs:
            continue
        try:
            bundle, zones, n, tris = GS.into_ps2(tgt.get, names, get(a, area + ".rsc"), get(a, zfs[0]).decode("latin-1"),
                                                 movie, area, cams)
            if movie in GS.MORE and GS.MORE[movie][0] in tgt.archives:     # the same place from another level (the porch)
                bundle, zones, n2, t2 = GS.into_ps2(tgt.get, set(tgt.archives[GS.MORE[movie][0]]["names"]), bundle, zones,
                                                    movie, area, cams, GS.MORE[movie], name="gm")
                n, tris = n + n2, tris + t2
        except Exception as ex:                            # noqa: BLE001
            log("  %s: its place could not be put in (%s)" % (movie, ex))
            return False
        put(a, area + ".rsc", bundle)
        put(a, zfs[0], zones.encode("latin-1"))
        lit = GS.ps2_light_files(tgt.get, names, movie, show)
        for f, b in lit.items():
            put(a, f, b)
        done = True
    if done:
        log("  %s: its place put in from %s, what the camera sees of it (%d models, %d triangles)%s" % (
            movie, GS.SETS[movie][1], n, tris, ", lit as %s" % GS.PS2_LIGHT[movie][1] if lit else ""))
    return done


def put_train(per, tgt, get, put, holders, offset, log):
    """The train that pulls in at the station (gameset.train), in Railroaded's files."""
    from . import gameset as GS
    for a in holders("lvl_traingood.xrsc"):
        zones = {n: get(a, n).decode("latin-1") for n in sorted(set(tgt.archives.get(a, {}).get("names", [])) | set(per.get(a, {})))
                 if re.fullmatch(r"lvl_traingood_\w+\.xznes", n)}
        home = "lvl_traingood_skydome.xznes"
        if home not in zones:
            continue
        try:
            bundle, text, steam = GS.train(get(a, "lvl_traingood.xrsc"), zones, home, offset)
        except Exception as ex:                                # noqa: BLE001
            log("  station: no train (%s)" % ex)
            continue
        put(a, "lvl_traingood.xrsc", bundle)
        put(a, home, text.encode("latin-1"))
        try:
            for n, d in GS.puffs(lambda n: get(a, n) if get(a, n) is not None else get("swat.dat", n)).items():
                put(a, n, d)
            put(a, GS.STEAM_FX + ".fx", steam.encode("latin-1"))
        except Exception as ex:                                # noqa: BLE001
            log("  station: the train without its steam (%s)" % ex)


def put_wreck(per, tgt, get, put, holders, log):
    """The burning stagecoach of Sunset Canyon's ending (gameset.burning_coach)."""
    from . import gameset as GS
    done = False
    for a in holders("lvl_coach.xrsc"):
        zones = get(a, "lvl_coach_wagon.xznes")
        if zones is None:
            continue
        try:
            bundle, zones, fire = GS.burning_coach(lambda n: get(a, n) if get(a, n) is not None else get("swat.dat", n),
                                                   get(a, "lvl_coach.xrsc"), zones.decode("latin-1"))
        except Exception as ex:                                # noqa: BLE001
            log("  coach03: no burning coach (%s)" % ex)
            continue
        put(a, "lvl_coach.xrsc", bundle)
        put(a, "lvl_coach_wagon.xznes", zones.encode("latin-1"))
        put(a, GS.WRECK_FX + ".fx", fire.encode("latin-1"))
        done = True
    if done:
        log("  coach03: the burning coach is there")
    return done


def put_fountain(per, tgt, get, put, holders, log, own=False):
    """The fountain's water in the final scene. own: the Mansion's own garden was put in; else the roof level's fountain
    loses its stone, which is in the camera's way (gameset.fountain)."""
    from . import gameset as GS
    done = False
    for a in holders("lvl_mansroof.xrsc"):
        zones = get(a, "lvl_mansroof_fountain.xznes")
        if zones is None:
            continue
        files = {}
        try:
            for n in [GS.FOUNTAIN_WATER + ".swptxemitter"] + [p + ".swptx" for p in GS.FOUNTAIN_PARTICLES]:
                if get(a, n) is None:
                    files[n] = next(d for d in (get(b, n) for b in ["swat.dat"] + holders(n)) if d is not None)
            if own:
                water = GS.fountain_water(p + q for p, q in zip(GS.FOUNTAIN_REAL, GS.MANS07))
            else:
                bundle, text, water = GS.fountain(get(a, "lvl_mansroof.xrsc"), zones.decode("latin-1"))
        except Exception as ex:                                # noqa: BLE001
            log("  mans07: the fountain left as it is (%s)" % (ex or "no water"))
            continue
        for n, d in files.items():
            put(a, n, d)
        if not own:
            put(a, "lvl_mansroof.xrsc", bundle)
            put(a, "lvl_mansroof_fountain.xznes", text.encode("latin-1"))
        put(a, GS.FOUNTAIN_FX + ".fx", water.encode("latin-1"))
        done = True
    return done


def put_garden(per, tgt, get, put, holders, log):
    """The final scene's garden on the PS2: the roof level's, as large as the Mansion's (gameset.wide_garden)."""
    from . import gameset as GS
    done = False
    for a in holders("lvl_mansroof.rsc"):
        files = {n: get(a, n) for n in ("lvl_mansroof_%s.znes" % k for k in GS.GARDEN)}
        files = {n: d.decode("latin-1") for n, d in files.items() if d is not None}
        if not files:
            continue
        try:
            for n in [GS.FOUNTAIN_WATER + ".swptxemitter"] + [p + ".swptx" for p in GS.FOUNTAIN_PARTICLES]:
                if get(a, n) is None:
                    put(a, n, next(d for d in (get(b, n) for b in ["swat.dat"] + holders(n)) if d is not None))
        except StopIteration:
            log("  mans07: the fountain without its water")
        files, fx = GS.wide_garden(files)
        for n, t in files.items():
            put(a, n, t.encode("latin-1"))
        put(a, GS.FOUNTAIN_FX + ".fx", fx.encode("latin-1"))
        done = True
    return done


def put_bridge(per, tgt, get, put, holders, log):
    """The Bridge made of pieces that can break, for the show of it blowing up (bridgebreak.py)."""
    from . import bridgebreak as BB
    done = False
    for a in holders(BB.LEVEL + ".xrsc"):
        zfs = {n: get(a, n).decode("latin-1") for n in sorted(set(tgt.archives.get(a, {}).get("names", [])) | set(per.get(a, {})))
               if re.fullmatch(BB.LEVEL + r"_(bridge|coverobjs|extras)\.xznes", n)}
        if not any(n == BB.LEVEL + "_bridge.xznes" for n in zfs):
            continue
        try:
            bundle, texts = BB.into_xbox(get(a, BB.LEVEL + ".xrsc"), zfs)
        except Exception as ex:                                # noqa: BLE001
            log("  bridge05: the bridge could not be made to break (%s)" % ex)
            continue
        put(a, BB.LEVEL + ".xrsc", bundle)
        for n, t in texts.items():
            put(a, n, t.encode("latin-1"))
        done = True
    if done:
        for n, change in (("lvl_bridgend_bridgeburning.fx", BB.crack_lines),
                          ("lvl_bridgend_bridgeexplosion.fx", lambda _t: BB.timeline())):
            for a in holders(n):
                put(a, n, change(get(a, n).decode("latin-1")).encode("latin-1"))
        log("  bridge05: the bridge breaks")


# what a level's own scripts go on doing while a movie's show plays, and the movie hid: (movies, script, state, what it
# does, when it may). The Bridge's ExplosionGuy lets shells burst round the player (the user saw them in the scenes)
QUIET = [(("bridge01",), "bridge_explosionguy_start.stateb", "Opening", "Bridge_AmbientExplosionSet_Wave1", None),
         (("bridge04", "bridge05", "tosher06"), "bridge_explosionguy_start.stateb", "ThirdWave", "Bridge_AmbientExplosionSet_Wave3",
          "(time >= 1) and (who0(25,393541398).value == 0)")]


def hush(data, state, act, when):
    """A .stateb with one thing a state does taken out, or done only `when`."""
    doc = S.parse(data)
    for st in doc["states"]:
        if st["name"].lower() != state.lower():
            continue
        items = []
        for it in st["items"]:
            if it.get("handler", "").strip('"').lower() == act.lower():
                if when is None:
                    continue
                it["when"] = S.parse_cond(when)
            items.append(it)
        st["items"] = items
    return S.write(doc)


# on the PS2 the game plays the show by itself, with no recomp to help: only scenes whose place is the level's own
PS2_MOVIES = {"bridge05": "the bridge breaking is the recomp's", "coach03": "the burning coach is made for the Xbox",
              "coach02": "its people are more than the level has room for beside its own"}


# the PS2 has places for 15 people at once, the level's and the player among them; one more is not there, and a show without
# one of its people stops the game. Scripts that call people of the level's on just before a scene that hides them: not there
PS2_PLACES = 15
PS2_UNCALLED = {"barfight_cinematic_ending.actb": "Actors"}


def uncalled(data, group):
    """The script without its calls on stage to a group."""
    doc, name = A.parse(data), _cue(CUE, group)[0]["num"]
    for act in doc["actions"]:
        if "cmds" in act:
            act["cmds"] = [c for c in act["cmds"] if not (
                c["op"] == OP_COMMAND and len(c["args"]) == 2 and str(c["args"][1][1]) == str(CUE) and _same(c["args"][0][1], name))]
    return A.write(doc)


def _same(v, num):
    v = v.get("num") if isinstance(v, dict) else v
    return isinstance(v, (int, float)) and abs(v - num) <= abs(num) * 1e-6


def on_ps2(movie):
    """The movie's show plays on the PS2 as well (by the game alone): its place is the level's own."""
    from . import gameset as GS
    from . import protoset as PT
    if movie == "mans07":                                  # its garden can be had there too (put_garden)
        return True
    if movie in PT.PS2_SETS:                               # its place from the prototype, cut to what is seen (put_set)
        return True
    if movie in GS.PS2_SETS:                               # another level's place, cut to what is seen (put_game_set_ps2)
        return True
    return not (movie in PT.SETS or movie in GS.SETS or movie in SPLICE or movie in PS2_MOVIES)


class _Mods(dict):
    """An archive's files of the mod, {name: path, or the bytes put there since}: read when they are asked for."""

    def get(self, name, other=None):
        v = dict.get(self, name, other)
        return open(v, "rb").read() if isinstance(v, str) else v


def ps2_files(de, todo, log):
    """What the Level > Cutscenes choices add to a PS2 build: {archive: {file: path}}, over the mod's own files.
    todo: {archive: [(name, path, how)]} as the build has gathered it."""
    import os
    import shutil
    import sys
    st = state(de)
    mine = placed(st)
    from . import protoset as PT
    on = [m for m in st["on"] if (on_ps2(m) and (m not in PT.PS2_SETS or st.get("proto"))) or MOVIES[m][2] in mine]
    if not on and not st["edits"]:
        return {}
    lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataeditor_lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import modconvert as MC
    src = MC.Game(de.s.vanilla_path, os.path.join(de.cache, "xbox_build_ps2"), False)
    per = {a: _Mods((n.replace("\\", "/").rsplit("/", 1)[-1].lower(), p) for n, p, _how in items) for a, items in todo.items()}
    stms = {m: movie_stm(de.s.vanilla, m) for m in on}
    stms = {m: b for m, b in stms.items() if b}
    st = dict(st, on=on)
    if len(on) < len(state(de)["on"]):
        log("Real time cutscenes: %d of the %d chosen can play on the PS2, the others stay movies there (their place is made "
            "for the Xbox)" % (len(on), len(state(de)["on"])))
    done = put_in(per, src, st, stms, log)
    for m in done:
        if m in stms:
            per.setdefault("streams.dat", _Mods())[stream_name(m) + ".stm"] = stms[m]
    for show, e in st["edits"].items():                    # moved people, parts from Blender, cameras
        try:
            raw = src.get("pupshow.dat", show + ".iani")
            tracks, new = motion_of(show, e, lambda: src.get("swat.dat", show + ".pup"), lambda: raw)
            c = e.get("splice")                            # as write_motion does on the Xbox: without it the show's pup has
            if c:                                          # more tracks than its motion and the camera reads others' numbers
                new = P.splice_iani(tracks, new, P.parse_pup(src.get("swat.dat", c["show"] + ".pup")),
                                    src.get("pupshow.dat", c["show"] + ".iani"), c["at"], c["clips"], c["offset"], c.get("skip", 0))
            elif e.get("held"):
                new = P.hold_iani(tracks, new, e["held"])
        except Exception as ex:                            # noqa: BLE001
            log("  %s: its changes were left out (%s)" % (show, ex))
            continue
        if new != raw:
            per.setdefault("pupshow.dat", _Mods())[show + ".iani"] = new
    out, top = {}, os.path.join(de.cache, "ps2_cutscenes")
    shutil.rmtree(top, ignore_errors=True)
    for a, files in per.items():
        for n, v in dict.items(files):
            if isinstance(v, str):
                continue
            path = os.path.join(top, a.replace("/", "_"), n)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(v)
            out.setdefault(a, {})[n] = path
    return out


def put_in(per, tgt, st, stms, log):
    """The chosen movies' files put into the Xbox build: per {archive: {file: bytes}} of the mod, over tgt (the game).
    Every archive that has a script, a level's own files or a list gets its own version changed (a level brought into
    another one's archive, with its edits, too)."""
    def get(arch, name):
        own = per.get(arch, {}).get(name)
        return own if own is not None else tgt.get(arch, name)

    def holders(name):
        got = {a for a in tgt.holders.get(name, ()) if a in tgt.archives}
        return sorted(got | {a for a, files in per.items() if name in files})

    def put(arch, name, data):
        per.setdefault(arch, {})[name] = data
    xbox = getattr(tgt, "xbox", True)
    lods = "_lods.xrsc" if xbox else "_lods.rsc"
    known = {n[:-3] for n in tgt.holders if n.endswith(".cr") and n[:-3] + lods in tgt.holders}
    from . import gameset as GS
    from . import bodies as BD
    from . import protoset as PT
    edits, staged, codes, done, groups = st["edits"], set(), {}, [], {}
    on = playing(st)
    made, news = made_shows(st, tgt, known, log, read=lambda n: get("swat.dat", n)), set()
    for movie in on:
        area, script, show, _set = MOVIES[movie]
        pup0, csv0, who, fresh = made.get(show) or (None, None, {}, False)     # its cast as changed, or a cutscene of the user's own
        if movie not in st["on"] and not fresh:
            continue
        where = holders(script)
        src = next((a for a in ["swat.dat"] + where if get(a, show + ".pup") is not None), None)
        if not where or src is None:
            log("  %s: its script or show is not in this game -- left a movie" % movie)
            continue
        if not xbox and not on_ps2(movie) and not fresh:
            log("  %s: stays a movie on the PS2 (%s)" % (movie, PS2_MOVIES.get(movie, "its place is not in the level's files")))
            continue
        if not xbox and movie in PT.PS2_SETS and not fresh and not st.get("proto"):
            log("  %s: stays a movie on the PS2 (its place comes from the prototype: pick its SWAT.ZIP in Level > Cutscenes)" % movie)
            continue
        pup = get(src, show + ".pup")
        csv = get(src, show + ".csv")
        csv = csv.decode("latin-1") if csv else P.default_cast(P.parse_pup(pup))
        if pup0:
            pup, csv = pup0, csv0
        pup = P.edit_shots(pup, edits.get(show) or {})     # the user's cuts and who is shown, numbered as the show has them
        if movie in SPLICE and not fresh:
            cut = SPLICE[movie]
            other = get("swat.dat", cut["show"] + ".pup")
            ok = other is not None and put_game_set(per, tgt, get, put, holders, movie, area, log)
            if ok:
                csv = csv.rstrip("\r\n") + "\r\n" + "".join(
                    ",".join([cut["rename"].get(r[0], r[0])] + r[1:]) + "\r\n"
                    for r in ([c.strip() for c in line.split(",")] for line in
                              get("swat.dat", cut["show"] + ".csv").decode("latin-1").splitlines()[1:]) if r[0])
                pup = P.splice_pup(pup, other, cut["at"], cut["clips"], cut["rename"], cut.get("skip", 0))
                f = cut["at"]                              # the cuts into it, in it and out of it dissolve (the recomp's ShowLightOn)
                for n in [0] + [c for _s, c in cut["clips"]]:
                    f += n
                    for a in where:
                        put(a, "%s.d%d" % (show, f), b"1")
                edits.setdefault(show, {})["splice"] = dict(cut, offset=list(GS.SETS[movie][3]))
        if movie in BD.CAST and not fresh and (xbox or BD.PS2):                    # the dead of the movie, posed for its recording
            try:
                held = BD.cast(movie, lambda n: get("swat.dat", n) or next((get(a, n) for a in holders(n)), None),
                               lambda s: tgt.get("pupshow.dat", s + ".iani"))
            except Exception as ex:                            # noqa: BLE001
                held = []
                log("  %s: without its dead (%s)" % (movie, ex))
            if held:
                csv = csv.rstrip("\r\n") + "\r\n" + "".join("%s,%s,Character,\r\n" % (t, n) for t, n, _r, _s in held)
                pup = P.hold_pup(pup, [(t, len(r), s) for t, _n, r, s in held])
                edits.setdefault(show, {})["held"] = [r for _t, _n, r, _s in held]
        moved = None                                      # its place, from the prototype, the game, or both; the show goes along
        if movie in PT.SETS and not fresh and st.get("proto") and put_set(per, tgt, get, put, holders, movie, area, st["proto"], log, xbox):
            moved = PT.OFFSETS.get(movie, PT.OFFSET)
        if xbox and movie in GS.SETS and not fresh and movie not in SPLICE and put_game_set(per, tgt, get, put, holders, movie, area, log):
            moved = GS.SETS[movie][3]
        if not xbox and movie in GS.PS2_SETS and not fresh and put_game_set_ps2(per, tgt, get, put, holders, movie, area, log):
            moved = GS.SETS[movie][3]
        if moved and movie == "station":
            csv = csv.replace("zone_tombTrain_anim_01", GS.TRAIN_ZONE)
            put_train(per, tgt, get, put, holders, moved, log)
        if moved:
            e = edits.setdefault(show, {})
            e["moves"] = (e.get("moves") or []) + shift_moves(P.parse_pup(pup), csv, moved)
        if movie == "bridge05" and not fresh:                            # the movie's cuts: its sound goes with them
            from . import bridgebreak as BB
            e = edits.setdefault(show, {})
            e["moves"] = [{"track": "camera", "from": a, "to": b, "set": list(k)} for a, b, k in BB.CAMERA] + [BB.EFFECT] + (e.get("moves") or [])
        banned = set() if xbox else unheard(n for a in where if a.lower().startswith("lvls")
                                                for n in list(per.get(a, {})) + list(tgt.archives.get(a, {}).get("names", [])))
        csv, left, actors = cast(whole_cast(csv, P.parse_pup(pup)), known, who, banned=banned)
        named = armed(show, (get("swat.dat", "swat.guns") or b"").decode("latin-1")) if xbox and not fresh else {}
        swapped = {m.group(2) for m in re.finditer(r"(?m)^([^,\r\n]*),(\w+)(?=,)", csv) if m.group(1) in ((edits.get(show) or {}).get("cast") or {})}
        named = {n: v for n, v in named.items() if n not in swapped}       # Red's guns are not another's
        csv = re.sub(r"(?m)^([^,\r\n]*),(\w+)(?=,)", lambda m: m.group(1) + "," + named.get(m.group(2), m.group(2)), csv)
        actors = [(c, named.get(n, n)) for c, n in actors]
        for a in where:
            put(a, show + ".pup", pup)
            put(a, show + ".csv", csv.encode("latin-1"))
        if not xbox and actors:                           # the PS2 has room for one scene's people at a time: a group each
            letter = chr(ord("A") + sum(1 for s in groups if s[1] == area))
            groups[show, area] = "Actors" + letter
            mine = {n: n + letter for _c, n in actors}
            csv = re.sub(r"(?m)^([^,\r\n]*),(\w+)(?=,)", lambda m: m.group(1) + "," + mine.get(m.group(2), m.group(2)), csv)
            actors = [(c, mine[n]) for c, n in actors]
            for a in where:
                put(a, show + ".csv", csv.encode("latin-1"))
        heads = {m.group(1) for n in tgt.holders for m in [re.match(r"(\w{3})_hd\d_lod_01\.", n)] if m}
        if not xbox and len(actors) > 8:
            log("  %s: %d people in it; the PS2 has places for %d at once, the level's own too -- try it there" % (movie, len(actors), PS2_PLACES))
        if actors:
            staged.add(show)
            names = {n for a in set(where) | set(per) for n in list(per.get(a, {})) + list(tgt.archives.get(a, {}).get("names", []))
                     if re.fullmatch(re.escape(area) + r"(_var_\d+\.enm|\.aisp)", n)}
            for n in names:
                for a in holders(n):
                    t = get(a, n).decode("latin-1")
                    put(a, n, (add_actors(t, actors, heads, groups.get((show, area), "Actors")) if n.endswith(".enm") else add_spawn_point(t)).encode("latin-1"))
        cfg = next((get(a, "snd_cfg_%s.csv" % area) for a in holders("snd_cfg_%s.csv" % area)), None)
        m = re.search(rb"SndBegin,(\d+)", cfg or b"")
        other = (edits.get(show) or {}).get("sound")       # one of the game's streams, picked by the user
        if m and (other or movie in stms and not fresh):
            ln = "snd_%d.csv" % (int(m.group(1)) + VOICES)
            for a in holders(ln):
                t, codes[movie] = add_sound(get(a, ln).decode("latin-1"), movie, code=codes.get(movie), stream=other)
                put(a, ln, t.encode("latin-1"))
        elif movie not in stms and not fresh:
            log("  %s: no sound (the PS2 disc has no such movie)" % movie)
        if left:
            log("  %s: not in the scene: %s" % (movie, ", ".join(left)))
        quiet = sorted({c for c in (who.get(t) or code_of(t, known) for t in left) if c and c.lower() in banned})
        if quiet:
            log("  %s: on the PS2 without %s -- its sounds are not this level's, and with them the main menu could not "
                "load after the level" % (movie, ", ".join(quiet)))
        for f in (edits.get(show) or {}).get("dissolves") or [] if xbox else []:
            for a in where:
                put(a, "%s.d%d" % (show, f), b"1")
        done.append(movie)
        if fresh:
            news.add(movie)
    effects = {}
    own_shows(per, tgt, get, put, holders, st, made, known, groups, xbox, log)
    stay = [m for m in done if m not in news]              # what goes with the game's own scenes
    if "station" in stay and "station" in GS.SETS and holders(GS.STEAM_FX + ".fx"):
        effects[MOVIES["station"][2]] = GS.STEAM_FX
    if xbox and "mans07" in stay and put_fountain(per, tgt, get, put, holders, log, "mans07" in GS.SETS):
        effects[MOVIES["mans07"][2]] = GS.FOUNTAIN_FX
    if not xbox and "mans07" in stay and put_garden(per, tgt, get, put, holders, log):
        effects[MOVIES["mans07"][2]] = GS.FOUNTAIN_FX
    if xbox and "coach03" in stay and put_wreck(per, tgt, get, put, holders, log):
        effects[MOVIES["coach03"][2]] = "lvl_coachend_wreck"
    for script in sorted({f for m in done for f in (MOVIES[m][1],) + ALSO.get(m, ())}):
        shows = {m: MOVIES[m][2] for m in done if script in (MOVIES[m][1],) + ALSO.get(m, ())}
        for a in holders(script):
            data = get(a, script)
            if not xbox and script in PS2_UNCALLED:
                data = uncalled(data, PS2_UNCALLED[script])
            data, swapped = convert_script(data, shows, codes, staged, effects,
                                           1 if xbox else 3, {s: g for (s, _a), g in groups.items()}, hold=not xbox)
            for m in swapped[:-1]:                        # another follows: the recomp keeps the screen black in between
                put(a, shows[m] + ".rtn", b"next")
            if swapped:
                put(a, script, data)
    if xbox and "bridge05" in stay:
        put_bridge(per, tgt, get, put, holders, log)
    for movies, f, state_, act, when in QUIET:
        if set(movies) & set(done):
            for a in holders(f):
                put(a, f, hush(get(a, f), state_, act, when))
    for show, e in edits.items():                         # who is shown in which shot
        if (e.get("shots") or e.get("cuts")) and show not in made and show not in {MOVIES[m][2] for m in done}:
            for a in holders(show + ".pup"):
                put(a, show + ".pup", P.edit_shots(get(a, show + ".pup"), e))
    if done:
        log("Real time cutscenes: %d movie(s) played by the game itself (%s)" % (len(done), ", ".join(done)))
    return done


def own_shows(per, tgt, get, put, holders, st, made, known, groups, xbox, log):
    """The shows the game's levels play by themselves, changed by the user: another cast, sound or dissolves, or a new
    cutscene in one's place. Those put in get performers of their own, called on stage by the script that plays the show;
    the level's own people play on as they do."""
    movies = {v[2] for v in MOVIES.values()}
    want = {n for n, e in st["edits"].items() if n not in movies and (n in made or e.get("sound") or e.get("dissolves"))}
    if not want:
        return
    played = scripts_of(per, tgt, get, want)
    for show in sorted(want):
        pup, csv, who, fresh = made.get(show) or (None, None, {}, False)
        e, where = st["edits"].get(show) or {}, played.get(show) or {}
        actors, stem = [], re.sub(r"_pupshow_\d+$", "", show)
        if pup:
            pup = P.edit_shots(pup, e)
            tracks = P.parse_pup(pup)
            csv = whole_cast(csv, tracks)
            only = {t for t, c in who.items() if fresh or t in (e.get("cast") or {}) or t in {x["track"] for x in e.get("added") or []}}
            banned = set() if xbox else unheard(n for a in where if a.lower().startswith("lvls")
                                                for n in list(per.get(a, {})) + list(tgt.archives.get(a, {}).get("names", [])))
            csv, left, actors = cast(csv, known, who, only, banned)
            quiet = sorted({c for c in (who.get(t) or code_of(t, known) for t in left) if c and c.lower() in banned})
            if quiet:
                log("  %s: on the PS2 without %s -- its sounds are not this level's, and with them the main menu could not "
                    "load after the level" % (show, ", ".join(quiet)))
            if actors and not where:
                log("  %s: no level's script plays it, its new people cannot be called" % show)
        if not xbox and len(actors) > 4:
            log("  %s: %d new people in it; the PS2 has places for %d at once, the level's own too -- try it there" % (show, len(actors), PS2_PLACES))
        if actors:
            letter = chr(ord("A") + len(groups) % 26)
            group = "CutCast" + letter
            names = {n: n + "C" + letter for _c, n in actors}   # its own, also beside a movie's in the same level
            csv = re.sub(r"(?m)^([^,\r\n]*),(\w+)(?=,)", lambda m: m.group(1) + "," + names.get(m.group(2), m.group(2)), csv)
            csv = re.sub(r"(?m)^([^,\r\n]*),RT(\w+C%s)(?=,)" % letter, r"\1,RC\2", csv)     # (RT: the level is held for them)
            actors = [(c, "RC" + names[n][2:]) for c, n in actors]
            heads = {m.group(1) for n in tgt.holders for m in [re.match(r"(\w{3})_hd\d_lod_01\.", n)] if m}
            for a in where:
                files = [n for n in set(per.get(a, {})) | set(tgt.archives.get(a, {}).get("names", []))
                         if re.fullmatch(r"lvl_\w+?(_var_\d+\.enm|\.aisp)", n)]
                mine = [n for n in files if re.fullmatch(re.escape(stem) + r"(_var_\d+\.enm|\.aisp)", n)]
                for n in mine if any(n.endswith(".enm") for n in mine) else files:
                    t = get(a, n).decode("latin-1")
                    t = add_actors(t, actors, heads, group) if n.endswith(".enm") else add_spawn_point(t)
                    put(a, n, t.encode("latin-1"))
            groups[show, stem] = group
        if pup:
            for a in holders(show + ".pup"):
                put(a, show + ".pup", pup)
                put(a, show + ".csv", csv.encode("latin-1"))
        for f in e.get("dissolves") or [] if xbox else []:
            for a in where:
                put(a, "%s.d%d" % (show, f), b"1")
        for a, scripts in where.items():
            code = None
            if e.get("sound"):
                ln = _voice_list(a, get, tgt, per)
                if ln:
                    t, code = add_sound(get(a, ln).decode("latin-1"), show, stream=e["sound"])
                    put(a, ln, t.encode("latin-1"))
                else:
                    log("  %s: its sound was left out (no voice list in %s)" % (show, a))
            if not actors and code is None:
                continue
            for n in scripts:
                data, _d = convert_script(get(a, n), {}, actors={show} if actors else (), ready=1 if xbox else 3,
                                          groups={show: groups.get((show, stem), "Actors")}, own={show: code}, hold=not xbox)
                put(a, n, data)
        log("  %s: changed%s" % (show, " (%d new in it)" % len(actors) if actors else ""))


def scripts_of(per, tgt, get, shows):
    """{show: {archive: [the scripts that play it]}}, swat.dat's copies of every script left out."""
    out, names = {}, {s: s.encode("latin-1") for s in shows}
    for a in sorted(set(tgt.archives) | set(per)):
        if a.lower().endswith(("swat.dat", "pupshow.dat", "streams.dat", "front.dat")):
            continue
        for n in sorted(set(per.get(a, {})) | set(tgt.archives.get(a, {}).get("names", []))):
            if not n.endswith(".actb"):
                continue
            data = get(a, n)
            low = data.lower() if data else b""
            for s, key in names.items():
                if key in low:
                    try:
                        hit = any(c["op"] == OP_SHOW and _bare(c["args"][0][1]) == s for act in A.parse(data)["actions"] for c in act.get("cmds", []))
                    except Exception:                      # noqa: BLE001
                        hit = False
                    if hit:
                        out.setdefault(s, {}).setdefault(a, []).append(n)
    return out


def _voice_list(arch, get, tgt, per):
    """The name of a level archive's list of voice streams (snd_<SndBegin + 98>.csv), or None."""
    for n in sorted(set(per.get(arch, {})) | set(tgt.archives.get(arch, {}).get("names", []))):
        if re.fullmatch(r"snd_cfg_\w+\.csv", n):
            m = re.search(rb"SndBegin,(\d+)", get(arch, n) or b"")
            ln = "snd_%d.csv" % (int(m.group(1)) + VOICES) if m else ""
            if ln and get(arch, ln) is not None:
                return ln
    return None


def write_streams(assets, cache, stms, log):
    """The movies' sounds as the game's next stream file (it opens stream0.dat, stream1.dat ... until one is missing)."""
    import os
    from . import dave
    mark = os.path.join(cache, "realtime_streams.txt")
    path = os.path.join(assets, "stream5.dat")
    mine = os.path.isfile(mark)
    if not stms:
        if mine:
            if os.path.isfile(path):
                os.remove(path)
            os.remove(mark)
        return
    if os.path.isfile(path) and not mine:
        raise ValueError("stream5.dat is there already and is not the Studio's")
    with open(mark, "w", encoding="utf-8") as f:
        f.write("stream5.dat is the Studio's (real time cutscenes)")
    with open(path, "wb") as f:
        f.write(dave.create({stream_name(m) + ".stm": b for m, b in stms.items()}, magic="DAVE"))


def write_motion(assets, backup, cache, edits, log):
    """Edited motion into the game's pupshow.dat, each show in its own place; a show edited at the last build and not now
    gets its own back. One made longer (splice) is written after the archive's end, its line in the index pointed there:
    every build first puts the index and the length back."""
    import json
    import os
    from .dave import Dave, FileBacking
    rec_path = os.path.join(cache, "realtime_motion.json")
    try:
        rec = set(json.load(open(rec_path, encoding="utf-8")))
    except (OSError, ValueError):
        rec = set()
    want = {s for s, e in edits.items() if e.get("moves") or e.get("splice") or e.get("held") or e.get("tracks") or e.get("motion")}
    if not want | rec:
        return
    clean = Dave(FileBacking(os.path.join(backup, "pupshow.dat")), label="pupshow.dat")
    game = Dave(FileBacking(os.path.join(assets, "pupshow.dat"), writable=True), label="pupshow.dat")
    swat = Dave(FileBacking(os.path.join(backup, "swat.dat")), label="swat.dat")
    try:
        end = os.path.getsize(os.path.join(backup, "pupshow.dat"))
        top = min(e.offset for e in clean)
        with open(os.path.join(backup, "pupshow.dat"), "rb") as f:
            game.backing.write_at(0, f.read(top))
        game.backing.flush()
        game.backing.close()
        os.truncate(os.path.join(assets, "pupshow.dat"), end)
        game = Dave(FileBacking(os.path.join(assets, "pupshow.dat"), writable=True), label="pupshow.dat")
        for show in sorted(want | rec):
            data = clean.read(show + ".iani")
            if show in want:
                tracks, data = motion_of(show, edits[show], lambda: swat.read(show + ".pup"), lambda: data)
                if edits[show].get("splice") or edits[show].get("held") or edits[show].get("motion"):
                    c = edits[show].get("splice")
                    if c:
                        data = P.splice_iani(tracks, data, P.parse_pup(swat.read(c["show"] + ".pup")), clean.read(c["show"] + ".iani"),
                                             c["at"], c["clips"], c["offset"], c.get("skip", 0))
                    elif edits[show].get("held"):
                        data = P.hold_iani(tracks, data, edits[show]["held"])
                    e = game.find(show + ".iani")
                    end = (end + 2047) // 2048 * 2048
                    game.backing.write_at(end, data + bytes(-len(data) % 2048))
                    game.backing.write_at(2048 + e.index * 16 + 4, struct.pack("<III", end, len(data), len(data)))
                    end += len(data)
                    continue
            game.patch(show + ".iani", data, keep_raw=True, flush=False)
        log("Cutscenes: the motion of %d show(s) edited, %d put back" % (len(want), len(rec - want)))
    finally:
        for d in (clean, game, swat):
            d.backing.close()
    with open(rec_path, "w", encoding="utf-8") as f:
        json.dump(sorted(want), f)
