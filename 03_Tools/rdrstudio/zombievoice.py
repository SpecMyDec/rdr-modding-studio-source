"""A zombie voice from a folder of WAVs (2026-12-22, the user: "I have these zombie sounds I want used, apply these to
our zombie" -- a folder of sub-folders by kind: attack, pain, death, taunt, amb, sprint, behind, crawler, elec).

A sound bank of its own (sndbanks.make: a copy of the zombie character's, 155, on both consoles; made once and used
again after) gets the WAVs in place of its takes, by what each code of the bank is: 0 the battle cry (attack / sprint),
1 / 2 / 10 the hurts (pain), 3 dying (death), 4 the laugh (taunt), 9 burning (elec), 50-52 idle / task / patrol (amb,
behind). Footsteps are kept. Then every zombie kind of the Survival modes is given that bank (a line of each event:
its type's CreatureSoundSet becomes the bank, and the game plays its hurt and death sounds by itself).

  * PS2 (BANKS.DAT snd_<n>.bd, the .hd's offsets fixed): each take in place, as Media > Audio's import does -- the
    WAV made the take's own rate and cut to fit its slot (a bank does not grow: the .hd holds absolute offsets);
  * Xbox (the mod's Master snd_<n>.xhd / .xbd): xsound.replace_splits, at most 48 kHz, whole.
"""
import os
import re

import numpy as np

BASE_BANK = 155                 # gwk's (the Zombie kind's character): Cowboy9's battle cries, hurts, deaths ...
NAME = "Zombie voice"
# The bank holds 9 voice samples (keys 13-21: on the PS2 its only waves; its deaths and big hurts are STREAMS of the
# stream files). The new bank's list points dying (code 3) and the big hurts (2, 10) at its own samples instead, so
# each key carries one of the user's sounds on both consoles.
# (2026-12-24, the user: "their taunting lines also don't seem to play at all" -- the 9 keys held battle cries, hurts
# and deaths only: the taunt and amb folders never went in, and the "taunt" code played a battle cry. Now 2 taunts, an
# ambient growl, a sprint growl, an attack cry, 2 hurts, 2 deaths; the walking growl its own code (50, the idle), the
# running one 51, a foot shot the leg hurt (10).)
SPLITS = {13: "attack", 14: "sprint", 15: "taunt", 16: "death", 17: "pain", 18: "pain", 19: "amb", 20: "death",
          21: "taunt"}
FALLBACK = {"sprint": "attack", "attack": "sprint", "death": "pain", "pain": "death", "taunt": "behind",
            "behind": "attack", "amb": "behind"}
REPOINT = {0: (13,), 1: (17, 18), 2: (17, 18), 10: (17, 18), 3: (16, 20), 4: (15, 21), 9: (17, 18),
           50: (19,), 51: (14,), 52: (19,)}
# each voice moment of a zombie kind and the bank code it plays (survival.VOICE_EVENTS)
EVENT_CODES = (("spawn", 0), ("hurt", 1), ("foot", 10), ("death", 3), ("idle", 52), ("ambient", 50), ("sprint", 51), ("near", 4),
               ("taunt", 4), ("attack", 0), ("window", 4), ("burn", 9))


def wavs(folder):
    """{group: [path]} the folder's WAVs by the top sub-folder they are in, sorted."""
    out = {}
    for top in sorted(os.listdir(folder)):
        p = os.path.join(folder, top)
        if not os.path.isdir(p):
            continue
        files = []
        for root, _dirs, names in os.walk(p):
            files += [os.path.join(root, n) for n in names if n.lower().endswith(".wav")]
        if files:
            out[top.lower()] = sorted(files)
    return out


def _rows(csv_text, platform):
    """[(code, name, prg, split)] a bank list's rows of one platform."""
    out = []
    for line in csv_text.splitlines():
        c = [x.strip() for x in line.split(",")]
        if len(c) < 17 or not c[0] or c[0].startswith("#") or c[0].upper() in ("SAMPLES", "MAXCODE"):
            continue
        if not any(x.upper() == platform for x in c[15:]):
            continue
        try:
            out.append((int(c[1]), c[0], int(c[3] or 0), int(c[4] or 0)))
        except ValueError:
            continue
    return out


def _pick(groups, group, used):
    """The next WAV of a group (each in turn), or of its fallback group."""
    for g in (group, FALLBACK.get(group)):
        files = groups.get(g) or []
        if files:
            k = used.get(g, 0)
            used[g] = k + 1
            return files[k % len(files)]
    return None


def repoint(csv_text):
    """The bank's list with dying / the big hurts / laugh / burning played from its own samples (REPOINT), not streams:
    the Split (5th) column set, the Stream (14th) 0."""
    out, seen = [], {}
    for line in csv_text.split("\n"):
        c = line.rstrip("\r").split(",")
        try:
            code = int(c[1]) if len(c) >= 17 and c[0] and not c[0].startswith("#") else None
        except ValueError:
            code = None
        if code in REPOINT:
            plat = ",".join(c[15:]).upper()
            k = seen.get((code, "X" if "XBOX" in plat else "P"), 0)
            seen[(code, "X" if "XBOX" in plat else "P")] = k + 1
            c[4] = str(REPOINT[code][k % len(REPOINT[code])])
            c[13] = "0"
            line = ",".join(c) + ("\r" if line.endswith("\r") else "")
        out.append(line)
    return "\n".join(out)


def ensure_repoint(s):
    """The zombie voice bank's list brought up to REPOINT as a Build starts (2026-12-24, the user: "Zombies aren't
    taunting, I only hear voicelines of them spawning, jumping, attacking and getting hit" -- the walking, running and
    idle codes 50 / 51 / 52 came after the voice was made: still the base bank's streamed lines). -> the bank or None."""
    from . import sndbanks
    from . import doorwork as DW
    try:
        de = sndbanks._de(s)
        bank = next((b for b, v in sndbanks.made(de).items() if v.get("name") == NAME), None)
    except Exception:                                           # noqa: BLE001
        return None
    if bank is None:
        return None
    csv = (DW._read(s, "SWAT.DAT", "snd_%d.csv" % bank) or b"").decode("latin-1")
    if not csv:
        return None
    csv2 = repoint(csv)
    if csv2 == csv:
        return None
    DW._put(s, "SWAT.DAT", "snd_%d.csv" % bank, csv2.encode("latin-1"), "snd_%d.csv: the zombie voice's walking, running "
            "and idle lines" % bank, "zombie_voice")
    return bank


def _pcm(path):
    from . import vag
    with open(path, "rb") as fh:
        samples, rate = vag.from_wav(fh.read())
    return np.asarray(samples, np.float64), int(rate)


def run(s, folder, kinds=True):
    """The zombie voice made from folder -> report dict."""
    from . import sndbanks, vag, xsound
    from . import doorwork as DW
    from .studio import _bank_read, _xbox_bank, _xbox_bank_write, _xbox_mod_bank_data, _xbox_bank_files
    if not os.path.isdir(folder):
        raise ValueError("No folder %s" % folder)
    groups = wavs(folder)
    if not groups:
        raise ValueError("No .wav files in the folder's sub-folders (attack, pain, death ...)")
    de = sndbanks._de(s)
    bank = next((b for b, v in sndbanks.made(de).items() if v.get("name") == NAME), None)
    rep = dict(folder=folder, groups={g: len(f) for g, f in groups.items()}, ps2=0, xbox=0, notes=[])
    if bank is None:
        bank = sndbanks.make(s, BASE_BANK, NAME)["bank"]
        rep["made"] = True
    rep["bank"] = bank
    csv = (DW._read(s, "SWAT.DAT", "snd_%d.csv" % bank) or b"").decode("latin-1")
    if not csv:
        raise ValueError("Bank %d has no list of sounds" % bank)

    csv2 = repoint(csv)
    if csv2 != csv:
        DW._put(s, "SWAT.DAT", "snd_%d.csv" % bank, csv2.encode("latin-1"), "snd_%d.csv: the zombie voice's sounds"
                % bank, "zombie_voice")
    # ---- PS2: each take in place
    name = "snd_%d.bd" % bank
    try:
        bd = _bank_read(s, "BANKS.DAT", name)
        hd = _bank_read(s, "BANKS.DAT", "snd_%d.hd" % bank)
        snds = vag.sounds_with_rates(bd, hd)
        keys, waves = vag.key_sets(hd), vag.set_waves(hd)
        out = bytearray(bd)
        used = {}
        for split, group in sorted(SPLITS.items()):
            sset = keys.get((0, split))
            ws = waves[sset] if sset is not None and sset < len(waves) else []
            if not ws or ws[0] >= len(snds):
                rep["notes"].append("PS2 key %d: no sample" % split)
                continue
            idx = ws[0]
            path = _pick(groups, group, used)
            if not path:
                continue
            a, rate = _pcm(path)
            plays = int(snds[idx]["rate"] or 22050)
            if rate != plays:
                a = xsound.resample(a, rate, plays)
            slot = snds[idx]["blocks"] * vag.BLOCK
            most = max(28, (slot // vag.BLOCK - 1) * 28)          # 28 samples a 16-byte block, one for the end
            if len(a) > most:
                a = a[:most].copy()
                fade = min(len(a), plays // 50)                    # a 20 ms fade where it is cut
                a[-fade:] *= np.linspace(1.0, 0.0, fade)
            enc = vag.encode([int(x) for x in np.clip(a, -32768, 32767)])
            if len(enc) > slot:
                rep["notes"].append("PS2 key %d: did not fit" % split)
                continue
            off = snds[idx]["offset"]
            out[off:off + len(enc)] = enc
            pad = off + len(enc)
            while pad + vag.BLOCK <= off + slot:
                blk = bytearray(vag.BLOCK)
                blk[1] = vag.FLAG_END
                out[pad:pad + vag.BLOCK] = blk
                pad += vag.BLOCK
            rep["ps2"] += 1
        if rep["ps2"]:
            s.write("BANKS.DAT", name, bytes(out), "%s: the zombie voice (%s)" % (name, os.path.basename(folder)))
    except Exception as ex:                                     # noqa: BLE001
        rep["notes"].append("PS2 not done: %s" % ex)

    # ---- Xbox: the splits of the bank's Xbox rows
    try:
        xb_bank = _xbox_bank(s, name, mod=True)
        xh, xbd = _xbox_mod_bank_data(s, name) or _xbox_bank_files(s, name)
        have = {sp["lo"] for sp in xb_bank.splits}
        new, used = {}, {}
        for split, group in sorted(SPLITS.items()):
            if split not in have:
                rep["notes"].append("Xbox key %d: no sound" % split)
                continue
            path = _pick(groups, group, used)
            if not path:
                continue
            a, rate = _pcm(path)
            if rate > 48000:
                a, rate = xsound.resample(a, rate, 48000), 48000
            new[split] = (a, rate)
        if new:
            nh, nb = xsound.replace_splits(xh, xbd, new)
            _xbox_bank_write(s, name, nh, nb, "%s: the zombie voice" % name)
            rep["xbox"] = len(new)
    except Exception as ex:                                     # noqa: BLE001
        rep["notes"].append("Xbox not done: %s" % ex)

    # ---- the zombie kinds get the bank
    if kinds:
        from . import survival as SV
        de_ = SV._de(s)
        d = SV.load(de_)
        n = 0
        for m in d.get("modes") or []:
            sv = m.get("survival")
            if m.get("base") != "survival" or not isinstance(sv, dict):
                continue
            for e in sv.get("enemies") or []:
                if not (SV.AI.get(e.get("ai")) or {}).get("melee"):
                    continue
                v = dict(e.get("voice") or {})
                # (2026-12-23: the moments that come again too -- growls walking / running / swinging, the laugh's
                # slot near a player and at a window, burning on fire; the bank holds the 9 sounds above)
                for event, code in EVENT_CODES:   # (one bank a kind: others' lines out,
                    keep = [x for x in v.get(event) or []                          # the stream lines kept)
                            if not (isinstance(x, dict) and x.get("bank") not in (None, ""))]
                    v[event] = keep + [dict(bank=bank, code=code, caption="Zombie voice %d" % code)]
                e["voice"] = v
                n += 1
        SV.save(de_, d)
        rep["kinds"] = n
    return rep


def post_zombie_voice(handler, s, body):
    try:
        return dict(ok=True, **run(s, str(body.get("folder") or "").strip().strip('"'), bool(body.get("kinds", True))))
    except Exception as ex:                                     # noqa: BLE001
        return dict(ok=False, error_text=str(ex))
