"""Each console its own mod while Sync edits is off (2026-12-06).

The Data Editor's mods folder is the PS2's mod (the PS2 build's input, as before). What the Xbox has differently lives
beside it, in the Xbox layer (data_editor/xbox_only/ + xbox_only.json), one entry per file:

  kind 'kept'  a PS2 edit made with Sync edits off changed this file in the mods folder: the entry holds the Xbox's
               version from before (or `gone`: the Xbox has the stock file), so the Xbox keeps it
  kind 'xbox'  an edit made with Game: Xbox picked and Sync edits off: the Xbox's own version (the PS2 never sees it)
               `ps2_too`: the PS2 changed the file afterwards as well

The Xbox side (the level editor's view with Game: Xbox, the Xbox build) reads the mods folder with the layer on top.
Sync to Xbox drops the 'kept' entries (and the 'xbox' ones the PS2 changed too): the PS2's edits reach the Xbox.
Sync to PS2 moves the 'xbox' entries into the mods folder (waiting for the PS2 build): the Xbox's edits reach the PS2.
With Sync edits on, an edit goes to both at once (its entry, if any, dropped) and the page syncs by itself.
"""
from __future__ import annotations

import time
import json
import os


def sync_on(de):
    """Whether Sync edits is on (data_editor/sync_edits.json)."""
    try:
        return bool(json.load(open(os.path.join(de.home, 'sync_edits.json'), encoding='utf-8')).get('on'))
    except (OSError, ValueError, AttributeError):
        return False


def set_sync(de, on):
    with open(os.path.join(de.home, 'sync_edits.json'), 'w', encoding='utf-8') as fh:
        json.dump({'on': bool(on)}, fh)


def key_of(archive, name):
    return archive.replace('\\', '/').lower() + '/' + name.replace('\\', '/').lower()


class XboxLayer:
    def __init__(self, de):
        self.de = de
        self.root = os.path.join(de.home, 'xbox_only')
        self.idx = os.path.join(de.home, 'xbox_only.json')

    # ---- the index
    def entries(self):
        try:
            return json.load(open(self.idx, encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def _save(self, ents):
        if not ents:
            try:
                os.remove(self.idx)
            except OSError:
                pass
            return
        tmp = self.idx + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(ents, fh, indent=1, sort_keys=True)
        # another program (a virus scan, the search index) may hold the file for a moment: Windows refuses the swap then, and
        # a whole build stopped on it (2026-12-27)
        for k in range(40):
            try:
                return os.replace(tmp, self.idx)
            except PermissionError:
                if k == 39:
                    raise
                time.sleep(0.05 + 0.01 * k)

    def path(self, key):
        return os.path.join(self.root, *key.split('/'))

    def stamp(self):
        try:
            st = os.stat(self.idx)
            return '%d:%d' % (st.st_size, st.st_mtime_ns)
        except OSError:
            return '-'

    # ---- one file
    def get(self, archive, name):
        return self.entries().get(key_of(archive, name))

    def read(self, archive, name):
        """(True, bytes or None for the stock file) when the layer has the file, else (False, None)."""
        k = key_of(archive, name)
        e = self.entries().get(k)
        if e is None:
            return False, None
        if e.get('gone'):
            return True, None
        try:
            with open(self.path(k), 'rb') as fh:
                return True, fh.read()
        except OSError:
            return True, None

    def put(self, archive, name, data, kind, ps2_too=False):
        """The Xbox's version of a file (data None: the stock one)."""
        k = key_of(archive, name)
        ents = self.entries()
        p = self.path(k)
        if data is None:
            if os.path.isfile(p):
                os.remove(p)
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = p + '.tmp'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, p)
        ents[k] = {'archive': archive.replace('\\', '/'), 'name': name.replace('\\', '/'), 'kind': kind,
                   'gone': data is None, 'ps2_too': bool(ps2_too)}
        self._save(ents)

    def drop(self, archive=None, name=None, key=None):
        k = key or key_of(archive, name)
        ents = self.entries()
        if ents.pop(k, None) is None:
            return False
        p = self.path(k)
        if os.path.isfile(p):
            os.remove(p)
        self._save(ents)
        return True

    def mark_ps2_too(self, archive, name):
        k = key_of(archive, name)
        ents = self.entries()
        if k in ents:
            ents[k]['ps2_too'] = True
            self._save(ents)

    def clear(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)
        self._save({})

    # ---- counts for the header's Sync buttons
    def counts(self):
        ents = self.entries()
        own = sum(1 for e in ents.values() if e.get('kind') == 'xbox')
        behind = sum(1 for e in ents.values() if e.get('kind') == 'kept' or e.get('ps2_too'))
        return own, behind

    def names(self, which):
        ents = self.entries()
        if which == 'own':
            return sorted('%s/%s' % (e['archive'], e['name']) for e in ents.values() if e.get('kind') == 'xbox')
        return sorted('%s/%s' % (e['archive'], e['name']) for e in ents.values()
                      if e.get('kind') == 'kept' or e.get('ps2_too'))

    # ---- the two Syncs
    def sync_to_xbox(self):
        """The PS2's edits go to the Xbox: the Xbox's kept versions dropped. -> how many."""
        ents = self.entries()
        gone = [k for k, e in ents.items() if e.get('kind') == 'kept' or e.get('ps2_too')]
        for k in gone:
            self.drop(key=k)
        return len(gone)

    def sync_to_ps2(self):
        """The Xbox's own edits go to the PS2: each into the mods folder (waiting for the PS2 build). -> how many."""
        ents = self.entries()
        moved = 0
        for k, e in list(ents.items()):
            if e.get('kind') != 'xbox':
                continue
            dest = os.path.join(self.de.mods, *e['archive'].lower().split('/'), *e['name'].split('/'))
            if e.get('gone'):
                if os.path.isfile(dest):
                    os.remove(dest)
            else:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(self.path(k), 'rb') as src, open(dest + '.tmp', 'wb') as out:
                    out.write(src.read())
                os.replace(dest + '.tmp', dest)
                try:
                    self.de.ps2_waiting_set(e['archive'], e['name'])
                except Exception:                               # noqa: BLE001
                    pass
            self.drop(key=k)
            moved += 1
        return moved

    # ---- the Xbox side's inputs
    def overlay(self, archive, files):
        """{inner (lower, /): path} of a .dat folder's files as the Xbox has them: the layer's on top (a stock one
        taken out)."""
        pre = archive.replace('\\', '/').lower() + '/'
        for k, e in self.entries().items():
            if not k.startswith(pre):
                continue
            inner = k[len(pre):]
            if e.get('gone'):
                files.pop(inner, None)
            else:
                files[inner] = self.path(k)
        return files
