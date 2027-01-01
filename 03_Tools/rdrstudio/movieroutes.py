"""Media > Videos/Pictures: the movies of both games, watched and replaced (movies.py does the work).

GET  /api/videos                              every movie: its name, on the PS2 disc / in the Xbox game, replaced in the mod
GET  /api/movie_watch.mp4?name=&console=      an .mp4 of it the page plays (made once; seeking by byte ranges)
POST /api/movie_replace?name=&console=&file=  the body is the new video's bytes: PS2 -- any video (or a .pss as it is)
                                              made the game's PSS, into the mod and onto the working disc; Xbox -- a .bik,
                                              into the mod and the recomp's mods folder
POST /api/movie_restore?name=&console=        the game's own movie back
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
import urllib.parse

from . import movies as M


def _de(s):
    from .studio import _data_editor_for
    return _data_editor_for(s)


def _xbox_state(s):
    try:
        from .xboxmode import xbox as _xbox
        return _xbox(_de(s)).state()
    except Exception:                                        # noqa: BLE001
        return {}


def _ps2_files(s):
    """{stem: iso file} of the PS2 disc's movies (the working disc's)."""
    out = {}
    for f in s.disc.iso.files():
        if f.path.upper().endswith(".PSS"):
            out[f.path.split("/")[-1].split(";")[0].rsplit(".", 1)[0].lower()] = f
    return out


def _xbox_paths(s):
    """{stem: path} of the Xbox game's movies, the mod's replacements first."""
    st, out = _xbox_state(s), {}
    for d in (st.get("backup"), st.get("assets"), st.get("out"), os.path.join(_de(s).mods, "Movies")):
        if not d:
            continue
        for base in ((d,) if d.endswith("Movies") or d == st.get("out") else (os.path.join(d, "bik"),)):
            if os.path.isdir(base):
                for f in os.listdir(base):
                    if f.lower().endswith(".bik"):
                        out[f[:-4].lower()] = os.path.join(base, f)
    return out


def _replaced(s, stem):
    d = os.path.join(_de(s).mods, "Movies")
    return {"ps2": os.path.isfile(os.path.join(d, stem + ".pss")), "xbox": os.path.isfile(os.path.join(d, stem + ".bik"))}


def get(h, s, route, q):
    one = lambda k, d=None: (q.get(k) or [d])[0]           # noqa: E731
    if route == "videos":
        ps2 = _ps2_files(s)
        xb = _xbox_paths(s)
        rows = []
        for stem in sorted(set(ps2) | set(xb)):
            rows.append(dict(name=stem, ps2=stem in ps2, xbox=stem in xb,
                             ps2_bytes=ps2[stem].size if stem in ps2 else None,
                             xbox_bytes=os.path.getsize(xb[stem]) if stem in xb else None,
                             replaced=_replaced(s, stem)))
        return h._send(200, dict(ok=True, videos=rows, ffmpeg=bool(M.find_ffmpeg())))
    if route == "movie_watch.mp4":
        stem, console = (one("name") or "").lower(), one("console") or "ps2"
        try:
            if console == "xbox":
                src = _xbox_paths(s).get(stem)
                if not src:
                    return h._send(404, {"error": "the Xbox game has no movie %s" % stem})
                st = os.stat(src)
                path = M.watch_mp4(_de(s).cache, "xbox|%s|%d|%d" % (src, st.st_size, int(st.st_mtime)),
                                   lambda p: shutil.copyfile(src, p))
            else:
                f = _ps2_files(s).get(stem)
                if not f:
                    return h._send(404, {"error": "the PS2 disc has no movie %s" % stem})
                data = s.disc.iso.read_at(f.lba * 2048, f.size)
                path = M.watch_mp4(_de(s).cache, "ps2|" + hashlib.md5(data).hexdigest(),
                                   lambda p: open(p, "wb").write(data), ps2_pss=data)
        except M.MovieError as ex:
            return h._send(500, {"error": str(ex)})
        return _send_file(h, path, M.WATCH[1])
    return h._send(404, {"error": "no route %s" % route})


def _send_file(h, path, ctype):
    """A file, whole or the byte range asked for (the player seeks by ranges)."""
    size = os.path.getsize(path)
    a, b = 0, size - 1
    m = re.match(r"bytes=(\d*)-(\d*)", h.headers.get("Range") or "")
    if m and (m.group(1) or m.group(2)):
        if m.group(1):
            a = int(m.group(1))
            b = int(m.group(2)) if m.group(2) else size - 1
        else:
            a = max(0, size - int(m.group(2)))
        b = min(b, size - 1)
        h.send_response(206)
        h.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
    else:
        h.send_response(200)
    h.send_header("Content-Type", ctype)
    h.send_header("Accept-Ranges", "bytes")
    h.send_header("Content-Length", str(b - a + 1))
    h.end_headers()
    try:
        with open(path, "rb") as f:
            f.seek(a)
            left = b - a + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                h.wfile.write(chunk)
                left -= len(chunk)
    except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
        pass


def post(h, s, parsed):
    q = urllib.parse.parse_qs(parsed.query)
    one = lambda k, d=None: (q.get(k) or [d])[0]           # noqa: E731
    stem = re.sub(r"[^a-z0-9_]", "", (one("name") or "").lower())
    console = one("console") or "ps2"
    route = parsed.path[5:]
    de = _de(s)
    try:
        if route == "movie_restore":
            folder = os.path.join(de.mods, "Movies")
            if console == "xbox":
                for d in (folder, _xbox_state(s).get("out")):
                    p = os.path.join(d, stem + ".bik") if d else None
                    if p and os.path.isfile(p):
                        os.remove(p)
            else:
                p = os.path.join(folder, stem + ".pss")
                if os.path.isfile(p):
                    os.remove(p)
                de.put_movie_back(stem + ".pss")
            return h._send(200, dict(ok=True, name=stem, console=console, restored=True))
        if route != "movie_replace":
            return h._send(404, {"error": "no route %s" % route})
        n = int(h.headers.get("Content-Length") or 0)
        if not stem or not n:
            return h._send(200, dict(ok=False, error_text="Pick a movie and a video file."))
        given = (one("file") or "video").lower()
        tmp = tempfile.mkdtemp(prefix="rdr_movin_")
        try:
            src = os.path.join(tmp, "in" + os.path.splitext(given)[1][:8])
            with open(src, "wb") as f:
                left = n
                while left > 0:
                    chunk = h.rfile.read(min(1 << 20, left))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            if console == "xbox":
                if not given.endswith(".bik"):
                    return h._send(200, dict(ok=False, error_text=(
                        "The Xbox game plays Bink (.bik) movies, and the Studio cannot make those: make a .bik of "
                        "your video with RAD Game Tools' free Bink tools and replace the Xbox movie with that. "
                        "The PS2 movie can be made from any video here.")))
                folder = os.path.join(de.mods, "Movies")
                os.makedirs(folder, exist_ok=True)
                shutil.copyfile(src, os.path.join(folder, stem + ".bik"))
                out = _xbox_state(s).get("out")
                if out and os.path.isdir(os.path.dirname(out)):
                    os.makedirs(out, exist_ok=True)
                    shutil.copyfile(src, os.path.join(out, stem + ".bik"))
                return h._send(200, dict(ok=True, name=stem, console="xbox", bytes=os.path.getsize(src)))
            if stem not in _ps2_files(s):
                return h._send(200, dict(ok=False, error_text="The PS2 disc has no movie %s." % stem))
            with open(src, "rb") as f:
                head = f.read(4)
            data = open(src, "rb").read() if given.endswith(".pss") and head == b"\0\0\1\xba" else M.make_pss(src)
            de.put_movie(stem.upper() + ".PSS", data)
            try:
                s._side_cache_clear()
            except Exception:                                # noqa: BLE001
                pass
            return h._send(200, dict(ok=True, name=stem, console="ps2", bytes=len(data)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    except (M.MovieError, ValueError, OSError) as ex:
        return h._send(200, dict(ok=False, error_text=str(ex)))
