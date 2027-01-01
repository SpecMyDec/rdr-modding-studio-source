"""The game's movies: watched in the Studio, and replaced (Media > Videos/Pictures, 2026-12-17: "Add the ability to
watch and replace the videos").

PS2: PSS/<NAME>.PSS on the disc itself -- an MPEG-2 program stream as Sony's tools lay it out (packs of 16384 bytes:
a 14-byte pack header and four PES packets of 4090, 4090, 4090 and 4076; the first pack also holds the system header;
every PES header area 10 bytes), the picture 512 x 448 at 30 a second, the sound on private stream 1 as SShd / SSbd
whose header says 16-bit PCM at 12000 Hz but whose bytes are the game's IMA ADPCM at 48000 Hz, the channels taking
turns every 64 bytes (pssaudio.py). Made here the same way: ffmpeg encodes the picture (any video it can read) to an
MPEG-2 elementary stream and the sound to 48 kHz PCM, stm.encode_ima makes the sound the game's, mux() lays it out
(after the Spy Hunter Studio's pss.mux, which has the same layout). A replaced movie goes into the mod (Movies/) and
onto the working disc at once (DataEditor.put_movie); each PS2 build puts it there again.

Xbox: bik/<name>.bik, Bink -- which ffmpeg reads (to watch) but cannot write. A replacement for the Xbox has to be a
.bik already (RAD Game Tools' free Bink tools make one); it goes into the mod and loose into the recomp's mods folder,
where the game finds it by name.

Watching: ffmpeg makes an .mp4 (H.264, AAC) the page's player plays, kept in the cache by the source's checksum. The
PS2's sound is decoded here (pssaudio) -- ffmpeg would take its bytes for the PCM the header claims.
"""
from __future__ import annotations

import bisect
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile

from . import pssaudio, stm
from .system import NO_WINDOW, outside_env

PACK = 16384
PES_LENS = (4090, 4090, 4090, 4076)
HDR_AREA = 10
FRAME = 3000                         # 90 kHz ticks a picture at 30 a second
BASE = 2919                          # the first DTS, as Sony's tools write it
WIDTH, HEIGHT = 512, 448
RATE = 48000
# what the page plays: an .mp4 (H.264, AAC) on Windows; a .webm (VP8, Vorbis) on Linux, whose window (Qt WebEngine as
# its makers give it out) has no H.264 decoder
WATCH = (".mp4", "video/mp4") if os.name == "nt" else (".webm", "video/webm")


class MovieError(ValueError):
    pass


def find_ffmpeg():
    """ffmpeg: the one on PATH, else the one imageio-ffmpeg brings (bundled with the Studio)."""
    w = shutil.which("ffmpeg")
    if w:
        return w
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:                                        # noqa: BLE001
        return None


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW, env=outside_env())
    if r.returncode:
        raise MovieError("ffmpeg: " + ((r.stderr or "").strip().splitlines() or ["it stopped"])[-1])


# ---------------------------------------------------------------- the PSS layout
def _ts(prefix, t):
    return bytes([(prefix << 4) | (((t >> 30) & 7) << 1) | 1, (t >> 22) & 0xff, (((t >> 15) & 0x7f) << 1) | 1,
                  (t >> 7) & 0xff, ((t & 0x7f) << 1) | 1])


def _pack_header(scr, mux_rate):
    b = bytearray(b"\0\0\1\xba")
    b.append(0x40 | (((scr >> 30) & 7) << 3) | 4 | ((scr >> 28) & 3))
    b.append((scr >> 20) & 0xff)
    b.append((((scr >> 15) & 0x1f) << 3) | 4 | ((scr >> 13) & 3))
    b.append((scr >> 5) & 0xff)
    b.append(((scr & 0x1f) << 3) | 4)
    b.append(1)
    b += bytes([(mux_rate >> 14) & 0xff, (mux_rate >> 6) & 0xff, ((mux_rate & 0x3f) << 2) | 3, 0xf8])
    return bytes(b)


def _system_header(mux_rate):
    rb = mux_rate
    return b"\0\0\1\xbb\0\x09" + bytes([0x80 | ((rb >> 15) & 0x7f), (rb >> 7) & 0xff, ((rb & 0x7f) << 1) | 1,
                                        0x00, 0x21, 0x7f, 0xe0, 0xe7, 0x06])


def _pes(sid, payload, pts=None, dts=None, total=4090):
    if pts is not None and dts is not None:
        flags, area = 0xc0, _ts(3, pts) + _ts(1, dts)
    elif pts is not None:
        flags, area = 0x80, _ts(2, pts) + b"\xff" * 5
    else:
        flags, area = 0x00, b"\xff" * 10
    assert len(payload) == total - 3 - HDR_AREA, (len(payload), total)
    return b"\0\0\1" + bytes([sid]) + struct.pack(">H", total) + bytes([0x83, flags, HDR_AREA]) + area + payload


def _padding(total):
    return b"\0\0\1\xbe" + struct.pack(">H", total) + b"\xff" * total


def _pictures(es):
    out, gop, p = [], -1, 0
    while True:
        p = es.find(b"\0\0\1", p)
        if p < 0 or p + 6 > len(es):
            break
        c = es[p + 3]
        if c == 0xb8:
            gop += 1
        elif c == 0x00:
            out.append((p, (es[p + 5] >> 3) & 7, (es[p + 4] << 2) | (es[p + 5] >> 6), max(gop, 0)))
        p += 3
    return out


def _picture_times(es):
    out, first, cur, seen = [], 0, -1, 0
    for i, (off, pt, tr, g) in enumerate(_pictures(es)):
        if g != cur:
            first, cur = seen, g
        seen += 1
        out.append((off, BASE + FRAME * (first + tr + 1), BASE + FRAME * i if pt in (1, 2) else None))
    return out


def sound_stream(chans):
    """The game's SShd / SSbd sound from 16-bit samples of one or two channels at 48 kHz."""
    while len(chans) < 2:
        chans = list(chans) + [list(chans[0])]
    n = max(len(c) for c in chans) + RATE // 5               # a fifth of a second of quiet after, as the game's have
    pad = (-n) % (stm.INTERLEAVE * 2)
    parts = [stm.encode_ima(list(c) + [0] * (n + pad - len(c)))[0] for c in chans[:2]]
    body = stm.interleave(parts)
    return (b"SShd" + struct.pack("<7I", 24, 1, 12000, 2, 0x200, 0xffffffff, 0xffffffff)
            + b"SSbd" + struct.pack("<I", len(body)) + body)


def mux(es, audio):
    """PSS bytes from an MPEG-2 video elementary stream and the sound stream (sound_stream)."""
    bytes_per_tick = RATE * 2 * 0.5 / 90000.0               # IMA: half a byte a sample, two channels
    head = audio.find(b"SSbd") + 8
    if not es.rstrip(b"\0").endswith(b"\0\0\1\xb7"):
        es = es + b"\0\0\1\xb7"       # the sequence's end: the game's player only lets a movie finish on it (it froze
        #                               on the last picture without it, and the title never came)
    times = _picture_times(es)
    if not times:
        raise MovieError("the picture has no frames")
    starts = [t[0] for t in times]

    def v_due(pos):
        t = times[max(0, bisect.bisect_right(starts, pos) - 1)]
        return t[2] if t[2] is not None else t[1] - FRAME

    def a_due(pos):
        return BASE + FRAME + int(max(0, pos - head) / bytes_per_tick)

    total, dur = len(es) + len(audio), (len(times) + 1) * FRAME
    # the packs' clock spread over the movie's own length, as the game's movies have it (SHER7001's last pack reads
    # 33.77 s), and the declared rate what that takes; a fixed fast rate put a 34 s movie's last pack at 17 s
    packs = -(-total // (PACK - 14 - 4 * (3 + HDR_AREA + 6) - 4 * 4 - 15)) + 1
    ticks_per_pack = dur / float(packs)
    mux_rate = int(PACK / (ticks_per_pack / 90000.0) / 50) + 1
    out, vpos, apos, pack_i = bytearray(), 0, 0, 0
    while vpos < len(es) or apos < len(audio):
        pk = bytearray(_pack_header(int(pack_i * ticks_per_pack), mux_rate))
        for k, ln in enumerate(PES_LENS):
            room = ln - 3 - HDR_AREA
            if pack_i == 0 and k == 0:
                pk += _system_header(mux_rate)
                ln -= 15
                room -= 15
            if vpos < len(es) and (apos >= len(audio) or v_due(vpos) <= a_due(apos) + 9000):
                chunk = es[vpos:vpos + room]
                j = bisect.bisect_left(starts, vpos)
                pts = dts = None
                if j < len(starts) and starts[j] < vpos + len(chunk):
                    pts, dts = times[j][1], times[j][2]
                vpos += len(chunk)
                if len(chunk) < room:
                    pk += _pes(0xe0, chunk, pts, dts, total=len(chunk) + 3 + HDR_AREA)
                    pk += _padding(ln - (len(chunk) + 3 + HDR_AREA) - 6)
                else:
                    pk += _pes(0xe0, chunk, pts, dts, total=ln)
            elif apos < len(audio):
                chunk = audio[apos:apos + room - 4]
                pts = a_due(apos)
                apos += len(chunk)
                pay = b"\xff\xa0\0\0" + chunk
                if len(chunk) < room - 4:
                    pk += _pes(0xbd, pay, pts, None, total=len(pay) + 3 + HDR_AREA)
                    pk += _padding(ln - (len(pay) + 3 + HDR_AREA) - 6)
                else:
                    pk += _pes(0xbd, pay, pts, None, total=ln)
            else:
                pk += _padding(ln)
        if len(pk) != PACK:
            raise MovieError("a pack came out %d bytes" % len(pk))
        out += pk
        pack_i += 1
    out += b"\0\0\1\xb9"
    return bytes(out)


def make_pss(src, ffmpeg=None, video_kbps=5000, progress=None):
    """Any video ffmpeg reads -> the PS2 game's PSS bytes: the picture fitted into 512 x 448 (black bars keep its
    shape), 30 a second, MPEG-2; its sound (silence as long as the picture when it has none)."""
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        raise MovieError("ffmpeg was not found")
    tmp = tempfile.mkdtemp(prefix="rdr_pss_")
    try:
        m2v, raw = os.path.join(tmp, "v.m2v"), os.path.join(tmp, "a.raw")
        vf = ("scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,"
              "format=yuv420p" % (WIDTH, HEIGHT, WIDTH, HEIGHT))
        progress and progress("Making the picture…")
        _run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-an", "-vf", vf, "-c:v", "mpeg2video",
              "-b:v", "%dk" % video_kbps, "-maxrate", "%dk" % int(video_kbps * 1.6), "-minrate", "0",
              "-bufsize", "1835008", "-g", "12", "-bf", "2", "-aspect", "4:3", "-f", "mpeg2video", m2v])
        progress and progress("Making the sound…")
        try:
            _run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-vn", "-ac", "2", "-ar", str(RATE),
                  "-f", "s16le", "-acodec", "pcm_s16le", raw])
            pcm = open(raw, "rb").read()
        except MovieError:
            pcm = b""
        es = open(m2v, "rb").read()
        if not pcm:
            pcm = bytes(int(len(_pictures(es)) / 30 * RATE) * 4)
        n = len(pcm) // 4
        s = struct.unpack("<%dh" % (n * 2), pcm[:n * 4])
        progress and progress("Putting it together…")
        return mux(es, sound_stream([s[0::2], s[1::2]]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- watching
def watch_mp4(cache, key, write_source, ps2_pss=None, ffmpeg=None):
    """An .mp4 of a movie the page can play -> its path (made once, kept by key). write_source(path): writes the
    movie's own file there (the .pss or the .bik). ps2_pss: the PSS bytes, whose sound is decoded here."""
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        raise MovieError("ffmpeg was not found")
    folder = os.path.join(cache, "movie_watch")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, hashlib.md5(key.encode()).hexdigest() + WATCH[0])
    if os.path.isfile(out) and os.path.getsize(out) > 0:
        return out
    tmp = tempfile.mkdtemp(prefix="rdr_watch_")
    try:
        src = os.path.join(tmp, "movie.pss" if ps2_pss is not None else "movie.bik")
        write_source(src)
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", src]
        if ps2_pss is not None:
            wav = os.path.join(tmp, "a.wav")
            try:
                rate, chans = pssaudio.decode(ps2_pss)
                stm.write_wav(wav, chans, rate)
                cmd += ["-i", wav, "-map", "0:v:0", "-map", "1:a:0"]
            except Exception:                                # noqa: BLE001
                cmd += ["-an"]
        part = out + ".part" + WATCH[0]
        if WATCH[0] == ".webm":
            _run(cmd + ["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "4", "-b:v", "3M", "-pix_fmt", "yuv420p",
                        "-c:a", "libvorbis", "-b:a", "160k", part])
            os.replace(part, out)
            return out
        _run(cmd + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", part])
        os.replace(part, out)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
