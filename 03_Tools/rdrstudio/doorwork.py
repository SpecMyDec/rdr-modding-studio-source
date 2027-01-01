"""Doors that work in game: the "Press [] to enter <name>" prompt and the Square press, for any .sub door of any level.

Found 2026-12-10 (PS2, PCSX2; the user walked the doors):

  * A .sub door alone does nothing. The game's own doors (Tomb) work through the level's PLAYER AI: its state machine
    runs BR_PlayerAI_OpenShopDoor (one command, op1476 = go through the door) when Square is pressed
    (who12(7).pressed), the player stands in that door's AI sub-room box (who8(1,H).exists + who1(0).subroomname == H)
    and who1(0).nearcloseddoor is true; BR_PlayerAI_GoShop shows the prompt (op1555 with a .strtbl name).
  * nearcloseddoor (creature property 189, handler 0x2FC5A4 -> 0x24A360): in the main level, the player is within a
    door's Enter Dist of its Enter Pos (no facing test); inside a sub-level, within that door's Leave Dist of Leave Pos.
  * The sub-room name hash is the game's own (not PJW, FNV, CRC32, one-at-a-time, djb2...), so the boxes take names
    whose hashes Tomb's scripts already give: POOL below (the user's test: shop_gunshop01 in Bear Mountain worked).
  * A state machine state's FIRST item must stay its `event` line: rules put before it hung the level's load.

make_working() adds, for one door: a sub-room box at its Enter Pos (in the main level's AI boxes) and one at its
Leave Pos (in the sub-level's), the two rules for each in the level's UniversalState machine, the prompt actions, the
open action (Tomb's) and the prompt texts in the level's own .strtbl.
"""
import re
import struct

from . import links as L
from . import stateb as SB
from . import actbfile as AF
from . import strtbl as ST

# box name (as the game's box file writes it, without "box_AISUBROOM_" / "_01") -> its hash (from Tomb's scripts)
POOL = [
    ('shop_gunshop01', 1650003218), ('shop_closhop01', 4244640649), ('shop_saloon01', 871905725),
    ('shop_sheriff01', 1169338858), ('shop_genstore01', 1806599109), ('shop_bank01', 3574045689),
    ('closed_pawnbroker01', 1081148230), ('closed_hotel01', 1953863987), ('closed_barber01', 2946894711),
    ('closed_realtor01', 444184193), ('closed_undertaker01', 859706329), ('closed_bob01', 2278721648),
    ('closed_lawyer01', 2740792413), ('closed_theater01', 3046370138), ('closed_whoredoor01', 2252508239),
    ('closed_backdoor01', 4268103650),
    ('exit_gunshop', 894401292), ('exit_CloShop', 3688551980), ('exit_genstore', 2939199952),
    ('exit_bar', 2764771593), ('exit_bank', 1065862552), ('exit_sheriff', 367686597),
]
# more names: Bear Mountain's own AI sub-rooms, their hashes read out of the game's memory in a save state (the room
# records, 0xEC bytes each, hash at +4, in the box file's order -- 68 of the 76 hashes are in Bear Mountain's scripts)
POOL += [
    ('MGSPatrol_patrol01', 1622904890),
    ('MGSPatrol_patrol02', 2546859614),
    ('MGSPatrol_patrol03', 2240764385),
    ('trigger_trigger02A', 3736959720),
    ('trigger_trigger02B', 2755200480),
    ('trigger_trigger05', 215184543),
    ('trigger_trigger06', 4204056610),
    ('trigger_trigger11', 1316289945),
    ('trigger_trigger01', 1176823625),
    ('teleport_christester01', 1867544585),
    ('mark_summit01', 3307870759),
    ('mark_summit02', 3018323875),
    ('mark_cheater01', 3052522977),
    ('trigger_trigger04', 409439183),
    ('MGSPatrol_patrol07', 682303514),
    ('MGSPatrol_patrol08', 3777106181),
    ('MGSPatrol_patrol09', 3205221593),
    ('trigger_trigger03', 2057785421),
    ('trigger_trigger07', 4047879556),
    ('trigger_trigger08', 3742374169),
    ('trigger_trigger09', 396233260),
    ('trigger_trigger10', 2217339138),
    ('trigger_trigger12', 1470763011),
    ('trigger_trigger14', 3456072876),
    ('trigger_trigger13', 3149584419),
    ('MGSPatrol_patrol04', 442991507),
    ('MGSPatrol_patrol05', 408518515),
    ('MGSPatrol_patrol06', 991216877),
    ('MGSPatrol_patrol10', 1447360481),
    ('MGSPatrol_patrol11', 806202227),
    ('MGSPatrol_patrol12', 2879496857),
    ('MGSPatrol_patrol13', 4252223036),
    ('MGSPatrol_patrol14', 394525276),
    ('MGSPatrol_patrol15', 3921813209),
    ('MGSPatrol_patrol16', 1734842914),
    ('MGSPatrol_patrol17', 2041462447),
    ('MGSPatrol_patrol18', 3287012141),
    ('MGSPatrol_patrol19', 3592779680),
    ('MGSPatrol_patrol20', 3184379921),
    ('MGSPatrol_patrol21', 4030246118),
    ('MGSPatrol_patrol22', 3663888698),
    ('MGSPatrol_patrol23', 208561489),
    ('MGSPatrol_patrol24', 2324881816),
    ('MGSPatrol_patrol25', 2086290727),
    ('onduty_Campfire01A', 3873130364),
    ('onduty_Campfire01B', 523024458),
    ('onduty_Campfire02A', 3095651678),
    ('onduty_Campfire02B', 2304313097),
    ('onduty_Campfire03A', 3651151510),
    ('onduty_Campfire03B', 3957738274),
    ('onduty_Campfire04A', 1962106994),
    ('onduty_Campfire04B', 1262882072),
    ('onduty_Campfire04C', 1501342085),
    ('onduty_Campfire04D', 2799977555),
    ('onduty_Campfire05A', 1897355162),
    ('onduty_Campfire05B', 2568792012),
    ('onduty_Campfire06A', 3192118258),
    ('onduty_Campfire06B', 3470884141),
    ('onduty_Campfire06C', 3634860217),
    ('usualsuspect_check01', 2454674650),
    ('usualsuspect_check02', 3700224340),
    ('usualsuspect_check03', 1894914592),
    ('usualsuspect_check04', 797972313),
    ('usualsuspect_check05', 1095121605),
    ('usualsuspect_check06', 2330217936),
    ('usualsuspect_check07', 2603806317),
    ('usualsuspect_check08', 4101546283),
    ('usualsuspect_check09', 105006270),
    ('MGSPatrol_patrol26', 2805963509),
    ('MGSPatrol_patrol27', 3638066726),
    ('MGSPatrol_patrol28', 1398633262),
    ('MGSPatrol_patrol29', 1164891985),
    ('MGSPatrol_patrol30', 1129207992),
    ('trigger_trigger15', 2438333274),
    ('trigger_trigger16', 2744231889),
]
OPEN_ACTION = 'studio_door_open'
OPEN_SRC = ('LVLS_SNG/TOMB.DAT', 'br_playerai_openshopdoor.actb')
GLYPH_SRC = 'Tomb_Shop_Gunshop'          # the Square button glyph, font and scale of the game's own shop prompts
BOX_SIZE = (1.8, 3.4, 1.8)
# the room reaches this far below the door's position: the ground at the Waterfall's way out is 0.3 m lower than its
# Leave Pos (the player stood at y -3.68, the door at -3.40), and a room starting at the door's height missed him
BOX_BELOW = 1.0
REACH = 2.0             # a working door's Enter / Leave Dist (the game's own are 1 m, on flat doorsteps)


class DoorError(Exception):
    pass


def _f32(h):
    return struct.unpack('<f', struct.pack('<I', h & 0xFFFFFFFF))[0]


def _ftext(h):
    """The float text of a hash, as the state machine text writes it (round-trips to the same 32 bits)."""
    v = _f32(h)
    for digits in range(6, 12):
        t = '%.*g' % (digits, v)
        if struct.pack('<f', float(t)) == struct.pack('<I', h & 0xFFFFFFFF):
            return t if ('e' in t or '.' in t) else t + '.0'
    raise DoorError('hash %d has no exact float text' % h)


# ------------------------------------------------------------------ files
def _mods_dir(s, archive):
    import os
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    return os.path.join(de.mods, *archive.lower().split('/')) if de is not None else None


def _names(s, archive):
    """The archive's files: the disc's and the mod's .dat folder's (a level brought in waits there for the build)."""
    import os
    out = {}
    try:
        out = {e.name.lower(): e.name for e in s.disc.archive(archive)}
    except Exception:                                           # noqa: BLE001
        pass
    d = _mods_dir(s, archive)
    if d and os.path.isdir(d):
        for f in os.listdir(d):
            out.setdefault(f.lower(), f)
    if _xbox(s):                                                # the Xbox layer's own new files too
        try:
            for inner in s._xbox_layer().overlay(archive, {}):
                out.setdefault(inner.split('/')[-1].lower(), inner.split('/')[-1])
        except Exception:                                       # noqa: BLE001
            pass
    return out


def _xbox(s):
    try:
        return bool(s._xbox_side())
    except Exception:                                           # noqa: BLE001
        return False


def _read(s, archive, name):
    """A file as the level sees it: its own copy (the mod's), else SWAT.DAT's. None: neither. Game: Xbox -- the
    Xbox's own view first (its layer over the mods folder): the mods folder's PS2 copies were read instead and the
    Xbox's "Ends by itself" never stayed off (perfnew, 2026-12-09)."""
    if _xbox(s):
        try:
            data = s._xbox_now(archive, name)
            if data is not None:
                return data
        except Exception:                                       # noqa: BLE001
            pass
    from .loadpreview import _file
    return _file(s, archive, name)


def _put(s, archive, name, data, label, group):
    """Write a file of the level, new or not (a new one: the mod's .dat folder / the archive's next rebuild)."""
    there = name.lower() in _names(s, archive)
    if there and not s._xbox_side():
        # in the mod's folder only (an Xbox build made it, or the working disc was made anew): the disc has none to
        # write over -- "no such file in SWAT.DAT" left every game mode out of a PS2 build (2026-12-27)
        try:
            there = name.lower() in {e.name.lower() for e in s.game.archive(archive)}
        except Exception:                                       # noqa: BLE001
            pass
    if there or s._mods_folder_of(archive) or s._xbox_side():
        s.write(archive, name, data, label, group)
        return
    # a NEW file on the PS2 side: into the working disc's archive at once when its table has room (as AI Logic's New
    # does), so the Studio sees it straight away -- queued for the rebuild it stayed invisible (a level's first door
    # made its .sub and Sub Area Links still showed none, 2026-12-10); else into the mod (Build puts it in)
    try:
        import zlib
        w = s.game.archive(archive)
        z = zlib.compressobj(9, zlib.DEFLATED, -15)
        packed = z.compress(data) + z.flush()
        if w.can_add(name, min(len(packed), len(data))).get('ok'):
            w.add(name, data, compress=True)
            s._mirror([(archive, name, data)])
            s._drop_level(archive)
            try:
                s._side_cache_clear()
            except Exception:                                   # noqa: BLE001
                pass
            return
    except Exception:                                           # noqa: BLE001
        pass
    import os
    d = _mods_dir(s, archive)
    if d:
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name.lower()), 'wb') as fh:
            fh.write(data)
    s.pending.queue(archive, name, data, add=True)
    s._drop_level(archive)


# ------------------------------------------------------------------ what the level has
def sub_file(s, archive):
    subs = L.sub_files(s.disc.archive(archive))
    if not subs:
        raise DoorError('%s has no door file (.sub)' % archive)
    return subs[0]


def player_ais(s, archive, level):
    """The UniversalState machine files of `level`'s player AI: each lvl_<level>_var_<n>.enm starts with
    `playerbrain <tbl>` (the Waterfall has its own, waterfall_playerbrain, so a sub-level's way out needs ITS player
    AI -- the user's test 2026-12-10). Falls back to the archive's player .tbl."""
    names = _names(s, archive)
    tbls = []
    pre = level.lower() + '_var_'
    for low, real in sorted(names.items()):
        if low.startswith(pre) and low.endswith('.enm'):
            m = re.search(r'^\s*playerbrain\s+(\S+)', (_read(s, archive, real) or b'').decode('latin-1'), re.I | re.M)
            if m and m.group(1).lower() not in tbls:
                tbls.append(m.group(1).lower())
    out = []
    for tb in tbls:
        txt = (_read(s, archive, tb + '.tbl') or b'').decode('latin-1')
        m = re.search(r'^\s*UniversalState\s*:\s*(\S+)', txt, re.I | re.M)
        if m and m.group(1).lower() + '.stateb' not in out:
            out.append(m.group(1).lower() + '.stateb')
    if not out:
        out = [player_ai(s, archive)[1]]
    return out


def player_ai(s, archive):
    """(tbl name, UniversalState machine file name) of the level's player AI."""
    names = _names(s, archive)
    master = sub_file(s, archive).rsplit('.', 1)[0].lower()
    cands = []
    for low, real in names.items():
        if not low.endswith('.tbl') or 'player' not in low:
            continue
        txt = (_read(s, archive, real) or b'').decode('latin-1')
        m = re.search(r'^\s*UniversalState\s*:\s*(\S+)', txt, re.I | re.M)
        if m:
            score = (0 if low.startswith(master) else 1, 0 if 'playerai' in low or 'player_ai' in low else 1, low)
            cands.append((score, real, m.group(1)))
    if not cands:
        raise DoorError("%s: its player AI (a player .tbl with a UniversalState) was not found" % archive)
    cands.sort()
    _s, tbl, state = cands[0]
    return tbl, state.lower() + '.stateb'


def _lvl_boxes_file(s, archive, level):
    """The AI boxes file a level's .lvl lists (the one with sub-rooms, else an AI one, else the first)."""
    txt = (_read(s, archive, level + '.lvl') or b'').decode('latin-1')
    m = re.search(r'Boxes\s*\{([^}]*)\}', txt)
    files = [f for f in (m.group(1).split() if m else []) if f.lower().endswith('.bxes')]
    if not files:
        raise DoorError('%s.lvl lists no box files to add the door\'s room to' % level)
    names = _names(s, archive)
    best = None
    for f in files:
        real = names.get(f.lower(), f)
        data = (_read(s, archive, real) or b'').decode('latin-1')
        if 'AISUBROOM' in data:
            return real
        if best is None and ('airoom' in f.lower() or 'aibox' in f.lower()):
            best = real
    return best or names.get(files[0].lower(), files[0])


def _strtbl_name(s, archive, master):
    names = _names(s, archive)
    for cand in (master + '.strtbl', 'swat.strtbl'):
        if cand.lower() in names:
            return names[cand.lower()]
    return None


def _used_hashes(s, archive):
    """Pool hashes this archive already uses (its boxes or its scripts)."""
    used = set()
    names = _names(s, archive)
    for low, real in names.items():
        if low.endswith('.bxes'):
            txt = (_read(s, archive, real) or b'').decode('latin-1')
            for nm, h in POOL:
                if 'box_AISUBROOM_%s_' % nm in txt:
                    used.add(h)
        elif low.endswith(('.stateb', '.actb')):
            data = _read(s, archive, real) or b''
            for _nm, h in POOL:
                if struct.pack('<I', h) in data:
                    used.add(h)
    return used


# ------------------------------------------------------------------ the edits
def _box_text(name, pos, nl):
    w, h, d = BOX_SIZE
    return (nl + 'Box box_AISUBROOM_%s_01 {' % name + nl + '\twidth %f' % w + nl + '\theight %f' % h + nl
            + '\tdepth %f' % d + nl + '\tmatrix' + nl + '\t{' + nl + '\t\t1.000000\t0.000000\t0.000000' + nl
            + '\t\t0.000000\t1.000000\t0.000000' + nl + '\t\t0.000000\t0.000000\t1.000000' + nl
            + '\t\t%f\t%f\t%f' % (pos[0], pos[1] + h / 2.0 - BOX_BELOW, pos[2]) + nl + '\t}' + nl + '\tattributes 0 {' + nl
            + '\t}' + nl + '}' + nl)


def _add_box(text, name, pos):
    nl = '\r\n' if '\r\n' in text else '\n'
    m = re.search(r'NumBoxes\s+(\d+)', text)
    if not m:
        raise DoorError('not a box file')
    text = text[:m.start(1)] + str(int(m.group(1)) + 1) + text[m.end(1):]
    return text.rstrip() + nl + _box_text(name, pos, nl)


def _rules(h):
    f = _ftext(h)
    room = '(who8(1,%d).exists != 0) and ((who1(0).subroomname == %s)' % (h, f)
    return [
        {'kind': 'do', 'action': '"%s"' % OPEN_ACTION,
         'when': '(who12(7).pressed != 0) and (%s and ((who1(0).nearcloseddoor != 0) and (time > 2))))' % room,
         'value': 1},
        {'kind': 'do', 'action': '"studio_door_prompt_%d"' % h, 'when': '%s and (time > 2))' % room, 'value': 2},
    ]


def _prompt_actb(h, key):
    f = _ftext(h)
    s = '"%s"' % key
    ed = {'actions': [
        {'name': 'Msg', 'head': [['name', 'Msg']], 'kind': 'cmds',
         'when': '(acttime < 0.1) or (who1(0).subroomname == %s)' % f,
         'cmds': [{'op': 1555, 'args': [{'k': 'int', 'v': '1'}, {'k': 'str', 'v': s}]}]},
        {'name': None, 'head': [], 'kind': 'cmds', 'when': 'acttime < 0.1',
         'cmds': [{'op': 1555, 'args': [{'k': 'int', 'v': '0'}, {'k': 'str', 'v': s}]}]},
        {'name': None, 'head': [], 'kind': 'one', 'one': 7}]}
    r = AF.from_edit(ed)
    doc = r[0] if isinstance(r, tuple) else r
    return AF.write(doc)


def _add_text(data, key, text, ref):
    t = ST.parse(data)
    if t.find(key)[1] is not None:
        t.set_text(key, text)
        for slot in t.blocks:
            if slot:
                try:
                    t.set_text(key, text, slot)
                except KeyError:
                    pass
        return t.encode()
    t.keys.append(key)
    for _slot, recs in t.blocks.items():
        recs.append(ST.Record(ST.name_hash(key), ref.flags, ref.font, text, ref.sx, ref.sy, ref.tail))
    return t.encode()


def status(s, archive, index):
    """Does one door work in game, and its prompt's name -> {working, name}."""
    subname = sub_file(s, archive)
    master = subname.rsplit('.', 1)[0]
    door = L.parse(_read(s, archive, subname))[int(index)]
    v = door.values
    try:
        room = _room_at((_read(s, archive, _lvl_boxes_file(s, archive, master)) or b'').decode('latin-1'),
                        v.get('enter_pos'))
    except DoorError:
        room = None
    name = None
    if room:
        stname = _strtbl_name(s, archive, master)
        if stname:
            _i, r = ST.parse(_read(s, archive, stname)).find('Studio_Door_%d' % room[1])
            if r is not None:
                m = re.search(r' to enter (.*)$', r.text)
                name = m.group(1) if m else None
    return {'index': int(index), 'working': bool(room), 'name': name,
            'display': (v.get('display') or '').replace('_', ' ').strip()}


def make_working(s, archive, index, name=None, label=None):
    """Make door `index` of the archive's .sub work in game -> {ok, notes, box_enter, box_exit, ...}."""
    subname = sub_file(s, archive)
    master = subname.rsplit('.', 1)[0]
    sub = s.disc.archive(archive).read(subname)
    doors = L.parse(sub)
    try:
        door = doors[int(index)]
    except (IndexError, ValueError, TypeError):
        raise DoorError('no door %s in %s' % (index, subname))
    v = door.values
    level = (v.get('level') or '').strip()
    display = (name or (v.get('display') or '').replace('_', ' ').strip() or level).strip()
    enter = v.get('enter_pos')
    leave = v.get('leave_pos')
    if not enter:
        raise DoorError('this door has no Enter position')
    names = _names(s, archive)
    if (level.lower() + '.lvl') not in names:
        raise DoorError('%s is not in %s: its files have to be in this level first' % (level, archive))

    # Done before for this door: its rooms are there (a pool room at its way in / way out) -- reused, so pressing it
    # again (a new prompt name) changes the texts and adds nothing (2026-12-10: five presses made five sets of rooms
    # and the first set's old text still showed)
    in_file = _lvl_boxes_file(s, archive, master)
    in_text = (_read(s, archive, in_file) or b'').decode('latin-1')
    have_in = _room_at(in_text, enter)
    out_file = _lvl_boxes_file(s, archive, level) if leave else None
    out_text = None
    have_out = None
    if leave:
        out_text = in_text if out_file.lower() == in_file.lower() else (_read(s, archive, out_file) or b'').decode('latin-1')
        have_out = _room_at(out_text, leave)
    used = _used_hashes(s, archive)
    free = [p for p in POOL if p[1] not in used]
    picks = iter(free)
    try:
        (in_name, in_h) = have_in or next(picks)
        (out_name, out_h) = (have_out or next(picks)) if leave else (None, None)
    except StopIteration:
        raise DoorError('no free door rooms left in %s ' % archive)

    # the way in: the main level's player AI; the way out: the destination's (they may be one file)
    # The way out goes into BOTH: walking in through a door keeps the player's AI of the main level (the user's test
    # 2026-12-10: the exit rules in the Waterfall's own player AI never ran), while a level started in the sub-level
    # runs that one. A rule only fires in its own room, so the extra copy is harmless.
    want = {}
    mains = player_ais(s, archive, master)
    for mfile in mains:
        want.setdefault(mfile, []).extend(_rules(in_h))
    if out_h:
        for mfile in mains + [m for m in player_ais(s, archive, level) if m not in mains]:
            want.setdefault(mfile, []).extend(_rules(out_h))
    machines = {}
    for mfile, rules in want.items():
        mdata = _read(s, archive, mfile)
        if mdata is None:
            raise DoorError("%s (a player AI's always-on state machine) was not found" % mfile)
        # a room's rules already in this machine (done before): not added again
        rules = [r for r in rules
                 if struct.pack('<I', int(re.search(r'who8\(1,(\d+)\)', r['when']).group(1))) not in mdata]
        if not rules:
            continue
        ed = SB.to_edit(SB.parse(mdata))
        items = ed['states'][0]['items']
        at = 1 if items and items[0].get('kind') == 'event' else 0     # the event line stays first (else: a hang)
        for r in reversed(rules):
            items.insert(at, r)
        doc, probs = SB.from_edit(ed)
        if probs:
            raise DoorError('%s could not take the rules: %s' % (mfile, probs[0]))
        machines[mfile] = SB.write(doc)

    stname = _strtbl_name(s, archive, master)
    if not stname:
        raise DoorError('%s has no text table (.strtbl) for the prompt' % archive)
    sw = ST.parse(s.disc.archive('SWAT.DAT').read('swat.strtbl'))
    _i, ref = sw.find(GLYPH_SRC)
    glyph = ref.text[6] if ref is not None and len(ref.text) > 6 else '½'
    stdata = _read(s, archive, stname)
    key_in, key_out = 'Studio_Door_%d' % in_h, 'Studio_Door_%d' % (out_h or 0)
    stdata = _add_text(stdata, key_in, 'Press %s to enter %s' % (glyph, display), ref)
    if out_h:
        stdata = _add_text(stdata, key_out, 'Press %s to leave %s' % (glyph, display), ref)

    box_in = in_text if have_in else _add_box(in_text, in_name, enter)
    box_out = None
    if out_h:
        same = out_file.lower() == in_file.lower()
        base = box_in if same else out_text
        box_out = base if have_out else _add_box(base, out_name, leave)
        if same:
            box_in, box_out = box_out, None
        elif have_out:
            box_out = None                                      # nothing new for it
    if have_in and box_in == in_text:
        box_in = None                                           # nothing new for it

    # the door itself: unlocked (Lock -1) and a door (DoorType 1), as in every door that worked in the tests
    fields = {f.path: f for f in L.parse_fields(sub)}
    edits = []
    for key, want in (('lock', -1), ('door_type', 1)):
        path = door.paths.get(key)
        if path in fields and str(v.get(key)) != str(want):
            f = fields[path]
            edits.append((f.start, f.end, L.render(key, want, f.raw)))
    # its reach: the game measures the player's distance to the door IN 3D (0x24A360), and where the ground is lower
    # than the door's position (the Waterfall's way out: 0.3-1.3 m) 1 m missed -- the prompt showed, Square did nothing
    for key in ('enter_dist', 'leave_dist'):
        path = door.paths.get(key)
        cur = v.get(key)
        if path in fields and (cur is None or float(cur) < REACH):
            f = fields[path]
            edits.append((f.start, f.end, L.render(key, float(REACH), f.raw)))
    edits.sort()
    new_sub = None
    if edits:
        from .scene import splice
        new_sub = splice(sub, edits)

    group = s.journal.new_group()
    label = label or '%s: door to %s works in game' % (archive.split('/')[-1], level)
    if new_sub is not None:
        _put(s, archive, subname, new_sub, label, group)
    for mfile, mdata in machines.items():
        _put(s, archive, mfile, mdata, label, group)
    _put(s, archive, stname, stdata, label, group)
    if box_in is not None:
        _put(s, archive, in_file, box_in.encode('latin-1'), label, group)
    if box_out is not None:
        _put(s, archive, out_file, box_out.encode('latin-1'), label, group)
    names = _names(s, archive)
    if ('studio_door_prompt_%d.actb' % in_h) not in names:
        _put(s, archive, 'studio_door_prompt_%d.actb' % in_h, _prompt_actb(in_h, key_in), label, group)
    if out_h and ('studio_door_prompt_%d.actb' % out_h) not in names:
        _put(s, archive, 'studio_door_prompt_%d.actb' % out_h, _prompt_actb(out_h, key_out), label, group)
    if (OPEN_ACTION + '.actb') not in _names(s, archive):
        _put(s, archive, OPEN_ACTION + '.actb', s.disc.archive(OPEN_SRC[0]).read(OPEN_SRC[1]), label, group)
    s.note('%s: door %s -> %s made to work (rooms %s / %s)' % (archive, index, level, in_name, out_name))
    return {'ok': True, 'door': int(index), 'level': level, 'display': display, 'room_enter': in_name,
            'room_exit': out_name, 'player_ai': sorted(machines), 'text': stname, 'boxes': [in_file, out_file],
            'notes': ['Walk up to the door and press Square: "Press %s to enter %s" shows there.' % ('[]', display)]}


# ------------------------------------------------------------------ a level from another archive
PS2_BIG = 2_500_000          # a level bundle this big next to a town hung PCSX2 (Bear Mountain's 3.9 MB in Tomb)


def find_level(s, level, exclude=None):
    """The archive (single player first) that has `level`.lvl, or None: its home on the game as shipped first -- a
    level brought into another archive and built is on the working disc there too, and was taken for its home (a
    removed door's level was never offered for removal, 2026-12-09) -- else any on the working disc but `exclude`."""
    want = level.lower() + '.lvl'
    order = lambda arcs: sorted((a for a in arcs if a.upper().startswith('LVLS_')),
                                key=lambda a: (not a.upper().startswith('LVLS_SNG/'), a))
    try:
        for a in order(s.vanilla.archives()):
            try:
                if any(e.name.lower() == want for e in s.vanilla.archive(a)):
                    return a
            except Exception:                                   # noqa: BLE001
                continue
    except Exception:                                           # noqa: BLE001
        pass
    try:
        arcs = order(s.disc.archives())
    except Exception:                                           # noqa: BLE001
        arcs = []
    for a in arcs:
        if exclude and a.upper() == exclude.upper():
            continue
        if want in _names(s, a):
            return a
    return None


def bring_level(s, archive, level, dry=False):
    """Copy everything `level`'s archive has that `archive` lacks into `archive`'s mod folder, so a door can lead
    there (the game loads a door's level from the archive the door is in). -> {ok, source, files, bytes, warn}"""
    import os
    src = find_level(s, level)
    if src is None:
        raise DoorError('no archive on the disc has %s' % level)
    if src.upper() == archive.upper():
        return {'ok': True, 'source': src, 'files': 0, 'bytes': 0, 'already': True}
    have = _names(s, archive)
    srcnames = _names(s, src)
    todo = [real for low, real in srcnames.items() if low not in have and not low.endswith('.sub')]
    rsc = _read(s, src, level + '.rsc')
    big = rsc is not None and len(rsc) > PS2_BIG
    warn = ('%s is a big level (%.1f MB of models): next to %s it may not fit the PS2 memory (the load screen '
            'never ends). The Xbox has room for it.' % (level, len(rsc) / 1e6, archive.split('/')[-1])) if big else ''
    if dry:
        return {'ok': True, 'source': src, 'files': len(todo), 'warn': warn}
    d = _mods_dir(s, archive)
    if not d:
        raise DoorError('the Data Editor folder is not set up, so there is nowhere to put the level')
    os.makedirs(d, exist_ok=True)
    total = 0
    for real in todo:
        data = _read(s, src, real)
        if data is None:
            continue
        with open(os.path.join(d, real.lower()), 'wb') as fh:
            fh.write(data)
        total += len(data)
    try:
        s._drop_level(archive)
        s._side_cache_clear()
    except Exception:                                           # noqa: BLE001
        pass
    s.note('%s: brought %s from %s (%d files, %d bytes) for a door' % (archive, level, src, len(todo), total))
    return {'ok': True, 'source': src, 'files': len(todo), 'bytes': total, 'warn': warn}


# ------------------------------------------------------------------ a door moved: its rooms go with it
def _move_box(text, pos_from, pos_to):
    """Move the pool room box nearest pos_from (within 1.5 m on the ground) to pos_to. -> (text, moved?)"""
    best = None
    # the matrix's fourth row is the position
    pat = (r'Box box_AISUBROOM_(\S+?)_01 \{[^}]*?matrix\s*\{\s*'
           r'\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+(\S+)\s+(\S+)\s+(\S+)')
    for m in re.finditer(pat, text, re.S):
        if not any(m.group(1) == nm for nm, _h in POOL):
            continue
        x, y, z = (float(m.group(i)) for i in (2, 3, 4))
        dd = (x - pos_from[0]) ** 2 + (z - pos_from[2]) ** 2
        if dd < 1.5 ** 2 and (best is None or dd < best[0]):
            best = (dd, m, y - pos_from[1])
    if best is None:
        return text, False
    _dd, m, dy = best
    new = '%f\t%f\t%f' % (pos_to[0], pos_to[1] + dy, pos_to[2])
    return text[:m.start(2)] + new + text[m.end(4):], True


def _room_at(text, pos):
    """(name, hash) of the pool room "Make it work in game" put at pos (within 1.5 m on the ground), or None."""
    if not text or not pos:
        return None
    pat = (r'Box box_AISUBROOM_(\S+?)_01 \{[^}]*?matrix\s*\{\s*'
           r'\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+(\S+)\s+(\S+)\s+(\S+)')
    by = dict(POOL)
    best = None
    for m in re.finditer(pat, text, re.S):
        if m.group(1) not in by:
            continue
        x, z = float(m.group(2)), float(m.group(4))
        dd = (x - pos[0]) ** 2 + (z - pos[2]) ** 2
        if dd < 1.5 ** 2 and (best is None or dd < best[0]):
            best = (dd, m.group(1))
    return (best[1], by[best[1]]) if best else None


def follow_move(s, archive, door_before, door_after, label, group):
    """After a door's Enter / Leave position changed: move the rooms "Make it work in game" put there."""
    out = []
    try:
        subname = sub_file(s, archive)
        master = subname.rsplit('.', 1)[0]
    except DoorError:
        return out
    level = (door_after.get('level') or door_before.get('level') or '').strip()
    for key, lvl in (('enter_pos', master), ('leave_pos', level)):
        a, b = door_before.get(key), door_after.get(key)
        if not a or not b or [round(x, 4) for x in a] == [round(x, 4) for x in b]:
            continue
        try:
            fname = _lvl_boxes_file(s, archive, lvl)
        except DoorError:
            continue
        text = (_read(s, archive, fname) or b'').decode('latin-1')
        new, moved = _move_box(text, a, b)
        if moved:
            _put(s, archive, fname, new.encode('latin-1'), label, group)
            out.append(fname)
    return out


# ------------------------------------------------------------------ a level exit (Square ends the level)
# Found 2026-12-10 (PS2, PCSX2, the user pressed it): an action running op1432(), op1428(), op1205(), op1388() -- the
# commands of Bear Mountain's own woods_showmethemoney.actb -- ends the level: the level's stats screen, then the next
# chapter in the story order, as finishing it does. op1388() alone did nothing.
EXIT_ACTION = 'studio_level_exit'
EXIT_OPS = (1432, 1428, 1205, 1388)


def _exit_actb(reset=None):
    cmds = [{'op': o, 'args': []} for o in EXIT_OPS]
    if reset is not None:
        cmds.insert(0, _flag_cmd(reset, 0))     # the level's "own end gone by" flag back to 0 (game-wide: it'd stay)
    ed = {'actions': [{'name': None, 'head': [], 'kind': 'cmds', 'when': '1 != 0', 'cmds': cmds},
                      {'name': None, 'head': [], 'kind': 'one', 'one': 7}]}
    r = AF.from_edit(ed)
    doc = r[0] if isinstance(r, tuple) else r
    return AF.write(doc)


def master_of(s, archive, lvl=None):
    """The main level's name of an archive: its .sub's, else the level the editor loads, else lvl_<archive>."""
    try:
        return sub_file(s, archive).rsplit('.', 1)[0]
    except DoorError:
        pass
    if lvl is not None and getattr(lvl, 'lvl_file', None):
        return lvl.lvl_file.rsplit('.', 1)[0]
    return 'lvl_' + archive.split('/')[-1].split('.')[0].lower()


def _exit_rules(h, lock_master=None):
    """The player AI rules of the level exit in room h: Square ends the level, the prompt shows. lock_master: only
    once the level's own end has gone by and the player is back in that main level."""
    f = _ftext(h)
    room = '(who8(1,%d).exists != 0) and ((who1(0).subroomname == %s)' % (h, f)
    press = '(who12(7).pressed != 0) and (%s and (time > 2)))' % room
    show = '%s and (time > 2))' % room
    if lock_master:
        press = _after_end(lock_master, press)
        show = _after_end(lock_master, show)
    return [{'kind': 'do', 'action': '"%s"' % EXIT_ACTION, 'when': press, 'value': 1},
            {'kind': 'do', 'action': '"studio_door_prompt_%d"' % h, 'when': show, 'value': 2}]


def _exit_rooms(items):
    """The room hashes of the level exits among a state's items."""
    out = []
    for it in items:
        if it.get('kind') == 'do' and str(it.get('action', '')).strip('"').lower() == EXIT_ACTION:
            m = re.search(r'who8\(1,(\d+)\)', str(it.get('when', '')))
            if m and int(m.group(1)) not in out:
                out.append(int(m.group(1)))
    return out


def exits_locked(s, archive, master):
    """Are this level's exits shut until its own end has gone by?"""
    key = 'who0(26,%d)' % name_hash(hint_flag(master))
    for mfile in player_ais(s, archive, master):
        mdata = _read(s, archive, mfile)
        if not mdata:
            continue
        for it in SB.to_edit(SB.parse(mdata))['states'][0]['items']:
            if (it.get('kind') == 'do' and str(it.get('action', '')).strip('"').lower() == EXIT_ACTION
                    and key in str(it.get('when', ''))):
                return True
    return False


def lock_exits(s, archive, master, lock, label, group, changed):
    """Every level exit's rules again, shut until the level's own end has gone by (lock) or open."""
    for mfile in player_ais(s, archive, master):
        mdata = _read(s, archive, mfile)
        if not mdata:
            continue
        ed = SB.to_edit(SB.parse(mdata))
        items = ed['states'][0]['items']
        rooms = _exit_rooms(items)
        if not rooms:
            continue
        names = {EXIT_ACTION} | {'studio_door_prompt_%d' % h for h in rooms}
        at = None
        keep = []
        for it in items:
            if it.get('kind') == 'do' and str(it.get('action', '')).strip('"').lower() in names:
                at = len(keep) if at is None else at
                continue
            keep.append(it)
        new = []
        for h in rooms:
            new += _exit_rules(h, master if lock else None)
        keep[at:at] = new
        ed['states'][0]['items'] = keep
        doc, probs = SB.from_edit(ed)
        if probs:
            raise DoorError('%s could not take the exit rules: %s' % (mfile, probs[0]))
        out = SB.write(doc)
        if out != mdata:
            _put(s, archive, mfile, out, label, group)
            changed.append(mfile)


def make_exit(s, archive, pos, text=None, lvl=None, label=None):
    """A level exit at pos: "Press [] to <text>" there, Square ends the level. -> {ok, room, text}"""
    master = master_of(s, archive, lvl)
    bfile = _lvl_boxes_file(s, archive, master)
    btext = (_read(s, archive, bfile) or b'').decode('latin-1')
    # A room already there (the player is only ever in one room: an old one on the spot hid a new exit at Tombstone's
    # station, 2026-12-09): reused when no script uses it, else refused
    here = _room_at(btext, pos)
    reuse = False
    if here is not None:
        packed = struct.pack('<I', here[1] & 0xffffffff)
        users = [real for low, real in _names(s, archive).items() if low.endswith(('.stateb', '.actb'))
                 and packed in (_read(s, archive, real) or b'')]
        if users:
            raise DoorError('a door or exit room (%s) is already within 1.5 m of this spot -- pick another spot or '
                            'move that one' % here[0])
        name, h = here
        reuse = True
    else:
        used = _used_hashes(s, archive)
        free = [p for p in POOL if p[1] not in used]
        if not free:
            raise DoorError('no free rooms left in %s for an exit' % archive)
        name, h = free[0]
    rules = _exit_rules(h, master if exits_locked(s, archive, master) else None)
    machines = {}
    for mfile in player_ais(s, archive, master):
        mdata = _read(s, archive, mfile)
        if mdata is None:
            raise DoorError("%s (the player AI's always-on state machine) was not found" % mfile)
        ed = SB.to_edit(SB.parse(mdata))
        items = ed['states'][0]['items']
        at = 1 if items and items[0].get('kind') == 'event' else 0     # the event line stays first (else: a hang)
        for r in reversed(rules):
            items.insert(at, r)
        doc, probs = SB.from_edit(ed)
        if probs:
            raise DoorError('%s could not take the rules: %s' % (mfile, probs[0]))
        machines[mfile] = SB.write(doc)
    stname = _strtbl_name(s, archive, master)
    if not stname:
        raise DoorError('%s has no text table (.strtbl) for the prompt' % archive)
    sw = ST.parse(s.disc.archive('SWAT.DAT').read('swat.strtbl'))
    _i, ref = sw.find(GLYPH_SRC)
    glyph = ref.text[6] if ref is not None and len(ref.text) > 6 else '½'
    words = (text or 'leave').strip()
    key = 'Studio_Door_%d' % h
    stdata = _add_text(_read(s, archive, stname), key, 'Press %s to %s' % (glyph, words), ref)

    group = s.journal.new_group()
    label = label or '%s: a level exit' % archive.split('/')[-1]
    for mfile, mdata in machines.items():
        _put(s, archive, mfile, mdata, label, group)
    _put(s, archive, stname, stdata, label, group)
    if reuse:
        _put(s, archive, bfile, _move_box(btext, pos, pos)[0].encode('latin-1'), label, group)
    else:
        _put(s, archive, bfile, _add_box(btext, name, pos).encode('latin-1'), label, group)
    names = _names(s, archive)
    if ('studio_door_prompt_%d.actb' % h) not in names:
        _put(s, archive, 'studio_door_prompt_%d.actb' % h, _prompt_actb(h, key), label, group)
    if (EXIT_ACTION + '.actb') not in names:
        _put(s, archive, EXIT_ACTION + '.actb', _exit_actb(
            reset=name_hash(hint_flag(master)) if hint_flag(master).encode() in (_read(s, archive, 'swat.flags') or b'')
            else None), label, group)
    s.note('%s: level exit at %s (room %s)' % (archive, [round(x, 2) for x in pos], name))
    return {'ok': True, 'room': name, 'text': 'Press [] to %s' % words, 'player_ai': sorted(machines)}


# ------------------------------------------------------------------ a level's own end, on or off
# Found 2026-12-10 (PS2, PCSX2, the user pressed it): op1428() ends the level by itself -- the level exit with only
# op1428() brought up the stats screen and the next chapter. The game's own ends run it: the money / reward actions
# (woods_showmethemoney, brim_showmethemoney), the Waterfall's ending, Ranch's boss death camera, the chapter cutscenes
# (brim_kng_pupshow_*). Off: op1428 taken out of every action file of the level's archive except the level exits', so the
# level only ends at an exit.
END_OP = 1428
BLACKOUT_OP = 1205      # beside op1428 in every chapter end (and in the death cameras): the cut to black
CAMERA_BACK = (         # the game camera on the player again: the sheriff's dialog's "Emergency_Cam" (talking to him
    # brought the picture back after Tombstone's sheriff cutscene with the level end off)
    {'op': 1311, 'args': [{'k': 'int', 'v': '5'}, {'k': 'SUBJECT', 'v': 'who1(11)'}]},
    {'op': 1315, 'args': [{'k': 'int', 'v': '0'}]},
    {'op': 1339, 'args': [{'k': 'int', 'v': '0'}]},
)
CINE_OP, CINE_ON, CINE_OFF = 1061, -166898972, -1853445500   # op1061(x, hash): cinematic on / off
FADE_OUT_OP, FADE_BACK_OP = 1432, 1433                        # the screen to black / back
HINT_KEY = 'Studio_Level_Hint'  # the level's text table entry: the hint once the level's own end has gone by
HINT_ACTION = 'studio_level_hint'
HINT_SECONDS = 5           # on screen, as Tombstone's own tooltips (Brim1_ToolTip_1: 5 s)
HINT_EVERY = 120           # and again every 2 minutes (their shared timer: > 1.2e+02)


def name_hash(name):
    """The game's hash of a name (flags, level names, ...): found 2026-12-09 at 0x182570 in the PS2 executable (the
    .flags loader 0x43b3c8 hashes each flag name with it). Jenkins one-at-a-time on the lower-cased name (a leading
    quote skipped, stops at the next), arithmetic right shifts, then nudged off float NaN/Inf/denormal patterns.
    Checked: Ending_Shown -> 881641957, lvl_tomb -> -5.5419297e+31 as a float (Tombstone's tooltips' levelname),
    every who0(26, ...) and op1386 flag in Tombstone is a swat.flags name."""
    def s32(x):
        x &= 0xffffffff
        return x - 0x100000000 if x & 0x80000000 else x
    b = name.encode('latin-1')
    if b[:1] == b'"':
        b = b[1:]
    h = 0
    for c in b:
        if c == 0x22:
            break
        if c >= 0x80:
            c -= 256
        if 0 <= c - 0x41 < 26:
            c += 0x20
        h = s32(h + c)
        h = s32(h + (h << 10))
        h = s32(h ^ (h >> 6))
    h = s32(h + (h << 3))
    h = s32(h ^ (h >> 11))
    h = s32(h + (h << 15))
    u = h & 0xffffffff
    if (u & 0x7f800000) == 0x7f800000:
        u &= 0xf7ffffff
    elif u and not (u & 0x7f800000):
        u |= 0x08000000
    if u == 0xbadf00:
        u = 0xbadeff
    return u


def _s32(u):
    return u - 0x100000000 if u & 0x80000000 else u


def _text_cmd(show, key):
    return {'op': 1555, 'args': [{'k': 'int', 'v': '1' if show else '0'}, {'k': 'str', 'v': '"%s"' % key}]}


def _flag_cmd(h, v):
    """op1386(flag, v): set a game-wide flag (swat.flags; who0(26, flag) reads it). Not a level flag (op1387 /
    who0(25)): each sub area has its own, so the sheriff's office's never reached Brimstone (2026-12-09, PCSX2: the
    station said "flag NO, level YES" after the cutscene). The game's own Tomb_EndTheLevel_* are game-wide for that.
    Declared in SWAT.DAT's swat.flags AND the level archive's own copy (the level's copy is the one read)."""
    return {'op': 1386, 'args': [{'k': 'int', 'v': str(_s32(h))}, {'k': 'OPERAND', 'v': str(v)}]}


def _timer_cmd(h, v):
    """op1508(timer, v): a timer set to v; it counts up from there (who0(36, timer) reads it, 0 = never set).
    Made on first use: Tombstone's tooltip timers are in no file."""
    return {'op': 1508, 'args': [{'k': 'int', 'v': str(_s32(h))}, {'k': 'float', 'v': str(v)}]}


def hint_flag(master):
    return 'Studio_Hint_%s' % master


def hint_timer(master):
    return 'Studio_Hint_Timer_%s' % master


def _after_end(master, rest):
    """rest, and "the level's own end has gone by and the player is back in the main level" (nested in twos, as the
    game's own conditions are)."""
    return '(who0(26,%d).value == 1) and ((levelname == %s) and (%s))' % (
        name_hash(hint_flag(master)), _ftext(name_hash(master)), rest)


def _without_end(data, flag=None):
    """An .actb with its op1428 commands taken out -> (new bytes, how many), or (data, 0). flag: a swat.flags hash
    set to 1 where the level would have ended (the hint shows once the player is back in the main level)."""
    try:
        ed = AF.to_edit(AF.parse(data))
    except Exception:                                           # noqa: BLE001
        return data, 0
    acts = ed.get('actions') or []
    cine = [c for a in acts for c in (a.get('cmds') or [])
            if int(c.get('op', -1)) == CINE_OP and len(c.get('args') or []) == 2
            and str(c['args'][1].get('v')) == str(CINE_ON)]
    n = 0
    for a in acts:
        cmds = a.get('cmds')
        if not cmds or not any(int(c.get('op', -1)) == END_OP for c in cmds):
            continue
        # The end's op1205 goes with it, and what the level end would have undone is undone here. The chapter
        # cutscenes go cinematic with op1061(x, -166898972) and only the level end took that away: the screen stayed
        # black after Tombstone's sheriff cutscene until the sheriff was talked to (2026-12-09). brim_kng_pupshow_04,
        # the one that doesn't end the level, ends with op1061(x, -1853445500), so that goes in.
        keep = [c for c in cmds if int(c.get('op', -1)) not in (END_OP, BLACKOUT_OP)]
        n += sum(1 for c in cmds if int(c.get('op', -1)) == END_OP)
        back = [{'op': FADE_BACK_OP, 'args': []}] + [dict(c) for c in CAMERA_BACK]
        if cine:
            back.insert(0, {'op': CINE_OP, 'args': [dict(cine[0]['args'][0]), {'k': 'int', 'v': str(CINE_OFF)}]})
        if flag is not None:
            back.append(_flag_cmd(flag, 1))
        keep[:0] = back
        a['cmds'] = keep
    if n:
        # The screen's fade to black before the end (op1432; brim_showmethemoney runs it for 1.5 s, then op1428) becomes
        # its fade back in (op1433, br_playerai_screenfadein's). The player AI keeps running that action in its
        # "itsover" state, so with only op1428 gone the screen stayed black (Tombstone, 2026-12-09).
        for a in acts:
            for c in a.get('cmds') or []:
                if int(c.get('op', -1)) == FADE_OUT_OP:
                    c['op'] = FADE_BACK_OP
    if not n:
        return data, 0
    r = AF.from_edit(ed)
    doc = r[0] if isinstance(r, tuple) else r
    return AF.write(doc), n


def _stock(s, archive, name):
    try:
        return s.vanilla.archive(archive).read(name)
    except Exception:                                           # noqa: BLE001
        return None


def _hint_actb(key, timer):
    """The hint up for HINT_SECONDS, then down and its timer started over (Tombstone's Brim1_FirstMessage +
    HideHudTextBox): the player AI rule brings it back when the timer passes HINT_EVERY."""
    # put up again every half second: the text box is shared, and a door's prompt takes it down as the player walks
    # off the door (the hint went the moment the player left the sheriff's office door, 2026-12-09)
    ed = {'actions': [
        {'name': None, 'head': [], 'kind': 'cmds', 'when': 'acttime < 0.5', 'cmds': [_text_cmd(True, key)]}
        for _ in range(int(HINT_SECONDS * 2))] + [
        {'name': None, 'head': [], 'kind': 'cmds', 'when': 'acttime < 0.001',
         'cmds': [_timer_cmd(timer, 0.1), _text_cmd(False, key)]},
        {'name': None, 'head': [], 'kind': 'one', 'one': 7}]}
    r = AF.from_edit(ed)
    doc = r[0] if isinstance(r, tuple) else r
    return AF.write(doc)


def _with_flag_line(data, name):
    """A .flags file with `name 0` added (the game sizes its flag table by the lines, so a new one just goes on)."""
    text = (data or b'').decode('latin-1')
    if any(ln.split()[:1] == [name] for ln in text.splitlines()):
        return data
    nl = '\r\n' if '\r\n' in text else '\n'
    if text and not text.endswith(('\n', '\r')):
        text += nl
    return (text + '%s\t\t\t\t0%s' % (name, nl)).encode('latin-1')


def _add_level_flag(s, archive, master, fname, label, group, changed):
    """The game-wide flag declared: SWAT.DAT's swat.flags and the level archive's own copy, if it has one."""
    places = [('SWAT.DAT', 'swat.flags')]
    if 'swat.flags' in _names(s, archive):
        places.append((archive, _names(s, archive)['swat.flags']))
    for arc, f in places:
        data = (s.game.archive(arc).read(f) if arc == 'SWAT.DAT' else _read(s, arc, f)) or b''
        new = _with_flag_line(data, fname)
        if new != data:
            _put(s, arc, f, new, label, group)
            changed.append('%s/%s' % (arc.split('/')[-1], f))


def _set_hint_rule(s, archive, master, flag, on, label, group, changed):
    """The player AI rule: after the level's end, in the main level, every HINT_EVERY s: the hint (or take it out)."""
    tm = name_hash(hint_timer(master))
    cond = ('((who0(36,%d).value == 0) or (who0(36,%d).value > %d)) and (%s)'
            % (tm, tm, HINT_EVERY, _after_end(master, 'time > 5')))
    for mfile in player_ais(s, archive, master):
        mdata = _read(s, archive, mfile)
        if mdata is None:
            continue
        ed = SB.to_edit(SB.parse(mdata))
        items = ed['states'][0]['items']
        mine = [i for i, it in enumerate(items) if it.get('kind') == 'do'
                and str(it.get('action', '')).strip('"').lower() == HINT_ACTION]
        if not on and not mine:
            continue
        rule = {'kind': 'do', 'action': '"%s"' % HINT_ACTION, 'when': cond, 'value': 5}
        at = mine[0] if mine else (1 if items and items[0].get('kind') == 'event' else 0)
        for i in reversed(mine):
            del items[i]
        if on:
            items.insert(at, rule)
        doc, probs = SB.from_edit(ed)
        if probs:
            raise DoorError('%s could not take the hint rule: %s' % (mfile, probs[0]))
        out = SB.write(doc)
        if out != mdata:
            _put(s, archive, mfile, out, label, group)
            changed.append(mfile)


def _hint_text(s, archive):
    """The level's hint text (HINT_KEY in its text table) or ''."""
    try:
        stname = _strtbl_name(s, archive, master_of(s, archive))
        _i, rec = ST.parse(_read(s, archive, stname)).find(HINT_KEY) if stname else (None, None)
        return rec.text if rec is not None else ''
    except Exception:                                           # noqa: BLE001
        return ''


def auto_end(s, archive):
    """-> {on, files: [action files that end the level], off_files: [the ones switched off], hint}"""
    on_files, off_files = [], []
    hinted = False
    for low, real in sorted(_names(s, archive).items()):
        if not low.endswith('.actb') or low == EXIT_ACTION + '.actb':
            continue
        data = _read(s, archive, real) or b''
        _new, n = _without_end(data)
        if n:
            on_files.append(real)
            continue
        st = _stock(s, archive, real)
        if st is not None and _without_end(st)[1]:
            off_files.append(real)                              # the game's has an end, this copy has none
    if off_files:
        try:
            hinted = any(HINT_ACTION.encode() in (_read(s, archive, m) or b'').lower()
                         for m in player_ais(s, archive, master_of(s, archive)))
        except DoorError:
            hinted = False
    try:
        locked = bool(off_files) and exits_locked(s, archive, master_of(s, archive))
    except DoorError:
        locked = False
    return {'on': not off_files or bool(on_files), 'files': on_files, 'off_files': off_files,
            'hint': _hint_text(s, archive) if hinted else '', 'exits_locked': locked}


def set_auto_end(s, archive, on, label=None, hint=None, lock=None):
    """The level's own end on (the game's) or off (only its level exits end it). hint (off only): text shown where
    the level would have ended ("When you're ready to leave town, head to the Station"). -> {ok, changed: [files]}"""
    group = s.journal.new_group()
    label = label or '%s: the level %s by itself' % (archive.split('/')[-1], 'ends' if on else 'no longer ends')
    changed = []
    hint = (hint or '').strip()
    master = master_of(s, archive)
    fname = hint_flag(master)
    if lock is None:
        lock = exits_locked(s, archive, master)
    lock = bool(lock) and not on
    flag = name_hash(fname) if not on else None              # the end marks itself (for the hint and the lock)
    if flag is not None:
        _add_level_flag(s, archive, master, fname, label, group, changed)
    if flag is not None and hint:
        # the hint: its text, its game-wide flag (swat.flags), its action, the player AI rule, the exit's reset
        stname = _strtbl_name(s, archive, master)
        if not stname:
            raise DoorError('%s has no text table (.strtbl) for the hint' % archive)
        _i, ref = ST.parse(s.disc.archive('SWAT.DAT').read('swat.strtbl')).find(GLYPH_SRC)
        stdata = _read(s, archive, stname)
        new_st = _add_text(stdata, HINT_KEY, hint, ref)
        if new_st != stdata:
            _put(s, archive, stname, new_st, label, group)
            changed.append(stname)
        ha = _hint_actb(HINT_KEY, name_hash(hint_timer(master)))
        if _read(s, archive, HINT_ACTION + '.actb') != ha:
            _put(s, archive, HINT_ACTION + '.actb', ha, label, group)
            changed.append(HINT_ACTION + '.actb')
    _set_hint_rule(s, archive, master, name_hash(fname), bool(flag is not None and hint), label, group, changed)
    lock_exits(s, archive, master, lock, label, group, changed)
    ex = _exit_actb(reset=flag)
    if (EXIT_ACTION + '.actb') in _names(s, archive) and _read(s, archive, EXIT_ACTION + '.actb') != ex:
        _put(s, archive, EXIT_ACTION + '.actb', ex, label, group)
        changed.append(EXIT_ACTION + '.actb')
    for low, real in sorted(_names(s, archive).items()):
        if not low.endswith('.actb') or low == EXIT_ACTION + '.actb':
            continue
        data = _read(s, archive, real) or b''
        st = _stock(s, archive, real)
        st_off, st_n = _without_end(st, flag) if st is not None else (None, 0)
        new, n = _without_end(data, flag)
        if on:
            if st_n and not n and data != st:
                _put(s, archive, real, st, label, group)        # the game's own back
                changed.append(real)
        elif n:
            _put(s, archive, real, new, label, group)
            changed.append(real)
        elif st_n and data != st_off:
            # switched off by an older Studio (op1428 out but its blackout left in): redo it from the game's own
            _put(s, archive, real, st_off, label, group)
            changed.append(real)
    s.note('%s: automatic level end %s (%d files)' % (archive, 'on' if on else 'off', len(changed)))
    return {'ok': True, 'on': bool(on), 'changed': changed}


# ------------------------------------------------------------------ the chain exit: one click (2026-12-09)
# Level > 3D editor > Add > Chain exit: the level's own end triggers off, a level exit at the spot, no stats screen
# (levelflow.csv "Show Reward" 0 for the level's chapters: Tombstone's own rows have 0 and its end shows none), and the
# next chapter's load show black (loadhold.set_blank). What is left between the levels: the game's save screen (the
# logo with the spinning cylinder) and a black screen while the next level loads -- tested in PCSX2, Tombstone.
REWARD_COL = 'Show Reward'


def _flow(s):
    """levelflow.csv -> (text, header cells, rows as cell lists, newline)."""
    data = _read(s, 'SWAT.DAT', 'levelflow.csv')
    if data is None:
        raise DoorError('levelflow.csv was not found')
    text = data.decode('latin-1')
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = text.split(nl)
    return text, lines, nl


def _arc_key(archive):
    return archive.replace('\\', '/').split('/')[-1].split('.')[0].lower()


def chain_plan(s, archive):
    """The levelflow rows of this level (by the game's archive rule) and the next chapter's archive of each."""
    from .modes import mission_archive_key
    from . import loadhold as LH
    arcs = {_arc_key(a): a for a in LH.archives(s)}
    _text, lines, _nl = _flow(s)
    head = lines[0].split(',')
    rows = []
    for i, ln in enumerate(lines[1:], 1):
        c = ln.split(',')
        if len(c) < 2 or not c[0].strip():
            continue
        rows.append((i, c, mission_archive_key(c[0], c[1], set(arcs))))
    me = _arc_key(archive)
    mine, nexts = [], []
    for k, (i, c, key) in enumerate(rows):
        if key != me:
            continue
        mine.append(i)
        if k + 1 < len(rows) and rows[k + 1][2]:
            nxt = arcs[rows[k + 1][2]]
            if nxt not in nexts:
                nexts.append(nxt)
    return {'rows': mine, 'next': nexts, 'head': head}


def make_chain_exit(s, archive, pos, text=None, lvl=None):
    """Everything for going on to the next chapter at one spot. -> {ok, exit, ends_off, rewards_off, black, notes}"""
    from . import loadhold as LH
    notes = []
    plan = chain_plan(s, archive)
    ex = make_exit(s, archive, pos, text, lvl=lvl, label='%s: chain exit' % archive.split('/')[-1])
    ae = set_auto_end(s, archive, False, label='%s: chain exit (its own end off)' % archive.split('/')[-1],
                      hint=_hint_text(s, archive) or None)
    group = s.journal.new_group()
    rewards = 0
    if plan['rows']:
        if REWARD_COL not in plan['head']:
            notes.append('levelflow.csv has no "%s" column: the stats screen stays' % REWARD_COL)
        else:
            col = plan['head'].index(REWARD_COL)
            text0, lines, nl = _flow(s)
            for i in plan['rows']:
                c = lines[i].split(',')
                if len(c) > col and c[col].strip() != '0':
                    c[col] = '0'
                    lines[i] = ','.join(c)
                    rewards += 1
            if rewards:
                _put(s, 'SWAT.DAT', 'levelflow.csv', nl.join(lines).encode('latin-1'),
                     '%s: no stats screen' % archive.split('/')[-1], group)
    else:
        notes.append('this level is not in the story order (levelflow.csv): its exit goes where the game sends it')
    black = []
    for nxt in plan['next']:
        try:
            if LH.set_blank(s, nxt, True, 'Black load screen: %s (chain exit of %s)' % (nxt, archive), group):
                black.append(nxt)
            else:
                black.append(nxt)                               # already black
        except ValueError as ex2:
            notes.append(str(ex2))
    s.note('%s: chain exit (%d own ends off, %d stats screens off, black load screen: %s)'
           % (archive, len(ae.get('changed') or []), rewards, ', '.join(black) or 'none'))
    return {'ok': True, 'exit': ex, 'ends_off': ae.get('changed') or [], 'rewards_off': rewards,
            'black': black, 'notes': notes}


# ------------------------------------------------------------------ a door taken out (2026-12-09, asked)
def _drop_box(text, name):
    """The box file without box_AISUBROOM_<name>_01 (NumBoxes one less). -> (text, dropped?)"""
    m = re.search(r'(\r?\n)?Box box_AISUBROOM_%s_01 \{.*?\r?\n\}[ \t]*(\r?\n)?' % re.escape(name), text, re.S)
    if not m:
        return text, False
    out = text[:m.start()] + (m.group(1) or '') + text[m.end():]
    n = re.search(r'NumBoxes\s+(\d+)', out)
    if n:
        out = out[:n.start(1)] + str(max(0, int(n.group(1)) - 1)) + out[n.end(1):]
    return out, True


def _drop_rules(data, hashes):
    """A player AI with the door rules of these rooms taken out (studio_door_open / its prompt). -> bytes or None"""
    ed = SB.to_edit(SB.parse(data))
    hit = False
    for st in ed['states']:
        keep = []
        for it in st['items']:
            act = str(it.get('action', '')).strip('"').lower()
            m = re.search(r'who8\(1,(\d+)\)', str(it.get('when', '')))
            if (it.get('kind') == 'do' and m and int(m.group(1)) in hashes
                    and (act == OPEN_ACTION or act.startswith('studio_door_prompt_'))):
                hit = True
                continue
            keep.append(it)
        st['items'] = keep
    if not hit:
        return None
    doc, probs = SB.from_edit(ed)
    if probs:
        raise DoorError('a player AI could not lose the door rules: %s' % probs[0])
    return SB.write(doc)


def brought_files(s, archive, level, keep_levels=()):
    """The files `bring_level` copied into the archive's mod folder for `level`: in the folder, in the level's own
    archive, not in this archive as the game ships it -- less any another linked level (keep_levels) needs."""
    import os
    d = _mods_dir(s, archive)
    src = find_level(s, level, exclude=archive)
    if not d or not os.path.isdir(d) or src is None or src.upper() == archive.upper():
        return []
    try:
        stock = {e.name.lower() for e in s.vanilla.archive(archive)}
    except Exception:                                           # noqa: BLE001
        stock = set()
    srcnames = set(_names(s, src))
    keep = set()
    for other in keep_levels:
        osrc = find_level(s, other, exclude=archive)
        if osrc and osrc.upper() != archive.upper():
            keep |= set(_names(s, osrc))
    out = []
    for f in os.listdir(d):
        low = f.lower()
        if low in stock or low not in srcnames or low in keep or low.startswith('studio_') or low.endswith('.sub'):
            continue
        out.append(f)
    return sorted(out)


def remove_door(s, archive, index, drop_level=False, dry=False, label=None):
    """Take door `index` out of the archive's .sub, with its rooms and player AI rules. drop_level: also delete the
    files brought in for its level when no other door goes there (not undoable: they leave the mod folder).
    -> {ok, level, display, level_still_used, level_files, removed_files}"""
    import os
    subname = sub_file(s, archive)
    master = subname.rsplit('.', 1)[0]
    sub = _read(s, archive, subname)
    doors = L.parse(sub)
    try:
        door = doors[int(index)]
    except (IndexError, ValueError, TypeError):
        raise DoorError('no door %s in %s' % (index, subname))
    v = door.values
    level = (v.get('level') or '').strip()
    display = (v.get('display') or '').replace('_', ' ').strip() or level
    others = [(d.values.get('level') or '').strip() for i, d in enumerate(doors) if i != int(index)]
    still = any(o.lower() == level.lower() for o in others)
    files = [] if still or not level else brought_files(s, archive, level, keep_levels=others)
    if dry:
        return {'ok': True, 'level': level, 'display': display, 'level_still_used': still,
                'level_files': len(files)}

    group = s.journal.new_group()
    label = label or '%s: door to %s removed' % (archive.split('/')[-1], display)
    hashes = set()
    machines = list(dict.fromkeys(player_ais(s, archive, master) + (player_ais(s, archive, level) if level else [])))

    def _other_use(h):
        """A rule other than a door's uses room h (a level exit on the same spot, say: a test door on Tombstone's
        station took the exit's room with it, 2026-12-09)."""
        for mfile in machines:
            mdata = _read(s, archive, mfile)
            if not mdata or struct.pack('<I', h) not in mdata:
                continue
            for st in SB.to_edit(SB.parse(mdata))['states']:
                for it in st['items']:
                    act = str(it.get('action', '')).strip('"').lower()
                    if ('who8(1,%d)' % h) in str(it.get('when', '')) and not (
                            act == OPEN_ACTION or act.startswith('studio_door_prompt_')):
                        return True
        return False
    # its rooms (only when no other door stands on the same spot and nothing else uses them)
    for key, lvl in (('enter_pos', master), ('leave_pos', level)):
        pos = v.get(key)
        if not pos or not lvl:
            continue
        shared = any(_near(d.values.get(key), pos) for i, d in enumerate(doors) if i != int(index))
        bfile = _lvl_boxes_file(s, archive, lvl)
        btext = (_read(s, archive, bfile) or b'').decode('latin-1')
        room = _room_at(btext, pos)
        if room is None or shared or _other_use(room[1]):
            continue
        hashes.add(room[1])
        new, dropped = _drop_box(btext, room[0])
        if dropped:
            _put(s, archive, bfile, new.encode('latin-1'), label, group)
    if hashes:
        for mfile in machines:
            mdata = _read(s, archive, mfile)
            if not mdata:
                continue
            new = _drop_rules(mdata, hashes)
            if new is not None:
                _put(s, archive, mfile, new, label, group)
    from . import eventedit as EE
    text = sub.decode('latin-1')
    _put(s, archive, subname, EE.door_remove(text, int(index)).encode('latin-1'), label, group)

    removed = _drop_files(s, archive, files) if (drop_level and files) else []
    s.note('%s: door %s (to %s) removed%s' % (archive, index, level,
                                              ', %d of its level files taken out' % len(removed) if removed else ''))
    return {'ok': True, 'level': level, 'display': display, 'level_still_used': still,
            'level_files': len(files), 'removed_files': len(removed)}


def _near(a, b, r=1.5):
    if not a or not b:
        return False
    return (a[0] - b[0]) ** 2 + (a[2] - b[2]) ** 2 < r * r


def _drop_files(s, archive, files):
    """Files out of the archive's mod folder (and the Xbox layer). -> [removed]"""
    import os
    d = _mods_dir(s, archive)
    try:
        lay = s._xbox_layer()
    except Exception:                                           # noqa: BLE001
        lay = None
    removed = []
    for f in files:
        try:
            os.remove(os.path.join(d, f))
            removed.append(f)
        except OSError:
            pass
        if lay is not None:
            try:
                lay.drop(archive, f)
            except Exception:                                   # noqa: BLE001
                pass
    try:
        s._drop_level(archive)
        s._side_cache_clear()
    except Exception:                                           # noqa: BLE001
        pass
    return removed


def added_levels(s, archive):
    """The sub area levels brought into this archive (their .lvl in its mod folder, not in the archive as the game
    ships it): [{level, home, files, doors}]."""
    import os
    d = _mods_dir(s, archive)
    if not d or not os.path.isdir(d):
        return []
    try:
        stock = {e.name.lower() for e in s.vanilla.archive(archive)}
    except Exception:                                           # noqa: BLE001
        stock = set()
    try:
        doors = [(x.values.get('level') or '').strip().lower() for x in L.parse(_read(s, archive, sub_file(s, archive)))]
    except DoorError:
        doors = []
    levels = sorted(f[:-4] for f in os.listdir(d) if f.lower().endswith('.lvl') and f.lower() not in stock)
    out = []
    for lv in levels:
        others = [x for x in levels if x != lv]
        out.append({'level': lv, 'home': find_level(s, lv, exclude=archive),
                    'files': len(brought_files(s, archive, lv, keep_levels=others)),
                    'doors': sum(1 for x in doors if x == lv.lower())})
    return out


def area_files(s, archive):
    """Which files are whose, for the 3D editor's "only this sub area's objects": {'__home__': the archive's own files
    as the game ships it, '<area>': every file a brought-in level's home archive has that is in this one (lower case,
    area without lvl_)}. A file two brought levels share is in both. (2026-12-11: name prefixes alone left every
    brought level's duelview_lvl_*.cam and unprefixed files drawn over perfnew.)"""
    import os
    out = {}
    try:
        out['__home__'] = sorted({e.name.lower() for e in s.vanilla.archive(archive)})
    except Exception:                                           # noqa: BLE001
        out['__home__'] = []
    d = _mods_dir(s, archive)
    if not d or not os.path.isdir(d):
        return out
    have = {f.lower() for f in os.listdir(d)}
    home = set(out['__home__'])
    for lv in added_levels(s, archive):
        src = lv.get('home')
        if not src:
            continue
        try:
            names = {n.lower() for n in _names(s, src)}
        except Exception:                                       # noqa: BLE001
            continue
        key = lv['level'].lower()
        key = key[4:] if key.startswith('lvl_') else key
        out[key] = sorted((names & have) - home)
    return out


def remove_level_files(s, archive, level):
    """A brought-in level's files out of the archive's mod folder (those another brought-in level needs stay).
    -> {ok, removed, doors}"""
    others = [x['level'] for x in added_levels(s, archive) if x['level'].lower() != level.lower()]
    files = brought_files(s, archive, level, keep_levels=others)
    removed = _drop_files(s, archive, files)
    try:
        doors = sum(1 for x in L.parse(_read(s, archive, sub_file(s, archive)))
                    if (x.values.get('level') or '').strip().lower() == level.lower())
    except DoorError:
        doors = 0
    s.note('%s: %s taken out (%d files)' % (archive, level, len(removed)))
    return {'ok': True, 'removed': len(removed), 'doors': doors}


def list_exits(s, archive, lvl=None):
    """The level's exits for the 3D editor: {box name: prompt text} -- the AI room boxes the player AI's
    studio_level_exit rules are for (a box_AISUBROOM_<type>_<name>_01 room is name_hash(<name>))."""
    try:
        master = master_of(s, archive, lvl)
        machines = player_ais(s, archive, master)
    except Exception:                                           # noqa: BLE001
        return {}
    hashes = set()
    for mfile in machines:
        mdata = _read(s, archive, mfile)
        if not mdata or EXIT_ACTION.encode() not in mdata.lower():
            continue
        try:
            for it in SB.to_edit(SB.parse(mdata))['states'][0]['items']:
                if it.get('kind') == 'do' and str(it.get('action', '')).strip('"').lower() == EXIT_ACTION:
                    m = re.search(r'who8\(1,(\d+)\)', str(it.get('when', '')))
                    if m:
                        hashes.add(int(m.group(1)))
        except Exception:                                       # noqa: BLE001
            continue
    if not hashes:
        return {}
    texts = {}
    try:
        st = ST.parse(_read(s, archive, _strtbl_name(s, archive, master)))
        for h in hashes:
            _i, rec = st.find('Studio_Door_%d' % h)
            if rec is not None:
                texts[h] = rec.text.replace('\u00bd', '\u25a1').replace('½', '\u25a1')
    except Exception:                                           # noqa: BLE001
        pass
    out = {}
    for low, real in _names(s, archive).items():
        if not low.endswith('.bxes'):
            continue
        txt = (_read(s, archive, real) or b'').decode('latin-1')
        for m in re.finditer(r'Box (box_AISUBROOM_[^_\s]+_(\S+?)_01) \{', txt):
            h = name_hash(m.group(2))
            if h in hashes:
                out[m.group(1)] = texts.get(h, 'Level exit')
    return out
