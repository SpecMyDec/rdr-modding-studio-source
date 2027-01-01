"""RDR Online content packs kept up to date by the Xbox build (2026-12-27).

RDR Online sends a room's joiners a content pack (packs/<Name>/: pack.ini, files/ the map archives, mods/ loose files),
never the host's own mods folder or assets. A pack whose pack.ini says "studio=<a Showdown mode's name>" was made from a
Studio mod: an Xbox build into that game makes it again from what it just built, so an edit reaches everybody who joins.

The pack holds the mode, the maps its map= lines name, and every file of the mod that differs from the unedited game.
Never the game's own archives. The pack before this one is kept in packs_old/<Name>.
"""
import hashlib
import os
import re
import shutil

SKIP = {'mpmode.swui', 'postermultiview.swui'}      # the select screens: RDR Online has its own
# files a map brings itself (its gun list has the Pack-a-Punch's own guns, 87 to SWAT.DAT's 55): a loose copy of SWAT.DAT's
# would hide the map's, and an upgraded gun then has no place in the player's storage: the game crashed (2026-12-28)
MAP_OWN = ('swat.guns', 'data.plyr')
# written by hand in a pack, not part of any build: its maps' rows in the Showdown map list (2027-01-01: a build dropped it)
KEEP = ('showdown_maps.txt',)
OLD = 'packs_old'                                   # beside packs/, which the game reads whole


def read_ini(path):
    """pack.ini -> {key: value, 'map': [lines]}."""
    out = {'map': []}
    try:
        lines = open(path, encoding='utf-8').read().splitlines()
    except OSError:
        return out
    for l in lines:
        k, eq, v = l.partition('=')
        if not eq or l[:1] in ';#':
            continue
        k, v = k.strip().lower(), v.strip()
        if k == 'map':
            out['map'].append(v)
        else:
            out[k] = v
    return out


def studio_packs(game):
    """[(folder, ini)] of the game's packs made from a Studio mode."""
    root = os.path.join(game, 'packs')
    out = []
    if os.path.isdir(root):
        for n in sorted(os.listdir(root)):
            ini = read_ini(os.path.join(root, n, 'pack.ini'))
            if ini.get('studio') and not n.startswith('_new_'):
                out.append((os.path.join(root, n), ini))
    return out


def mode_number(modes_txt, name):
    """The number showdown_modes.txt gives the mode called name, or None."""
    for l in modes_txt.splitlines():
        t = l.split(None, 3)                            # mode <number> <base> <name>
        if len(t) == 4 and t[0] == 'mode' and t[1].isdigit() and t[3].strip().lower() == name.strip().lower():
            return int(t[1])
    return None


def map_own(paths):
    """The MAP_OWN files every one of these map archives has."""
    from .dave import Dave, FileBacking
    has = []
    for p in paths:
        f = FileBacking(p)
        has.append({e.name.lower() for e in Dave(f).entries})
        f._f.close()                                        # (the folder is moved into place next)
    return {n for n in MAP_OWN if has and all(n in h for h in has)}


def loose_files(dest, per, no, maps, other_maps, own=()):
    """{name: bytes} of the pack's mods folder. own: names left to the maps' own copies."""
    out = {}

    def put(name, b):
        k = name.lower()
        if k in SKIP or k.endswith(('.hd', '.bd')) or k in out:     # (the game opens the .xhd / .xbd ones)
            return
        if k.startswith('levelselect_') and os.path.splitext(k)[0][12:] in other_maps:
            return
        out[k] = b
    for f in sorted(os.listdir(dest)):                  # the loose ones first: they are what the game opens
        p = os.path.join(dest, f)
        if not os.path.isfile(p):
            continue
        b = open(p, 'rb').read()
        low = f.lower()
        m = re.match(r'survival_mode(\d+)\.txt$', low)
        if m:
            if int(m.group(1)) != no:
                continue
            lines = []
            for l in b.decode('utf-8').splitlines():
                t = l.split()
                if t and t[0] == 'maps':
                    l = 'maps ' + ' '.join(maps)
                elif any(x in other_maps for x in t[1:]):
                    continue
                lines.append(l)
            b = ('\n'.join(lines) + '\n').encode('utf-8')
        elif low == 'showdown_modes.txt':
            b = b''.join(l for l in b.splitlines(True)
                         if not l.startswith(b'mode') or l.split()[1] == str(no).encode())
        elif low == 'rdrstudio_hooks.cfg':              # (the buttons are each player's own)
            b = b''.join(l for l in b.splitlines(True) if not l.startswith(b'control'))
        put(f, b)
    for arch in ('swat.dat', 'front.dat', 'banks.dat'):
        for a, files in per.items():
            if a.lower() == arch:
                for n, b in sorted(files.items()):
                    if n.lower() not in own:
                        put(n, b)
    return out


def _digest(folder):
    h = hashlib.sha1()
    for r, ds, fs in os.walk(folder):
        ds.sort()
        for f in sorted(fs):
            p = os.path.join(r, f)
            rel = os.path.relpath(p, folder).replace(os.sep, '/').lower()
            if rel in ('pack.ini', 'pack.sum'):
                continue
            h.update(rel.encode('utf-8') + b'\0' + hashlib.sha1(open(p, 'rb').read()).digest())
    return h.hexdigest()


def refresh(exe, assets, dest, per, all_maps, log=print):
    """Every Studio pack of the game made again from the build that just ended. -> [names of the changed ones]"""
    game, changed = os.path.dirname(exe), []
    for folder, ini in studio_packs(game):
        name = ini.get('name') or os.path.basename(folder)
        try:
            maps = [m.split(':')[0].strip().lower() for m in ini['map'] if m.split(':')[0].strip()]
            modes = os.path.join(dest, 'showdown_modes.txt')
            no = mode_number(open(modes, encoding='utf-8').read(), ini['studio']) if os.path.isfile(modes) else None
            if no is None:
                log('Online pack %s: this mod has no Showdown mode called %s -- the pack is left as it is'
                    % (name, ini['studio']))
                continue
            arcs = [(g, '%s%s.dat' % (m, g[-1])) for m in maps for g in ('lvls_m2', 'lvls_m4')]
            missing = [f for g, f in arcs if not os.path.isfile(os.path.join(assets, g, f))]
            if not maps or missing:
                log('Online pack %s: %s -- the pack is left as it is'
                    % (name, 'no map' if not maps else 'the game has no ' + ', '.join(missing)))
                continue
            new = os.path.join(game, 'packs', '_new_studio')
            shutil.rmtree(new, ignore_errors=True)
            for g, f in arcs:
                os.makedirs(os.path.join(new, 'files', g), exist_ok=True)
                shutil.copyfile(os.path.join(assets, g, f), os.path.join(new, 'files', g, f))
            os.makedirs(os.path.join(new, 'mods'))
            others = {m.lower() for m in all_maps} - set(maps)
            own = map_own([os.path.join(new, 'files', g, f) for g, f in arcs])
            files = loose_files(dest, per, no, maps, others, own)
            for n in KEEP:
                p = os.path.join(folder, 'mods', n)
                if n not in files and os.path.isfile(p):
                    with open(p, 'rb') as f:
                        files[n] = f.read()
            for n, b in files.items():
                with open(os.path.join(new, 'mods', n), 'wb') as f:
                    f.write(b)
            if _digest(new) == _digest(folder):
                shutil.rmtree(new)
                log('Online pack %s: nothing changed (version %s)' % (name, ini.get('version', '?')))
                continue
            v = ini.get('version', '')
            ini['version'] = str(int(v) + 1) if v.isdigit() else '1'
            with open(os.path.join(new, 'pack.ini'), 'w', encoding='utf-8') as f:
                for k in ('name', 'version', 'description', 'studio'):
                    if ini.get(k):
                        f.write('%s=%s\n' % (k, ini[k]))
                for m in ini['map']:
                    f.write('map=%s\n' % m)
            old = os.path.join(game, OLD, os.path.basename(folder))
            shutil.rmtree(old, ignore_errors=True)
            os.makedirs(os.path.dirname(old), exist_ok=True)
            os.replace(folder, old)
            os.replace(new, folder)
            changed.append(name)
            log('Online pack %s: made again from this build, version %s (%d files). Everybody who joins your room is '
                'offered this version; the one before is in %s' % (name, ini['version'], len(files) + len(arcs), old))
        except Exception as ex:                                 # noqa: BLE001
            log('Online pack %s was not made again: %s' % (name, ex))
    return changed
