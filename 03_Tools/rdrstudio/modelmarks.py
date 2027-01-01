"""An Xbox model's "last record" marks. A model's draw list (MOD0 batch) is a row of 20 byte records; bit 0 of a record's
first word means "the last one". The game's vertex walk (0x188560) takes no next record after a marked one and reads
address 8: a crash as the map loads, when a mark stands in the middle (2026-12-27: train cars joined from several
models). Every Xbox build puts the marks right in what it writes.

And a collision piece's (BND0) surface numbers: each face's area carries its material in its low byte, an index into the
piece's own list. A piece turned or stretched in the 3D editor before 2026-12-27 got a byte of the new area there: the game
reads a material far outside the list when a character touches that face, and crashes."""
import os
import struct


def _batches(b):
    n = b[0]
    bats = struct.unpack_from('<I', b, 8)[0]
    for i in range(n):
        o = struct.unpack_from('<I', b, bats + 4 * i)[0]
        cnt, _tot, rec = struct.unpack_from('<HHI', b, o)
        if rec + 20 * cnt > len(b):
            raise ValueError('not a model this reads')
        yield cnt, rec


def early(b):
    """How many records are marked last in the middle of their batch."""
    return sum(b[rec + 20 * k] & 1 for cnt, rec in _batches(b) for k in range(cnt - 1))


def fixed(b):
    out = bytearray(b)
    for cnt, rec in _batches(b):
        for k in range(cnt):
            out[rec + 20 * k] = (out[rec + 20 * k] & 0xFE) | (k == cnt - 1)
    return bytes(out)


def bad_faces(b):
    """The faces (their material byte's place) of a collision piece whose material is not in its list."""
    if len(b) < 0x90 or struct.unpack_from('<I', b, 0)[0] != 0x0FFFFF00:
        return []
    n, at = struct.unpack_from('<I', b, 0x50)[0], struct.unpack_from('<I', b, 0x6C)[0]
    if at + 32 * n > len(b):
        return []
    return [at + 32 * k + 12 for k in range(n) if b[at + 32 * k + 12] >= max(1, b[5])]


def put_right(data, chunks, models=True):
    """(the bundle's bytes with wrong record marks and surface numbers put right, how many models, how many collision
    pieces had them). chunks = its rsc.read_chunks(); models: False for a PS2 bundle (its models are another format)."""
    out, at, n, m = None, 0, 0, 0
    for c in chunks:
        raw = bytes(c.data)
        if not raw:
            continue
        o = data.find(raw, at)
        if o < 0:
            raise ValueError('a chunk was not found where it was read')
        at = o + len(raw)
        try:
            if c.tag == 'MOD0' and models and fixed(raw) != raw:   # (a missing last mark too: every model of the game's own has it)
                new = fixed(raw)
                n += 1
            elif c.tag == 'BND0' and bad_faces(raw):
                new = bytearray(raw)
                for k in bad_faces(raw):
                    new[k] = 0
                m += 1
            else:
                continue
        except (struct.error, ValueError, IndexError):
            continue
        out = bytearray(data) if out is None else out
        out[o:o + len(new)] = new
    return (bytes(out) if out is not None else data), n, m


def mend_project(de, log=print):
    """Every level bundle of the mods folder put right in place, before a build (the PS2's too). Its date is kept: which of
    a level's two bundles is newer means something."""
    from . import modeladd
    read = modeladd._lib()[4].read_chunks
    done = 0
    for group in ('lvls_m2', 'lvls_m4', 'lvls_sng'):
        for top, _dirs, files in os.walk(os.path.join(de.mods, group)):
            for f in files:
                low = f.lower()
                if not (low.startswith('lvl_') and low.endswith(('.rsc', '.xrsc'))):
                    continue
                p = os.path.join(top, f)
                try:
                    with open(p, 'rb') as fh:
                        data = fh.read()
                    new, n, m = put_right(data, read(data), low.endswith('.xrsc'))
                    if not n and not m:
                        continue
                    st = os.stat(p)
                    with open(p + '.tmp', 'wb') as fh:
                        fh.write(new)
                    os.utime(p + '.tmp', ns=(st.st_atime_ns, st.st_mtime_ns))
                    os.replace(p + '.tmp', p)
                    done += 1
                    log('  %s: put right what would crash the game: %d model(s), %d collision piece(s)' % (f, n, m))
                except Exception as ex:                         # noqa: BLE001
                    log('  %s could not be checked: %s' % (f, ex))
    return done
