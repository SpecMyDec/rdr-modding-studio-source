"""Build Survival's PS2 code (survival.c + shims.S) into rdrstudio/codemods_survival_blob.py.

Needs the Zig compiler as a Python package (pip install ziglang): it carries clang and lld for MIPS. The Studio itself
does not need it: the blob module this writes is part of the source. Run it again after changing survival.c:

    python 03_Tools/ps2code/survival/build.py

Built as MIPS III n32 (16-byte stack frames, arguments in a0-a7, 64-bit register saves: the same as the game's own
EE code calls with), soft float, no small data, no PIC. Checked after the link: no instruction the EE does not have
(64-bit multiply / divide, ll / sc, MIPS32 / 64 R2 ones), and loops short enough to trip the EE's short-loop erratum
are refused unless their branch's delay slot is a nop (LLVM's delay slot filler is off for that).
"""
from __future__ import annotations

import base64
import hashlib
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "..", "rdrstudio", "codemods_survival_blob.py"))
BASE = 0x000C0000
LIMIT = 0x000E0000        # the Studio's table starts here
SOURCES = ("survival.h", "survival.c", "shims.S", "link.ld", "build.py")
CFLAGS = ["-target", "mips64el-freestanding-gnuabin32", "-mcpu=mips3", "-msoft-float", "-O2", "-fno-pic",
          "-mno-abicalls", "-G0", "-ffreestanding", "-fno-builtin", "-fomit-frame-pointer", "-fno-common",
          "-fno-asynchronous-unwind-tables", "-fno-unwind-tables", "-fno-stack-protector", "-Wall", "-Werror",
          "-Wno-unused-function", "-mllvm", "-disable-mips-delay-filler"]
# instructions the EE (R5900) does not carry
NOT_EE = {"dmult", "dmultu", "ddiv", "ddivu", "ll", "sc", "lld", "scd", "dext", "dins", "seb", "seh", "wsbh", "ext",
          "ins", "rotr", "clz", "clo", "madd", "maddu", "msub", "msubu", "mul", "sync"}


def zig(*args):
    r = subprocess.run([sys.executable, "-m", "ziglang", *args], capture_output=True, text=True, cwd=HERE)
    msg = (r.stdout + r.stderr).strip()
    msg = "\n".join(line for line in msg.splitlines() if "small-data accesses" not in line)
    if r.returncode:
        raise SystemExit("zig %s failed:\n%s" % (args[0], msg))
    if msg:
        print(msg)


def elf_symbols(path):
    d = open(path, "rb").read()
    shoff, = struct.unpack_from("<I", d, 32)
    shentsize, shnum, _shstrndx = struct.unpack_from("<HHH", d, 46)
    secs = [struct.unpack_from("<10I", d, shoff + i * shentsize) for i in range(shnum)]
    out = {}
    for s in secs:
        if s[1] != 2:          # SHT_SYMTAB
            continue
        strtab = secs[s[6]]
        for k in range(s[5] // 16):
            name_off, value, _size, info, _other, _shndx = struct.unpack_from("<IIIBBH", d, s[4] + 16 * k)
            if not name_off:
                continue
            e = d.index(b"\0", strtab[4] + name_off)
            name = d[strtab[4] + name_off:e].decode()
            if (info >> 4) == 1 or name in ("__bss_start", "_end"):   # global (or the two the script makes)
                out[name] = value
    return out


def check_code(blob, text_end):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS64 + capstone.CS_MODE_LITTLE_ENDIAN)
    bad, loops = [], []
    for i in md.disasm(blob[:text_end - BASE], BASE):
        if i.mnemonic in NOT_EE:
            bad.append("0x%08X %s %s" % (i.address, i.mnemonic, i.op_str))
        if i.mnemonic.startswith("b") and i.op_str:
            try:
                target = int(i.op_str.split(",")[-1].strip(), 0)
            except ValueError:
                continue
            slot = struct.unpack_from("<I", blob, i.address + 4 - BASE)[0]
            if target <= i.address and (i.address - target) // 4 + 2 <= 6 and slot != 0:
                loops.append("0x%08X %s %s" % (i.address, i.mnemonic, i.op_str))
    return bad, loops


def main():
    tmp = os.path.join(HERE, "_build")
    os.makedirs(tmp, exist_ok=True)
    zig("cc", *CFLAGS, "-c", "survival.c", "-o", os.path.join(tmp, "survival.o"))
    zig("cc", *CFLAGS, "-c", "shims.S", "-o", os.path.join(tmp, "shims.o"))
    elf = os.path.join(tmp, "survival.elf")
    zig("ld.lld", "-m", "elf32ltsmipn32", "-T", "link.ld", "--no-undefined", "-e", "sv_frame", "-o", elf,
        os.path.join(tmp, "survival.o"), os.path.join(tmp, "shims.o"))
    raw = os.path.join(tmp, "survival.bin")
    zig("objcopy", "-O", "binary", elf, raw)
    blob = open(raw, "rb").read()
    syms = elf_symbols(elf)
    end = syms["_end"]
    if end > LIMIT:
        raise SystemExit("the code runs to 0x%08X, past the table at 0x%08X" % (end, LIMIT))
    blob = blob + bytes(end - BASE - len(blob))           # .bss as zeros: the installer clears it at boot
    blob += bytes((-len(blob)) % 4)
    bad, loops = check_code(blob, syms["__bss_start"])
    if bad:
        raise SystemExit("instructions the EE does not have:\n  " + "\n  ".join(bad))
    if loops:   # the EE runs a loop of six instructions or fewer wrongly unless its branch's delay slot is a nop
        raise SystemExit("short loops with a filled delay slot (the EE's short-loop erratum):\n  " + "\n  ".join(loops))
    want = sorted(k for k in syms if k.startswith("sv_"))
    digest = hashlib.sha1(b"".join(open(os.path.join(HERE, f), "rb").read() for f in SOURCES)).hexdigest()
    text = ['"""Survival\'s PS2 code, built by 03_Tools/ps2code/survival/build.py -- do not edit by hand."""',
            "BASE = 0x%08X" % BASE,
            "SOURCE_SHA1 = %r" % digest,
            "SYMBOLS = {%s}" % ", ".join("%r: 0x%08X" % (k, syms[k]) for k in want),
            "BLOB_B64 = ("]
    b64 = base64.b64encode(blob).decode()
    for k in range(0, len(b64), 100):
        text.append("    %r" % b64[k:k + 100])
    text.append(")")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(text) + "\n")
    print("Survival PS2 code: %d bytes at 0x%08X-0x%08X, %d functions -> %s" % (len(blob), BASE, BASE + len(blob),
                                                                            len(want), OUT))


if __name__ == "__main__":
    main()
