#!/bin/bash
# Starts an AppImage once on a pretend display (rdrshell/linux.py, smoke): its pages must come up and reach Python, and
# the system's own graphics libraries must load beside the bundled ones.
#   packaging/appimage_smoke.sh RDR-Modding-Studio-x.y.z-x86_64.AppImage
set -uo pipefail
APP="$(readlink -f "$1")"
chmod +x "$APP"
export RDR_SMOKE=1
# (a build machine has no graphics card, and its root user no sandbox)
export QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox"
timeout 260 xvfb-run -a -s "-screen 0 1600x1000x24" "$APP" --appimage-extract-and-run > smoke.log 2>&1
code=$?
cat smoke.log
echo "exit code $code"
fail=0
grep -q "SMOKE OK" smoke.log || { echo "::error::the Studio did not come up whole (see above)"; fail=1; }
if grep -E "GLIBCXX_[0-9.]+' not found|GLIBC_[0-9.]+' not found|Failed to get system egl display|Fontconfig error" smoke.log; then
  echo "::error::the system's libraries failed to load beside the AppImage's (see above)"
  fail=1
fi
exit $fail
