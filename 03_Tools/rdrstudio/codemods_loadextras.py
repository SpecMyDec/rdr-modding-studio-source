"""More characters and props on the PS2 load screen (part of the "loadhold" code mod; 2026-12-18).

The work is C (03_Tools/ps2code/loadextras: loadextras.c + shims.S, built by its build.py into
codemods_loadextras_blob.py, linked at 0x000A0000 -- free RAM: the game's own low memory ends near 0x00095100,
Survival's hooks start at 0x000BC000). loadextras.c's docstring has how the game makes and draws its one character
and what this repeats. Three entries:

  the .lsh fields      loadhold's parse wrapper (0x002268B4) also calls lx_hook_register (a0 = the reader):
                       Extra1..4 and Prop1..8, one text each (emptied before each parse)
  0x00224CE0           jal 0x002259C0 at the end of the show's setup -> lx_hook_create: ours made, then the game's call
  0x00224128           jal 0x00222008 (the main character's first weapon) -> lx_hook_draw: the game's, then ours

Field text (written by loadhold.py from the Studio's Load screen scene):
  ExtraN  "<code>,<loop animation>,<x>,<y>,<z>,<turn degrees>[,<phase 0..1>[,<scale>]]"
  PropN   "<model>,<x>,<y>,<z>,<pitch>,<turn>,<roll>[,<scale>[,<owner 0 main / 1-4 extra>[,<bone>]]]"
in the main character's own space (metres; y up), a prop turned roll, then pitch, then turn.
"""
from __future__ import annotations

import base64
import struct

from . import codemods as C

CREATE_SITE = 0x00224CE0          # jal 0x002259C0: the show's setup, after its character
DRAW_SITE = 0x00224128            # jal 0x00222008: the main character's first weapon, after its body, hat and face
VANILLA = {CREATE_SITE: C._jal_word(0x002259C0), DRAW_SITE: C._jal_word(0x00222008)}
NX, NP = 4, 8
EXTRA_KEYS = ["Extra%d" % (k + 1) for k in range(NX)]
PROP_KEYS = ["Prop%d" % (k + 1) for k in range(NP)]
TEXT_MAX = 111


def blob():
    """(base, bytes, {symbol: address}) of the built C."""
    from . import codemods_loadextras_blob as B
    return B.BASE, base64.b64decode("".join(B.BLOB_B64)), dict(B.SYMBOLS)


def register_entry():
    """The routine loadhold's parse wrapper calls (a0 = the .lsh reader)."""
    return blob()[2]["lx_hook_register"]


def build(img):
    """-> (cave words, hook words)."""
    if img is not None:
        for at, w in VANILLA.items():
            if img.word(at) != w:
                raise ValueError("load screen extras: 0x%08X is not the vanilla load show code" % at)
    base, code, sym = blob()
    code = code + bytes((-len(code)) % 4)
    words = [(base + k, struct.unpack_from("<I", code, k)[0], "") for k in range(0, len(code), 4)]
    hooks = [(CREATE_SITE, C._jal_word(sym["lx_hook_create"]), "jal: the load screen's extra characters and props made"),
             (DRAW_SITE, C._jal_word(sym["lx_hook_draw"]), "jal: the first weapon, then the extra characters and props")]
    return words, hooks


def extra_text(code, anim, pos, turn=0.0, phase=0.0, scale=1.0):
    """One ExtraN value."""
    parts = [code, anim] + ["%g" % round(float(v), 4) for v in (pos[0], pos[1], pos[2], turn)]
    if phase or scale != 1.0:
        parts.append("%g" % round(float(phase), 4))
    if scale != 1.0:
        parts.append("%g" % round(float(scale), 4))
    t = ",".join(parts)
    if len(t) > TEXT_MAX:
        raise ValueError("%s: too long for the load screen (%d characters, at most %d)" % (code, len(t), TEXT_MAX))
    return t


def prop_text(model, pos, rot=(0, 0, 0), scale=1.0, owner=0, bone=""):
    """One PropN value."""
    parts = [model] + ["%g" % round(float(v), 4) for v in (pos[0], pos[1], pos[2], rot[0], rot[1], rot[2])]
    if scale != 1.0 or owner or bone:
        parts.append("%g" % round(float(scale), 4))
    if owner or bone:
        parts.append(str(int(owner)))
    if bone:
        parts.append(bone)
    t = ",".join(parts)
    if len(t) > TEXT_MAX:
        raise ValueError("%s: too long for the load screen (%d characters, at most %d)" % (model, len(t), TEXT_MAX))
    return t
