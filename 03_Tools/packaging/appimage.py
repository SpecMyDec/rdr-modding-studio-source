#!/usr/bin/env python3
"""The Linux AppImage: the same program build.py freezes for Windows, its window drawn by a bundled Qt WebEngine.

    python packaging/appimage.py          (on Linux, x86-64)

Needs pyinstaller, pillow, numpy, imageio-ffmpeg and "pywebview[qt]". .github/workflows/appimage.yml runs it on an
older Ubuntu, so the result starts on older systems too, then starts it there and on Arch Linux.
Result: packaging/dist/RDR-Modding-Studio-<version>-x86_64.AppImage and its .sha256.
"""
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request

import build

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"

# Libraries that have to come from the user's system and not from the machine this is built on (the AppImage project's
# own exclude list): the C++ runtime, and everything graphics, display and font. Old copies of them in the bundle stop
# a newer system's graphics driver from loading, and the window never appears. Qt's own, in PyQt6/, stay.
FROM_THE_SYSTEM = (
    "libstdc++.so*", "libgcc_s.so*", "libGL.so*", "libGLX*.so*", "libGLdispatch.so*", "libOpenGL.so*", "libEGL*.so*",
    "libGLES*.so*", "libgbm.so*", "libdrm*.so*", "libwayland-*.so*", "libvulkan.so*", "libX11*.so*", "libxcb*.so*",
    "libXau.so*", "libXdmcp.so*", "libxkbcommon*.so*", "libfontconfig.so*", "libfreetype.so*", "libexpat.so*",
    "libasound.so*", "libdbus-1.so*", "libnss3.so*", "libnssutil3.so*", "libsmime3.so*", "libnspr4.so*", "libplc4.so*",
    "libplds4.so*")

DESKTOP = """[Desktop Entry]
Type=Application
Name=RDR Modding Studio
Comment=Modding tool and 3D level editor for Red Dead Revolver
Exec=rdr-modding-studio
Icon=rdr-modding-studio
Categories=Game;Development;
Terminal=false
"""

# What other programs had set is kept aside: rdrstudio/system.py gives it back to the programs the Studio starts.
APPRUN = """#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
for v in QT_QPA_PLATFORM QTWEBENGINE_CHROMIUM_FLAGS QT_QUICK_BACKEND LIBGL_ALWAYS_SOFTWARE; do
  eval "w=\\${$v:-}"
  [ -n "$w" ] && export "RDR_ORIG_$v=$w"
done
# Qt WebEngine's sandbox needs a helper installed by root, which an AppImage cannot carry. The window shows only the
# Studio's own pages, from this computer.
export QTWEBENGINE_DISABLE_SANDBOX=1
# Wayland where it works, else X11
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-wayland;xcb}"
# the 3D editor is most of the program: 3D stays on for the older and virtual graphics cards Chromium would refuse it
export QTWEBENGINE_CHROMIUM_FLAGS="--ignore-gpu-blocklist ${QTWEBENGINE_CHROMIUM_FLAGS:-}"
# RDR_SOFTWARE=1: Mesa draws without the graphics card, for a machine whose driver will not load
if [ -n "${RDR_SOFTWARE:-}" ]; then
  export QT_QUICK_BACKEND=software LIBGL_ALWAYS_SOFTWARE=1
fi
exec "$HERE/usr/lib/rdr-modding-studio/RDR Modding Studio" "$@"
"""


def main():
    if os.name != "posix":
        print("This builds on Linux. For Windows: python build_app.py --internal")
        return 1
    manifest = build.read_manifest()
    stage, report = build.stage_web("linux", "internal", manifest)
    print("stripped:", ", ".join(report["stripped"]) or "nothing")
    report["web"], report["stubs"], report["missing_modules"] = build.snapshot(stage)
    if not build.manifest_gate(stage, manifest, "internal", report) or not build.syntax_gate(stage):
        return 1
    root, secs = build.freeze("onedir", True, "linux", stage, "internal")
    if root is None:
        return 1
    print("frozen in %.0f s" % secs)
    docs, lics = build.furnish(root, "internal")
    build.stamp(root, "internal", "linux", "", report)
    print("%d docs, %d licence components" % (docs, lics))

    app = os.path.join(HERE, "build", "AppDir")
    shutil.rmtree(app, ignore_errors=True)
    lib = os.path.join(app, "usr", "lib", "rdr-modding-studio")
    shutil.copytree(root, lib, symlinks=True)
    inside = os.path.join(lib, "_internal")
    for pat in FROM_THE_SYSTEM:
        for p in glob.glob(os.path.join(inside, pat)):
            # a name with a checksum in it (libxcb-9065bb12.so) is a copy a Python package keeps for itself
            if not re.search(r"-[0-9a-f]{8}\.so", os.path.basename(p)):
                print("  left to the system:", os.path.basename(p))
                os.remove(p)
    shutil.copyfile(os.path.join(HERE, "icon.png"), os.path.join(app, "rdr-modding-studio.png"))
    shutil.copyfile(os.path.join(HERE, "icon.png"), os.path.join(app, ".DirIcon"))
    with open(os.path.join(app, "rdr-modding-studio.desktop"), "w") as f:
        f.write(DESKTOP)
    with open(os.path.join(app, "AppRun"), "w") as f:
        f.write(APPRUN)
    os.chmod(os.path.join(app, "AppRun"), 0o755)

    tool = os.path.join(HERE, "build", "appimagetool")
    if not os.path.isfile(tool):
        urllib.request.urlretrieve(TOOL, tool)
        os.chmod(tool, 0o755)
    out = os.path.join(HERE, "dist", "RDR-Modding-Studio-%s-x86_64.AppImage" % build.VERSION)
    r = subprocess.run([tool, "--appimage-extract-and-run", app, out], env=dict(os.environ, ARCH="x86_64"))
    if r.returncode:
        return r.returncode
    h = hashlib.sha256()
    with open(out, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    with open(out + ".sha256", "w") as f:
        f.write("%s  %s\n" % (h.hexdigest(), os.path.basename(out)))
    print("built %s, %.0f MB" % (out, os.path.getsize(out) / 1048576))
    return 0


if __name__ == "__main__":
    sys.exit(main())
