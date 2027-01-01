"""New sound banks (2026-12-21, the user: an "Add new bank" button in Media > Audio's Sound effects (banks), copying an
existing character's; "when adding a new snd it needs to check that the ID isn't used").

A bank is snd_<N>: on the PS2 BANKS.DAT snd_<N>.bd / .hd (the sounds) and SWAT.DAT snd_<N>.csv / .hd (its list of sounds,
which a character's .swt "CreatureSoundSet N" and operation 1343(N, code) go by); on the Xbox Master snd_<N>.xhd / .xbd
(given to the game as loose files by name) and the same .csv. A new bank is a copy of one, made at once on both
consoles, under a number no file of either game or of the mod has. The made ones are listed in data_editor/
sound_banks.json ({"<N>": {"copy_of": M, "name": "..."}}) so the lists can title them and Reset to stock clears them.
"""
import json
import os
import re
import struct

FREE = range(190, 300)      # after the characters' sets (101-188), before the levels' (300 on): the game keeps 0-399
FILE = "sound_banks.json"
_NUM = re.compile(r"(?:^|/)snd_(\d+)\.", re.I)
_USED_CACHE = {}


def _de(s):
    from .studio import _data_editor_for
    return _data_editor_for(s)


def made(de):
    """{bank: {"copy_of": int, "name": str}} the banks made in the Studio."""
    if de is None:
        return {}
    try:
        with open(os.path.join(de.home, FILE), encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in (raw or {}).items():
        try:
            cp = v.get("copy_of")                  # None: an empty bank, a copy of none (2026-12-24)
            out[int(k)] = dict(copy_of=None if cp is None else int(cp), name=str(v.get("name") or ""))
        except (TypeError, ValueError, AttributeError):
            continue
    return out


def is_made(de, bank):
    """Whether bank `bank` was made in the Studio (a copy, or an empty one)."""
    try:
        return int(bank) in made(de)
    except (TypeError, ValueError):
        return False


def _save(de, d):
    p = os.path.join(de.home, FILE)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({str(k): v for k, v in sorted(d.items())}, fh, indent=1)
    os.replace(tmp, p)


def source_of(de, bank):
    """The bank a made bank was copied from (followed back to a game bank), or None."""
    m = made(de)
    seen = set()
    b = int(bank)
    while b in m and b not in seen:
        seen.add(b)
        b = m[b]["copy_of"]
    return b if seen else None


def _game_numbers(s):
    """Every snd_<N> number a file of the PS2 disc or the Xbox game has (any archive, any kind of file)."""
    from .dataeditor_more import more as _more
    out = set()
    try:
        for a in s.vanilla.archives():
            for e in s.vanilla.archive(a):
                m = _NUM.search(e.name)
                if m:
                    out.add(int(m.group(1)))
    except Exception:                                           # noqa: BLE001
        pass
    try:
        g = _more(_de(s))._xbox_game()
        for a in (g.archives if g is not None else {}):
            for n in g.archives[a].get("names", []):
                m = _NUM.search(n.replace("\\", "/"))
                if m:
                    out.add(int(m.group(1)))
    except Exception:                                           # noqa: BLE001
        pass
    return out


def used(s):
    """Every bank number taken: the games' own (both consoles, every archive), the working disc's, the mod's files
    (its .dat folders, Master), the banks made here, and the ones the Showdown editor has asked for."""
    de = _de(s)
    key = id(s.vanilla)
    if key not in _USED_CACHE:
        _USED_CACHE.clear()
        _USED_CACHE[key] = _game_numbers(s)
    out = set(_USED_CACHE[key])
    try:                                    # the working disc's own new files (a bank added there)
        for a in ("BANKS.DAT", "SWAT.DAT"):
            for e in s.disc.archive(a):
                m = _NUM.search(e.name)
                if m:
                    out.add(int(m.group(1)))
    except Exception:                                           # noqa: BLE001
        pass
    for top in ((de.mods, os.path.join(de.home, "xbox_only")) if de is not None else ()):
        for root, _dirs, files in os.walk(top):                # the mod's files, and the Xbox's own layer
            for f in files:
                m = _NUM.search(f)
                if m:
                    out.add(int(m.group(1)))
    out |= set(made(de))
    try:
        from . import survival
        out |= set(survival.made_banks(survival.load(de)))
    except Exception:                                           # noqa: BLE001
        pass
    return out


def free(s, start=None):
    """The first unused bank number (from `start`), or None."""
    taken = used(s)
    return next((n for n in FREE if n not in taken and (start is None or n >= start)), None)


def check_number(s, bank):
    """'' when `bank` may be a new bank, else why not."""
    try:
        bank = int(bank)
    except (TypeError, ValueError):
        return "A bank number is a whole number."
    if bank not in FREE:
        return "A new bank is numbered %d to %d (lower ones are the game's characters, higher its levels)." % (FREE[0], FREE[-1])
    if bank in used(s):
        return "Bank %d is taken already (a file of the game or of your mod has that number)." % bank
    return ""


def _read(s, arc, name):
    from . import doorwork as DW
    try:
        return DW._read(s, arc, name)
    except Exception:                                           # noqa: BLE001
        return None


def ps2_files(read, new, old):
    """{(archive, file): bytes}: the PS2's copy of bank `old` as bank `new` (BANKS.DAT .bd / .hd, SWAT.DAT .csv / .hd)."""
    out = {}
    for ext in ("bd", "hd"):
        b = read("BANKS.DAT", "snd_%d.%s" % (old, ext))
        if b is None:
            raise ValueError("Bank %d is not in the game, so it cannot be copied." % old)
        out[("BANKS.DAT", "snd_%d.%s" % (new, ext))] = b
    csv = read("SWAT.DAT", "snd_%d.csv" % old)
    if csv is None:
        raise ValueError("Bank %d has no list of sounds (snd_%d.csv), so the game could not play a copy of it." % (old, old))
    # its rows name the bank they are in (the VB column)
    out[("SWAT.DAT", "snd_%d.csv" % new)] = re.sub(rb"(?m)^([^#,\r\n][^,\r\n]*,-?\d+,)%d," % old,
                                                lambda m: m.group(1) + b"%d," % new, csv)
    hd = read("SWAT.DAT", "snd_%d.hd" % old)
    if hd is not None:
        out[("SWAT.DAT", "snd_%d.hd" % new)] = hd
    return out


def make(s, copy_of, name="", bank=None, label=None, empty=False):
    """Bank `copy_of` copied as a new bank (the first free number, or `bank`) on both consoles -> {bank, written}.
    empty (2026-12-24, the user: "allow for a brand new bank without copying from another"): a bank of no sounds
    (blank_files, xsound.blank_bank), its sounds added after in Media > Audio (add_sound)."""
    from . import doorwork as DW
    from .studio import _xbox_bank_files, _xbox_bank_write
    de = _de(s)
    if empty:
        copy_of = None
    elif copy_of in (None, ""):
        raise ValueError("Pick the bank to copy (or make an empty one).")
    else:
        copy_of = int(copy_of)
    if bank in (None, ""):
        bank = free(s)
        if bank is None:
            raise ValueError("Every bank number from %d to %d is taken." % (FREE[0], FREE[-1]))
    why = check_number(s, bank)
    if why:
        raise ValueError(why)
    bank = int(bank)
    label = label or ("New sound bank %d (empty)" % bank if empty else "New sound bank %d (a copy of %d)" % (bank, copy_of))
    xbox = None
    if empty:
        from . import xsound
        files = blank_files(bank, name)
        xbox = xsound.blank_bank()
    else:
        files = ps2_files(lambda a, n: _read(s, a, n), bank, copy_of)
    try:
        if not empty:
            xbox = _xbox_bank_files(s, "snd_%d.bd" % copy_of)
    except Exception:                                           # noqa: BLE001
        from .studio import _xbox_mod_bank_data              # a copy of a made bank: the mod's Xbox copy of it
        if is_made(de, copy_of):
            xbox = _xbox_mod_bank_data(s, "snd_%d.bd" % copy_of)
    written = []
    grp = s.journal.new_group()
    for (arc, f), b in sorted(files.items()):
        DW._put(s, arc, f, b, label, grp)
        written.append("%s/%s" % (arc, f))
    if xbox is not None:
        _xbox_bank_write(s, "snd_%d.bd" % bank, xbox[0], xbox[1], label)
        written.append("Master/snd_%d.xhd, .xbd" % bank)
    else:
        written.append("(the Xbox game is not set: its copy is made when it is)")
    d = made(de)
    d[bank] = dict(copy_of=copy_of, name=(name or "").strip()[:60])
    _save(de, d)
    return dict(bank=bank, copy_of=copy_of, empty=bool(empty), written=written)


def rename(s, bank, name):
    """A bank made in the Studio given a new name (the one the bank list shows) -> {bank, name, old}. Only the
    Studio's own list (data_editor/sound_banks.json) changes: the game never sees the name, so nothing to build.
    (2026-12-25, the user: "Add a rename option for custom banks")"""
    de = _de(s)
    if de is None:
        raise ValueError("The Data Editor's folder is not set, so the Studio has no list of your banks.")
    try:
        bank = int(re.sub(r"\D", "", str(bank)) or -1)
    except (TypeError, ValueError):
        raise ValueError("Pick the bank to rename.")
    d = made(de)
    if bank not in d:
        raise ValueError("snd_%d is one of the game's own banks: only a bank you made in the Studio can be renamed."
                         % bank)
    new = re.sub(r"[\r\n\t]+", " ", name or "").strip()[:60]
    if not new:
        raise ValueError("Type a name for the bank.")
    old = d[bank]["name"]
    d[bank]["name"] = new
    _save(de, d)
    return dict(bank=bank, name=new, old=old)


# ---- routes
def post_sound_bank_new(handler, s, body):
    try:
        r = make(s, body.get("copy_of"), body.get("name") or "", body.get("bank"), empty=bool(body.get("empty")))
    except (ValueError, KeyError, TypeError) as ex:
        return dict(ok=False, error_text=str(ex))
    return dict(ok=True, **r)


def post_sound_bank_free(handler, s, body):
    """The first free number, and whether a given one may be used: {bank?} -> {free, why}."""
    out = dict(ok=True, free=free(s))
    if body.get("bank") not in (None, ""):
        out["why"] = check_number(s, body.get("bank"))
    return out


def post_sound_banks_made(handler, s, body):
    de = _de(s)
    return dict(ok=True, made=[dict(bank=b, **v) for b, v in sorted(made(de).items())])


def post_sound_bank_rename(handler, s, body):
    """{bank, name} -> {ok, bank, name, old}: a bank made in the Studio renamed (2026-12-25)."""
    try:
        r = rename(s, body.get("bank"), body.get("name"))
    except (ValueError, KeyError, TypeError, OSError) as ex:
        return dict(ok=False, error_text=str(ex))
    return dict(ok=True, **r)


# ---- a brand-new sound in a bank (2026-12-24, the user: "In Media>Audio> Sound effects (banks), within the bank files
# add an option to add an entirely new audio file"; and "allow for a brand new bank without copying from another")
# A WAV as one more sound of a bank, on both consoles at once: a new code (or another take of a code) in the bank's
# list -- a PS2 row and an Xbox row, both at one new key -- and a new wave there: the PS2's BANKS.DAT .bd / .hd
# (vag.add_sound; SWAT.DAT's copy of the .hd too) and the Xbox's Master .xhd / .xbd (xsound.add_split).
_CSV_HEAD = ("# {name},,,,,,,,,,,,,,,,,\r\nMaxCode,100,,,,,,,,,,,,,,,,\r\n"
             "SAMPLES,Code,VB,Prg,Split,Prio,ID,poly,Vol,Pan,Trans,Rnd,Link,Stream,Loop,Delay,Platform,Comment\r\n")
MARK = "Added in the Studio"  # the Comment of a new sound's rows: what Delete may take out (the game's own: never)
PS2_RATE = 22050             # a new PS2 sound's most (the PS2 keeps a level's banks in 2 MB of sound memory)


def blank_csv(name):
    return _CSV_HEAD.format(name=re.sub(r"[,\r\n]+", " ", name or "A new bank made in the Studio")[:60]).encode("latin-1")


def blank_files(new, name=""):
    """{(archive, file): bytes}: a bank of no sounds (one short silence at key 0 that no row plays) as bank `new`."""
    from . import vag
    bd, hd = vag.blank_bank()
    return {("BANKS.DAT", "snd_%d.bd" % new): bd, ("BANKS.DAT", "snd_%d.hd" % new): hd,
            ("SWAT.DAT", "snd_%d.hd" % new): hd, ("SWAT.DAT", "snd_%d.csv" % new): blank_csv(name)}


def csv_table(text):
    """A bank list's sound rows -> [{line, code, key, stream, platform, cells}] (line: its index in text's lines)."""
    out = []
    for i, line in enumerate(text.split("\n")):
        c = [x.strip() for x in line.rstrip("\r").split(",")]
        if len(c) < 17 or not c[0] or c[0].startswith("#") or c[0].upper() in ("SAMPLES", "MAXCODE"):
            continue
        try:
            code, key = int(c[1]), int(c[4] or 0)
        except ValueError:
            continue
        stream = c[13] not in ("", "0")
        out.append(dict(line=i, code=code, key=key, stream=stream, platform=c[16].upper(), cells=c))
    return out


def csv_names(text, platform):
    """{key: name} the bank's list gives its own (not streamed) sounds of one platform ('PS2' or 'XBOX')."""
    out = {}
    for r in csv_table(text):
        if not r["stream"] and r["platform"].startswith(platform[:3]):
            out.setdefault(r["key"], r["cells"][0])
    return out


def _clean_name(name, fallback):
    n = re.sub(r"[^A-Za-z0-9_]+", "_", (name or "").strip()).strip("_")[:40]
    return n or fallback


def _row(name, code, bank, key, tpl, vol, platform, comment):
    prio, ident, poly, v, pan = "100", "0", "1", "100", "-1"
    if tpl is not None:
        prio, ident, poly, v, pan = tpl[5] or prio, tpl[6] or ident, tpl[7] or poly, tpl[8] or v, tpl[9] or pan
    if vol not in (None, ""):
        v = str(max(0, min(127, int(vol))))
    return ",".join([name, str(code), str(bank), "0", str(key), prio, ident, poly, v, pan, "0", "0", "-1", "0", "0", "0",
                     platform, comment])


def csv_add(text, bank, name, code, key, platforms, vol=None, comment=""):
    """The bank list with a row of the new sound for each platform ('PS2', 'XBOX'): each after that platform's last
    row (else at the end); MaxCode raised to the code when it is higher (the game's own lists use up to MaxCode)."""
    lines = text.split("\n")
    eol = "\r" if any(x.endswith("\r") for x in lines) else ""
    rows = csv_table(text)
    for i, line in enumerate(lines):
        c = line.rstrip("\r").split(",")
        if c[0].strip().upper() == "MAXCODE" and len(c) > 1:
            try:
                if int(c[1]) < code:
                    c[1] = str(code)
                    lines[i] = ",".join(c) + eol
            except ValueError:
                pass
            break
    else:
        at = next((i + 1 for i, x in enumerate(lines) if x.startswith("#")), 0)
        lines.insert(at, "MaxCode,%d" % max(100, code) + "," * 16 + eol)
        rows = csv_table("\n".join(lines))
    adds = []
    for plat in platforms:
        mine = [r for r in rows if r["platform"].startswith(plat[:3])]
        own = [r for r in mine if r["code"] == code] or [r for r in mine if not r["stream"]] or mine
        tpl = own[0]["cells"] if own else None
        where = (mine[-1]["line"] + 1) if mine else len(lines)
        adds.append((where, _row(name, code, bank, key, tpl, vol, plat, comment) + eol))
    for where, line in sorted(adds, key=lambda a: -a[0]):
        if where >= len(lines) and lines and lines[-1] == "":
            lines.insert(len(lines) - 1, line)          # before the file's last line end
        else:
            lines.insert(where, line)
    return "\n".join(lines)


def _bank_file(s, arc, name):
    """A bank file as the Studio has it now (the Xbox side's view first with Game: Xbox picked), else None."""
    from .studio import _bank_read
    data = None
    try:
        if s._xbox_side():
            data = _read(s, arc, name)
    except Exception:                                           # noqa: BLE001
        data = None
    if data is None:
        try:
            data = _bank_read(s, arc, name)
        except Exception:                                       # noqa: BLE001
            data = None
    return data


def add_sound(s, bank, wav, name="", code=None, vol=None, ps2_rate=None, dry=False, group=None):
    """A WAV as a NEW sound of bank `bank` on both consoles -> report {bank, key, code, name, ps2, xbox, notes}.
    group: the undo group of an earlier add (Add many sounds: one Ctrl+Z takes them all out), else a new one."""
    import numpy as np
    from . import vag, xsound
    from . import doorwork as DW
    from .studio import _xbox_mod_bank_data, _xbox_bank_files
    bank = int(re.sub(r"\D", "", str(bank)) or -1)
    pcm, rate = vag.from_wav(wav)
    a = np.asarray(pcm, np.float64)
    if not len(a):
        raise ValueError("The WAV has no sound in it.")
    rate = int(rate)
    csv = _read(s, "SWAT.DAT", "snd_%d.csv" % bank)
    if csv is None:
        raise ValueError("Bank %d has no list of sounds (snd_%d.csv), so a new sound would have no code to play by."
                         % (bank, bank))
    text = csv.decode("latin-1")
    rows = csv_table(text)
    notes = []
    bd = _bank_file(s, "BANKS.DAT", "snd_%d.bd" % bank)
    hd = _bank_file(s, "BANKS.DAT", "snd_%d.hd" % bank)
    swat_hd = _read(s, "SWAT.DAT", "snd_%d.hd" % bank)
    xb = None
    try:
        xb = _xbox_mod_bank_data(s, "snd_%d.bd" % bank) or _xbox_bank_files(s, "snd_%d.bd" % bank)
    except Exception as ex:                                     # noqa: BLE001
        notes.append("Xbox: %s" % ex)
    if (bd is None or hd is None) and xb is None:
        raise ValueError("Bank %d has no sound files on either console." % bank)
    # a key free on both consoles and in the list
    used = {r["key"] for r in rows if not r["stream"]}
    if hd is not None:
        used |= vag.hd_keys(hd)
    if xb is not None:
        used |= xsound.keys_of(xb[0])
    key = max(used) + 1 if used else 1
    if key > 127:
        key = next((k for k in range(1, 128) if k not in used), None)
        if key is None:
            raise ValueError("Bank %d has a sound at every key (1-127)." % bank)
    codes = {r["code"] for r in rows}
    if code in (None, ""):
        code = max(codes) + 1 if codes else 0
    code = int(code)
    if not 0 <= code <= 9999:
        raise ValueError("A code is 0 to 9999.")
    name = _clean_name(name, "New_sound_%d" % code)
    rep = dict(bank=bank, key=key, code=code, name=name, take=code in codes, wav_rate=rate,
               secs=round(len(a) / rate, 3), notes=notes, ps2=None, xbox=None)
    files = {}
    platforms = []
    nb = None
    if bd is not None and hd is not None:
        want = int(ps2_rate or PS2_RATE)
        r2 = int(min(rate, max(4000, want), 48000))
        a2 = xsound.resample(a, rate, r2) if r2 != rate else a
        try:
            nb, nh, wave = vag.add_sound(bd, hd, [int(v) for v in np.clip(np.round(a2), -32768, 32767)], r2, key)
        except (vag.VagError, ValueError) as ex:
            nb = None
            notes.append("PS2: %s" % ex)
    if bd is not None and hd is not None and nb is not None:
        files[("BANKS.DAT", "snd_%d.bd" % bank)] = nb
        files[("BANKS.DAT", "snd_%d.hd" % bank)] = nh
        if swat_hd is not None:
            files[("SWAT.DAT", "snd_%d.hd" % bank)] = nh
        rep["ps2"] = dict(rate=r2, wave=wave, bytes_before=len(bd), bytes=len(nb), grows=len(nb) - len(bd))
        try:
            from .studio import _bank_room
            room, tight = _bank_room(s, "snd_%d.bd" % bank)
            rep["ps2"].update(limit=room["limit"], tight=tight, over=max(0, len(nb) - room["limit"]))
        except Exception:                                       # noqa: BLE001
            pass
        platforms.append("PS2")
    elif bd is None or hd is None:
        notes.append("PS2: bank %d has no .bd / .hd" % bank)
    xfiles = None
    if xb is not None:
        r3 = min(rate, 48000)
        a3 = xsound.resample(a, rate, r3) if r3 != rate else a
        try:
            xh2, xb2 = xsound.add_split(xb[0], xb[1], a3, r3, key)
            xfiles = (xh2, xb2)
            rep["xbox"] = dict(rate=r3, xbd_before=len(xb[1]), xbd_bytes=len(xb2))
            platforms.append("XBOX")
        except ValueError as ex:
            notes.append("Xbox: %s" % ex)
    if not platforms:
        raise ValueError("The sound could not go in on either console: " + "; ".join(notes))
    new_csv = csv_add(text, bank, name, code, key, platforms, vol, MARK)
    files[("SWAT.DAT", "snd_%d.csv" % bank)] = new_csv.encode("latin-1")
    rep["platforms"] = platforms
    if dry:
        return rep
    label = "snd_%d: a new sound, %s (code %d, key %d)" % (bank, name, code, key)
    grp = group if isinstance(group, str) and re.fullmatch(r"g\d+", group) else s.journal.new_group()
    rep["group"] = grp
    for (arc, f), b in sorted(files.items()):
        DW._put(s, arc, f, b, label, grp)
    if xfiles is not None:
        s._xbox_write("Master", "snd_%d.xhd" % bank, xfiles[0], label, grp)
        s._xbox_write("Master", "snd_%d.xbd" % bank, xfiles[1], label, grp)
    rep["written"] = ["%s/%s" % k for k in sorted(files)] + (["Master/snd_%d.xhd, .xbd" % bank] if xfiles else [])
    return rep


def post_sound_bank_add(handler, s, body):
    """{bank, wav_b64, name?, code?, vol?, ps2_rate?, dry?} -> add_sound's report."""
    import base64
    try:
        wav = base64.b64decode(body.get("wav_b64") or "")
        r = add_sound(s, body.get("bank"), wav, body.get("name") or "", body.get("code"), body.get("vol"),
                      body.get("ps2_rate"), bool(body.get("dry")), body.get("group"))
    except Exception as ex:                                     # noqa: BLE001
        return dict(ok=False, error_text=str(ex))
    return dict(ok=True, **r)


def post_sound_bank_names(handler, s, body):
    """{bank} -> {ok, ps2: {wave index: name}, xbox: {key: name}}: the names the bank's list (as the mod has it now)
    gives its own sounds, so a sound added in the Studio is listed by its name."""
    from . import vag
    try:
        bank = int(re.sub(r"\D", "", str(body.get("bank"))) or -1)
        csv = _read(s, "SWAT.DAT", "snd_%d.csv" % bank)
        text = csv.decode("latin-1") if csv else ""
        ps2, xbox = {}, csv_names(text, "XBOX")
        hd = _bank_file(s, "BANKS.DAT", "snd_%d.hd" % bank)
        if hd is not None:
            ks, sw = vag.key_sets(hd), vag.set_waves(hd)
            for r in csv_table(text):
                if r["stream"] or not r["platform"].startswith("PS2"):
                    continue
                try:
                    st = ks.get((int(r["cells"][3] or 0), r["key"]))
                except ValueError:
                    continue
                if st is not None and st < len(sw) and sw[st]:
                    ps2.setdefault(str(sw[st][0]), []).append(dict(name=r["cells"][0], code=r["code"],
                                                                   note=r["cells"][17] if len(r["cells"]) > 17 else ""))
        return dict(ok=True, bank=bank, ps2=ps2, xbox={str(k): v for k, v in xbox.items()})
    except Exception as ex:                                     # noqa: BLE001
        return dict(ok=False, error_text=str(ex))


# ---- taking sounds out of a bank (2026-12-24, the user: "Add the option to delete sounds as well")
# Only a sound added in the Studio (its rows' Comment is MARK) may be taken out. The game's own sounds are played by
# their code from the game's scripts, characters and other lists we cannot all see, so one taken out could leave
# those playing nothing -- "replace" (a silent WAV) is the way to quiet one of those. Taking a sound out removes its
# rows from the bank's list, its key from the PS2's .hd and the Xbox's .xhd, and its wave from the .bd / .xbd. No
# other sound's code or key moves (codes and keys are what the game plays by), so every other sound plays as before.
# A bank MADE in the Studio (a copy of a game bank, or an empty one) may lose any of its sounds (2026-12-25, the user:
# "Add a rename option for custom banks and remove sounds from banks"): nothing of the game plays those bank numbers
# -- only what the mod points at them (a character's CreatureSoundSet, the Survival voice lines, which _voice_uses
# warns about) -- so a sound copied from the game bank goes as one added here does.

def _is_mark(cells):
    return len(cells) > 17 and cells[17] == MARK


def bank_sounds(text, every=False):
    """{key: {key, code, codes, name, platforms, prg, prgs, added}} the sounds of a bank's list (not the streamed
    ones), by key: only those added in the Studio, or with `every` all of them (a bank made in the Studio). A key
    several rows play (other codes, other takes) is one sound: its first row names it; `codes` are all of them."""
    out = {}
    for r in csv_table(text):
        c = r["cells"]
        if r["stream"] or not (every or _is_mark(c)):
            continue
        e = out.setdefault(r["key"], dict(key=r["key"], code=r["code"], codes=[], name=c[0], platforms=[], prg=0,
                                          prgs=[], added=False))
        e["added"] = e["added"] or _is_mark(c)
        if r["code"] not in e["codes"]:
            e["codes"].append(r["code"])
        plat = "XBOX" if r["platform"].startswith("XB") else "PS2"
        if plat not in e["platforms"]:
            e["platforms"].append(plat)
        if plat == "PS2":
            try:
                p = int(c[3] or 0)
            except ValueError:
                continue
            if not e["prgs"]:
                e["prg"] = p
            if p not in e["prgs"]:
                e["prgs"].append(p)
    return out


def added_sounds(text):
    """{key: {key, code, name, platforms, prg, ...}} the sounds of a bank's list that were added in the Studio."""
    return bank_sounds(text, False)


def _voice_uses(s, bank, codes):
    """The codes of `codes` (of bank `bank`) that a Survival voice line plays."""
    out = set()
    try:
        from . import survival
        d = survival.load(_de(s))
    except Exception:                                           # noqa: BLE001
        return out

    def walk(x):
        if isinstance(x, dict):
            try:
                if int(x.get("bank")) == bank and int(x.get("code")) in codes:
                    out.add(int(x["code"]))
            except (TypeError, ValueError):
                pass
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(d)
    return out


def delete_sounds(s, bank, keys, dry=False):
    """Sounds (by key) taken out of bank `bank` on both consoles -> report: in a bank made in the Studio any of its
    sounds, in the game's own banks only the sounds added in the Studio."""
    from . import vag, xsound
    from . import doorwork as DW
    from .studio import _xbox_mod_bank_data, _xbox_bank_files
    bank = int(re.sub(r"\D", "", str(bank)) or -1)
    try:
        keys = sorted({int(k) for k in (keys or [])})
    except (TypeError, ValueError):
        raise ValueError("Pick the sounds to take out.")
    if not keys:
        raise ValueError("Pick the sounds to take out.")
    csv = _read(s, "SWAT.DAT", "snd_%d.csv" % bank)
    if csv is None:
        raise ValueError("Bank %d has no list of sounds (snd_%d.csv)." % (bank, bank))
    text = csv.decode("latin-1")
    every = is_made(_de(s), bank)                 # a bank made in the Studio: any of its sounds (2026-12-25)
    mine = bank_sounds(text, every)
    bad = [k for k in keys if k not in mine]
    if bad and every:
        raise ValueError("Bank %d's list has no sound at key %s (it may have been deleted already)."
                         % (bank, ", ".join(map(str, bad))))
    if bad:
        raise ValueError("Only sounds added in the Studio can be taken out (key %s is one of the game's own: "
                         "use replace with a silent WAV to quiet it)." % ", ".join(map(str, bad)))
    notes = []
    bd = _bank_file(s, "BANKS.DAT", "snd_%d.bd" % bank)
    hd = _bank_file(s, "BANKS.DAT", "snd_%d.hd" % bank)
    swat_hd = _read(s, "SWAT.DAT", "snd_%d.hd" % bank)
    xb = None
    if any("XBOX" in mine[k]["platforms"] for k in keys):
        try:
            xb = _xbox_mod_bank_data(s, "snd_%d.bd" % bank) or _xbox_bank_files(s, "snd_%d.bd" % bank)
        except Exception as ex:                                 # noqa: BLE001
            notes.append("Xbox: %s" % ex)
    done, ps2_bytes, x_bytes = [], 0, 0
    nb, nh = bd, hd
    xh, xbd = (xb if xb is not None else (None, None))
    stays = " (its wave stays in the bank, but no row of the list plays it any more)"
    blank = set()                                       # the consoles whose bank lost its last sound: a blank bank now
    for k in keys:
        e = mine[k]
        if "PS2" in e["platforms"] and nb is not None and nh is not None and "PS2" not in blank:
            for prg in (e.get("prgs") or [e["prg"]]):
                try:
                    nb, nh, inf = vag.remove_key(nb, nh, k, prg)
                    ps2_bytes += inf["bytes"]
                except (vag.VagError, ValueError, struct.error) as ex:
                    if "no wave left" in str(ex):           # the bank's last sound: a blank bank in its place
                        before = len(nb)
                        nb, nh = vag.blank_bank()
                        ps2_bytes += max(0, before - len(nb))
                        blank.add("PS2")
                        break
                    else:
                        notes.append("PS2, %s: %s%s" % (e["name"], ex, stays))
        if "XBOX" in e["platforms"] and xh is not None and "XBOX" not in blank:
            try:
                xh, xbd, inf = xsound.remove_split(xh, xbd, k)
                x_bytes += inf["bytes"]
            except ValueError as ex:
                if "no sound left" in str(ex):            # the bank's last sound: a blank bank in its place
                    before = len(xbd)
                    xh, xbd = xsound.blank_bank()
                    x_bytes += max(0, before - len(xbd))
                    blank.add("XBOX")
                else:
                    notes.append("Xbox, %s: %s%s" % (e["name"], ex, stays))
        done.append(dict(key=k, code=e["code"], codes=e.get("codes") or [e["code"]], name=e["name"]))
    if nh is not hd and nh is not None:
        try:
            if not vag.hd_keys(nh):                     # every sound gone: the PS2's blank bank (a bank is never empty)
                before = len(nb)
                nb, nh = vag.blank_bank()
                ps2_bytes += max(0, before - len(nb))
        except Exception:                                       # noqa: BLE001
            pass
    # the list: the rows of those keys out (in the game's banks ours only; in a bank made here every row of the key)
    drop = {r["line"] for r in csv_table(text) if r["key"] in keys and not r["stream"]
            and (every or _is_mark(r["cells"]))}
    lines = [x for i, x in enumerate(text.split("\n")) if i not in drop]
    new_text = "\n".join(lines)
    left = {r["code"] for r in csv_table(new_text)}
    gone_codes = sorted({c for d in done for c in d["codes"]} - left)
    uses = _voice_uses(s, bank, set(gone_codes))
    if uses:
        notes.append("A Survival enemy's voice lines play code %s of this bank: those lines will be silent until you "
                     "pick others for it." % ", ".join(map(str, sorted(uses))))
    rep = dict(bank=bank, removed=done, codes_gone=gone_codes, notes=notes,
               ps2=dict(bytes_before=len(bd), bytes=len(nb), freed=ps2_bytes) if bd is not None and nb is not bd else None,
               xbox=dict(xbd_before=len(xb[1]), xbd_bytes=len(xbd), freed=x_bytes) if xb is not None and xbd is not xb[1] else None)
    if dry:
        return rep
    files = {("SWAT.DAT", "snd_%d.csv" % bank): new_text.encode("latin-1")}
    if nb is not bd and nb is not None:
        files[("BANKS.DAT", "snd_%d.bd" % bank)] = nb
        files[("BANKS.DAT", "snd_%d.hd" % bank)] = nh
        if swat_hd is not None:
            files[("SWAT.DAT", "snd_%d.hd" % bank)] = nh
    label = "snd_%d: %s taken out" % (bank, ", ".join(d["name"] for d in done) if len(done) <= 3
                                      else "%d sounds" % len(done))
    grp = s.journal.new_group()
    for (arc, f), b in sorted(files.items()):
        DW._put(s, arc, f, b, label, grp)
    if xb is not None and xbd is not xb[1]:
        s._xbox_write("Master", "snd_%d.xhd" % bank, xh, label, grp)
        s._xbox_write("Master", "snd_%d.xbd" % bank, xbd, label, grp)
    rep["written"] = ["%s/%s" % k for k in sorted(files)] + (["Master/snd_%d.xhd, .xbd" % bank]
                                                             if xb is not None and xbd is not xb[1] else [])
    return rep


def post_sound_bank_added(handler, s, body):
    """{bank} -> {ok, made, sounds: [{key, code, codes, name, platforms, added}]}: the sounds Delete may take out --
    in the game's own banks the ones added in the Studio, in a bank made in the Studio (made: true) every one."""
    try:
        bank = int(re.sub(r"\D", "", str(body.get("bank"))) or -1)
        every = is_made(_de(s), bank)
        csv = _read(s, "SWAT.DAT", "snd_%d.csv" % bank)
        mine = bank_sounds(csv.decode("latin-1"), every) if csv else {}
        waves = {}                                  # the PS2 wave each key plays (Delete's ▶ when it has no Xbox copy)
        try:
            from . import vag
            from .studio import _bank_read
            hd = _bank_read(s, "BANKS.DAT", "snd_%d.hd" % bank)
            ks, sw = vag.key_sets(hd), vag.set_waves(hd)
            for k, v in mine.items():
                st = ks.get((v["prg"], k))
                if st is not None and st < len(sw) and sw[st]:
                    waves[k] = sw[st][0]
        except Exception:                           # noqa: BLE001
            pass
        return dict(ok=True, bank=bank, made=every,
                    sounds=[dict(key=v["key"], code=v["code"], codes=v["codes"], name=v["name"],
                                 platforms=v["platforms"], added=v["added"], wave=waves.get(_k))
                            for _k, v in sorted(mine.items())])
    except Exception as ex:                                     # noqa: BLE001
        return dict(ok=False, error_text=str(ex))


def post_sound_bank_delete(handler, s, body):
    """{bank, keys: [..], dry?} -> delete_sounds' report."""
    try:
        r = delete_sounds(s, body.get("bank"), body.get("keys"), bool(body.get("dry")))
    except Exception as ex:                                     # noqa: BLE001
        return dict(ok=False, error_text=str(ex))
    return dict(ok=True, **r)
