"""The Studio without a PS2 disc (2027-01-01, the user: "people who only have Xbox or PS2 versions don't need the other").

Every tab reads the unedited game through one clean PS2 disc (Studio.vanilla), and with Game: Xbox picked nothing else of
the PS2 is needed: edits go to the mods folder, the build goes into the recomp. So somebody with only the Xbox game gets
a clean disc made from it, once: an ISO with the Xbox game's archives under the PS2's names, every file in the PS2's
format (modconvert, as an Xbox level or model is converted to look at). The Xbox build then leaves out what is the same
as this disc, as it does with the PS2's own, and converts the rest back over the Xbox game's own files.

What the disc does not have: the PS2's program, its movies and its voice streams (Media shows the Xbox's own). It is not
a playable disc and never leaves the PC: it is the user's own game files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import sys
import time
import zlib

from . import dave as D

NAME = 'RDR_FROM_XBOX.iso'
VERSION = 1                                     # a disc of an older one is made again
VOLUME = 'RDR_FROM_XBOX'
NEED = ('swat.dat', 'front.dat', 'banks.dat')
GROUPS = ('lvls_m2', 'lvls_m4', 'lvls_sng')
SECTOR = 2048
# the Xbox's own sound banks and the voice streams stay out: Media > Audio reads them from the Xbox game itself
LEAVE = ('.xbd', '.xhd')


class Stopped(Exception):
    pass


def _lib():
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dataeditor_lib')
    if here not in sys.path:
        sys.path.insert(0, here)
    import modconvert
    return modconvert


def archives(folder):
    """{'SWAT.DAT': path, 'LVLS_M2/FORT2.DAT': path ...} of an Xbox game folder (the recomp's assets)."""
    out = {}
    if not folder or not os.path.isdir(folder):
        return out
    for f in sorted(os.listdir(folder)):
        p = os.path.join(folder, f)
        if os.path.isdir(p) and f.lower() in GROUPS:
            for g in sorted(os.listdir(p)):
                if g.lower().endswith('.dat'):
                    out['%s/%s' % (f.upper(), g.upper())] = os.path.join(p, g)
        elif f.lower().endswith('.dat') and not f.lower().startswith('stream'):
            out[f.upper()] = p
    return out


def problem(folder):
    """What is wrong with an Xbox game folder, in words, or ''."""
    have = archives(folder)
    gone = [n for n in NEED if n.upper() not in have]
    if gone:
        return ('%s has no %s: it is not the folder with the Xbox game\'s files (swat.dat, front.dat, the lvls_ folders).'
                % (folder or 'That folder', gone[0]))
    if not any(k.startswith('LVLS_SNG/') for k in have):
        return '%s has no lvls_sng folder: the game\'s files are not complete there.' % folder
    return ''


def stamp(folder):
    """Changes when the Xbox files the disc was made from do."""
    h = hashlib.sha1(b'%d' % VERSION)
    for k, p in sorted(archives(folder).items()):
        st = os.stat(p)
        h.update(('%s %d\n' % (k, st.st_size)).encode())
    return h.hexdigest()


def info(iso):
    """What a stand-in disc says of itself ({'from', 'stamp', 'version'}), or None for any other file."""
    try:
        with open(iso + '.json', encoding='utf-8') as f:
            d = json.load(f)
        with open(iso, 'rb') as f:
            f.seek(16 * SECTOR + 40)
            if f.read(32).decode('latin-1').strip() != VOLUME:
                return None
        return d
    except (OSError, ValueError):
        return None


def is_stand_in(iso):
    try:
        with open(iso, 'rb') as f:
            f.seek(16 * SECTOR + 40)
            return f.read(32).decode('latin-1').strip() == VOLUME
    except OSError:
        return False


class _XboxFiles:
    """What the converters ask a game for: a file by its name, from any archive (skeletons, name lists)."""

    def __init__(self, daves):
        self.daves = daves
        self.where = {}
        for k, d in sorted(daves.items(), key=lambda kv: (kv[0].count('/'), kv[0])):
            for e in d:
                self.where.setdefault(e.name.lower(), (k, e))

    def find(self, name, prefer=()):
        for a in prefer:
            try:
                return a, self.daves[a].read(name)
            except KeyError:
                pass
        at = self.where.get(name.lower())
        return (at[0], self.daves[at[0]].read(at[1])) if at else (None, None)


class _Archive:
    """An archive written entry by entry (payloads already packed), laid out as dave._emit does."""

    def __init__(self, f, magic, names):
        self.f, self.magic = f, magic
        if magic == 'DAVE':
            self.names = sorted(names, key=str.lower)
            block, where = bytearray(), {}
            for nm in sorted(names, key=lambda n: (n.rsplit('.', 1)[-1].lower() if '.' in n else '', n.lower())):
                where[nm] = len(block)
                block += nm.encode('ascii') + b'\0'
            offs = [where[n] for n in self.names]
        else:
            self.names = sorted(names, key=lambda n: [D.CHARS.find(c) for c in n.lower()])
            block, offs, prev, run = bytearray(), [], '', 0
            for nm in self.names:
                offs.append(len(block))
                enc = D.encode_packed_name_shared(nm, prev) if run < D.MAX_SHARED_RUN else D.encode_packed_name(nm)
                run = run + 1 if (enc[0] & 0x3F) >= 0x38 else 0
                block += enc
                prev = nm.lower()
        self.offs, self.block = offs, block
        self.start = f.tell()
        self.info = -(-len(self.names) * 16 // SECTOR) * SECTOR
        self.nsize = -(-len(block) // SECTOR) * SECTOR
        self.at = SECTOR + self.info + self.nsize
        self.toc = bytearray()
        f.seek(self.start + self.at)

    def put(self, k, payload, full):
        self.toc += struct.pack('<IIII', self.offs[k], self.at, full, len(payload))
        self.f.write(payload)
        pad = -len(payload) % SECTOR
        self.f.write(bytes(pad))
        self.at += len(payload) + pad

    def close(self):
        self.f.seek(self.start)
        self.f.write(struct.pack('<4sIII', self.magic.encode(), len(self.names), self.info, self.nsize))
        self.f.seek(self.start + SECTOR)
        self.f.write(self.toc)
        self.f.seek(self.start + SECTOR + self.info)
        self.f.write(self.block)
        self.f.seek(self.start + self.at)
        return self.at


def _iso_heads(f, files, total):
    """The ISO's descriptors and directories, written last: files {path: (sector, size)}."""
    def both(n, c):
        return struct.pack('<' + c, n) + struct.pack('>' + c, n)

    def rec(name, lba, size, folder):
        r = (b'\0' + both(lba, 'I') + both(size, 'I') + bytes(7) + bytes([2 if folder else 0, 0, 0]) + both(1, 'H')
             + bytes([len(name)]) + name)
        r += bytes(len(r) + 1 & 1)
        return bytes([len(r) + 1]) + r
    dirs = {'': []}
    for p in files:
        d = p.rpartition('/')[0]
        if d and d not in dirs:
            dirs[d] = []
            dirs[''].append(d)
        dirs[d].append(p)
    at = {d: 20 + 2 * i for i, d in enumerate(dirs)}        # two sectors each (a directory of 35 levels is 1.7 KB)
    for d, kids in dirs.items():
        out, room = bytearray(), SECTOR
        for r in [rec(b'\0', at[d], 2 * SECTOR, True), rec(b'\1', 20, 2 * SECTOR, True)] + [
                rec(k.encode(), at[k], 2 * SECTOR, True) if k in dirs else
                rec(k.rpartition('/')[2].encode() + b';1', files[k][0], files[k][1], False) for k in sorted(kids)]:
            if len(r) > room:                               # a record never crosses a sector
                out += bytes(room)
                room = SECTOR
            out += r
            room -= len(r)
        if len(out) > 2 * SECTOR:
            raise ValueError('too many files in %s' % (d or 'the disc'))
        f.seek(at[d] * SECTOR)
        f.write(out + bytes(2 * SECTOR - len(out)))
    pvd = bytearray(SECTOR)
    pvd[0:7], pvd[8:40], pvd[40:72] = b'\1CD001\1', b'PLAYSTATION'.ljust(32), VOLUME.encode().ljust(32)
    pvd[80:88], pvd[120:124], pvd[124:128], pvd[128:132] = both(total, 'I'), both(1, 'H'), both(1, 'H'), both(SECTOR, 'H')
    r = rec(b'\0', 20, 2 * SECTOR, True)
    pvd[156:156 + len(r)] = r
    f.seek(16 * SECTOR)
    f.write(pvd)
    f.write(b'\xffCD001\1' + bytes(SECTOR - 7))


FIRST = 40                                                  # the first file's sector (directories are in front of it)


class Maker:
    """One run: what was converted once is kept for the archives after it (most files are in many)."""

    def __init__(self, folder, log=None, stop=None):
        self.MC = _lib()
        self.log = log or (lambda m: None)
        self.stop = stop or (lambda: False)
        self.tick = lambda part: None                       # how far into the archive (0..1)
        self.src = archives(folder)
        self.daves = {k: D.Dave(D.FileBacking(p), label=k) for k, p in self.src.items()}
        self.files = _XboxFiles(self.daves)
        self.games = [self.files]
        self.kept = {}                                      # (raw sha1, ext, name when it matters) -> packed payload
        self.notes, self.spent, self.counts = [], {}, {}

    def close(self):
        for d in self.daves.values():
            try:
                d.backing.close()
            except Exception:                               # noqa: BLE001
                pass

    # ---- one file
    def convert(self, arc, name, data, passes):
        """An Xbox file's bytes as the PS2's -> bytes (None: left out)."""
        MC = self.MC
        low = name.lower()
        stem, ext = os.path.splitext(low)
        if ext == '.xtex':
            return self.texture(data)
        if ext == '.xmod':
            return MC.convert_model(data, name, False, {}, self.games, self.notes)
        if ext == '.xznes':
            text = MC.renumber_zone(data.decode('latin-1'), MC._Same(), True, False)
            return MC.add_pass_nodes(text, passes).encode('latin-1')
        if ext == '.bnds':
            return re.sub(r'(resourceIndex\s+)(-?\d+)(\s*resourceIndexXbox\s+)(-?\d+)',
                          lambda m: f'{m[1]}{m[4] if int(m[4]) > 0 else m[2]}{m[3]}{m[4]}',
                          data.decode('latin-1')).encode('latin-1')
        if ext in MC.TEXT_FORMATS:
            return MC.text_to_ps2(data, ext)[0]
        return data

    def texture(self, data):
        """The Xbox's compressed textures in full colour: nothing is lost, and the whole game takes seconds (256
        colours, as the PS2 itself needs, took half an hour). A palette texture is the same on both games."""
        from rdrformats import tex
        t = tex.read(data)
        if self.MC.shared_format(t):
            return data
        return tex.encode(t.mips[0], tex.RGBA8888, mips=len(t.mips) > 1, flags=t.flags, platform='ps2')

    def bundle(self, arc, name, data):
        """(.rsc, .rnt) of a character bundle."""
        stem = name[:-5]
        try:
            names = self.daves[arc].read(stem + '.xrnt')
        except KeyError:
            names = self.files.find(stem + '.xrnt')[1]
        if names is None:
            return self.MC.repack_ps2(data), None
        return self.MC.convert_bundle(data, names, stem, False, {}, self.games, self.notes)

    @staticmethod
    def _pack(b):
        c = zlib.compressobj(4, zlib.DEFLATED, -15)
        p = c.compress(b) + c.flush()
        return (p if len(p) < len(b) else bytes(b)), len(b)

    # ---- one archive
    def archive(self, arc, f):
        MC = self.MC
        src = self.daves[arc]
        entries = {e.name.lower(): e for e in src if not e.name.endswith('/')}
        plan = {}                                           # the PS2 name -> what makes it
        for low, e in entries.items():
            ext = os.path.splitext(low)[1]
            if ext in LEAVE:
                continue
            out = MC.target_name(low, False)
            if out != low or out not in plan:               # both a .tex and its .xtex: the one the Xbox reads
                plan[out] = low
        magic = 'DAVE' if arc == 'BANKS.DAT' else 'Dave'
        lvl = 'lvl_' + os.path.basename(arc)[:-4].lower() if '/' in arc else None
        passes, made = {}, {}
        models = sum(1 for low in plan.values() if low.endswith('.xrsc')) or 1
        did = 0
        # the level bundles first: the zones need the numbers of the meshes added to them
        for out, low in sorted(plan.items()):
            if low.endswith('.xrsc'):
                t = time.perf_counter()
                raw = src.read(entries[low])
                key = (hashlib.sha1(raw).digest(), low)
                if key not in self.kept:
                    try:
                        if low.startswith('lvl_'):
                            got = {}
                            b = (MC.convert_level_xonly(raw, self.notes, low[:-5], None, got) if low[:-5] == lvl or
                                 self._has_level(raw) else MC.repack_ps2(raw))
                            self.kept[key] = (self._pack(b), None, got)
                        else:
                            b, nm = self.bundle(arc, low, raw)
                            self.kept[key] = (self._pack(b), nm and self._pack(nm), {})
                    except Exception as ex:                 # noqa: BLE001 -- one file does not stop the rest
                        self.notes.append('%s/%s: not converted (%s: %s)' % (arc, low, type(ex).__name__, ex))
                        self.kept[key] = (None, None, {})
                b, nm, got = self.kept[key]
                made[out] = b
                if nm:
                    made[low[:-5] + '.rnt'] = nm
                if low[:-5] == lvl:
                    passes = got
                self._time('.xrsc', t)
                if self.stop():
                    raise Stopped()
                did += 1
                if did % 25 == 0:                           # (swat.dat: half the archive's time is its models)
                    self.tick(0.5 * did / models)
        names = [n for n in plan if made.get(n, 1) is not None]
        for n in made:                                      # a name list its bundle brought, with none in this archive
            if made[n] is not None and n not in plan:
                names.append(n)
        w = _Archive(f, magic, names)
        for k, n in enumerate(w.names):
            if k % 256 == 0:
                if self.stop():
                    raise Stopped()
                self.tick(0.5 + 0.5 * k / max(1, len(w.names)))
            if n in made:
                w.put(k, *made[n])
                continue
            low = plan[n]
            e = entries[low]
            ext = os.path.splitext(low)[1]
            if ext not in MC.BACK and ext != '.bnds':       # the same on both games: as it lies in the archive
                w.put(k, src.raw(e), e.size_full)
                continue
            t = time.perf_counter()
            raw = src.read(e)
            key = (hashlib.sha1(raw).digest(), ext, low if ext == '.xmod' else '', repr(passes) if ext == '.xznes' else '')
            if key not in self.kept:
                try:
                    self.kept[key] = self._pack(self.convert(arc, low, raw, passes))
                except Exception as ex:                     # noqa: BLE001
                    self.notes.append('%s/%s: not converted (%s: %s): as the Xbox has it' % (arc, low, type(ex).__name__, ex))
                    self.kept[key] = self._pack(raw)
            w.put(k, *self.kept[key])
            self._time(ext, t)
        return w.close()

    def _has_level(self, raw):
        return b'BND0' in raw or b'MOD0' in raw

    def _time(self, ext, t):
        self.spent[ext] = self.spent.get(ext, 0) + time.perf_counter() - t
        self.counts[ext] = self.counts.get(ext, 0) + 1


def make(folder, iso, progress=None, stop=None, log=None, only=None):
    """The clean disc from an Xbox game folder. progress(part 0..1, text). -> the notes."""
    bad = problem(folder)
    if bad:
        raise ValueError(bad)
    progress = progress or (lambda p, t: None)
    m = Maker(folder, log, stop)
    part = iso + '.part'
    try:
        os.makedirs(os.path.dirname(os.path.abspath(iso)), exist_ok=True)
        todo = [a for a in m.src if only is None or a in only]
        size = {a: os.path.getsize(m.src[a]) for a in todo}
        total, done, files, t0 = sum(size.values()) or 1, 0, {}, time.time()
        with open(part, 'w+b') as f:
            f.write(bytes(FIRST * SECTOR))
            for a in todo:
                progress(done / total, a)
                m.tick = lambda part, done=done, a=a: progress((done + part * size[a]) / total, a)
                at = f.tell()
                f_size = m.archive(a, f)
                files[a] = (at // SECTOR, f_size)
                done += size[a]
            end = f.tell() // SECTOR
            _iso_heads(f, files, end)
        if only is None:
            with open(iso + '.json', 'w', encoding='utf-8') as f:
                json.dump({'from': os.path.abspath(folder), 'stamp': stamp(folder), 'version': VERSION,
                           'seconds': round(time.time() - t0), 'notes': m.notes[:400]}, f, indent=1)
        os.replace(part, iso)
        progress(1.0, 'done')
        return m
    finally:
        m.close()
        if os.path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass


# ---- a mod made on the other kind of Studio (the PS2 disc's numbers and values / the Xbox game's)
# A shipped level's zone files name its models by their number in the level's bundle, and the two games number them
# differently. New levels bring their own bundle and are the same everywhere.

_NUM = re.compile(r'(resourceIndex\s+)(-?\d+)(\s*resourceIndexXbox\s+)(-?\d+)')
AIM = 'AimRampOnGGun'                                       # data.plyr: the Xbox game's own block, missing on the PS2
AIM_RATE = ('0.989992', '0.600000')                         # ... and VFineLogZone2 as each game ships it


def _nodes(text):
    """{node name: its model's number} of a zone file with the PS2's column (a mod's; the disc's)."""
    return {m[2]: int(m[4]) for m in _lib().ZONE_RE.finditer(text) if int(m[4]) > 0}


def _plyr(text, to_xbox, stock):
    """data.plyr between the two: the gatling gun's own aiming put in from the Xbox's file / taken out."""
    block = r'(?ms)^[ \t]*%s \{.*?^[ \t]*\}[ \t]*\r?\n'
    has = re.search(block % AIM, text)
    if to_xbox == bool(has):
        return text
    if not to_xbox:
        text = text[:has.start()] + text[has.end():]
        return re.sub(r'(VFineLogZone2\s+)%s' % re.escape(AIM_RATE[1]), r'\g<1>' + AIM_RATE[0], text)
    own = re.search(block % AIM, stock)
    text = re.sub(r'(VFineLogZone2\s+)%s' % re.escape(AIM_RATE[0]), r'\g<1>' + AIM_RATE[1], text)
    before = [m for m in re.finditer(block % r'\w+', stock[:own.start()])] if own else []
    after = before and re.search(block % re.escape(before[-1][0].split()[0]), text)
    return text[:after.end()] + own[0] + text[after.end():] if after else text


def rebase(mods, vanilla, to_xbox, only=None):
    """The mods folder's files of shipped levels, made on the other kind of Studio, given this one's numbers. vanilla:
    this Studio's unedited disc; only: the files that came in ('lvls_m2/fort2.dat/lvl_fort2_house.znes' ...).
    -> (files changed, [level folders with models of their own, which cannot be moved over])"""
    have = {a.upper() for a in vanilla.archives()}
    done, stuck = 0, []

    def text_of(path):
        with open(path, 'rb') as f:
            return f.read().decode('latin-1')

    def put(path, text, was):
        if text == was:
            return 0
        with open(path, 'wb') as f:
            f.write(text.encode('latin-1'))
        return 1

    for group in ('',) + tuple(GROUPS):
        top = os.path.join(mods, group) if group else mods
        for d in sorted(os.listdir(top)) if os.path.isdir(top) else ():
            folder, rel = os.path.join(top, d), (group + '/' + d if group else d).lower()
            if not os.path.isdir(folder) or not (d.lower().endswith('.dat') or d.lower() == 'master'):
                continue
            files = {f.lower(): os.path.join(folder, f) for f in os.listdir(folder)
                     if only is None or rel + '/' + f.lower() in only}
            arc = vanilla.archive(rel.upper()) if rel.upper() in have else None
            stock = {e.name.lower(): e for e in arc} if arc is not None else {}
            if 'data.plyr' in files:
                at = rel.upper() if 'data.plyr' in stock else (vanilla.locate('data.plyr') or [''])[0]
                if at:
                    was = text_of(files['data.plyr'])
                    done += put(files['data.plyr'], _plyr(was, to_xbox, vanilla.read(at, 'data.plyr').decode('latin-1')), was)
            if not group or arc is None:
                continue
            stem = 'lvl_' + d.lower()[:-4]
            if stem + '.rsc' in files and stem + '.xrsc' not in files:
                stuck.append(rel)
                continue
            texts = {n: text_of(p) for n, p in files.items() if n in stock and n.endswith(('.znes', '.bnds'))}
            # an archive may hold more than one level, each with numbers of its own (the bar fight's theater)
            stems = sorted((n[:-4] for n in stock if n.endswith('.rsc') and n.startswith('lvl_')), key=len, reverse=True)
            names, number = {}, {}                          # the mod's number -> this game's, by the nodes' names
            for n, t in texts.items():
                if n.endswith('.znes'):
                    here = names[n] = _nodes(arc.read(stock[n]).decode('latin-1'))
                    of = number.setdefault(next((s for s in stems if n.startswith(s)), ''), {})
                    for name, k in _nodes(t).items():
                        if name in here:
                            of.setdefault(k, here[name])
            for n, t in texts.items():
                if n.endswith('.znes'):
                    of = number[next((s for s in stems if n.startswith(s)), '')]
                    new = _lib().ZONE_RE.sub(lambda m: m[1] + str(names[n].get(m[2], of.get(int(m[4]), int(m[4]))))
                                             + m[5] + m[6] if int(m[4]) > 0 else m[0], t)
                else:                                       # (a bounds file has both games' numbers)
                    own = [(m[2], int(m[4])) for m in _NUM.finditer(arc.read(stock[n]).decode('latin-1'))]
                    back = {x: k for k, x in own}
                    if len(own) == len(_NUM.findall(t)):    # as many as shipped: the same ones, in their order
                        # (one level's Xbox column on the PS2 disc is an older build's)
                        it = iter(own)
                        new = _NUM.sub(lambda m: m[1] + next(it)[0] + m[3] + m[4], t)
                    else:
                        new = _NUM.sub(lambda m: m[1] + ((m[4] if int(m[4]) > 0 else m[2]) if to_xbox
                                                         else back.get(int(m[4]), m[2])) + m[3] + m[4], t)
                done += put(files[n], new, t)
    return done, stuck
