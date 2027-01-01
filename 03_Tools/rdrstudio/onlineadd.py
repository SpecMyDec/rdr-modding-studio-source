"""RDR Online with a mod (2027-01-01, the user: "add an Online tab with a tick box to "Add Online to build" That way the
.rdrmod file can be a single import option to install Online with the mods").

The person who makes the mod: online.json beside the mods folder has the tick and the RDR Online folder. While it is
ticked every Xbox build makes that folder's packs again (onlinepack.py), and Export Mod puts the Online program and its
packs into the .rdrmod, under Settings/online/ (an older Studio leaves that part out by itself).

The person who imports it: the part is kept in the project (online_in/) and goes into an "RDR Online" folder beside
their recomp's RDR.exe: a game of its own, so the one they have stays as it is. The compiler comes from their recomp, and
"assets" is a link to the unedited game files the Studio keeps there. No game file and no game code is ever in the
.rdrmod, and nothing personal: RDR.dll, assets, saves, logs, settings.toml, rdr-online.ini (name, password, addresses)
and the server list stay out.
"""
import json
import os
import re
import shutil
import subprocess
import time

from . import onlinepack as OP
from . import recomppatch as RP

CONF = 'online.json'
IN = 'online_in'                        # what an imported .rdrmod brought, in the project
PREFIX = 'Settings/online/'
TARGET = 'RDR Online'                   # beside the recomp's RDR.exe
BACKUP = 'online_backup'
# of the program: what goes along (nothing else ever does)
FILES = ('RDR.exe', 'd3dcompiler_47.dll', 'msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'THIRD_PARTY.txt',
         'HOW-TO-PLAY.txt', 'compiler/RDR.lib', 'compiler/xbe_recomp.exe')
NEED = ('RDR.exe', 'compiler/RDR.lib', 'compiler/xbe_recomp.exe', 'compiler/config/game_us.toml')
_OK = (re.compile(r'^(%s)$' % '|'.join(re.escape(f) for f in FILES), re.I),
       re.compile(r'^compiler/config/[\w\- ]+\.toml$', re.I), re.compile(r'^data/[\w\- ]+\.txt$', re.I),
       re.compile(r'^modes/[\w\- .]+\.ini$', re.I), re.compile(r'^packs/[\w\-][\w\- .]*/pack\.ini$', re.I),
       re.compile(r'^packs/[\w\-][\w\- .]*/files/lvls_(m2|m4)/\w+\.dat$', re.I),
       re.compile(r'^packs/[\w\-][\w\- .]*/mods/[\w\-][^/\\:*?"<>|]*$', re.I))
_NOT = ('.exe', '.dll', '.bat', '.cmd', '.ps1', '.vbs', '.js', '.lnk', '.scr', '.com', '.msi', '.hta', '.reg')
INI = ('; RDR-Online options. The game adds the others from its ONLINE menu.\r\n'
       '; 0 = never ask whether a newer release is out (the official installer would take the mod out)\r\nupdate_check=0\r\n'
       '; 0 = your room is not put on a server list, friends join with the code\r\npublic=0\r\n')
README = '''RDR ONLINE, set up by the RDR Modding Studio

Start RDR.exe in this folder. The first start builds the game code for your PC: a few minutes, once. Press Start when it
is ready. If Windows asks about the firewall, allow it.

  Join:  ONLINE > JOIN GAME > ENTER ROOM CODE, and paste the code the host sent you.
  Host:  ONLINE > HOST GAME, pick the game mode, OPEN ROOM > COPY JOIN CODE, and send the code to your friends.

Everybody in the room needs the same version. "assets" here is a link to your own game files: don't send this folder to
anybody, send the mod file instead. Problems: look in logs\\rdr.log.
'''


def allowed(rel):
    """May this name be in the Online part of a mod? (its own fixed places only, no other program in a pack)"""
    rel = rel.replace('\\', '/')
    parts = rel.split('/')
    if any(p in ('', '.', '..') or p.endswith((' ', '.')) for p in parts) or not any(r.match(rel) for r in _OK):
        return False
    return not (parts[0].lower() == 'packs' and parts[-1].lower().endswith(_NOT))


# ---------------------------------------------------------------- the one who makes the mod

def conf(home):
    try:
        with open(os.path.join(home, CONF), encoding='utf-8') as f:
            d = json.load(f)
        return {'on': bool(d.get('on')), 'folder': str(d.get('folder') or '')}
    except (OSError, ValueError, AttributeError):
        return {'on': False, 'folder': ''}


def set_conf(home, on, folder):
    folder = str(folder or '').strip().strip('"')
    if folder.lower().endswith('.exe'):
        folder = os.path.dirname(folder)
    bad = problem(folder) if on else ''
    if bad:
        raise ValueError(bad)
    p = os.path.join(home, CONF)
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'on': bool(on), 'folder': os.path.normpath(folder) if folder else ''}, f, indent=1)
    os.replace(p + '.tmp', p)


def problem(folder):
    """What is wrong with an RDR Online folder, or ''."""
    if not folder:
        return 'Pick your RDR Online folder first (the one with its RDR.exe in it).'
    exe = os.path.join(folder, 'RDR.exe')
    if not os.path.isfile(exe):
        return 'There is no RDR.exe in %s.' % folder
    kind = RP.online_build(exe)
    if not kind:
        return 'The RDR.exe in %s has no online play: pick the folder of RDR Online.' % folder
    if kind != 'studio':
        return ('The RDR Online in %s does not load Studio mods: it needs the version made with the Studio\'s mod loader.'
                % folder)
    gone = [n for n in NEED if not os.path.isfile(os.path.join(folder, *n.split('/')))]
    if gone:
        return '%s is not complete: %s missing.' % (folder, ', '.join(gone))
    return ''


def packs_of(folder):
    """[{name, version, studio, maps, made}] of an RDR Online folder."""
    out = []
    root = os.path.join(folder or '', 'packs')
    for n in sorted(os.listdir(root)) if folder and os.path.isdir(root) else []:
        p = os.path.join(root, n, 'pack.ini')
        if not os.path.isfile(p) or n.startswith('_new_'):
            continue
        ini = OP.read_ini(p)
        out.append(dict(folder=n, name=ini.get('name') or n, version=ini.get('version', ''), studio=ini.get('studio', ''),
                        maps=[m.partition(':')[2].strip() or m for m in ini['map']],
                        made=time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(p)))))
    return out


def new_pack(folder, mode, maps):
    """An empty pack for one of the mod's game modes: the next Xbox build fills it. maps: [(map, its name in the game)]"""
    name = re.sub(r'[^\w\- ]', '', str(mode or '')).strip()
    bad = problem(folder)
    if bad or not name or not maps:
        raise ValueError(bad or 'Pick a game mode that has a map.')
    if any(p['studio'].lower() == str(mode).lower() for p in packs_of(folder)):
        raise ValueError('There is a pack made from %s already.' % mode)
    d = os.path.join(folder, 'packs', name)
    if os.path.exists(d):
        raise ValueError('There is a pack called %s already.' % name)
    os.makedirs(os.path.join(d, 'files'))
    os.makedirs(os.path.join(d, 'mods'))
    one = lambda s: re.sub(r'[\r\n]+', ' ', str(s)).strip()
    with open(os.path.join(d, 'pack.ini'), 'w', encoding='utf-8') as f:
        f.write('name=%s\nversion=0\nstudio=%s\n' % (name, one(mode)))
        for m, shown in maps:
            f.write('map=%s:%s\n' % (one(m).lower(), one(shown) or one(m)))
    return name


def program_files(folder):
    """{name in the mod: path} of what goes along: the program, and every pack."""
    out = {}
    for r, ds, fs in os.walk(folder):
        rel = os.path.relpath(r, folder).replace(os.sep, '/')
        if rel == '.':
            ds[:] = [d for d in ds if d.lower() in ('compiler', 'data', 'modes', 'packs')]
        elif rel.lower() == 'compiler':
            ds[:] = [d for d in ds if d.lower() == 'config']
        elif rel.lower() == 'packs':
            ds[:] = [d for d in ds if not d.startswith('_new_')]
        ds.sort()
        for f in sorted(fs):
            n = f if rel == '.' else rel + '/' + f
            if f.lower() != 'pack.sum' and allowed(n):
                out[n] = os.path.join(r, f)
    return out


def write(z, home):
    """The Online part into an open .rdrmod, when it is ticked. -> files written (0: not ticked)"""
    c = conf(home)
    if not c['on']:
        return 0
    bad = problem(c['folder'])
    if bad:
        raise ValueError('Online (Add Online to build): ' + bad)
    empty = [p['name'] for p in packs_of(c['folder']) if p['version'] in ('', '0')]
    if empty:
        raise ValueError('Online: the pack %s is still empty. Build (Xbox) once, then export.' % ', '.join(empty))
    files = program_files(c['folder'])
    for n, p in files.items():
        z.write(p, PREFIX + n)
    return len(files)


def after_build(home, assets, dest, per, all_maps, log):
    """An Xbox build has ended: the ticked Online folder's packs made again from it."""
    c = conf(home)
    if not c['on']:
        return
    bad = problem(c['folder'])
    if bad:
        log('Online: ' + bad)
        return
    if running(c['folder']):
        log('Online: RDR Online is running, its packs are left as they are. Close it and Build again.')
        return
    OP.refresh(os.path.join(c['folder'], 'RDR.exe'), assets, dest, per, all_maps, log)


# ---------------------------------------------------------------- the one who imports it

def read(z, home):
    """The Online part of an open .rdrmod into the project's online_in/. -> files read (0: it has none)"""
    got = {}
    for i in z.infolist():
        n = i.filename.replace('\\', '/')
        if i.is_dir() or not n.lower().startswith(PREFIX.lower()):
            continue
        rel = n[len(PREFIX):]
        if allowed(rel):
            got[rel] = i
    if not got:
        return 0
    gone = [n for n in NEED if n.lower() not in {g.lower() for g in got}]
    if gone:
        raise ValueError('The RDR Online in this mod is not complete: %s missing' % ', '.join(gone))
    d = os.path.join(home, IN)
    new = d + '.new'
    shutil.rmtree(new, ignore_errors=True)
    for rel, i in got.items():
        p = os.path.join(new, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with z.open(i) as src, open(p, 'wb') as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
    shutil.rmtree(d, ignore_errors=True)
    os.replace(new, d)
    return len(got)


def waiting(home):
    """The packs of an imported Online part, or None."""
    d = os.path.join(home, IN)
    return packs_of(d) if os.path.isfile(os.path.join(d, 'RDR.exe')) else None


def target_of(exe):
    """The RDR Online folder that goes with the recomp's RDR.exe."""
    return os.path.join(os.path.dirname(exe), TARGET) if exe else ''


def running(folder):
    """Is the RDR.exe of this folder open? (a running program's file cannot be written)"""
    p = os.path.join(folder, 'RDR.exe')
    if not os.path.isfile(p):
        return False
    try:
        with open(p, 'r+b'):
            return False
    except OSError:
        return True


def _link(src, dst):
    """dst a folder that shows src's files (a junction on Windows: no administrator needed)."""
    if os.name == 'nt':
        r = subprocess.run(['cmd', '/c', 'mklink', '/J', dst, src], capture_output=True,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if r.returncode:
            raise ValueError('The link to your game files could not be made in %s' % os.path.dirname(dst))
    else:
        os.symlink(src, dst, target_is_directory=True)


def _same(a, b):
    if not os.path.isfile(b) or os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, 'rb') as f, open(b, 'rb') as g:
        while True:
            x = f.read(1 << 20)
            if x != g.read(1 << 20):
                return False
            if not x:
                return True


def _same_pack(a, b):
    return _same(os.path.join(a, 'pack.ini'), os.path.join(b, 'pack.ini')) and OP._digest(a) == OP._digest(b)


def install(home, exe, game, log=print):
    """The imported Online part into the RDR Online folder beside exe. game: the unedited game files. -> the folder"""
    src = os.path.join(home, IN)
    if not os.path.isfile(os.path.join(src, 'RDR.exe')):
        raise ValueError('No mod with RDR Online in it was imported.')
    if not exe or not os.path.isfile(exe):
        raise ValueError('RDR Online needs the Xbox PC recomp: pick Xbox at the bottom right and your RDR.exe, then install.')
    entry = RP.disc_entry(game)
    if not entry:
        raise ValueError('The unedited game files are not there yet (%s): Build (Xbox) once, then install.' % (game or 'none'))
    if entry != RP.USA_ENTRY:
        raise ValueError('RDR Online needs the USA release of the game: these files are another one.')
    root, dst = os.path.dirname(exe), target_of(exe)
    if running(dst):
        raise ValueError('RDR Online is running: close it first.')
    log('RDR Online goes into %s' % dst)
    os.makedirs(dst, exist_ok=True)
    keep = os.path.join(dst, BACKUP, time.strftime('%Y-%m-%d_%H%M%S'))

    def put(a, rel, aside=True):
        b = os.path.join(dst, *rel.split('/'))
        if _same(a, b):
            return 0
        if aside and os.path.isfile(b):
            k = os.path.join(keep, *rel.split('/'))
            os.makedirs(os.path.dirname(k), exist_ok=True)
            shutil.copy2(b, k)
        os.makedirs(os.path.dirname(b), exist_ok=True)
        shutil.copyfile(a, b)               # (a new date: the program sees its game code is an older one's and builds it)
        return 1
    n = 0
    mine = os.path.join(root, 'compiler')   # the compiler itself: the recomp's own
    if not os.path.isfile(os.path.join(mine, 'clang.exe')):
        raise ValueError('%s has no compiler (clang.exe): get the whole recomp release again.' % mine)
    for r, ds, fs in os.walk(mine):
        rel = os.path.relpath(r, root).replace(os.sep, '/')
        if rel.lower() == 'compiler':
            ds[:] = [d for d in ds if d.lower() not in ('work', 'config')]
        for f in fs:
            one = rel + '/' + f
            if one.lower() not in {x.lower() for x in FILES}:
                n += put(os.path.join(r, f), one, False)
    for pack in sorted(os.listdir(os.path.join(src, 'packs')) if os.path.isdir(os.path.join(src, 'packs')) else []):
        have = os.path.join(dst, 'packs', pack)
        if os.path.isdir(have) and not _same_pack(os.path.join(src, 'packs', pack), have):   # (whole: a file the new pack has not is gone from it too)
            os.makedirs(os.path.join(keep, 'packs'), exist_ok=True)
            os.replace(have, os.path.join(keep, 'packs', pack))
    last = []
    for r, _ds, fs in os.walk(src):
        for f in sorted(fs):
            rel = os.path.relpath(os.path.join(r, f), src).replace(os.sep, '/')
            if not allowed(rel):
                continue
            if rel.lower() == 'rdr.exe':
                last.append(rel)
                continue
            n += put(os.path.join(r, f), rel)
    for rel in last:
        n += put(os.path.join(src, rel), rel)
    for f, text in (('rdr-online.ini', INI), ('START HERE.txt', README.replace('\n', '\r\n'))):
        p = os.path.join(dst, f)
        if f != 'rdr-online.ini' or not os.path.isfile(p):   # (their name and settings stay)
            with open(p, 'w', encoding='utf-8', newline='') as fh:
                fh.write(text)
    assets = os.path.join(dst, 'assets')
    if not os.path.isfile(os.path.join(assets, 'default.xbe')):
        if os.path.lexists(assets):
            try:
                os.rmdir(assets)            # (an empty folder, or a link that leads nowhere)
            except OSError:
                raise ValueError('%s has files but no default.xbe: move them away, then install again.' % assets)
        _link(os.path.abspath(game), assets)
        log('  its "assets" is a link to %s: no second copy of the game' % game)
    log('RDR Online is ready (%d file(s) new)%s. Start %s: the first start builds the game code, a few minutes, once.'
        % (n, ', the ones before are in %s' % keep if os.path.isdir(keep) else '', os.path.join(dst, 'RDR.exe')))
    return dst


def state(home, exe='', modes=()):
    """What the Online tab shows."""
    c = conf(home)
    d = target_of(exe)
    has = bool(d) and os.path.isfile(os.path.join(d, 'RDR.exe'))
    return dict(ok=True, on=c['on'], folder=c['folder'], problem=problem(c['folder']) if c['folder'] else '',
                packs=packs_of(c['folder']), modes=list(modes), waiting=waiting(home), target=d, installed=has,
                installed_packs=packs_of(d) if has else [])
