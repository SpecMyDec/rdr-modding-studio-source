"""Copies the RDR XBE recomp build's host files into 03_Tools/recomp_patch/, which the Studio carries and puts into a
player's recomp (rdrstudio/recomppatch.py).

    py -3 packaging/stage_recomp_patch.py <recomp build folder>

The build folder is the recomp's out/build/release (or name it in RDR_RECOMP_BUILD). Run it after rebuilding the recomp and
before freezing the Studio.
"""
import hashlib
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'recomp_patch')
sys.path.insert(0, os.path.dirname(HERE))
from rdrstudio.recomppatch import FILES  # noqa: E402


def sha1(p):
    return hashlib.sha1(open(p, 'rb').read()).hexdigest()


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('RDR_RECOMP_BUILD') or sys.exit(__doc__)
    exe = os.path.join(src, 'RDR.exe')
    if b"replace the game's" not in open(exe, 'rb').read():
        sys.exit('%s has no mods folder loader' % exe)
    shutil.rmtree(OUT, ignore_errors=True)
    sums = {}
    for name in FILES:
        s = os.path.join(src, *name.split('/'))
        d = os.path.join(OUT, *name.split('/'))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(s, d)
        sums[name] = sha1(d)
    made = time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(exe)))
    json.dump({'made': made, 'sha1': sums}, open(os.path.join(OUT, 'patch.json'), 'w'), indent=1)
    print('staged %d files from %s (RDR.exe of %s) into %s' % (len(sums), src, made, OUT))


if __name__ == '__main__':
    main()
