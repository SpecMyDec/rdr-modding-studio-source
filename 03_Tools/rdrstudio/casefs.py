"""Linux: a file is found whatever the capitals of its name, as on Windows.

The game's files, the mods folder and everything the Studio makes from them were named on Windows, where SWAT.DAT,
Swat.dat and swat.dat are one file: a mod says lvls_m2 in one place and LVLS_M2 in another and means the same folder.
On Linux those are two, and a mod made on Windows would quietly lose half of itself. So the file calls are wrapped
here: a path that is not there as written is looked for again without regard to capitals, folder by folder. A path
that is there as written costs nothing extra.

Folders are also listed in name order, as Windows lists them: Linux gives them in any order.

install() does nothing on Windows. RDR_CASE_SENSITIVE=1 leaves Linux as it is.
"""
from __future__ import annotations

import builtins
import functools
import io
import os
import time

_installed = False
_real = {}
_names = {}                      # folder -> (its date, {lower-case name: name})


def _listing(folder):
    """{lower-case name: name} of a folder. Kept until the folder's date changes; not kept at all while the date is
    so new that a second change could carry the same one."""
    st = _real["stat"](folder)
    hit = _names.get(folder)
    if hit and hit[0] == st.st_mtime_ns:
        return hit[1]
    out = {}
    for n in sorted(_real["listdir"](folder)):
        out.setdefault(n.lower(), n)
    if time.time_ns() - st.st_mtime_ns > 200_000_000:
        if len(_names) > 4096:
            _names.clear()
        _names[folder] = (st.st_mtime_ns, out)
    return out


def _there(p):
    try:
        _real["lstat"](p)
        return True
    except (OSError, ValueError):
        return False


def resolve(path):
    """The path as it is spelled on the disk. What is not there in any spelling keeps the name given, in the folder
    as it is spelled."""
    if isinstance(path, int) or path is None:
        return path
    try:
        p = os.fspath(path)
    except TypeError:
        return path
    if not isinstance(p, str) or not p or "\0" in p or _there(p):
        return path
    q = p.rstrip("/")
    folder, name = os.path.split(q)
    if not name or name in (".", ".."):
        return path
    if folder and not _there(folder):
        folder = resolve(folder)
        if not _there(folder):
            return path
    try:
        name = _listing(folder or ".").get(name.lower(), name)
    except OSError:
        return path
    return os.path.join(folder, name) if folder else name


def _one(fn):
    """A call whose first argument is a path."""
    @functools.wraps(fn)
    def call(path, *a, **k):
        if k.get("dir_fd") is not None:
            return fn(path, *a, **k)
        return fn(resolve(path), *a, **k)
    return call


def _opener(fn):
    @functools.wraps(fn)
    def open(file, *a, **k):                               # noqa: A001 - it stands in for open()
        return fn(resolve(file), *a, **k)
    return open


def _two(fn):
    """rename / replace. Changing only the capitals of a name is a rename, not "onto itself"."""
    @functools.wraps(fn)
    def call(src, dst, *a, **k):
        if k.get("src_dir_fd") is not None or k.get("dst_dir_fd") is not None:
            return fn(src, dst, *a, **k)
        s, d = resolve(src), resolve(dst)
        try:
            if isinstance(d, str) and os.path.abspath(os.fspath(s)) == os.path.abspath(d):
                d = os.path.join(os.path.dirname(d), os.path.basename(os.fspath(dst).rstrip("/")))
        except TypeError:
            pass
        return fn(s, d, *a, **k)
    return call


def _listdir(path="."):
    if isinstance(path, int):
        return _real["listdir"](path)
    return sorted(_real["listdir"](resolve(path)), key=lambda n: n.upper() if isinstance(n, str) else n)


class _Scan:
    """os.scandir's iterator, in name order."""

    def __init__(self, it):
        with it:
            self._rows = iter(sorted(it, key=lambda e: e.name.upper() if isinstance(e.name, str) else e.name))

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._rows)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def close(self):
        self._rows = iter(())


def _scandir(path="."):
    if isinstance(path, int):
        return _real["scandir"](path)
    return _Scan(_real["scandir"](resolve(path)))


def install(force=False):
    """Wraps the file calls. force: on Windows too (the test)."""
    global _installed
    if _installed or not (force or (os.name == "posix" and os.environ.get("RDR_CASE_SENSITIVE") != "1")):
        return False
    _installed = True
    one = ("stat", "lstat", "open", "mkdir", "remove", "unlink", "rmdir", "utime", "chmod", "access", "truncate",
           "readlink", "chown", "statvfs", "listxattr", "getxattr", "setxattr", "removexattr")   # (shutil's copies ask these)
    for n in one + ("rename", "replace", "listdir", "scandir"):
        if hasattr(os, n):
            _real[n] = getattr(os, n)
    _real["bopen"] = builtins.open
    new = {n: _one(_real[n]) for n in one if n in _real}
    new.update({n: _two(_real[n]) for n in ("rename", "replace") if n in _real})
    new["listdir"] = functools.wraps(_real["listdir"])(_listdir)
    new["scandir"] = functools.wraps(_real["scandir"])(_scandir)
    for n, fn in new.items():
        setattr(os, n, fn)
        # the sets that say what a call can do hold the calls themselves (shutil asks them)
        for able in (os.supports_dir_fd, os.supports_effective_ids, os.supports_fd, os.supports_follow_symlinks):
            if _real[n] in able:
                able.add(fn)
    builtins.open = io.open = _opener(_real["bopen"])
    return True


def uninstall():
    """Everything as it was (the test)."""
    global _installed
    if not _installed:
        return
    for n, fn in _real.items():
        if n != "bopen":
            for able in (os.supports_dir_fd, os.supports_effective_ids, os.supports_fd, os.supports_follow_symlinks):
                able.discard(getattr(os, n))
            setattr(os, n, fn)
    builtins.open = io.open = _real["bopen"]
    _names.clear()
    _installed = False
