"""A Mod as one .rdrmod, whole (2026-12-27): the mods folder's files, and what is kept beside it.

  <archive>.dat/..., Master/, lvls_*/...   the mods folder's own layout (the RDR Data Editor app reads these)
  Workbench/...                            the Workbench
  Settings/<list>.json                     the mod's lists: Showdown's modes, zombie maps, perk machines, sound banks ...
  Settings/perk_icons/, Settings/xbox_only/  the perks' pictures, and the Xbox's own versions of files (sideonly.py)
  Settings/zombie_clips/                   the zombies' clips the mod brings (zombieclips.py)
  Settings/times.json                      each file's date, and which Xbox files were made from which PS2 ones: a build
                                           takes the newer of a file's two versions (.znes / .xznes, .rsc / .xrsc)
  mod.ini

A file without Settings/ (an older one, the app's) is read as before. Read into a project that has lists of its own,
the mod's entries go in beside them (the same map, mode, bank or file: the mod's), and what they replace is kept in
"Before import <time>" beside the lists.
"""
import json
import os
import shutil
import time

DIRS = ('perk_icons', 'xbox_only', 'zombie_clips')
MADE = 'xbox_made.json'                     # in the cache: xboxmode.Xbox.stamp
EXTRA = ('perk_icons.json', 'weapon_extras.json', 'survival_perk_placeholders.json', 'abilities_code.json',
         'xbox_only.json')


def _load(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _save(path, d):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, path)


def write(z, home, mods, workbench, lists, note='', keep=None, change=None, cache=None,
          xbox_base=False):
    """The mod into an open ZipFile. keep(name in the zip) -> False leaves a file out; change(list's name, dict) -> the
    dict to write instead (None: left out). xbox_base: made on a Studio with no PS2 game (mod.ini says so: the levels'
    numbers are the Xbox game's, xboxbase.rebase). -> files written"""
    n, times = 0, {}
    for root, sub in ((mods, ''), (workbench, 'Workbench/')) + tuple(
            (os.path.join(home, d), 'Settings/%s/' % d) for d in DIRS):
        if not root or not os.path.isdir(root):
            continue
        for r, ds, fs in os.walk(root):
            ds.sort()
            for f in sorted(fs):
                full = os.path.join(r, f)
                rel = sub + os.path.relpath(full, root).replace(os.sep, '/')
                if keep is None or keep(rel):
                    z.write(full, rel)
                    times[rel] = os.stat(full).st_mtime_ns
                    n += 1
    for f in tuple(lists) + EXTRA:
        d = _load(os.path.join(home, f))
        if d is None:
            continue
        if f == 'perk_icons.json':
            d.pop('folder', None)                       # where the pictures came from on this PC
        if change is not None:
            d = change(f, d)
        if d:
            z.writestr('Settings/' + f, json.dumps(d, indent=1))
            n += 1
    if workbench is not None and any(isinstance(m, dict) and m.get('base') == 'survival'
                                     for m in (_load(os.path.join(home, 'showdown_modes.json')) or {}).get('modes') or []):
        from . import zombieclips
        for name, data in sorted(zombieclips.packed().items()):
            rel = 'Settings/zombie_clips/' + name
            if rel not in times and (keep is None or keep(rel)):
                z.writestr(rel, data)
                n += 1
    low = {t.lower() for t in times}
    made = _load(os.path.join(cache, MADE)) if cache else None
    z.writestr('Settings/times.json', json.dumps(
        {'files': times, 'made': {k: v for k, v in (made or {}).items() if k in low}}))
    z.writestr('mod.ini', '# a Mod exported from the RDR Modding Studio (DISC > Data Editor)\nexported=%s\n%s%s'
               % (time.strftime('%Y-%m-%d %H:%M'), 'base=xbox\n' if xbox_base else '', note))
    return n


# ---- a Saved Mod (dataeditor_more.save_mod / load_mod): the same things beside the mods folder, as files in its
# Settings folder. WHOLE marks one that has them: an older save has none, and says nothing about them.
WHOLE = 'saved_whole.json'


def save_beside(home, cache, settings):
    """The perks' pictures, the Xbox's own versions of files, the weapons' extras ... into a Saved Mod's Settings folder
    (dates kept). -> files copied"""
    os.makedirs(settings, exist_ok=True)
    n = 0
    for f in EXTRA:
        if os.path.isfile(os.path.join(home, f)):
            shutil.copy2(os.path.join(home, f), os.path.join(settings, f))
            n += 1
    for d in DIRS:
        if os.path.isdir(os.path.join(home, d)):
            shutil.copytree(os.path.join(home, d), os.path.join(settings, d), dirs_exist_ok=True)
            n += sum(len(fs) for _r, _d, fs in os.walk(os.path.join(settings, d)))
    if cache and os.path.isfile(os.path.join(cache, MADE)):
        shutil.copy2(os.path.join(cache, MADE), os.path.join(settings, MADE))
    _save(os.path.join(settings, WHOLE), {'version': 1})
    return n


def load_beside(settings, home, cache, recycle):
    """A Saved Mod's in place of the project's (what was there: recycle([paths])). -> False for an older save, which has
    none of it: the project's are left as they are."""
    if not os.path.isfile(os.path.join(settings, WHOLE)):
        return False
    for f in EXTRA + DIRS:
        src, dst = os.path.join(settings, f), os.path.join(home, f)
        if os.path.exists(dst):
            recycle([dst])
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        elif os.path.isfile(src):
            shutil.copy2(src, dst)
    if cache:
        src, dst = os.path.join(settings, MADE), os.path.join(cache, MADE)
        if os.path.isfile(src):
            os.makedirs(cache, exist_ok=True)
            shutil.copy2(src, dst)
        elif os.path.isfile(dst):
            os.remove(dst)
    return True


def merge(name, mine, theirs):
    """The project's list with the mod's entries in it."""
    if not isinstance(mine, dict) or not isinstance(theirs, dict):
        return theirs
    if name == 'showdown_modes.json':
        out = dict(theirs)
        out.update({k: v for k, v in mine.items() if k != 'modes'})
        modes = [dict(m) for m in mine.get('modes') or []]
        for m in theirs.get('modes') or []:
            at = next((i for i, x in enumerate(modes)
                       if str(x.get('name', '')).lower() == str(m.get('name', '')).lower()), None)
            if at is not None:
                modes[at] = dict(m, id=modes[at].get('id'))
                continue
            ids = {x.get('id') for x in modes}
            k, base = 2, m.get('id') or 'mode'
            new = base
            while new in ids:
                new = '%s%d' % (base, k)
                k += 1
            modes.append(dict(m, id=new))
        out['modes'] = modes
        return out
    out = dict(mine)
    for k, v in theirs.items():
        out[k] = dict(out[k], **v) if name == 'perk_icons.json' and isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def times_of(z):
    """{name in the zip: its date in ns}, {the made record} of an open .rdrmod."""
    try:
        d = json.loads(z.read('Settings/times.json'))
        return ({k: int(v) for k, v in (d.get('files') or {}).items()}, dict(d.get('made') or {}))
    except (KeyError, ValueError, TypeError, AttributeError):
        return {}, {}


def put_made(cache, made):
    if made and cache:
        os.makedirs(cache, exist_ok=True)
        p = os.path.join(cache, MADE)
        _save(p, dict(_load(p) or {}, **made))


def read_settings(z, home, mod_files, lists):
    """The Settings/ part of an open .rdrmod into the project. mod_files: the mods folder files the same .rdrmod
    brought ('swat.dat/x.swt'). -> (lists read, the folder what they replaced is in or '')"""
    allowed = set(lists) | set(EXTRA)
    names = {}
    for i in z.infolist():
        parts = [p for p in i.filename.replace('\\', '/').split('/') if p]
        if i.is_dir() or len(parts) < 2 or parts[0].lower() != 'settings':
            continue
        if any(p in ('.', '..') or ':' in p for p in parts):
            continue
        names['/'.join(parts[1:])] = i
    if not names:
        return 0, ''
    stamp, k = 'Before import ' + time.strftime('%Y-%m-%d %H%M%S'), 2
    aside = os.path.join(home, stamp)
    while os.path.exists(aside):
        aside = os.path.join(home, '%s (%d)' % (stamp, k))
        k += 1

    def put_aside(rel, move=False):
        p = os.path.join(home, *rel.split('/'))
        if os.path.isfile(p):
            q = os.path.join(aside, *rel.split('/'))
            os.makedirs(os.path.dirname(q), exist_ok=True)
            (shutil.move if move else shutil.copy2)(p, q)
    # the Xbox's own versions this project had of files the mod brings: the mod's now
    theirs = json.loads(z.read(names['xbox_only.json'])) if 'xbox_only.json' in names else {}
    layer = _load(os.path.join(home, 'xbox_only.json')) or {}
    stale = [key for key in layer if key in mod_files and key not in theirs]
    if stale:
        put_aside('xbox_only.json')
        for key in stale:
            put_aside('xbox_only/' + key, move=True)
            del layer[key]
        _save(os.path.join(home, 'xbox_only.json'), layer)
    done, times = 0, times_of(z)[0]
    for rel, i in sorted(names.items()):
        top = rel.split('/')[0]
        dst = os.path.join(home, *rel.split('/'))
        if '/' in rel and top in DIRS:
            data = z.read(i)
            if os.path.isfile(dst):
                with open(dst, 'rb') as f:
                    if f.read() == data:
                        continue
                put_aside(rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(data)
            if i.filename in times:
                os.utime(dst, ns=(times[i.filename],) * 2)
        elif rel in allowed:
            new = json.loads(z.read(i))
            old = _load(dst)
            if old is not None:
                new = merge(rel, old, new)
                if new == old:
                    done += 1
                    continue
                if not os.path.isfile(os.path.join(aside, rel)):
                    put_aside(rel)
            _save(dst, new)
            done += 1
    return done, aside if os.path.isdir(aside) else ''
