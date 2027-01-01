"""The shell on Linux (the AppImage): the Qt window, its file dialogs and downloads, restarting, updating, and the
start-up check the AppImage is built with. Every function is safe to call on Windows, where it changes nothing."""

import os
import shutil
import subprocess
import sys
import threading
import time

LINUX = os.name == "posix"


def system():
    """rdrstudio.system, importable before the toolkit's folder is on the path (running from source)."""
    try:
        from rdrstudio import system as m
    except ImportError:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        from rdrstudio import system as m
    return m


def types(label, exts):
    """A file dialog's file_types. Linux dialogs mind capitals (GAME.ISO is not *.iso), and its *.* leaves out every
    file without a dot, which its programs are."""
    if not LINUX:
        return ("%s (%s)" % (label, ";".join("*." + e for e in exts)), "All files (*.*)")
    every = []
    for e in exts:
        every += [x for x in (e, e.lower(), e.upper()) if x not in every]
    return ("%s (%s)" % (label, ";".join("*." + e for e in every)), "All files (*)")


def gui():
    """webview.start's extra arguments."""
    if not LINUX:
        return {}
    _fix_downloads()
    return {"gui": "qt"}


def _fix_downloads():
    """pywebview 6.2.1 saves a download with setPath, which Qt 6 no longer has, and offers the address's last part as
    its name -- for a file the page makes, a row of random letters. The name the page gave it, and Qt 6's own calls."""
    from webview.platforms import qt

    def asked(self, download):
        name = download.downloadFileName() if hasattr(download, "downloadFileName") else ""
        start = os.path.join(system().documents(), name or "download")
        path, _ = qt.QFileDialog.getSaveFileName(self, self.localization["global.saveFile"], start)
        if not path:
            download.cancel()
            return
        download.setDownloadDirectory(os.path.dirname(path))
        download.setDownloadFileName(os.path.basename(path))
        download.accept()
    qt.BrowserView.on_download_requested = asked


# ---------------------------------------------------------------- restart, update
def _me():
    """What starts this app again: the AppImage file, the program, or python and the script."""
    a = os.environ.get("APPIMAGE")
    if a and os.path.isfile(a):
        return [a]
    return [sys.executable] if getattr(sys, "frozen", False) else [sys.executable] + sys.argv


def restart_when_closed():
    """A small waiting shell that starts the app again once this one has let go of the disc."""
    subprocess.Popen(["/bin/sh", "-c", 'n=0; while kill -0 "$0" 2>/dev/null && [ $n -lt 120 ]; do sleep 0.5; '
                      'n=$((n+1)); done; exec "$@"', str(os.getpid())] + _me(),
                     env=system().outside_env(), start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def apply_update(api, up, window):
    """The release's AppImage in this one's place: downloaded beside it, checked, and put over it whole."""
    import hashlib
    import urllib.request
    here = os.environ.get("APPIMAGE")
    if not here or not os.path.isfile(here):
        return {"ok": False, "error": "Updating works in the AppImage only (this one runs from an unpacked folder)."}
    new = here + ".new"
    hdr = {"User-Agent": "RDR-Modding-Studio-updater", "Accept": "application/octet-stream"}
    try:
        total = int(up["zip"].get("size") or 0)
        api._update_progress = {"stage": "download", "done": 0, "total": total}
        h = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(up["zip"]["browser_download_url"], headers=hdr),
                                    timeout=60) as r, open(new, "wb") as out:
            while True:
                buf = r.read(1 << 16)
                if not buf:
                    break
                out.write(buf)
                h.update(buf)
                api._update_progress = {"stage": "download", "done": out.tell(), "total": total}
        if total and os.path.getsize(new) != total:
            raise ValueError("the download stopped early")
        if up.get("sha"):
            with urllib.request.urlopen(urllib.request.Request(up["sha"]["browser_download_url"], headers=hdr),
                                        timeout=30) as r:
                want = r.read().decode("ascii", "replace").split()[0].lower()
            if want != h.hexdigest():
                raise ValueError("the download does not match its published checksum")
        shutil.copymode(here, new)
        os.chmod(new, os.stat(new).st_mode | 0o755)
        os.replace(new, here)
    except Exception as ex:                                # noqa: BLE001
        api._update_progress = {"stage": "failed", "error": str(ex)}
        try:
            os.remove(new)
        except OSError:
            pass
        return {"ok": False, "error": "The update could not be put in: %s. Nothing was changed." % ex}
    api._update_progress = {"stage": "restart"}
    restart_when_closed()

    def close_soon():
        time.sleep(1.0)
        try:
            window.destroy()
        except Exception:                                  # noqa: BLE001
            pass
        time.sleep(2.0)
        os._exit(0)
    threading.Thread(target=close_soon, daemon=True).start()
    return {"ok": True}


# ---------------------------------------------------------------- the build's own start-up check
def smoke(s, res, paths, firstrun_html, app_api, splash, gui_args):
    """Starts the app once and ends it: the set-up page must answer and reach Python, then the Studio itself must
    come up, draw in 3D, and read and write a file whatever its capitals. Prints SMOKE OK, or what went wrong.

    There is no game on a build machine, so the Studio is opened on a disc image made here with no game in it: its
    page, its server and the way between them are what is checked."""
    import json
    import tempfile

    import webview
    from rdrshell.server import StudioServer
    said = {}

    def js(win, code, tries=60):
        for _ in range(tries):
            try:
                v = win.evaluate_js(code)
                if v:
                    return v
            except Exception:                              # noqa: BLE001
                pass
            time.sleep(0.5)
        return None

    tmp = tempfile.mkdtemp(prefix="rdr_smoke_")
    disc = os.path.join(tmp, "GAME.ISO")
    _empty_iso(disc)
    work = os.path.join(tmp, "RDR_WORKING.iso")
    shutil.copyfile(disc, work)
    s = dict(s, vanilla_iso=disc, working_iso=work, accepted_disclaimer=True, pcsx2_exe="",
             mods_dir=os.path.join(tmp, "mods"), checkpoints_dir=os.path.join(tmp, "checkpoints"),
             exports_dir=os.path.join(tmp, "exports"), data_editor_dir=os.path.join(tmp, "data_editor"))
    paths.ensure_dirs(s)
    server = StudioServer()
    ref = []

    def run(win):
        try:
            said["setup_page"] = js(win, "document.querySelectorAll('.panel').length")
            js(win, "window.pywebview && window.pywebview.api && (window.__s=null, "
                    "pywebview.api.find_pcsx2().then(function(d){window.__s=JSON.stringify(d)}), 1)")
            said["setup_reaches_python"] = js(win, "window.__s", 30)
            url = server.start(s, res)
            server.wait_ready()
            win.load_url(url)
            said["studio_page"] = js(win, "location.protocol==='http:' && document.readyState==='complete' && "
                                          "document.querySelectorAll('nav button').length")
            js(win, "window.pywebview && window.pywebview.api && (window.__u=null, "
                    "pywebview.api.app_settings().then(function(d){window.__u=JSON.stringify(d)}), 1)")
            said["studio_reaches_python"] = js(win, "window.__u", 30)
            said["webgl"] = js(win, "(function(){var c=document.createElement('canvas');var g=c.getContext('webgl2');"
                                    "return g?g.getParameter(g.VERSION):'none'})()", 4)
            js(win, "(window.__f=null, fetch('/api/warmup').then(function(r){window.__f='HTTP '+r.status}), 1)")
            said["server_answers"] = js(win, "window.__f", 30)
        except Exception as ex:                            # noqa: BLE001
            said["error"] = "%s: %s" % (type(ex).__name__, ex)
        finally:
            win.destroy()

    with open(firstrun_html(), encoding="utf-8") as fh:
        html = fh.read()
    win = webview.create_window("RDR Modding Studio", html=html, width=1500, height=950, hidden=not LINUX,
                                js_api=app_api(s, ref, server))
    ref.append(win)
    threading.Thread(target=lambda: (time.sleep(200), print("SMOKE FAILED: no answer in 200 s", said, flush=True),
                                     os._exit(4)), daemon=True).start()
    webview.start(run, win, **gui_args)
    server.stop()

    # names whatever their capitals
    d = os.path.join(tmp, "LVLS_M2")
    os.makedirs(d)
    with open(os.path.join(d, "Level.TXT"), "w") as f:
        f.write("found")
    try:
        with open(os.path.join(tmp, "lvls_m2", "level.txt")) as f:
            said["capitals"] = f.read()
    except OSError as ex:
        said["error"] = "capitals: %s" % ex
    # ffmpeg, for the movies
    from rdrstudio import movies
    try:
        ff = movies.find_ffmpeg()
        movies._run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=1:s=128x96", "-c:v", "libvpx",
                     os.path.join(tmp, "a.webm")])
        said["ffmpeg"] = "ok"
    except Exception as ex:                                # noqa: BLE001
        said["error"] = "ffmpeg: %s" % ex
    shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps(said, indent=1))
    want = ("setup_page", "setup_reaches_python", "studio_page", "studio_reaches_python", "server_answers", "capitals",
            "ffmpeg")
    bad = [k for k in want if not said.get(k)]
    if said.get("server_answers") != "HTTP 200":
        bad.append("server_answers")
    if "error" in said or bad or said.get("webgl") in (None, "none"):
        print("SMOKE FAILED:", said.get("error", ""), ", ".join(bad), "webgl", said.get("webgl"), flush=True)
        return 4
    print("SMOKE OK", flush=True)
    return 0


def _empty_iso(path):
    """A disc image with a root folder and nothing of the game: enough to be opened."""
    import struct

    def both(n, f):
        return struct.pack("<" + f, n) + struct.pack(">" + f, n)

    def record(name, lba, size, folder):
        r = (bytes([0]) + both(lba, "I") + both(size, "I") + bytes(7) + bytes([2 if folder else 0, 0, 0])
             + both(1, "H") + bytes([len(name)]) + name)
        r += bytes(len(r) + 1 & 1)
        return bytes([len(r) + 1]) + r
    text = b"BOOT2 = cdrom0:\\SMOKE.ELF;1\r\n"
    root = record(b"\0", 20, 2048, True) + record(b"\1", 20, 2048, True) + record(b"SYSTEM.CNF;1", 21, len(text), False)
    pvd = bytearray(2048)
    pvd[0:7] = b"\1CD001\1"
    pvd[8:40] = b"PLAYSTATION".ljust(32)
    pvd[40:72] = b"SMOKE".ljust(32)
    pvd[80:88] = both(64, "I")
    for at in (120, 124):
        pvd[at:at + 4] = both(1, "H")
    pvd[128:132] = both(2048, "H")
    r = record(b"\0", 20, 2048, True)
    pvd[156:156 + len(r)] = r
    end = b"\xffCD001\1".ljust(2048, b"\0")
    with open(path, "wb") as f:
        f.write(bytes(16 * 2048) + bytes(pvd) + end + bytes(2 * 2048) + root.ljust(2048, b"\0")
                + text.ljust(2048, b"\0") + bytes(42 * 2048))
