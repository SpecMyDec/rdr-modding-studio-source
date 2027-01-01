"""The recomp files the Studio's Xbox side needs, put into the player's recomp when the Studio attaches to it.

The Studio's Xbox build writes loose files into <exe folder>/mods/RDR Modding Studio/ and settings into
rdrstudio_hooks.cfg, and both are read by code in RDR.exe: the mods folder loader (src/game/mods.cpp), the Script Hooks,
the trainer, seamless level changes, sub area doors. That code is in the RDR XBE recomp build the Studio is made with,
not in the official release (TGP482/RDR-XBERecomp V2), so with the official RDR.exe a build reached nothing and the game
showed no change (reported 2026-12-11).

So the Studio carries that build's host files (recomp_patch/, staged by packaging/stage_recomp_patch.py):
    RDR.exe                          the recomp program (no game code)
    compiler/RDR.lib                 what the game code links against
    compiler/xbe_recomp.exe          the translator the hooks need
    compiler/config/*.toml           the game's addresses and hooks
and puts them over the recomp's own, keeping those in studio_recomp_backup/. RDR.exe stamps the game code it built with
its own size and date (RDR_built.txt), so on its next start it sees the new RDR.exe and builds the game code again from
the player's disc, behind its own progress window. clang and lld stay the release's.

Left alone: a recomp build folder (CMakeCache.txt beside RDR.exe -- the Studio's own developer's), a RDR.exe that is the
Studio's already, and a disc other than the USA release (the hooks have the USA release's addresses only).
"""
import hashlib
import json
import os
import shutil
import struct
import time

FILES = ('RDR.exe', 'compiler/RDR.lib', 'compiler/xbe_recomp.exe',
         'compiler/config/game_us.toml', 'compiler/config/game.toml', 'compiler/config/game_jp.toml')
STAMP = 'studio_recomp_patch.json'   # beside RDR.exe: what was put in, and from which Studio patch
BACKUP = 'studio_recomp_backup'
USA_ENTRY = 0x11652                  # default.xbe's entry point, retail key: USA 0x11652, Europe 0x116DF
_RETAIL_KEY = 0xA8FC57AB


def bundle_dir():
    from .studio import resource
    p = resource('recomp_patch')
    return p if p and os.path.isfile(os.path.join(p, 'patch.json')) else ''


def _sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def disc_entry(assets):
    """default.xbe's entry point in the game files, 0 when it cannot be read."""
    try:
        with open(os.path.join(assets, 'default.xbe'), 'rb') as f:
            head = f.read(0x130)
    except OSError:
        return 0
    if len(head) < 0x12C or head[:4] != b'XBEH':
        return 0
    return struct.unpack_from('<I', head, 0x128)[0] ^ _RETAIL_KEY


def online_build(exe):
    """'' for a RDR.exe without RDR Online, 'studio' for one that reads the Studio's mods too, 'plain' for the others."""
    with open(exe, 'rb') as f:
        b = f.read()
    if b'RDR-ONLINE-BUILD' not in b:
        return ''
    return 'studio' if b'rdrstudio_hooks' in b and b'showdown_modes.txt' in b else 'plain'


def status(exe, assets=''):
    """{'state': ok | needs | dev | no_bundle | region | no_disc | no_exe, 'message': ...} for the RDR.exe given."""
    if not exe or not os.path.isfile(exe):
        return {'state': 'no_exe', 'message': 'No RDR.exe set'}
    root = os.path.dirname(exe)
    if os.path.isfile(os.path.join(root, 'CMakeCache.txt')) or os.path.isfile(os.path.join(root, 'build.ninja')):
        return {'state': 'dev', 'message': 'A recomp build folder: its own RDR.exe is kept'}
    online = online_build(exe)       # the Studio's own RDR.exe has no online play: never put over one that has
    if online == 'studio':
        return {'state': 'ok', 'message': 'RDR Online with the Studio\'s files: its own RDR.exe is kept'}
    if online:
        return {'state': 'online', 'message': 'This RDR.exe is RDR Online without the mods folder loader: it is left as '
                'it is and does not show Studio mods. Pick a recomp without it, or an RDR Online made with the loader'}
    b = bundle_dir()
    if not b:
        return {'state': 'no_bundle', 'message': 'This copy of the Studio has no recomp files to put in'}
    want = json.load(open(os.path.join(b, 'patch.json'), encoding='utf-8'))
    if _sha1(exe) == want['sha1']['RDR.exe']:
        return {'state': 'ok', 'message': 'The recomp has the Studio\'s files (%s)' % want.get('made', '')}
    assets = assets or os.path.join(root, 'assets')
    entry = disc_entry(assets)
    if not entry:
        return {'state': 'no_disc', 'message': 'No default.xbe in %s: extract the game there, then attach again' % assets}
    if entry != USA_ENTRY:
        return {'state': 'region', 'message': 'The game files are not the USA release (entry 0x%X): the Studio\'s Xbox '
                'mods need the USA disc, the recomp is left as it is' % entry}
    return {'state': 'needs', 'message': 'The recomp has no mods folder loader: the Studio puts its recomp files in'}


def install(exe, log=print):
    """Puts the Studio's recomp files over the recomp's, the originals kept in studio_recomp_backup/<time>/."""
    root = os.path.dirname(exe)
    b = bundle_dir()
    want = json.load(open(os.path.join(b, 'patch.json'), encoding='utf-8'))
    keep = os.path.join(root, BACKUP, time.strftime('%Y-%m-%d_%H%M%S'))
    for name in FILES:
        src = os.path.join(b, *name.split('/'))
        if not os.path.isfile(src):
            continue
        dst = os.path.join(root, *name.split('/'))
        if os.path.isfile(dst):
            if os.path.isfile(dst) and _sha1(dst) == want['sha1'].get(name):
                continue
            os.makedirs(os.path.dirname(os.path.join(keep, *name.split('/'))), exist_ok=True)
            shutil.copy2(dst, os.path.join(keep, *name.split('/')))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        # a new date, so RDR.exe's stamp of the game code it built no longer matches and it builds it again
        shutil.copyfile(src, dst)
    # copies of an older mod that the game reads instead of the mods folder (hdd/E/RdrMods) are made again from it
    shutil.rmtree(os.path.join(root, 'hdd', 'E', 'RdrMods'), ignore_errors=True)
    with open(os.path.join(root, STAMP), 'w', encoding='utf-8') as f:
        json.dump({'patch': want.get('made', ''), 'installed': time.strftime('%Y-%m-%d %H:%M:%S'),
                   'backup': keep if os.path.isdir(keep) else ''}, f, indent=1)
    log('Recomp: the Studio\'s recomp files are in (the originals are in %s). The next start of RDR.exe builds the '
        'game code again from your disc: that takes a few minutes, once.' % (keep if os.path.isdir(keep) else root))
    return {'installed': True, 'backup': keep if os.path.isdir(keep) else ''}


def ensure(exe, assets='', running=False, log=print):
    """status(), and install() when it says so. -> the status, with 'installed' when files were put in."""
    st = status(exe, assets)
    if st['state'] != 'needs':
        return st
    if running:
        st['message'] = 'RDR.exe is running: quit it, and the Studio puts its recomp files in'
        st['state'] = 'running'
        return st
    st.update(install(exe, log))
    st['state'] = 'ok'
    st['message'] = ('The Studio\'s recomp files are in: the next start of RDR.exe builds the game code again from '
                     'your disc (a few minutes, once)')
    return st
