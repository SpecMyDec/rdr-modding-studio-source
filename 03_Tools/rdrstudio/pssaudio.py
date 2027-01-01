"""The sound of a `.PSS` movie: private stream 1 (0xBD), Sony's SShd / SSbd stream, as 16 bit samples.

Each packet's payload starts with four bytes of substream id (FF Ax 00 00), then the stream goes on where the last
packet stopped. The stream: "SShd", u32 0x18, u32 format, u32 rate, u32 channels, u32 interleave (bytes a channel), two
loop words, then "SSbd", u32 size and the channels' blocks in turn.

The header of every movie says 16 bit PCM at 12000 Hz and is not true: the bytes are the game's own IMA ADPCM (stm.py)
at 48000 Hz, a quarter of the size, so a header asking for PCM at a quarter of the rate moves the bytes at the right
speed; the channels alternate every 64 bytes as in a `.stm`, not the 512 the header says. Read as PCM it is noise; as IMA the 33.79 s of SHER7001 are clean.
"""
import struct

from . import stm


RATE = 48000


class PssAudioError(Exception):
    pass


def demux(data):
    out, o, n = bytearray(), 0, len(data)
    while o + 6 <= n:
        if data[o:o + 3] != b"\0\0\1":
            o = data.find(b"\0\0\1", o)
            if o < 0:
                break
            continue
        sid = data[o + 3]
        if sid == 0xBA:                                   # a pack header: 14 bytes and its stuffing
            o += 14 + (data[o + 13] & 7)
        elif sid == 0xB9:
            break
        elif sid < 0xB9:                                  # inside a video payload: never at a packet boundary
            o += 4
        else:
            size = struct.unpack_from(">H", data, o + 4)[0]
            if sid == 0xBD:
                skip = 9 + data[o + 8]
                out += data[o + skip + 4:o + 6 + size]
            o += 6 + size
    return bytes(out)


def _body(data):
    es = demux(data)
    if es[:4] != b"SShd":
        raise PssAudioError("this movie has no SShd sound stream")
    _size, _fmt, rate, chans, _inter = struct.unpack_from("<5I", es, 4)
    at = es.find(b"SSbd")
    if at < 0 or not 1 <= chans <= 2 or rate != 12000:
        raise PssAudioError("the sound stream's header is not understood")
    total = struct.unpack_from("<I", es, at + 4)[0]
    body = es[at + 8:at + 8 + total]
    return chans, body[:len(body) // (64 * chans) * (64 * chans)]


def to_stm(data):
    """The movie's sound as one of the game's `.stm` streams: the same bytes under the stream's header, no loss."""
    chans, body = _body(data)
    body += bytes(-len(body) % stm.WHOLE)
    return stm.build_header(RATE, chans, len(body)) + body


def decode(data):
    """(rate, [samples of each channel]) of a movie's bytes."""
    chans, body = _body(data)
    return RATE, [stm.decode_ima(p)[0] for p in stm.deinterleave(body, chans)]
