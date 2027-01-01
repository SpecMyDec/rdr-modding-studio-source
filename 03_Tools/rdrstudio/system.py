"""What the Studio asks of the computer it runs on, Windows or Linux: show a folder, put a file in the bin, start
another program, see whether one is running.

The Studio was written on Windows. The Linux AppImage is the same program, and everything that differs is here, in
casefs.py (names whatever their capitals) and in the shell (rdrshell).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
import urllib.parse

WINDOWS = os.name == "nt"
NO_WINDOW = 0x08000000 if WINDOWS else 0

# set for this program alone by the AppImage: another program must not get them
_OURS = ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM", "QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QUICK_BACKEND", "QML2_IMPORT_PATH",
         "QTWEBENGINE_DISABLE_SANDBOX", "QTWEBENGINE_CHROMIUM_FLAGS", "QTWEBENGINEPROCESS_PATH", "LIBGL_ALWAYS_SOFTWARE",
         "PYTHONHOME", "PYTHONPATH", "APPDIR", "APPIMAGE", "ARGV0", "OWD")


def outside_env():
    """The environment for a program that is not ours (Blender, PCSX2, Wine, the file manager), for Popen's env=.
    None on Windows: as it is. A frozen Linux program runs with LD_LIBRARY_PATH on its own libraries, and a program
    started with that loads ours instead of its own and does not start."""
    if WINDOWS:
        return None
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "LD_PRELOAD"):
        was = env.pop(k + "_ORIG", None)
        if was:
            env[k] = was
        elif k == "LD_LIBRARY_PATH":
            env.pop(k, None)
    if os.environ.get("APPIMAGE") or os.environ.get("APPDIR"):
        for k in _OURS:
            env.pop(k, None)
            was = env.pop("RDR_ORIG_" + k, None)
            if was:
                env[k] = was
    return env


def start(cmd, cwd=None):
    """Starts another program and lets it be."""
    if WINDOWS:
        return subprocess.Popen(cmd, cwd=cwd)
    runnable(cmd[0])
    return subprocess.Popen(cmd, cwd=cwd, env=outside_env(), start_new_session=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def runnable(path):
    """A downloaded AppImage usually has not been marked as a program yet: done here, as the user picked it to run."""
    try:
        if not WINDOWS and os.path.isfile(path) and not os.access(path, os.X_OK):
            os.chmod(path, os.stat(path).st_mode | 0o755)
    except OSError:
        pass


def open_folder(folder):
    """The folder in Explorer, or in the desktop's own file manager."""
    if WINDOWS:
        os.startfile(folder)                               # noqa: S606 - the user's own folder
        return
    for opener in (["xdg-open"], ["gio", "open"]):
        if shutil.which(opener[0]):
            start(opener + [folder])
            return
    raise OSError("there is no program to open a folder with (xdg-open): it is %s" % folder)


def show_file(path):
    """The file picked out in its folder; the folder alone where the file manager cannot."""
    if WINDOWS:
        subprocess.Popen(["explorer.exe", "/select,", path])
        return
    uri = "file://" + urllib.parse.quote(os.path.abspath(path))
    if shutil.which("dbus-send"):
        try:
            r = subprocess.run(["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
                                "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                                "array:string:" + uri.replace(",", "%2C"), "string:"], env=outside_env(),
                               capture_output=True, timeout=10)
            if r.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
    open_folder(os.path.dirname(os.path.abspath(path)))


# ---------------------------------------------------------------- the bin (Linux; Windows': dataeditor_more.recycle)
def _mount_of(path):
    path = os.path.realpath(path)
    while not os.path.ismount(path):
        path = os.path.dirname(path)
    return path


def _bin_for(path):
    """(bin folder, the folder its paths are written against) for a file, per the freedesktop.org trash rules: the
    home bin, or on another drive that drive's own .Trash-<user>."""
    home = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share"),
                        "Trash")
    near = os.path.dirname(os.path.abspath(path))
    probe = home
    while not os.path.isdir(probe):
        probe = os.path.dirname(probe)
    if os.stat(near).st_dev == os.stat(probe).st_dev:
        return home, ""
    top = _mount_of(near)
    return os.path.join(top, ".Trash-%d" % os.getuid()), top


def to_bin(path):
    """A file or folder to the desktop's bin (it can be put back from there). Raises OSError when it cannot."""
    path = os.path.abspath(path)
    trash, top = _bin_for(path)
    files, info = os.path.join(trash, "files"), os.path.join(trash, "info")
    for d in (trash, files, info):
        if not os.path.isdir(d):
            os.makedirs(d, mode=0o700, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(path))
    where = os.path.relpath(path, top) if top else path
    note = ("[Trash Info]\nPath=%s\nDeletionDate=%s\n"
            % (urllib.parse.quote(where), time.strftime("%Y-%m-%dT%H:%M:%S"))).encode("ascii")
    for n in range(1, 100000):
        name = stem + (".%d" % n if n > 1 else "") + ext
        ifile = os.path.join(info, name + ".trashinfo")
        try:                                               # the note first, and only if the name is free: as the rules say
            fd = os.open(ifile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "wb") as f:
            f.write(note)
        dst = os.path.join(files, name)
        if os.path.lexists(dst):
            os.remove(ifile)
            continue
        try:
            os.rename(path, dst)
        except OSError:
            os.remove(ifile)
            raise
        return dst
    raise OSError("the bin has no free name for %s" % path)


# ---------------------------------------------------------------- programs running (Linux)
def command_lines():
    """[[argument, ...], ...] of the user's running programs, this one left out. Linux only (Windows: [])."""
    out = []
    if WINDOWS:
        return out
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return out
    for pid in pids:
        if int(pid) == os.getpid():
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                args = [a.decode("utf-8", "replace") for a in f.read().split(b"\0") if a]
        except OSError:
            continue
        if args:
            out.append(args)
    return out


# ---------------------------------------------------------------- where Linux keeps things
def data_home():
    """Where a Linux program keeps its own files."""
    return os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")


def documents():
    """The Documents folder on Linux, whatever the desktop's language calls it (Dokumente, Documentos...)."""
    home = os.path.expanduser("~")
    conf = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    try:
        with open(os.path.join(conf, "user-dirs.dirs"), encoding="utf-8") as f:
            for line in f:
                k, _eq, v = line.strip().partition("=")
                v = v.strip().strip('"').replace("$HOME", home)
                if k == "XDG_DOCUMENTS_DIR" and os.path.isabs(v) and os.path.normpath(v) != os.path.normpath(home):
                    return os.path.normpath(v)
    except OSError:
        pass
    return os.path.join(home, "Documents")


def pcsx2_folders():
    """PCSX2's own folders (logs, sstates) on Linux, installed or from Flathub."""
    home = os.path.expanduser("~")
    conf = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return [os.path.join(conf, "PCSX2"),
            os.path.join(home, ".var", "app", "net.pcsx2.PCSX2", "config", "PCSX2")]


def blenders():
    """Blender programs on Linux: on the PATH, unpacked in the usual places, Steam's, Flathub's, Snap's."""
    import glob
    home = os.path.expanduser("~")
    out = []
    for pat in (os.path.join(home, "blender*", "blender"), os.path.join(home, "Applications", "blender*", "blender"),
                os.path.join(home, "Downloads", "blender*", "blender"), os.path.join(home, ".local", "blender*", "blender"),
                "/opt/blender*/blender",
                os.path.join(home, ".local", "share", "Steam", "steamapps", "common", "Blender", "blender"),
                os.path.join(home, ".steam", "steam", "steamapps", "common", "Blender", "blender"),
                "/var/lib/flatpak/exports/bin/org.blender.Blender",
                os.path.join(home, ".local", "share", "flatpak", "exports", "bin", "org.blender.Blender"),
                "/snap/bin/blender"):
        out += sorted((p for p in glob.glob(pat) if os.path.isfile(p)), reverse=True)
    w = shutil.which("blender")
    return ([w] if w else []) + [p for p in out if p != w]


def windows_program(exe):
    """The command that runs a Windows program on Linux: Wine, or what RDR_WINE names."""
    given = os.environ.get("RDR_WINE")
    for w in ([given] if given else []) + ["wine", "wine64", "umu-run"]:
        p = shutil.which(w)
        if p:
            return [p, exe]
    raise ValueError("%s is a Windows program: to play it on Linux, install Wine, or add it to Steam as a non-Steam "
                     "game and choose Proton. The mod is built and in its folder either way." % os.path.basename(exe))
