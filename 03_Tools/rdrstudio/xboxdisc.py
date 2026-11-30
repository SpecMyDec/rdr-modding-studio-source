"""The Xbox game's files read the way the Studio reads the PS2 disc (Media > Audio with Game: Xbox picked, 2026-11-30).

The Xbox game is a folder, not an ISO: banks.dat, swat.dat, front.dat, lvls_*/*.dat ... and its streams split over
stream0.dat .. stream4.dat where the PS2 has one STREAMS.DAT. XboxDisc.archive("STREAMS.DAT") is the five as one
archive, so streams.py lists and plays the Xbox's streams as it does the PS2's.
"""
from __future__ import annotations

import os

from .dave import Dave, FileBacking

STREAMS = "STREAMS.DAT"


class MultiDave:
    """Several Dave archives as one: entries of all, read from the one each came from."""

    def __init__(self, daves, label=""):
        self.daves = daves
        self.label = label
        self._of = {}
        self._entries = []
        for d in daves:
            for e in d:
                if e.name.lower() not in self._of:
                    self._of[e.name.lower()] = d
                    self._entries.append(e)

    def __len__(self):
        return len(self._entries)

    def __iter__(self):
        return iter(self._entries)

    def dave_of(self, entry_or_name):
        n = entry_or_name if isinstance(entry_or_name, str) else entry_or_name.name
        d = self._of.get(n.lower())
        if d is None:
            raise KeyError(n)
        return d

    def backing_for(self, entry):
        return self.dave_of(entry).backing

    def find(self, name):
        return self.dave_of(name).find(name)

    def read(self, name_or_entry):
        return self.dave_of(name_or_entry).read(name_or_entry)


class XboxDisc:
    def __init__(self, root):
        self.root = root
        self.path = "xbox:" + root
        self._cache = {}
        self._files = {}
        for dp, _dn, fns in os.walk(root):
            for fn in fns:
                if fn.lower().endswith(".dat"):
                    rel = os.path.relpath(os.path.join(dp, fn), root).replace(os.sep, "/").upper()
                    self._files[rel] = os.path.join(dp, fn)

    def archives(self):
        return sorted(self._files)

    def archive(self, name):
        key = name.upper()
        if key not in self._cache:
            if key == STREAMS and key not in self._files:
                parts = sorted(k for k in self._files if k.startswith("STREAM") and k[6:-4].isdigit())
                if not parts:
                    raise KeyError("the Xbox game has no stream0.dat ... stream4.dat")
                self._cache[key] = MultiDave([Dave(FileBacking(self._files[k]), label=k) for k in parts], label=key)
            else:
                if key not in self._files:
                    raise KeyError("the Xbox game has no %s" % name)
                self._cache[key] = Dave(FileBacking(self._files[key]), label=key)
        return self._cache[key]

    def read(self, archive, filename):
        return self.archive(archive).read(filename)

    def close(self):
        for d in self._cache.values():
            for one in getattr(d, "daves", [d]):
                try:
                    one.backing.close()
                except Exception:                           # noqa: BLE001
                    pass
        self._cache = {}
