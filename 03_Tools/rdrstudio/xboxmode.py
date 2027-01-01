"""The Studio's Xbox side: one mod, both games.

The Data Editor's mods folder is the mod. On the PS2 the build packs it into the working disc. On the Xbox the game is
the recompiled RDR.exe, which reads loose files from the mods folder beside it: a file there replaces the game's file
of that NAME wherever the game would find it (any archive), or adds one (src/game/mods.cpp). So the Xbox build writes
the mod's files, made the Xbox's, into <exe folder>/mods/RDR Modding Studio/ -- a folder the Studio owns and writes
again on every build (nothing else in the mods folder is touched).

Which bytes go there, file by file:
  - an Xbox file the mod brought in (an imported Xbox .dat's .xrsc / .xtex / .xbd ...) goes as it is, unless its PS2
    copy beside it was changed after the Studio made it (cache/xbox_made.json stamps every PS2 copy the Studio makes
    from an Xbox file) -- then the PS2 copy is the mod and is converted back;
  - a PS2 file the same as the PS2 game's own (or, in an archive the PS2 disc has not, the PS2 base map's copy the
    Studio laid in) is not a mod: the Xbox game uses its own;
  - every other file is converted to the Xbox's (modconvert.convert: textures, models, bundles, levels, zones, text
    merged over the Xbox's own ...);
  - a result the same as the Xbox game's own file is left out.
Matching by name alone has one catch: a file of a name other archives have would be replaced in all of them (each
level's data.plyr: the same in all 64 on the Xbox disc). A level archive with such a file, or a shared one (swat.dat,
front.dat) whose other copies differ, goes as a whole archive instead (the Xbox game's copy with the mod's files in it), under its own
name -- as does an archive the Xbox game has not.

Settings: data_editor/xbox_game.json {"platform": "ps2" | "xbox", "exe": ".../RDR.exe"}. The Xbox game's unedited
files come from the Xbox reference (Settings: the Xbox game), else the recomp's assets folder.
"""
from __future__ import annotations

import filecmp
import struct
import json
import os
import re
import shutil
import subprocess
import time

OUT_NAME = 'RDR Modding Studio'           # the Studio's folder in the recomp's mods folder
XBOX_FILES = ('.xrsc', '.xrnt', '.xznes', '.xtex', '.xmod', '.xck', '.xfilm', '.xhud', '.xlsh', '.xshadows', '.xmmb',
              '.xflares', '.xrain', '.xalpha', '.xbd', '.xhd', '.xstm')
# .xstm: a stream (voice / music) replaced with Game: Xbox picked, kept as mods/streams.dat/<name>.xstm -- the PS2 build
# leaves it out; the Xbox build writes it into its slot in stream0..4.dat (_patch_streams), as the PS2 one is written
# into STREAMS.DAT (2026-11-30)


def default_exe():
    for p in (os.path.join(os.path.expanduser('~'), 'Desktop', 'RDR.exe', 'RDR.exe'),
              os.path.join(os.path.expanduser('~'), 'Desktop', 'RDR', 'RDR.exe')):
        if os.path.isfile(p):
            return p
    return ''


XRSC_LIMIT = 4_200_000  # bytes: the largest shipped Xbox level bundle is 4.06 MB (lvl_shernite)


_RUNNING_CACHE = {}   # exe -> (when, running): Xbox.running kept 5 s


class Xbox:
    def __init__(self, de):
        from .dataeditor_more import more
        self.de = de
        self.mx = more(de)

    # ------------------------------------------------------------------ settings
    def _path(self):
        return os.path.join(self.de.home, 'xbox_game.json')

    def _read(self):
        try:
            return json.load(open(self._path(), encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def state(self):
        s = self._read()
        exe = s.get('exe') or default_exe()
        ref = self.mx.xbox_ref_folders()
        assets = self.assets_dir(s, exe)
        # the backup of the unedited game files: one set (a backup the user has already, 2026-11-24), else
        # "unedited assets" beside the game files
        backup = s.get('backup') or self.backup_dir(assets)
        only = bool(getattr(self.de.s, 'xbox_only', False))      # no PS2 game set up: always the Xbox one
        return {'platform': 'xbox' if only else s.get('platform') if s.get('platform') in ('ps2', 'xbox') else 'ps2',
                'ps2_missing': only,
                'exe': exe, 'exe_ok': bool(exe and os.path.isfile(exe)),
                'out': self.out_dir(exe) if exe else '',
                'reference': ref[0] if ref else '',
                'assets': assets, 'assets_ok': bool(assets and os.path.isdir(assets)),
                'backup': backup, 'backup_exists': bool(backup and os.path.isdir(backup)),
                'backup_set': bool(s.get('backup')),
                'backup_asked': bool(s.get('backup_asked')),
                'running': self.running(exe)}

    def reset(self, clear_mods=True, save=True, save_name=None, include_new=True):
        """Reset to stock on the Xbox side: the recomp's game files put back as "unedited assets" has them (a file
        that differs copied back, one the backup has not to the Recycle Bin) and the Studio's own folder in the
        recomp's mods folder taken out; with clear_mods the Data Editor's mod files go too, kept as a Saved Mod (as
        the PS2 side's reset does). A Data Editor job. -> {saved, cleared, copied, removed}."""
        from .dataeditor_more import recycle
        log = self.de._log
        st = self.state()
        src, dst = st['backup'], st['assets']
        if not st['backup_exists']:
            raise ValueError('There is no backup of the unedited Xbox game files (%s)' % src)
        if self.running(self.state().get('exe')):
            raise ValueError('The Xbox game (RDR.exe) is running: quit it first')
        files = [os.path.relpath(os.path.join(r, f), src) for r, _d, fs in os.walk(src) for f in fs]
        have = {os.path.normcase(r) for r in files}
        log("Reset to stock (Xbox): the recomp's game files from %s" % src)
        copied = 0
        for i, rel in enumerate(files):
            self.de._stop_point('while putting the Xbox game files back')
            a, b = os.path.join(src, rel), os.path.join(dst, rel)
            # the same size is not the same file (an edit can keep it): the contents compared then
            same = os.path.isfile(b) and os.path.getsize(a) == os.path.getsize(b) and filecmp.cmp(a, b, shallow=False)
            if not same:
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(a, b)
                copied += 1
                log('  put back %s' % rel)
        extra = [os.path.join(r, f) for r, _d, fs in os.walk(dst, followlinks=True) for f in fs
                 if os.path.normcase(os.path.relpath(os.path.join(r, f), dst)) not in have]
        if extra:
            recycle(extra)
            log('  %d file(s) the unedited game has not: to the Recycle Bin' % len(extra))
        out = self.out_dir(st['exe']) if st['exe'] else ''
        if out and os.path.isdir(out):
            shutil.rmtree(out)
            log("  the Studio's files taken out of the recomp's mods folder")
        aside = self._put_aside_loose(st['exe'], self.stock_names(src, files)) if st['exe'] else []
        saved, cleared = None, 0
        if clear_mods:
            saved, cleared = self.mx.clear_for_reset(save, save_name, include_new)
            try:                        # the Xbox's own versions of files (Sync edits off) go too
                from .sideonly import XboxLayer
                XboxLayer(self.de).clear()
            except Exception:                                   # noqa: BLE001
                pass
        for rec in (self._record_path(), self._assets_record()):     # nothing of the mod is built in it now
            try:
                os.remove(rec)
            except OSError:
                pass
        log('Done: the Xbox game is as the backup has it (%d file(s) put back).' % copied)
        return {'saved': saved, 'cleared': cleared, 'copied': copied, 'removed': len(extra), 'put_aside': aside}

    @staticmethod
    def stock_names(src, files):
        """Every file name of the unedited Xbox game (lower case, no folder): its loose files and the files inside
        each .dat archive (read from the archive's header only)."""
        import sys
        from .dataeditor import _LIB
        if _LIB not in sys.path:
            sys.path.insert(0, _LIB)
        from ps2build import archive_info   # (top-level: see altlooks.shrink_bundle's note)
        out = {os.path.basename(r).lower() for r in files}
        for rel in files:
            if not rel.lower().endswith('.dat'):
                continue
            try:
                with open(os.path.join(src, rel), 'rb') as f:
                    head = f.read(16)
                    if head[:4] not in (b'DAVE', b'Dave'):
                        continue
                    _c, info, names = struct.unpack_from('<3I', head, 4)
                    f.seek(0)
                    data = f.read(0x800 + info + names)
                out.update(n.replace('\\', '/').rsplit('/', 1)[-1].lower() for n in archive_info(data)[0])
            except (OSError, ValueError, struct.error):
                continue
        return out

    def _put_aside_loose(self, exe, stock_names):
        """Loose files in the recomp's mods folder (outside the Studio's own folder) replace the game file of the
        same name in every level -- an old hand-made level override stays in game after a reset otherwise
        (2026-12-06: lvl_tomb.xrsc kept a cube in tomb5). Those whose name is a stock game file are moved to
        "mods_put_aside\\<date>" beside the mods folder (never deleted); new content (a custom character's own
        files) has names the game has not and is left. -> [relative paths moved]."""
        import time
        log = self.de._log
        mods = os.path.join(os.path.dirname(exe), 'mods')
        own = os.path.normcase(os.path.normpath(self.out_dir(exe)))
        if not os.path.isdir(mods):
            return []
        moved, kept = [], []
        dest = os.path.join(os.path.dirname(exe), 'mods_put_aside', time.strftime('%Y-%m-%d_%H%M%S'))
        for r, ds, fs in os.walk(mods):
            ds[:] = [d for d in ds if os.path.normcase(os.path.normpath(os.path.join(r, d))) != own]
            for f in fs:
                rel = os.path.relpath(os.path.join(r, f), mods)
                if f.lower() not in stock_names:
                    kept.append(rel)
                    continue
                out = os.path.join(dest, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                shutil.move(os.path.join(r, f), out)
                moved.append(rel)
                log('  loose mod file %s replaces a game file: moved to %s' % (rel, os.path.dirname(out)))
        if kept:
            log("  left in the recomp's mods folder (new files, not stock ones): %s"
                % ', '.join(kept[:8]) + (' ...' if len(kept) > 8 else ''))
        return moved

    @staticmethod
    def backup_dir(assets):
        """Where the unedited Xbox game files are kept: "unedited assets" beside the recomp's assets folder."""
        return os.path.join(os.path.dirname(os.path.normpath(assets)), 'unedited assets') if assets else ''

    def backup(self):
        """The first time the Xbox game is edited: its game files (the recomp's assets) copied, as they are, to
        "unedited assets" beside them -- the Xbox reference too when none is set. A Data Editor job."""
        log = self.de._log
        st = self.state()
        src, dst = st['assets'], st['backup']
        if not st['assets_ok']:
            raise ValueError('The Xbox game files are not set (Settings: Xbox working disc)')
        files = [os.path.join(r, f) for r, _d, fs in os.walk(src, followlinks=True) for f in fs]
        total = sum(os.path.getsize(p) for p in files)
        log('Backing up the Xbox game files: %d files, %.1f GB, %s -> %s' % (len(files), total / 2 ** 30, src, dst))
        done = 0
        for i, p in enumerate(files):
            self.de._stop_point('while backing up the Xbox game files')
            rel = os.path.relpath(p, src)
            out = os.path.join(dst, rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            if not (os.path.isfile(out) and os.path.getsize(out) == os.path.getsize(p)):
                shutil.copy2(p, out)
            done += os.path.getsize(p)
            if i % 25 == 0 or i == len(files) - 1:
                log('  %d%%  %s' % (done * 100 // max(total, 1), rel))
        s = self._read()
        s['backup_asked'] = True
        with open(self._path(), 'w', encoding='utf-8') as f:
            json.dump(s, f, indent=1)
        if not self.mx.xbox_ref_folders():
            self.mx.xbox_ref_set([dst])
            log('It is now the unedited Xbox game the Studio compares mods against (Settings: Xbox game).')
        log('Done: the unedited Xbox game files are in %s' % dst)
        return {'backup': dst}

    @staticmethod
    def assets_dir(s, exe):
        """The Xbox side's "working disc": the recomp's game files (its assets folder, set or beside RDR.exe)."""
        if s.get('assets'):
            return s['assets']
        return os.path.join(os.path.dirname(exe), 'assets') if exe else ''

    # ---- the Xbox game's levels the PS2 disc has not (Coliseum): read from the Xbox side, made the PS2's to show
    def xbox_level_archives(self):
        """{'LVLS_M2/COLSEUM2.DAT': its .dat file}: every level archive of the Xbox game, from its working disc (the
        recomp's assets) and the unedited reference."""
        out = {}
        st = self.state()
        self.shipped_levels = set()                    # the ones the unedited Xbox game has (the reference)
        refs = self.mx.xbox_ref_folders()
        # the new level archives the Studio's own Xbox build wrote are the mods folder's levels, built: not listed
        # again from the recomp's files (left there after a PS2 reset, they showed as custom levels still)
        try:
            built = {a.upper() for a, r in json.load(open(self._assets_record(), encoding='utf-8')).items()
                     if r.get('new')}
        except (OSError, ValueError):
            built = set()
        for root in refs + [st['assets']]:
            if not root or not os.path.isdir(root):
                continue
            for group in ('lvls_m2', 'lvls_m4', 'lvls_sng'):
                for d in (os.path.join(root, group), os.path.join(root, group.upper())):
                    if not os.path.isdir(d):
                        continue
                    for f in os.listdir(d):
                        if f.lower().endswith('.dat') and os.path.isfile(os.path.join(d, f)):
                            arc = ('%s/%s' % (group, f)).upper()
                            if arc in built and root not in refs:
                                continue
                            out.setdefault(arc, os.path.join(d, f))
                            if root in refs:
                                self.shipped_levels.add(arc)
        return out

    def converted_level(self, arc, src):
        """An Xbox level archive (its .dat) made the PS2's in the cache, to look at: its files extracted, the level
        converted where they lie (modconvert.place_foreign_level, as an import does). -> the folder."""
        import modconvert as MC
        from . import dave as D
        group, fname = arc.lower().split('/', 1)
        folder = os.path.join(self.de.cache, 'xbox_levels', group, fname)
        stamp = os.path.join(folder, '.from')
        key = '%s %d %d' % (src, os.path.getsize(src), int(os.path.getmtime(src)))
        try:
            if open(stamp, encoding='utf-8').read() == key:
                return folder
        except OSError:
            pass
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder, exist_ok=True)
        a = D.Dave(D.FileBacking(src))
        for e in a:
            if e.name.endswith('/'):
                continue
            p = os.path.join(folder, *e.name.split('/')[-1:])
            with open(p, 'wb') as f:
                f.write(a.read(e))
        stem = 'lvl_' + fname[:-4]
        MC.place_foreign_level(arc.lower(), folder, None, stem, [], dst=folder)
        with open(stamp, 'w', encoding='utf-8') as f:
            f.write(key)
        return folder

    def converted_folder_level(self, arc, folder):
        """A new level in the mods folder that has only its Xbox bundle (lvl_<name>.xrsc, no .rsc): its files copied
        into the cache and the level made the PS2's there, to look at in the 3D level editor -- the mods folder itself
        is left as it is (nothing converted on the way in). Made again when a file of the folder changes. -> the
        cache folder."""
        import modconvert as MC
        group, fname = arc.lower().split('/', 1)
        out = os.path.join(self.de.cache, 'xbox_levels', 'mods_' + group, fname)
        names = sorted(f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f)))
        key = '|'.join('%s:%d:%d' % (f, os.path.getsize(os.path.join(folder, f)),
                                     int(os.path.getmtime(os.path.join(folder, f)))) for f in names)
        stamp = os.path.join(out, '.from')
        try:
            if open(stamp, encoding='utf-8').read() == key:
                return out
        except OSError:
            pass
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out, exist_ok=True)
        for f in names:
            shutil.copyfile(os.path.join(folder, f), os.path.join(out, f))
        stem = 'lvl_' + fname[:-4]
        MC.place_foreign_level(arc.lower(), out, None, stem, [], dst=out)
        with open(stamp, 'w', encoding='utf-8') as f:
            f.write(key)
        return out

    def level_files(self, arc, ps2_files, xbox):
        """A level's own files for Export whole level as level files: ps2_files {name: bytes} (the archive's files of
        the level, as the PS2 disc or the mods folder has them) as they are, or made the Xbox's. An Xbox level the PS2
        disc has not (Coliseum) is the Xbox game's own: its mods folder Xbox files, else its .dat on the Xbox side."""
        if not xbox:
            return dict(ps2_files)
        import modconvert as MC
        group, fname = arc.lower().split('/', 1)
        stem = 'lvl_' + fname[:-4]
        out = {}
        native = self.xbox_level_archives()
        if arc.upper() in getattr(self, 'shipped_levels', set()):
            from .dave import Dave, FileBacking
            mods = os.path.join(self.de.mods, group, fname)
            mine = {f.lower(): os.path.join(mods, f) for f in os.listdir(mods)} if os.path.isdir(mods) else {}
            a = Dave(FileBacking(native[arc.upper()]))
            for e in a:
                n = e.name.rsplit('/', 1)[-1]
                if n.lower().startswith(stem):
                    out[n] = open(mine[n.lower()], 'rb').read() if n.lower() in mine else a.read(e)
            for n, p in mine.items():                       # the mod's own Xbox files the game has not
                if n.startswith(stem) and os.path.splitext(n)[1] in XBOX_FILES and n not in {k.lower() for k in out}:
                    out[os.path.basename(p)] = open(p, 'rb').read()
            return out
        # a level of both games: converted as the Xbox build converts (the PS2 and the Xbox game read for it)
        st = self.state()
        xroot = st['reference'] or st['assets']
        ps2_iso = getattr(self.de.s, 'vanilla_path', None) or self.de.s.modded_path
        src = MC.Game(ps2_iso, os.path.join(self.de.cache, 'xbox_build_ps2'), False)
        tgt = MC.Game(xroot, os.path.join(self.de.cache, 'xbox_build_xbox'), True)
        stage = os.path.join(self.de.cache, 'level_export_stage')
        conv = os.path.join(self.de.cache, 'level_export_out')
        for d in (stage, conv):
            shutil.rmtree(d, ignore_errors=True)
        folder = os.path.join(stage, group, fname)
        os.makedirs(folder, exist_ok=True)
        for n, b in ps2_files.items():
            with open(os.path.join(folder, n), 'wb') as f:
                f.write(b)
        _counts, notes = MC.convert(stage, conv, src, tgt, True, log=lambda *_a: None)
        for root, _d, fs in os.walk(conv):
            for f in fs:
                out[f] = open(os.path.join(root, f), 'rb').read()
        if notes:
            out['conversion notes.txt'] = '\r\n'.join(notes).encode('utf-8')
        return out

    @staticmethod
    def looks_like_game(folder):
        """Is it the Xbox game's files (default.xbe, or its level folders)?"""
        try:
            have = {f.lower() for f in os.listdir(folder)}
        except OSError:
            return False
        return 'default.xbe' in have or ('lvls_m2' in have and 'swat.dat' in have)

    def set(self, platform=None, exe=None, assets=None, backup_asked=None, backup=None):
        s = self._read()
        if platform == 'ps2' and getattr(self.de.s, 'xbox_only', False):
            from .studio import NO_PS2
            raise ValueError(NO_PS2)
        if platform in ('ps2', 'xbox'):
            s['platform'] = platform
        if exe is not None:
            exe = str(exe).strip().strip('"')
            if exe and os.path.isdir(exe):
                exe = os.path.join(exe, 'RDR.exe')
            if exe and not os.path.isfile(exe):
                raise ValueError('There is no RDR.exe at %s' % exe)
            s['exe'] = exe
            attach = exe
        else:
            attach = ''
        if assets is not None:
            assets = str(assets).strip().strip('"')
            if assets and not os.path.isdir(assets):
                raise ValueError('There is no folder %s' % assets)
            s['assets'] = assets
        if backup_asked is not None:
            s['backup_asked'] = bool(backup_asked)
        if backup is not None:
            # a backup of the unedited game files the user has already: Reset to stock (Xbox) puts the game back from
            # it ('' goes back to "unedited assets" beside the game files)
            backup = str(backup).strip().strip('"')
            if backup:
                if not os.path.isdir(backup):
                    raise ValueError('There is no folder %s' % backup)
                if not self.looks_like_game(backup):
                    raise ValueError('%s does not look like the Xbox game files (no default.xbe, no lvls_m2 and '
                                     'swat.dat): pick the folder that holds them' % backup)
                if os.path.normcase(os.path.abspath(backup)) == os.path.normcase(os.path.abspath(self.assets_dir(s, s.get('exe') or default_exe()) or '?')):
                    raise ValueError('That is the game files folder itself (the one the Studio builds into): a backup '
                                     'has to be a separate copy')
                s['backup'] = backup
                s['backup_asked'] = True
            else:
                s.pop('backup', None)
        os.makedirs(self.de.home, exist_ok=True)
        with open(self._path(), 'w', encoding='utf-8') as f:
            json.dump(s, f, indent=1)
        out = self.state()
        if attach:
            # attaching to a recomp: the Studio's recomp files go in when it has not got them (recomppatch.py)
            out['recomp'] = self.recomp_ready(out)
        return out

    def recomp_ready(self, st=None):
        """The recomp set up for the Studio's Xbox side: its mods folder loader and hooks put in when the RDR.exe
        lacks them (the official release has neither). -> recomppatch status."""
        from . import recomppatch
        st = st or self.state()
        log = getattr(self.de, '_log', print)
        try:
            r = recomppatch.ensure(st['exe'], st['assets'], st['running'], log)
        except OSError as e:
            r = {'state': 'error', 'message': 'The Studio could not put its recomp files in: %s' % e}
        if r['state'] not in ('ok', 'dev'):
            log('Recomp: ' + r['message'])
        return r

    @staticmethod
    def out_dir(exe):
        return os.path.join(os.path.dirname(exe), 'mods', OUT_NAME)

    @staticmethod
    def running(exe=None):
        """Is THIS game running (the RDR.exe set in the Studio)? Another copy of RDR.exe elsewhere (a test build, a
        second game folder) does not read this one's files and does not stop a build (2026-12-18, the user: "do a
        check to see if it's specifically the working [game]"). No exe given, or its path cannot be read: any RDR.exe.
        (Kept 5 s: every file a build step reads asked this -- two programs started a read, 2026-12-22: "applying the
        saved modes" spent 2 minutes of its 2 here.)"""
        import time as _time
        key = os.path.normcase(os.path.abspath(exe)) if exe else ''
        hit = _RUNNING_CACHE.get(key)
        if hit and _time.time() - hit[0] < 5.0:
            return hit[1]
        r = Xbox._running(exe)
        _RUNNING_CACHE[key] = (_time.time(), r)
        return r

    @staticmethod
    def _running(exe=None):
        if os.name != 'nt':                                 # Linux: RDR.exe runs under Wine, its name in the command
            from . import system
            return any(a.replace('\\', '/').rsplit('/', 1)[-1].lower() == 'rdr.exe'
                       for args in system.command_lines() for a in args)
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        if exe:
            try:
                r = subprocess.run(['powershell', '-NoProfile', '-Command',
                                    "Get-Process -Name RDR -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"],
                                   capture_output=True, text=True, timeout=15, creationflags=flags)
                if r.returncode == 0:
                    want = os.path.normcase(os.path.abspath(exe))
                    paths = [os.path.normcase(os.path.abspath(p.strip())) for p in r.stdout.splitlines() if p.strip()]
                    return want in paths
            except Exception:                                   # noqa: BLE001
                pass
        try:
            r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq RDR.exe', '/NH'], capture_output=True, text=True,
                               timeout=10, creationflags=flags)
            return 'rdr.exe' in r.stdout.lower()
        except Exception:                                       # noqa: BLE001
            return False

    # ---- Play without building again (2026-12-22, the user: "Why does pressing Play always cause the Xbox version to
    # build again?"): the mod's files, the Data Editor's settings and the working disc as the last good build left
    # them -- the same now: nothing to build
    def fingerprint(self):
        import hashlib
        h = hashlib.sha1()
        for root, dirs, files in os.walk(self.de.mods):
            dirs.sort()
            for f in sorted(files):
                try:
                    st = os.stat(os.path.join(root, f))
                except OSError:
                    continue
                h.update(("%s|%d|%d\n" % (os.path.relpath(os.path.join(root, f), self.de.mods), st.st_size,
                                          st.st_mtime_ns)).encode("utf-8", "replace"))
        for f in sorted(os.listdir(self.de.home)):
            p = os.path.join(self.de.home, f)
            if f.lower().endswith(".json") and os.path.isfile(p):
                st = os.stat(p)
                h.update(("%s|%d|%d\n" % (f, st.st_size, st.st_mtime_ns)).encode("utf-8", "replace"))
        for p in (getattr(self.de.s, "modded_path", None),):
            if p and os.path.isfile(p):
                st = os.stat(p)
                h.update(("disc|%d|%d\n" % (st.st_size, st.st_mtime_ns)).encode())
        st = self.state()
        h.update(("exe|%s\n" % st.get("exe")).encode("utf-8", "replace"))
        return h.hexdigest()

    def _fp_path(self):
        return os.path.join(self.de.cache, 'xbox_built_fingerprint.txt')

    def save_fingerprint(self):
        os.makedirs(self.de.cache, exist_ok=True)
        with open(self._fp_path(), 'w', encoding='utf-8') as f:
            f.write(self.fingerprint())

    def fresh(self):
        """True when nothing changed since the last good Xbox build."""
        try:
            return open(self._fp_path(), encoding='utf-8').read().strip() == self.fingerprint()
        except OSError:
            return False

    def play(self):
        st = self.state()
        if not st['exe_ok']:
            raise ValueError('No Xbox game set: point the Studio at the recomp\'s RDR.exe (the Xbox switch, bottom right)')
        r = self.recomp_ready(st)
        self.start_exe(st['exe'])
        return {'ok': True, 'launched': st['exe'], 'recomp': r}

    @staticmethod
    def start_exe(exe):
        from . import system
        system.start([exe] if os.name == 'nt' else system.windows_program(exe), cwd=os.path.dirname(exe))

    # ------------------------------------------------------------------ which PS2 copies the Studio made
    def _made_path(self):
        return os.path.join(self.de.cache, 'xbox_made.json')

    def made(self):
        try:
            return json.load(open(self._made_path(), encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def stamp(self, paths):
        """PS2 copies the Studio just made from Xbox files: their size and time, so the Xbox build can tell a copy
        changed since (the mod's edit, to convert back) from one as made (the Xbox file goes as it is)."""
        m = self.made()
        for p in paths:
            try:
                st = os.stat(p)
            except OSError:
                continue
            m[os.path.relpath(p, self.de.mods).replace(os.sep, '/').lower()] = [st.st_size, st.st_mtime_ns]
        os.makedirs(self.de.cache, exist_ok=True)
        with open(self._made_path(), 'w', encoding='utf-8') as f:
            json.dump(m, f)

    def changed_since_made(self, ps2_path, xbox_path, made):
        st = os.stat(ps2_path)
        if st.st_mtime <= os.stat(xbox_path).st_mtime + 1:
            return False        # the Xbox file is the newer (or both written together: the Blender add-on's pair)
        rec = made.get(os.path.relpath(ps2_path, self.de.mods).replace(os.sep, '/').lower())
        if rec:
            if rec[1] < os.stat(xbox_path).st_mtime_ns:
                # the stamp is older than this Xbox file: it was a copy of an EARLIER Xbox file, and the PS2 file there
                # now is the mod's own (dropped in after the Xbox one) -- both kept, the Xbox one for the Xbox. A stale
                # stamp had the mod's PS2 level converted over its own .xrsc (2026-11-17)
                return False
            return [st.st_size, st.st_mtime_ns] != rec
        # made before the stamps: a copy written within half an hour of its Xbox file counts as made from it
        return st.st_mtime - os.stat(xbox_path).st_mtime > 1800

    # ------------------------------------------------------------------ the build
    def build(self):
        import modconvert as MC
        import ps2build as PB
        from . import dave as D
        log = self.de._log
        st = self.state()
        if not st['exe_ok']:
            raise ValueError('No Xbox game set: point the Studio at the recomp\'s RDR.exe (the Xbox switch, bottom right)')
        if st['running']:
            raise ValueError('The Xbox game (RDR.exe) is running: quit it first (it reads the mods folder)')
        try:   # the game kept as an .iso in assets: an older recomp reads only the image, never the files built here
            a = st.get('assets') or ''
            if a and os.path.isdir(a) and not os.path.isfile(os.path.join(a, 'default.xbe')) and \
                    any(f.lower().endswith('.iso') for f in os.listdir(a)):
                log('NOTE: %s holds the game as an .iso, not its files. The recomp that comes with this Studio reads the '
                    'files built here before the .iso\'s; an older RDR.exe reads only the .iso and shows none of your '
                    'changes -- extract the .iso into assets (default.xbe and its folders) if they do not show.' % a)
        except OSError:
            pass
        self.recomp_ready(st)
        # the build writes into the recomp's game files (assets), as the PS2 build writes the working disc: the
        # unedited ones are read from their backup ("unedited assets", made now the first time) or the reference
        if not st['assets_ok']:
            raise ValueError('The Xbox game files are not set (Settings: Xbox working disc)')
        if not st['backup_exists']:
            log('First Xbox build: the unedited Xbox game files are backed up first ("unedited assets")')
            self.backup()
            st = self.state()
        xroot = st['reference'] or st['backup']
        ps2_iso = getattr(self.de.s, 'vanilla_path', None) or self.de.s.modded_path
        t0 = time.time()
        try:                       # the saved Showdown game modes (Gamemodes' Save only saves them)
            from . import survival as _sv
            # as the Xbox's, whatever Game is picked (2026-12-24: the build's modes followed the pick -- see dataeditor)
            s0 = self.de.s
            had = '_xbox_side' in vars(s0)
            keep = vars(s0).get('_xbox_side')
            s0._xbox_side = lambda: True
            try:
                _sv.apply_for_build(s0, self.de, log)
            finally:
                if had:
                    s0._xbox_side = keep
                else:
                    del s0._xbox_side
        except Exception as ex:                                 # noqa: BLE001
            log('  (the Showdown game modes could not be applied: %s)' % ex)
        try:                       # moving parts' riding collision back around its part (an older Studio moved it alone)
            from . import movingpart as _mpart
            _mpart.repair_bounds(self.de, log)
            from . import modelmarks as _mmk
            _mmk.mend_project(self.de, log)
            _mpart.drop_sky_bounds(self.de, log)
        except Exception as ex:                                 # noqa: BLE001
            log('  (the moving parts check could not run: %s)' % ex)
        self.de._stop_point('after the game modes')
        try:                       # placed enemies of an earlier Studio, whose rule never called them in
            from . import enemyspawn as _es
            for n in _es.mend_all(self.de.s):
                log('  ' + n)
        except Exception as ex:                                 # noqa: BLE001
            log('  (the placed enemies could not be checked: %s)' % ex)
        try:                       # a level chain's shops: the people their own doors put behind the counters
            from . import subdoors as _sd
            for _arc, _lst in _sd.all_doors(self.de.home).items():
                for n in (_sd.keepers(self.de.s, _arc) if _lst else []):
                    log('  ' + n)
        except Exception as ex:                                 # noqa: BLE001
            log('  the chain\'s shopkeepers could not be checked: %s' % ex)
        # the Studio's edits that did not fit their place on the working disc wait in a queue for a rebuild: they go
        # on the disc first, so the comparison below (the disc's edits are the mod too) has them
        pend = getattr(self.de.s, 'pending', None)
        try:
            queued = pend.archives() if pend is not None else []
        except Exception:                                       # noqa: BLE001
            queued = []
        if queued and hasattr(self.de.s, 'rebuild_pending'):
            log('Putting %d .dat file(s) with queued Studio edits on the working disc first: %s'
                % (len(queued), ', '.join(queued)))
            self.de.s.rebuild_pending()
        try:                                                    # a level export under another name: its .dat's
            self.mx.adopt_level_exports(log)
        except Exception as ex:                                 # noqa: BLE001
            log('  (the level exports in the mods folder could not be checked: %s)' % ex)
        log('Reading the two games (the first time indexes them)...')
        src = MC.Game(ps2_iso, os.path.join(self.de.cache, 'xbox_build_ps2'), False)
        tgt = MC.Game(xroot, os.path.join(self.de.cache, 'xbox_build_xbox'), True)
        self.de._stop_point('before converting')
        mods = self.de.mods
        fresh_ps2 = PB.new_archives(mods, src.archives)
        loose, targeted, every, master = PB.mod_files(mods, list(src.archives) + list(fresh_ps2))
        # each console its own mod while Sync edits is off (sideonly.py, 2026-12-06): the Xbox's own versions on top
        # of the mods folder (the PS2's mod) -- a PS2 edit not synced keeps the Xbox's file from before
        from .sideonly import XboxLayer
        layer = XboxLayer(self.de)
        layer_keys = set()
        arch_case = {a.lower(): a for a in list(tgt.archives) + list(src.archives) + list(fresh_ps2) + list(targeted)}
        for _k, e in layer.entries().items():
            al, inner = e['archive'].lower(), e['name'].replace(chr(92), '/').lower()
            layer_keys.add((al, inner.rsplit('/', 1)[-1]))
            if al == 'master':
                # a Master file of the Xbox's own (an Xbox sound bank edit, a new bank's .xhd / .xbd): by name, as the
                # mods folder's Master files -- taken as an archive called "Master" it never reached the game
                # (2026-12-21: a new bank's sounds missing on the Xbox, "Sound bank took longer than 300 frames")
                if e.get('gone'):
                    master.pop(inner.rsplit('/', 1)[-1], None)
                else:
                    master[inner.rsplit('/', 1)[-1]] = layer.path(_k)
                continue
            arch = arch_case.get(al, e['archive'])
            items = [(i, pth) for i, pth in targeted.get(arch, []) if i.lower() != inner]
            if not e.get('gone'):
                items.append((inner, layer.path(_k)))
            if items:
                targeted[arch] = items
            else:
                targeted.pop(arch, None)
        if layer_keys:
            log('%d file(s) the Xbox keeps its own version of (edited on one console only, Sync edits off)'
                % len(layer_keys))
        made = self.made()
        out = {}          # archive ('' for files every archive takes by name) -> {inner path: bytes}
        convert = []      # (archive or '', inner, path): PS2 files to convert
        base_geo = {}     # archive -> {name: bytes}: a new level's geometry that is still the base map's
        kept_x = 0
        pck_left = []     # Flash screens (.pck): the Xbox's are .xck, not converted yet
        for arch, items in sorted(targeted.items()):
            arch_l = arch.lower()
            in_ps2 = arch_l in {a.lower() for a in src.archives}
            byname = {inner.lower(): path for inner, path in items}
            used = set()
            for inner, path in items:                           # the mod's Xbox files
                low = inner.lower()
                ext = os.path.splitext(low)[1]
                if ext not in XBOX_FILES:
                    continue
                sib = MC.target_name(low, False)
                if sib != low and sib in byname and self.changed_since_made(byname[sib], path, made):
                    continue                                    # its PS2 copy was edited: that is the mod now
                if ext == '.xznes' and sib in byname and os.path.getmtime(byname[sib]) > os.path.getmtime(path) + 2:
                    log('  %s: older than its .znes (the editor\'s edits are there) -- made again from it' % inner)
                    continue
                # only when the PS2 bundle is the NEWER one (the editor changed it alone). An add-on export writes the
                # .rsc first and then the .xrsc, and they differ on purpose ("Xbox only" collections: the PS2 one can
                # be collision alone) -- the 4 KB PS2 stub was converted over a 13 MB Xbox mansion (2026-11-29)
                if ext == '.xrsc' and low.rsplit('/', 1)[-1].startswith('lvl_') and sib in byname and \
                        os.path.getmtime(byname[sib]) > os.path.getmtime(path) + 2 and \
                        self._level_pair_stale(open(byname[sib], 'rb').read(), open(path, 'rb').read()):
                    # a level bundle pair the editor keeps together that has come apart: the PS2 one is converted
                    log('  %s: its .xrsc no longer matches its .rsc chunk for chunk -- the .rsc converted instead'
                        % inner)
                    continue
                data = open(path, 'rb').read()
                if ext == '.xrsc':
                    try:                # a model that would crash the game as the map loads (modelmarks.py, 2026-12-27)
                        from . import modeladd as _mla, modelmarks as _mm
                        data, bad, bnds = _mm.put_right(data, _mla._lib()[4].read_chunks(data))
                        if bad or bnds:
                            log('  %s: put right what would crash the game: %d model(s), %d collision piece(s)'
                                % (inner, bad, bnds))
                    except Exception as ex:                     # noqa: BLE001
                        log('  %s: its models could not be checked: %s' % (inner, ex))
                out.setdefault(arch, {})[inner] = data
                used.add(sib)
                kept_x += 1
            base_own = []                                       # the base map's, as New .dat laid them in
            for inner, path in items:                           # the PS2 ones
                low = inner.lower()
                if os.path.splitext(low)[1] in XBOX_FILES or low in used:
                    continue
                data = open(path, 'rb').read()
                if self._ps2_own(arch, inner, data, src, in_ps2):
                    base_own.append((inner, path))
                    continue
                if low.endswith('.pck'):
                    # a Flash screen: the Xbox's are .xck -- the same objects at Xbox addresses, its pictures in
                    # the Xbox's formats -- not converted yet; written as it is the Xbox game would never read it
                    pck_left.append(inner)
                    continue
                convert.append((arch, inner, path))
            if base_own and not in_ps2 and arch_l not in {a.lower() for a in tgt.archives}:
                self._base_geometry(arch, base_own, {i.lower() for i, _p in items}, tgt, base_geo, convert)
        for group in (master, loose):                           # by name, into every archive that has it
            for low, path in group.items():
                data = open(path, 'rb').read()
                if os.path.splitext(low)[1] in XBOX_FILES:
                    out.setdefault('', {})[low] = data
                    continue
                _a, clean = src.find(low)
                if clean is not None and clean == data:
                    continue
                convert.append(('', low, path))
        if os.path.isfile(os.path.join(mods, PB.MODES_FILE)) and master:
            modes = open(os.path.join(mods, PB.MODES_FILE), encoding='utf-8').read()
            if '\tadd' in modes:
                log('Master files set to "Add to all" go only where the Xbox game has a file of that name: the Xbox '
                    'game reads loose files by name.')
        # a screen the mod also gives as .xck (the Flash screen editor makes the Xbox copy's text changes too) goes in
        # as that; only the ones without are reported
        have_x = {i.lower().rsplit('/', 1)[-1][:-4] for files in out.values() for i in files if i.lower().endswith('.xck')}
        pck_left = [i for i in pck_left if i.lower().rsplit('/', 1)[-1][:-4] not in have_x]
        if pck_left:
            log('Not on the Xbox yet: %d Flash screen(s) (%s) -- edit it in the Flash screen editor (its texts go into '
                'the Xbox copy, .xck, too)' % (len(pck_left), ', '.join(sorted(set(pck_left))[:6])))
        # the Studio's other editors write the working disc itself: its files that differ from the stock disc are
        # the mod too (where the mods folder has no file of theirs -- that is the Data Editor's, built onto it)
        disc_rows = self._disc_edits(targeted, master, loose, log)
        if layer_keys:                  # a PS2-only edit on the working disc: not the Xbox's (its layer decides)
            disc_rows = [r for r in disc_rows if (r[0].lower(), r[1].rsplit('/', 1)[-1].lower()) not in layer_keys]
        # the streams (voices, music): not rebuilt as an archive -- the Xbox's are 2 GB over stream0..4.dat -- but each
        # written into its slot there (_patch_streams). A stream replaced on the PS2 (the working disc's STREAMS.DAT
        # or the mods folder's streams.dat/) goes to the Xbox too: the format is the same; the Xbox's own (.xstm) wins
        streams = {}
        for arch, inner, data in [r for r in disc_rows if r[0].lower() == 'streams.dat']:
            streams[inner.rsplit('/', 1)[-1].lower()] = data
        disc_rows = [r for r in disc_rows if r[0].lower() != 'streams.dat']
        for c in [c for c in convert if c[0].lower() == 'streams.dat']:
            streams[c[1].rsplit('/', 1)[-1].lower()] = open(c[2], 'rb').read()
        convert = [c for c in convert if c[0].lower() != 'streams.dat']
        for a in [a for a in out if a.lower() == 'streams.dat']:
            for inner, b in out.pop(a).items():
                n = inner.rsplit('/', 1)[-1].lower()
                streams[n[:-5] + '.stm' if n.endswith('.xstm') else n] = b
        log('%d Xbox file(s) of the mod as they are; %d file(s) to convert for the Xbox (%d of them edited on the '
            'working disc)' % (kept_x, len(convert) + len(disc_rows), len(disc_rows)))
        # each file made the Xbox's, in this order:
        #   1. the Xbox game's own: a PS2 file the same as the PS2 game's own file of its name (in ANY archive -- a
        #      character put into a level that had not got it) is the Xbox game's file of that name, as it is. A
        #      conversion of the PS2 one would lose what only the Xbox's has (pgj's face morphs, MPH0: converted, the
        #      face animation crashed the level, 2026-11-17)
        #   2. an earlier conversion of the same input, kept in the Workbench's "Converted files" (convcache.py)
        #   3. converted now, archive by archive, and kept there for next time
        from .convcache import ConvCache
        cache = ConvCache(self.de.workbench, 'To Xbox')
        # the files the mod gives for the Xbox itself: never replaced by a conversion
        given_x = {(a.lower(), i.lower().rsplit('/', 1)[-1]) for a, files in out.items() for i in files}
        # a NEW level archive whose own level bundle the mod gives for the Xbox (lvl_<name>.xrsc, the Blender add-on's
        # export for both games): its files are not converted -- the text ones (the same on both games) go as they
        # are, the PS2's binary ones are left out, and the Xbox game's own base fills in the rest
        own_levels = set()
        for a, files in out.items():
            name = a.rsplit('/', 1)[-1]
            if a and a not in tgt.archives and name.endswith('.dat') and \
                    any(i.lower().rsplit('/', 1)[-1] == 'lvl_%s.xrsc' % name[:-4] for i in files):
                own_levels.add(a)
        groups = {}                                         # archive ('' = by name) -> [(inner, bytes)]
        for arch, inner, data in disc_rows:
            groups.setdefault(arch, []).append((inner, data))
        for arch, inner, path in convert:
            groups.setdefault(arch, []).append((inner, open(path, 'rb').read()))
        for a in list(groups):
            if a in own_levels:
                kept_text = 0
                for inner, data in groups.pop(a):
                    low_n = inner.lower().rsplit('/', 1)[-1]
                    if low_n.endswith('.znes') and MC.is_text(data):
                        # the editor's zone file carries both games' numbers (resourceIndex the PS2 bundle's,
                        # resourceIndexXbox the .xrsc's): the Xbox reads its .xznes, made here with the Xbox numbers
                        # unless the mod gives its own (the Blender add-on's) -- 2026-11-18
                        xn = low_n[:-5] + '.xznes'
                        if (a, xn) not in given_x:
                            def _x(m):
                                n = int(m[6]) if int(m[6]) > 0 else int(m[4])
                                return '%s0%s%d' % (m[1], m[5], n)
                            out.setdefault(a, {})[inner[:-5] + '.xznes'] = MC.ZONE_RE.sub(
                                _x, data.decode('latin-1')).encode('latin-1')
                            kept_text += 1
                        continue
                    # (a string table is binary, the same on both games: left out, the map had the base level's --
                    # its Pack-a-Punched weapons had no names, the HUD showed "Old_Pistol_Z", 2026-12-27)
                    if (MC.is_text(data) or low_n == 'swat.strtbl' or low_n == a.rsplit('/', 1)[-1][:-4] + '.strtbl') \
                            and (a, low_n) not in given_x:
                        out.setdefault(a, {})[inner] = data
                        kept_text += 1
                log('  %s: the mod\'s own Xbox level -- used as it is, nothing converted (%d text file(s) as they are)'
                    % (a, kept_text))
        own_n, converted_n = 0, 0
        for arch, items in sorted(groups.items()):
            self.de._stop_point('before converting')
            # a level's files convert together (zones, bundles, collision): their key covers all of them
            lvl = sorted((inner.lower(), cache.key(inner, data)) for inner, data in items
                         if os.path.basename(inner).lower().startswith('lvl_'))
            lvl_ctx = __import__('hashlib').sha1(repr(lvl).encode()).hexdigest() if lvl else ''
            todo = []
            for inner, data in items:
                name = os.path.basename(inner).lower()
                folder = inner[:len(inner) - len(os.path.basename(inner))]
                _a, clean = src.find(name)
                if clean is not None and clean == data:
                    xname = MC.target_name(name, True)
                    _a2, xown = tgt.find(xname)
                    if xown is not None:
                        out.setdefault(arch, {})[folder + xname] = xown
                        own_n += 1
                        continue
                ctx = lvl_ctx if name.startswith('lvl_') else ''
                hit = cache.get(cache.key(inner, data, ctx))
                if hit is not None:
                    for oname, obytes in hit.items():
                        if (arch.lower(), oname.lower().rsplit('/', 1)[-1]) not in given_x:
                            out.setdefault(arch, {})[oname] = obytes
                    continue
                todo.append((inner, data, ctx))
            if not todo:
                continue
            stage = os.path.join(self.de.cache, 'xbox_build_stage')
            conv = os.path.join(self.de.cache, 'xbox_build_out')
            for d in (stage, conv):
                shutil.rmtree(d, ignore_errors=True)
            top = arch.split('/') if arch else ['master']
            for inner, data, _c in todo:
                dst = os.path.join(stage, *top, *inner.split('/'))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, 'wb') as f:
                    f.write(data)
            extra = {a: {} for a in tgt.archives if a not in src.archives}
            saved = src.archives
            src.archives = dict(saved, **extra)
            try:
                counts, notes = MC.convert(stage, conv, src, tgt, True, log=log)
            finally:
                src.archives = saved
            for n in notes:
                log('  ' + n)
            made = {}
            for root, _d, fs in os.walk(conv):
                for f in fs:
                    rel = os.path.relpath(os.path.join(root, f), conv).replace(os.sep, '/')
                    if rel.lower() == PB.MODES_FILE:
                        continue
                    a2, inner = self._split(rel, tgt, src)
                    b = open(os.path.join(root, f), 'rb').read()
                    made[inner.lower()] = (inner, b)
                    if (a2.lower(), inner.lower().rsplit('/', 1)[-1]) in given_x:
                        continue                                # the mod's own Xbox file stays
                    out.setdefault(a2, {})[inner] = b
            # each input's outputs kept: its name made the Xbox's (.rsc -> .xrsc), its names file with a bundle
            for inner, data, ctx in todo:
                low = inner.lower()
                want = {MC.target_name(low, True), low}
                if low.endswith('.rsc'):
                    want.add(MC.target_name(low[:-4] + '.rnt', True))
                got = {made[w][0]: made[w][1] for w in want if w in made}
                if got:
                    cache.put(cache.key(inner, data, ctx), got, arch)
            converted_n += len(todo)
        cache.save()
        if groups:
            log('  %d file(s) are the Xbox game\'s own, %d from earlier conversions (Workbench > Converted files), %d '
                'converted now' % (own_n, cache.hits, converted_n))
        for arch, files in base_geo.items():                    # (after the conversions: the mod's own files go first)
            have = {i.lower().rsplit('/', 1)[-1] for i in out.get(arch, {})}
            out.setdefault(arch, {}).update({n: b for n, b in files.items() if n not in have})
        self.de._stop_point('before writing the Xbox game files')
        self._name_alternates(out, log)
        # Level > Load screen's MinLoadTime is the PS2 code mod's key: the recomp gets the seconds from
        # rdrstudio_hooks.cfg, so the Xbox's .xlsh is left as its own game reads it
        from .loadhold import _KEY_RE, _KEEP_RE, LINE_RE, EXTRA_RE      # (KeepCharacter: "loadorig"; the lines:
        #                                                                 "loadline"; Extra / Prop: the PS2's only)
        for arch in out:
            for inner in list(out[arch]):
                if inner.lower().endswith('.xlsh'):
                    try:
                        txt = out[arch][inner].decode('latin-1')
                    except Exception:                           # noqa: BLE001
                        continue
                    if _KEY_RE.search(txt) or _KEEP_RE.search(txt) or LINE_RE.search(txt) or EXTRA_RE.search(txt):
                        out[arch][inner] = EXTRA_RE.sub('', LINE_RE.sub('', _KEEP_RE.sub('', _KEY_RE.sub('', txt)))
                                                        ).encode('latin-1')
        # Remove load screens (Xbox): every single player level's load show black (hookmods.seamless; the recomp goes
        # straight on to the next chapter, this leaves its loading a black screen)
        try:
            from . import hookmods as _hm, loadhold as _lh2
            if _hm.seamless(self.de):
                blacked = 0
                for arch, info in tgt.archives.items():
                    if not arch.lower().replace('\\', '/').startswith('lvls_sng/'):
                        continue
                    for inner in info.get('names', []):
                        if not inner.lower().endswith('.xlsh'):
                            continue
                        cur = out.get(arch, {}).get(inner)
                        if cur is None:
                            cur = tgt.get(arch, inner)
                        if cur is None:
                            continue
                        try:
                            new = _lh2.blank_text(cur.decode('latin-1')).encode('latin-1')
                        except Exception:                       # noqa: BLE001
                            continue
                        out.setdefault(arch, {})[inner] = new
                        blacked += 1
                if blacked:
                    log('Remove load screens: %d load screen(s) made black' % blacked)
        except Exception as ex:                                 # noqa: BLE001
            log('Remove load screens: the load screens were not made black (%s)' % ex)
        # new levels' skies (before the files the same as the game's are left out: a sky made right in the game files
        # already is one of those then)
        try:
            self._sky_for_xbox({a: f for a, f in out.items() if a}, tgt, log)
        except Exception as ex:                                 # noqa: BLE001
            log('The skies of new levels not checked (%s)' % ex)
        # the Xbox game's own already: left out
        dropped = 0
        for arch in list(out):
            for inner in list(out[arch]):
                own = tgt.get(arch, inner) if arch else tgt.find(inner.rsplit('/', 1)[-1])[1]
                if own is not None and own == out[arch][inner]:
                    del out[arch][inner]
                    dropped += 1
            if not out[arch]:
                del out[arch]
        if dropped:
            log('%d file(s) the same as the Xbox game\'s own left out' % dropped)
        # files given by name: into every Xbox archive that has a file of the name (as the PS2 build's loose and
        # Master files); one no archive has stays loose in the mods folder, where the recomp finds it by name
        per = {}
        leftover = {}
        for arch, files in out.items():
            if arch:
                # at the archive's top, as the PS2 build puts a .dat folder's subfolders' files
                per.setdefault(arch, {}).update({k.lower().rsplit('/', 1)[-1]: v for k, v in files.items()})
        for inner, b in out.get('', {}).items():
            name = inner.rsplit('/', 1)[-1].lower()
            holders = [a for a in tgt.holders.get(name, ()) if a in tgt.archives]
            if not holders:
                leftover[name] = b
                continue
            for a in holders:
                per.setdefault(a, {}).setdefault(name, b)
        self._complete_new_levels(per, tgt, log)
        self._bnds_for_xbox(per, log)
        for arch, files in per.items():                         # view records vs AI rooms (crash on load)
            try:
                for n in PB.fit_level_counts(files):
                    log('  ' + n)
            except Exception as ex:                             # noqa: BLE001
                log('  %s: AI rooms not checked against its view data (%s)' % (arch, ex))
        # Level > Cutscenes: movies played as their puppet shows, and edited shows (realtime.py)
        from . import realtime as _rt
        cuts, stms = _rt.state(self.de), {}
        if cuts['on'] or cuts['edits']:
            for m in cuts['on']:
                b = _rt.movie_stm(self.de.s.vanilla, m) or _rt.movie_stm_xbox(st['backup'], m)
                if b:
                    stms[m] = b
            cuts['on'] = _rt.put_in(per, tgt, cuts, stms, log)
            stms = {m: b for m, b in stms.items() if m in cuts['on']}
        built = self._write_assets(per, tgt, st, log)
        _rt.write_streams(st['assets'], self.de.cache, stms, log)
        _rt.write_motion(st['assets'], st['backup'], self.de.cache, cuts['edits'], log)
        try:
            self._patch_streams(streams, st, log)
        except Exception as ex:                                 # noqa: BLE001
            log('  The streams could not be written into the Xbox game files: %s' % ex)
        # the mods folder keeps only the Script Hooks switches and files no archive has (the game's files are in
        # assets now: an old loose copy there would hide them)
        dest = self.out_dir(st['exe'])
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        os.makedirs(dest, exist_ok=True)
        from . import hookmods as _hooks                       # the recomp's script hooks switched off (Script Hooks)
        _hooks.write_xbox(self.de, dest)
        # a level chain's merged duel files (mods\RDR Modding Studio\chain_duels): the folder was just cleared, and
        # without them Roy at dusk's duel never began in the chain (2026-12-13)
        try:
            from . import subdoors as _sd
            for _arc, _lst in _sd.all_doors(self.de.home).items():
                if _lst:
                    _sd.write_chain_duels(self.de.s, _arc)
                    log('  %s: the level chain\'s duel files written' % _arc)
        except Exception as ex:                                 # noqa: BLE001
            log('  the level chain\'s duel files were not written: %s' % ex)
        for name, b in leftover.items():
            with open(os.path.join(dest, name), 'wb') as f:
                f.write(b)
        # lineup 2's own background: also loose here -- the recomp's lineup mod (src/game/lineup.cpp,
        # HasOwnBackground) uses it only when the mods folder has it, and a copy packed in front.dat / swat.dat alone
        # left lineup 2 on lineup 1's background (2026-11-29, the user's test)
        own_bg = 0
        for name in ('ui_characterlineup2l24b.xtex', 'ui_characterlineup2r24b.xtex'):
            b = next((files[name] for a in ('front.dat', 'swat.dat') for files in [per.get(a) or {}] if name in files),
                     None)
            if b is None:
                b = leftover.get(name)
            if b is not None:
                with open(os.path.join(dest, name), 'wb') as f:
                    f.write(b)
                own_bg += 1
        if own_bg:
            log('Lineup 2 has its own background: put in %s too (where the Xbox lineup mod looks for it)' % dest)
        try:                       # RDR Online's content packs made from one of the mod's modes
            from . import onlinepack as _op, survival as _sv2
            _op.refresh(st['exe'], st['assets'], dest, per, _sv2.zombie_maps(self.de), log)
        except Exception as ex:                                 # noqa: BLE001
            log('The online packs were not looked at: %s' % ex)
        try:                       # the RDR Online folder of the Online tab, while Add Online to build is ticked
            from . import onlineadd as _oa, survival as _sv3
            _oa.after_build(self.de.home, st['assets'], dest, per, _sv3.zombie_maps(self.de), log)
        except Exception as ex:                                 # noqa: BLE001
            log('The RDR Online folder was not looked at: %s' % ex)
        self.record_build(every)
        try:                       # what the mod was as this build ended: Play starts the game without building again
            self.save_fingerprint()
        except Exception:                                       # noqa: BLE001
            pass
        log('Done in %d s: %d archive(s) rebuilt into the Xbox game files (%s), %d unchanged, %d put back as '
            'unedited%s. Play starts the Xbox game with them.'
            % (time.time() - t0, len(built['written']), st['assets'], built['same'], len(built['restored']),
               (', %d loose file(s) in %s' % (len(leftover), dest)) if leftover else ''))
        return {'archives': built['written'], 'restored': built['restored'], 'out': st['assets']}

    # a new level archive's base on the Xbox: the Xbox game's own files, as New .dat (and complete_new_level) give
    # the PS2 one -- a Showdown half: the files every Xbox Showdown map of its player count shares and Ranch's other
    # ones; a single player level: the saloon's. Their geometry, zones and collision are the level's own.
    _XBOX_BASES = {'lvls_m2': ('lvls_m2/ranch2.dat', 'lvl_ranch2'), 'lvls_m4': ('lvls_m4/ranch4.dat', 'lvl_ranch4'),
                   'lvls_sng': ('lvls_sng/saloon.dat', 'lvl_saloon')}

    def make_level_xrsc(self, folder, stem, group, log=print):
        """lvl_<x>.xrsc beside a new level's lvl_<x>.rsc (New .dat without its template's geometry): the PS2 bundle
        made the Xbox's chunk by chunk, every chunk at its number (modconvert.convert_level_ps2only, as the Xbox build
        converts a new level), the physics materials the Xbox game's own base level's. From then on the editor writes
        both (a model, collision, a move), the PS2 build packs the .rsc and the Xbox build the .xrsc (2026-11-18).
        -> the path, or None."""
        import modconvert as MC
        from rdrformats import rsc as _rsc
        src = os.path.join(folder, stem + '.rsc')
        if not os.path.isfile(src):
            return None
        pmt = None
        st = self.state()
        xroot = st['reference'] or st['assets']
        if xroot and os.path.isdir(xroot) and group in self._XBOX_BASES:
            bp, bstem = self._XBOX_BASES[group]
            try:
                tgt = MC.Game(xroot, os.path.join(self.de.cache, 'xbox_build_xbox'), True)
                raw = tgt.get(bp, bstem + '.xrsc')
                if raw:
                    pmt = [(c.tag, c.data) for c in _rsc.read_chunks(raw) if c.tag == 'PMT0']
            except Exception as ex:                             # noqa: BLE001
                log('  (the Xbox game\'s physics materials could not be read: %s -- the PS2 ones padded)' % ex)
        notes = []
        data = MC.convert_level_ps2only(open(src, 'rb').read(), notes, stem, pmt)
        out = os.path.join(folder, stem + '.xrsc')
        with open(out, 'wb') as f:
            f.write(data)
        os.utime(out, None)
        log('  %s.xrsc made beside %s.rsc (the Xbox game\'s level bundle, every chunk at the PS2 one\'s number)'
            % (stem, stem))
        return out

    @staticmethod
    def _level_pair_stale(ps2_data, xbox_data):
        """Does a level's .xrsc no longer follow its .rsc (an edit that reached only one)? The two hold the same
        chunks in the same order (the editor writes both); textures and meshes are each game's encoding."""
        from rdrformats import rsc as _rsc
        try:
            a = [c.tag for c in _rsc.read_chunks(ps2_data)]
            b = [c.tag for c in _rsc.read_chunks(xbox_data)]
        except Exception:                                       # noqa: BLE001
            return True
        return a != b

    @staticmethod
    def _bnds_for_xbox(per, log):
        """A bound file (.bnds) carries both games' chunk numbers -- resourceIndex the PS2 bundle's, resourceIndexXbox
        the Xbox one's (the Blender add-on's export for both games) -- but the Xbox game reads resourceIndex too (the
        shipped levels have both the same): packed for the Xbox with its own numbers in resourceIndex. With the PS2's
        there it loaded the wrong chunk ("datResourceHeader::Translate - Expected BND0", 2026-11-17)."""
        node = re.compile(r'(node\s+\S+\s*\{.*?)(resourceIndex\s+)(-?\d+)(.*?resourceIndexXbox\s+)(-?\d+)', re.S)
        from rdrformats import rsc as _rsc
        fixed = 0
        for arch, files in per.items():
            # the chunk tags of the level bundles going into this archive: each bound's number is the one that
            # names a BND0 there (the mod's own .xrsc has its Xbox numbers; one converted from the PS2 bundle keeps
            # the PS2's -- the game read past the end of a converted one and crashed, "Expected BND0")
            tags = []
            for name, data in files.items():
                if name.lower().endswith('.xrsc') and name.lower().startswith('lvl_'):
                    try:
                        tags.append([c.tag for c in _rsc.read_chunks(data)])
                    except Exception:                       # noqa: BLE001
                        pass

            def is_bound(num):
                return any(0 < num <= len(t) and t[num - 1] == 'BND0' for t in tags)

            def pick(m):
                ps2_n, x_n = int(m.group(3)), int(m.group(5))
                n = x_n if is_bound(x_n) or not tags else ps2_n if is_bound(ps2_n) else x_n
                return m.group(1) + m.group(2) + str(n) + m.group(4) + str(n)
            for name in list(files):
                if not name.lower().endswith('.bnds'):
                    continue
                text = files[name].decode('latin-1')
                new = node.sub(pick, text)
                if new != text:
                    files[name] = new.encode('latin-1')
                    fixed += 1
        if fixed:
            log('  %d bound file(s) given the chunk numbers of the level bundle that goes with them' % fixed)

    @staticmethod
    def _sky_for_xbox(per, tgt, log):
        """A new level's sky (2026-12-25, the user: a skydome "Attach Skybox to Player" that "didn't show up in game"):
        a model named zone_skydome... is drawn by the game as the sky, but one made by the Studio's model conversion
        never drew on the Xbox (the rig: the user's Mansion sky black; the same level with Hang 'em High's own dome model
        in that chunk, the user's picture on it, drew) -- and the sky follows the camera only when the level has
        <level>_skydome_cpv.sky with FollowsCamera 1 (as the shipped train levels; none: it stays where it was put).
        So in the built copy (the mods folder left as it is): the sky's Xbox chunk becomes the shipped dome from the
        player's own Xbox game, its picture the model's own (all the game's domes share one shape and mapping), and
        the .sky file is added (kept if the level has one)."""
        import struct as _st
        from rdrformats import rsc as _rsc
        stock = None
        for arch, files in per.items():
            for zname in [n for n in files if n.lower().endswith('.xznes')]:
                text = files[zname].decode('latin-1')
                for m in re.finditer(r'(?s)node\s+(zone_skydome\S*)\s*\{(.*?)\n\}', text.replace('\r\n', '\n')):
                    if 'alpha' in m.group(1).lower():
                        continue
                    num = int((re.search(r'resourceIndexXbox\s+(\d+)', m.group(2)) or [0, 0])[1])
                    lvl = re.match(r'(lvl_[a-z0-9]+)', zname.lower())
                    if not lvl or num <= 0:
                        continue
                    lvl = lvl.group(1)
                    xr = next((n for n in files if n.lower() == lvl + '.xrsc'), None)
                    if xr is None:
                        continue
                    raw = files[xr]
                    chunks = _rsc.read_chunks(raw)
                    if num > len(chunks) or chunks[num - 1].tag != 'MOD0':
                        continue
                    mine = chunks[num - 1].data
                    if stock is None:   # the shipped dome: Hang 'em High's (from the player's own Xbox game)
                        _a, sx = tgt.find('lvl_hng2_skydome.xznes')
                        _b, sr = tgt.find('lvl_hng2.xrsc')
                        if not sx or not sr:
                            log('  %s: its sky left as it is (the shipped dome was not found in the Xbox game)' % lvl)
                            return
                        sn = int(re.search(r'(?s)node\s+zone_skydome_cpv_01\s*\{.*?resourceIndexXbox\s+(\d+)',
                                           sx.decode('latin-1')).group(1))
                        stock = _rsc.read_chunks(sr)[sn - 1].data
                    sky = mine
                    if len(_rsc.read_mod0(mine).vertices) <= 400 and mine[0x10:0x14] != stock[0x10:0x14]:
                        sky = bytearray(stock)
                        sky[0x30:0x34] = mine[0x30:0x34]          # its own picture (the material's texture chunk)
                        sky = bytes(sky)
                    if sky != mine:
                        n, hs = _st.unpack_from('<II', raw, 4)
                        out = bytearray(raw[:hs])
                        datas = [c.data for c in chunks]
                        datas[num - 1] = sky
                        for i, c in enumerate(datas):
                            while len(out) % 16:
                                out.append(0)
                            if i:
                                _st.pack_into('<I', out, 16 + (i - 1) * 8, len(out))
                            out += c
                        _st.pack_into('<I', out, 16 + (len(datas) - 1) * 8, len(out))
                        files[xr] = bytes(out)
                        log('%s: its sky (%s) given the shipped dome model, its own picture on it' % (lvl, m.group(1)))
                    skyf = lvl + '_skydome_cpv.sky'
                    if not any(f.lower() == skyf for f in files):
                        files[skyf] = (b"type: a\r\nsky {\r\n  RotateYSpeed 0.000000 \r\n  RotateYOffset 0.000000 \r\n"
                                       b"  FollowsCamera 1 \r\n}\r\n")
                        log('%s: %s added (the sky follows the player)' % (lvl, skyf))

    def _complete_new_levels(self, per, tgt, log):
        import ps2build as PB
        from . import dave as D
        cache = {}

        def names_of(arch):
            if arch not in cache:
                data = tgt.data(arch)
                cache[arch] = (data, [e.name for e in D.Dave(_Bytes(data), arch).entries if not e.name.endswith('/')])
            return cache[arch]
        for arch, files in per.items():
            group, _, name = arch.rpartition('/')
            if arch in tgt.archives or group not in self._XBOX_BASES or not name.endswith('.dat'):
                continue
            stem = 'lvl_' + name[:-4]
            if not any(k == stem + '.xrsc' for k in files):
                continue
            bp, bstem = self._XBOX_BASES[group]
            if bp not in tgt.archives:
                continue
            data, base_names = names_of(bp)
            take = set(n.lower() for n in base_names)
            if group != 'lvls_sng':
                sets = [set(n.lower() for n in names_of(a)[1]) for a in tgt.archives
                        if a.startswith(group + '/') and a != arch]
                if sets:
                    take |= set.intersection(*sets)
            pat = re.compile(r'(?<![a-z0-9])' + re.escape(bstem) + r'(?=[_.]|$)', re.I)
            by_low = {n.lower(): n for n in base_names}
            lvl_b = next((v for k, v in files.items() if k.lower() == stem + '.lvl'), b'')
            listed = {ln.strip().lower() for ln in lvl_b.decode('latin-1').splitlines() if ln.strip()}
            added = 0
            # a level with a sound set of its own (the Music tab gives a New .dat level one: studio._own_sound_set) does
            # not get the base map's: its lists and Xbox bank would load beside its own (two banks in sound memory)
            def _begin(blob):
                m_ = re.search(rb'SndBegin\s*,\s*(\d+)', blob or b'')
                return int(m_.group(1)) if m_ else None
            mine_b = _begin(next((v for k, v in files.items() if k.lower() == 'snd_cfg_%s.csv' % stem), None))
            base_cfg = by_low.get('snd_cfg_%s.csv' % bstem)
            base_b = _begin(PB.read_entry(data, base_cfg)[1]) if base_cfg else None
            skip_snd = set()
            if mine_b is not None and base_b is not None and mine_b != base_b:
                skip_snd = {'snd_%d.csv' % base_b, 'snd_%d.csv' % (base_b + 98), 'snd_%d.csv' % (base_b + 99),
                            'snd_%d.xbd' % base_b, 'snd_%d.xhd' % base_b}
            for low in sorted(take):
                if low in skip_snd:
                    continue
                own = bool(pat.search(low))
                if own and low.startswith(bstem) and (low == bstem + '.xrsc' or
                                                      low.endswith(('.znes', '.xznes', '.bnds'))):
                    continue                            # the base's geometry, zones and collision
                out_name = pat.sub(stem, low) if own else low
                if out_name in files:
                    continue                            # the level's own
                if low in by_low:
                    b = PB.read_entry(data, by_low[low])[1]
                else:                                   # shared, not in the base map: any Showdown map's copy
                    src_arch = next((a for a in tgt.archives if a.startswith(group + '/') and a != arch
                                     and low in set(n.lower() for n in names_of(a)[1])), None)
                    if not src_arch:
                        continue
                    sd, sn = names_of(src_arch)
                    b = PB.read_entry(sd, next(n for n in sn if n.lower() == low))[1]
                if own and low.endswith(('.lvl', '.lnes', '.bxes', '.spwn', '.aisp', '.lgt', '.shadows', '.fog',
                                         '.glows', '.sneak', '.fade', '.duel', '.flags', '.csv')):
                    b = pat.sub(stem, b.decode('latin-1')).encode('latin-1')
                files[out_name] = b
                added += 1
            if added:
                log('  %s: a new level -- %d of the Xbox game\'s own files added (%s\'s base, renamed for %s)'
                    % (arch, added, bp, stem))
            # a .lvl listing no lines or no boxes (every level of the game lists some; the Xbox crashed loading one
            # with none, 2026-11-17): the base's lists, renamed (their files were added above)
            lk = next((k for k in files if k.lower() == stem + '.lvl'), None)
            bl = by_low.get(bstem + '.lvl')
            if lk and bl:
                text = files[lk].decode('latin-1')
                btext = pat.sub(stem, PB.read_entry(data, bl)[1].decode('latin-1'))
                filled = []
                for section in ('Lines', 'Boxes'):
                    m = re.search(r'(?is)(^\s*' + section + r'\s*\{)(.*?)(\})', text, re.M)
                    bm = re.search(r'(?is)^\s*' + section + r'\s*\{(.*?)\}', btext, re.M)
                    if m and not m.group(2).split() and bm and bm.group(1).split():
                        names = [n for n in bm.group(1).split() if n.lower() in {k.lower() for k in files}]
                        if names:
                            text = text[:m.start(2)] + '\r\n' + ''.join(n + ' \r\n' for n in names) + text[m.end(2):]
                            filled.append('%s (%d)' % (section, len(names)))
                if filled:
                    files[lk] = text.encode('latin-1')
                    log('  %s: its .lvl listed no %s: %s\'s given (every level has them)'
                        % (arch, ' / '.join(s.split(' ')[0] for s in filled), bp))

    def _assets_record(self):
        return os.path.join(self.de.cache, 'xbox_assets_built.json')

    def _patch_streams(self, streams, st, log):
        """The mod's streams ({name.stm: bytes}) written into their slots in the Xbox game files' stream0..4.dat
        (in place, as the PS2's STREAMS.DAT is written: a stream longer than its slot is left out, said so). One the
        last build wrote and this one does not gets the unedited one back (the reference copy, else the backup)."""
        import hashlib
        from .dave import Dave, FileBacking, SlotOverflow
        rec_path = os.path.join(self.de.cache, 'xbox_streams_built.json')
        try:
            rec = json.load(open(rec_path, encoding='utf-8'))
        except (OSError, ValueError):
            rec = {}
        if not streams and not rec:
            return

        def parts(root):
            out = {}
            if root and os.path.isdir(root):
                for f in os.listdir(root):
                    m = re.fullmatch(r'stream(\d+)\.dat', f.lower())
                    if m and os.path.isfile(os.path.join(root, f)):
                        out['stream%s.dat' % m.group(1)] = os.path.join(root, f)
            return out
        here = parts(st['assets'])
        if not here:
            log('  The Xbox game files have no stream0..4.dat: %d stream(s) of the mod not written' % len(streams))
            return
        daves = {k: Dave(FileBacking(p, writable=True), label=k) for k, p in sorted(here.items())}
        where = {}
        for k, d in daves.items():
            for e in d:
                where.setdefault(e.name.lower(), k)
        unedited = [parts(st.get('reference')), parts(st['backup'] if st.get('backup_exists') else '')]
        new_rec, wrote, same, back, left = {}, [], 0, [], []
        try:
            for name, data in sorted(streams.items()):
                k = where.get(name)
                if k is None:
                    left.append('%s (the Xbox game has no stream of that name)' % name)
                    continue
                d = daves[k]
                sig = hashlib.sha1(data).hexdigest()
                if rec.get(name, {}).get('sig') == sig and d.read(name) == data:
                    new_rec[name] = rec[name]
                    same += 1
                    continue
                try:
                    d.patch(name, data, keep_raw=True, flush=False)
                except SlotOverflow as ex:
                    left.append('%s (%s)' % (name, ex))
                    continue
                new_rec[name] = {'sig': sig, 'file': k}
                wrote.append(name)
            for name, old in rec.items():                      # written before, not now: the unedited one back
                if name in new_rec:
                    continue
                k = old.get('file') or where.get(name)
                if k not in daves and not any(k in u for u in unedited):
                    # (its archive is no longer in the game -- the Studio's own stream5.dat of real-time cutscenes'
                    # streams, rt_*.stm, gone with them: nothing of the disc's to put back -- 2026-12-23, twelve
                    # "could not be found" lines at every build)
                    continue
                orig = None
                for u in unedited:
                    if k in u:
                        ud = Dave(FileBacking(u[k]), label=k)
                        try:
                            orig = ud.read(name)
                        except Exception:                       # noqa: BLE001
                            orig = None
                        finally:
                            ud.backing.close()
                        if orig is not None:
                            break
                if orig is None or k not in daves:
                    log('  %s: the unedited stream could not be found to put back' % name)
                    new_rec[name] = old
                    continue
                daves[k].patch(name, orig, keep_raw=True, flush=False)
                back.append(name)
        finally:
            for d in daves.values():
                try:
                    d.backing.flush()
                    d.backing.close()
                except Exception:                               # noqa: BLE001
                    pass
            with open(rec_path, 'w', encoding='utf-8') as f:
                json.dump(new_rec, f, indent=1)
        if wrote or back or left:
            log('Streams: %d written into the Xbox game\'s stream files%s%s%s' % (
                len(wrote), ', %d unchanged' % same if same else '',
                ', %d put back as unedited' % len(back) if back else '',
                '; left out: ' + '; '.join(left[:6]) if left else ''))

    def _write_assets(self, per, tgt, st, log):
        """The Xbox game's archives with the mod's files in them, written into the recomp's assets folder: each built
        from its unedited copy (the backup) with the files put in. An archive whose files are what they were at the
        last build (and still on disk as written) is left alone; one the last build changed and this one does not
        goes back to its unedited copy. -> {written, restored, same}."""
        import hashlib
        from . import dave as D
        import ps2build as PB
        assets, backup = st['assets'], st['backup']
        try:
            rec = json.load(open(self._assets_record(), encoding='utf-8'))
        except (OSError, ValueError):
            rec = {}

        def real_path(root, arch):
            """The archive's file under root, matching the folder's own case (lvls_m2/colseum2.dat)."""
            cur = root
            for part in arch.split('/'):
                hit = None
                if os.path.isdir(cur):
                    for f in os.listdir(cur):
                        if f.lower() == part.lower():
                            hit = f
                            break
                cur = os.path.join(cur, hit or part.lower())
            return cur
        written, same, restored = [], 0, []
        new_rec = {}
        for arch in sorted(per):
            self.de._stop_point('before writing the Xbox game files')
            files = per[arch]
            sig = hashlib.sha1(b'layout 6')     # 2: game_layout; 3: PS2 strips; 4: .lvl lists; 5/6: .bnds numbers
            for k in sorted(files):
                sig.update(k.encode('utf-8') + b'\0' + hashlib.sha1(files[k]).digest())
            sig = sig.hexdigest()
            dst = real_path(assets, arch)
            old = rec.get(arch)
            if old and old.get('sig') == sig and os.path.isfile(dst) and os.path.getsize(dst) == old.get('size') \
                    and int(os.path.getmtime(dst)) == old.get('mtime'):
                new_rec[arch] = old
                same += 1
                continue
            base, table = {}, None
            if arch in tgt.archives:
                data = tgt.data(arch)                          # the unedited copy (the backup / reference)
                for e in D.Dave(_Bytes(data), arch).entries:
                    if not e.name.endswith('/'):
                        base[e.name.lower()] = PB.read_entry(data, e.name)[1]
                table = PB.file_table(data[:0x800 + sum(struct.unpack_from('<2I', data, 8))])
            base.update(files)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = dst + '.studio-tmp'
            with open(tmp, 'wb') as f:
                f.write(D.create(base))
            # laid out as the game's own (each file stored or compressed as the original's -- the Flash screens
            # (.xck) are read as stored: compressed, the boot logo failed and the game crashed, 2026-11-17 -- in the
            # original's order, no file across a sector)
            PB.game_layout(tmp, table, None)
            os.replace(tmp, dst)
            new_rec[arch] = {'sig': sig, 'size': os.path.getsize(dst), 'mtime': int(os.path.getmtime(dst)),
                             'new': arch not in tgt.archives}
            written.append(arch)
            log('  %s: %d file(s) of the mod -> %s' % (arch, len(files), dst))
        for arch, old in rec.items():                           # built before, not now: back to unedited
            if arch in new_rec:
                continue
            dst = real_path(assets, arch)
            src = real_path(backup, arch)
            try:
                if old.get('new') or not os.path.isfile(src):
                    if os.path.isfile(dst):
                        os.remove(dst)
                else:
                    shutil.copy2(src, dst)
                restored.append(arch)
                log('  %s: no mod files now -- put back as unedited' % arch)
            except OSError as ex:
                log('  %s could not be put back: %s' % (arch, ex))
                new_rec[arch] = old
        with open(self._assets_record(), 'w', encoding='utf-8') as f:
            json.dump(new_rec, f, indent=1)
        return {'written': written, 'restored': restored, 'same': same}

    def _disc_edits(self, targeted, master, loose, log):
        """[(archive, inner path, bytes)]: files of the working disc that differ from the stock disc and that the
        mods folder does not give (modpack.scan: the same comparison a mod pack export makes)."""
        from . import modpack
        from .game import Game
        s = self.de.s
        try:
            # its own handles: the Studio's shared one on the stock disc can be closed under it ("I/O operation on
            # closed file" the first time, 2026-11-17)
            stock = Game(s.vanilla_path, writable=False)
            work = Game(s.modded_path, writable=False)
        except Exception as ex:                                 # noqa: BLE001
            log('The working disc could not be read (%s): only the Data Editor\'s mods folder goes to the Xbox' % ex)
            return []
        try:
            rows = self._scan_cached(stock, work, log)
        finally:
            for gm in (work, stock):
                try:
                    gm.close()
                except Exception:                               # noqa: BLE001
                    pass
        # by name within its archive: the PS2 build puts a .dat folder's subfolders' files at the archive's top
        # (swat.dat/gbw/gbw_lods.rsc is the disc's swat.dat:gbw_lods.rsc)
        given = {(a.lower(), inner.rsplit('/', 1)[-1].lower()) for a, items in targeted.items() for inner, _p in items}
        by_name = set(master) | set(loose)
        out = []
        for r in rows:
            arch, name = r['archive'].lower(), r['name']
            base = name.rsplit('/', 1)[-1].lower()
            if (arch, base) in given or base in by_name:
                continue
            out.append((arch, name, r['data']))
        return out

    def _scan_cached(self, stock, work, log):
        """modpack.scan, archive by archive, cached: an archive whose bytes on the working disc are what they were at
        the last build (a CRC of the whole archive) reuses that build's list of its changed files instead of
        comparing every file again. -> rows as modpack.scan's."""
        import zlib
        from . import modpack
        root = os.path.join(self.de.cache, 'xbox_scan')
        os.makedirs(root, exist_ok=True)
        try:
            idx = json.load(open(os.path.join(root, 'index.json'), encoding='utf-8'))
        except (OSError, ValueError):
            idx = {}
        stock_archives = {a.upper() for a in stock.archives()}
        rows, new_idx, rescanned = [], {}, 0
        for arc in work.archives():
            if arc.upper() not in stock_archives:
                continue
            self.de._stop_point('while comparing the working disc')
            rec = work.iso.get(arc)
            crc, off, left = 0, rec.offset if hasattr(rec, 'offset') else rec.lba * 2048, rec.size
            while left > 0:
                n = min(left, 8 << 20)
                crc = zlib.crc32(work.iso.read_at(off, n), crc)
                off += n
                left -= n
            key = '%08x:%d' % (crc, rec.size)
            old = idx.get(arc.upper())
            folder = os.path.join(root, re.sub(r'[^a-z0-9_.-]+', '_', arc.lower()))
            if old and old.get('key') == key and all(os.path.isfile(os.path.join(folder, f)) for f in old['files']):
                for name, f in zip(old['names'], old['files']):
                    rows.append({'archive': arc, 'name': name, 'data': open(os.path.join(folder, f), 'rb').read()})
                new_idx[arc.upper()] = old
                continue
            rescanned += 1

            class _One:                                         # the scan over this one archive
                def __init__(self, g):
                    self.g = g
                    self._cache = g._cache

                def archives(self):
                    return [arc]

                def archive(self, a):
                    return self.g.archive(a)
            got, _new = modpack.scan(_One(stock), _One(work))
            shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(folder, exist_ok=True)
            names, files = [], []
            for k, r in enumerate(got):
                f = '%05d.bin' % k
                with open(os.path.join(folder, f), 'wb') as fh:
                    fh.write(r['data'])
                names.append(r['name'])
                files.append(f)
                rows.append({'archive': arc, 'name': r['name'], 'data': r['data']})
            new_idx[arc.upper()] = {'key': key, 'names': names, 'files': files}
        with open(os.path.join(root, 'index.json'), 'w', encoding='utf-8') as f:
            json.dump(new_idx, f)
        log('Working disc compared with the stock disc: %d archive(s) changed since the last build looked again'
            % rescanned)
        return rows

    def _name_alternates(self, out, log):
        """Players 2-4's per-texture alternates (the Showdown editor's <code>0N_<k>.tex, k = the texture's place in
        the order the model's parts use them) named for the Xbox after the texture they replace: gbw02_vest.xtex.
        The recomp's alttex (src/game/alttex.cpp) looks each texture of the model up by that name."""
        from . import altlooks as AL
        orders = {}
        renamed = 0
        for arch, files in out.items():
            for inner in list(files):
                base = inner.rsplit('/', 1)[-1]
                m = re.match(r'(?i)^(.+?)(0[2-4])_(\d+)\.xtex$', base)
                if not m:
                    continue
                code, n, k = m.group(1).lower(), m.group(2), int(m.group(3))
                if code not in orders:
                    bundle = self.mx._mod_or_disc('swat.dat', '%s_lods.rsc' % code)
                    try:
                        orders[code] = [t['name'] for t in AL.part_order(bundle)] if bundle else []
                    except Exception:                           # noqa: BLE001
                        orders[code] = []
                if k >= len(orders[code]):
                    continue
                # named WITHOUT the picture's extension (gbw02_vest.xtex, not gbw02_vest.png.xtex): the game asks for
                # "gbw02_Vest" and opens gbw02_vest.xtex; the recomp's .png. alias is for loose mods files only, and
                # these go into swat.dat (2026-11-29: P2-4 drew player 1's textures on the Xbox)
                tname = orders[code][k]
                stem, ext = os.path.splitext(tname)
                if ext.lower() in ('.png', '.tga', '.bmp', '.jpg', '.jpeg', '.dds'):
                    tname = stem
                new = inner[:len(inner) - len(base)] + '%s%s_%s.xtex' % (code, n, tname.lower())
                files[new] = files.pop(inner)
                renamed += 1
        if renamed:
            log('%d alternate texture(s) for players 2-4 named after the textures they replace (as the recomp '
                'looks them up)' % renamed)

    def _record_path(self):
        return os.path.join(self.de.cache, 'xbox_last_build.tsv')

    def record_build(self, every):
        import hashlib
        with open(self._record_path(), 'w', encoding='utf-8') as f:
            for k, path in sorted(every.items()):
                try:
                    f.write('%s\t%s\n' % (k, hashlib.md5(open(path, 'rb').read()).hexdigest()))
                except OSError:
                    pass

    def last_build(self):
        """{mod key: md5} of the last Xbox build (the PS2 build's twin, last_build.tsv)."""
        out = {}
        try:
            for line in open(self._record_path(), encoding='utf-8'):
                k, _, md5 = line.rstrip('\n').partition('\t')
                if k:
                    out[k] = md5
        except OSError:
            pass
        return out

    def platform(self):
        return self._read().get('platform') if self._read().get('platform') in ('ps2', 'xbox') else 'ps2'

    def _base_geometry(self, arch, base_own, names, tgt, base_geo, convert):
        """A new level whose geometry (bundle, zones, collision lists) is still the base map's, all of it or a part:
        the rest of the base's files come from the Xbox game (_complete_new_levels), these did not, and the level was
        left out of the game or had no zones (2026-12-31: a New .dat story level nobody had edited yet). All of it
        unchanged: the Xbox game's own, renamed. Some edited: the others converted with them."""
        group, _, name = arch.lower().rpartition('/')
        stem = 'lvl_' + name[:-4]
        if group not in self._XBOX_BASES or stem + '.xrsc' in names:
            return

        def geometry(low):
            low = low.rsplit('/', 1)[-1]
            return low == stem + '.rsc' or (low.startswith(stem) and low.endswith(('.znes', '.bnds')))
        mine = [(i, p) for i, p in base_own if geometry(i.lower())]
        if not mine:
            return
        bp, bstem = self._XBOX_BASES[group]
        if {i.lower() for i, _p in mine} != {n for n in names if geometry(n)} or bp not in tgt.archives:
            convert.extend((arch, i, p) for i, p in mine)
            return
        pat = re.compile(r'(?<![a-z0-9])' + re.escape(bstem) + r'(?=[_.]|$)', re.I)
        for n in tgt.archives[bp]['names']:
            low = n.lower()
            if low == bstem + '.xrsc' or (low.startswith(bstem) and low.endswith(('.znes', '.xznes', '.bnds'))):
                b = tgt.get(bp, n)
                if not low.endswith('.xrsc'):
                    b = pat.sub(stem, b.decode('latin-1')).encode('latin-1')
                base_geo.setdefault(arch, {})[pat.sub(stem, low)] = b

    def _ps2_own(self, arch, inner, data, src, in_ps2):
        """Whether a PS2 file of the mods folder is only the PS2 game's own: the disc archive's copy, or in an
        archive the disc has not, the copy of the PS2 base map the Studio laid in (lvl_ranch2 -> lvl_<map>)."""
        name = inner.rsplit('/', 1)[-1]
        if in_ps2:
            clean = src.get(arch, inner)
            return clean is not None and clean == data
        _a, any_copy = src.find(name.lower())
        if any_copy is not None and any_copy == data:
            return True
        group, base = arch.rsplit('/', 1) if '/' in arch else ('', arch)
        b = self.mx._BASES.get(group)
        if not b:
            return False
        bp, bstem = b
        stem = 'lvl_' + os.path.splitext(base)[0].lower()
        bname = re.sub(re.escape(stem) + r'(?=[_.]|$)', bstem, name, flags=re.I)
        bdata = src.get(bp, bname)
        if bdata is None:
            return False
        if bdata == data:
            return True
        if MC_is_text(bdata):
            pat = re.compile(re.escape(bstem) + r'(?=[_.]|$)', re.I)
            return pat.sub(stem, bdata.decode('latin-1')).encode('latin-1') == data
        return False

    @staticmethod
    def _split(rel, tgt, src):
        """A converted file's path -> (archive, inner path); 'master/...' -> ('', name)."""
        low = rel.lower()
        if low.startswith('master/'):
            return '', rel.split('/', 1)[1]
        archs = sorted(set(tgt.archives) | set(src.archives), key=len, reverse=True)
        for a in archs:
            if low.startswith(a.lower() + '/'):
                return a, rel[len(a) + 1:]
        parts = rel.split('/')
        for n in range(len(parts) - 1, 0, -1):
            if parts[n - 1].lower().endswith('.dat'):
                return '/'.join(parts[:n]).lower(), '/'.join(parts[n:])
        return '', rel

    @staticmethod
    def _clashes(arch, inner, tgt):
        """Whether replacing this file by name would reach another archive's DIFFERENT file of that name."""
        name = inner.rsplit('/', 1)[-1].lower()
        holders = tgt.holders.get(name, set())
        others = [a for a in holders if a != arch]
        if not others:
            return False
        if arch.lower().startswith('lvls_'):
            # a level's own file: the mod changes that level only (each level's data.plyr is the same on the Xbox
            # disc, 64 of them; loose, the change would reach all 64)
            return True
        mine = tgt.get(arch, inner)
        for a in others:
            try:
                if tgt.get(a, name) != mine:
                    return True
            except Exception:                                   # noqa: BLE001
                return True
        return False


from .dataeditor import _Bytes  # noqa: E402  (a Dave backing over bytes)


def MC_is_text(d):
    return b'\0' not in d[:4096]


def xbox(de):
    if getattr(de, '_xbox', None) is None:
        de._xbox = Xbox(de)
    return de._xbox
