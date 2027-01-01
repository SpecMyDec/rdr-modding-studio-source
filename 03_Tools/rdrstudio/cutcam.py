"""The scene's camera, led by the user: a path through points, what it looks at, how it speeds up, a hand's unrest, and a
glide from one shot into the next. All of it ends as the camera track's own seven values a picture (place, turn Y X Z, the
view across), so both games play it with nothing of their own to do.

A change is one entry of the edit's moves (pupshow.edit_iani), track "camera":
  path    [[frame, [x, y, z, rx, ry, rz, across]], ...]   the points it goes through
  curve   "smooth" (default: a spline) or "straight"
  speed   "times" (default: at each point when it says) or "even" (as fast all the way from the first to the last)
  soft    true: sets off and comes to rest gently
  pace    0.25 .. 4: how fast it goes along the path (1 as the points' times say; 2 there in half the time, then waits
          at the last point; 0.5 half way by the shot's end)
  look    {track, up}                                     turned to someone or something, so much above their middle
  follow  {track}                                         carried along with them
  shake   {size 0..1, speed}
  glide   {at: the first frame of a shot, frames}         instead of a cut: over so many pictures into that shot
"""
import math

KEYS = ("path", "look", "follow", "shake", "glide")


def mine(m):
    return m.get("track") == "camera" and any(m.get(k) for k in KEYS)


def _near(v, was):
    """A turn written the way round that is nearest to the one before."""
    return v - 2 * math.pi * round((v - was) / (2 * math.pi))


def _smooth(u):
    return u * u * (3 - 2 * u)


def _points(m):
    out = []
    for f, v in sorted(m["path"], key=lambda p: p[0]):
        v = [float(x) for x in v]
        if out:
            for i in range(3, 6):
                v[i] = _near(v[i], out[-1][1][i])
        if out and int(f) == out[-1][0]:
            out[-1] = (int(f), v)
        else:
            out.append((int(f), v))
    return out


def _between(pts, i, u, straight):
    a, b = pts[i][1], pts[i + 1][1]
    if straight or len(pts) == 2:
        return [p + (q - p) * u for p, q in zip(a, b)]
    # a spline that passes each point in its own time (the points are not evenly spaced): tangents by time
    ta, tb = pts[i][0], pts[i + 1][0]
    h = float(max(1, tb - ta))

    def slope(k):
        if k == 0:
            return [(q - p) / max(1.0, pts[1][0] - pts[0][0]) for p, q in zip(pts[0][1], pts[1][1])]
        if k == len(pts) - 1:
            return [(q - p) / max(1.0, pts[k][0] - pts[k - 1][0]) for p, q in zip(pts[k - 1][1], pts[k][1])]
        return [(q - p) / max(1.0, pts[k + 1][0] - pts[k - 1][0]) for p, q in zip(pts[k - 1][1], pts[k + 1][1])]
    ma, mb = slope(i), slope(i + 1)
    u2, u3 = u * u, u * u * u
    return [(2 * u3 - 3 * u2 + 1) * p + (u3 - 2 * u2 + u) * h * s + (3 * u2 - 2 * u3) * q + (u3 - u2) * h * t
            for p, q, s, t in zip(a, b, ma, mb)]


def _at(pts, f, straight):
    if f <= pts[0][0]:
        return list(pts[0][1])
    if f >= pts[-1][0]:
        return list(pts[-1][1])
    i = next(i for i in range(len(pts) - 1) if f <= pts[i + 1][0])
    return _between(pts, i, (f - pts[i][0]) / float(pts[i + 1][0] - pts[i][0]), straight)


def along(m):
    """frame -> the camera's seven values on the path."""
    pts = _points(m)
    straight, even, soft = m.get("curve") == "straight", m.get("speed") == "even", bool(m.get("soft"))
    pace = min(4.0, max(0.25, float(m.get("pace") or 1)))
    if len(pts) == 1:
        return lambda k: list(pts[0][1])
    lo, hi = pts[0][0], pts[-1][0]
    if not even and not soft:
        return lambda k: _at(pts, lo + (k - lo) * pace, straight)
    n = max(64, (hi - lo) * 2)
    fs = [lo + (hi - lo) * i / float(n) for i in range(n + 1)]
    if even:                                               # how far along at each moment, to go as far in each
        far, was = [0.0], _at(pts, fs[0], straight)
        for f in fs[1:]:
            now = _at(pts, f, straight)
            far.append(far[-1] + math.dist(now[:3], was[:3]) + 0.3 * abs(now[4] - was[4]) + 0.3 * abs(now[3] - was[3]))
            was = now

    def go(k):
        u = min(1.0, max(0.0, (k - lo) * pace / float(hi - lo)))
        if soft:
            u = _smooth(u)
        if not even or far[-1] <= 1e-6:
            return _at(pts, lo + (hi - lo) * u, straight)
        want, a, b = u * far[-1], 0, n
        while b - a > 1:
            c = (a + b) // 2
            a, b = (c, b) if far[c] <= want else (a, c)
        t = (want - far[a]) / max(1e-9, far[b] - far[a])
        return _at(pts, fs[a] + (fs[b] - fs[a]) * t, straight)
    return go


def apply(a, per, frames, at, m):
    """One change put on the motion: a, the values of every picture one after the other; at {track: (offset, count)}."""
    o, c = at["camera"]
    if c < 7:
        return
    lo = max(0, int(m.get("from") or 0))
    hi = min(frames - 1, int(frames - 1 if m.get("to") is None else m["to"]))
    if m.get("glide"):
        return _glide(a, per, frames, o, int(m["glide"]["at"]), max(2, int(m["glide"].get("frames") or 15)))
    go = along(m) if m.get("path") else None
    look, follow, shake = m.get("look") or {}, m.get("follow") or {}, m.get("shake") or {}
    who, led = at.get(look.get("track")), at.get(follow.get("track"))
    size, quick = float(shake.get("size") or 0), float(shake.get("speed") or 1)
    for k in range(lo, hi + 1):
        b = k * per + o
        v = go(k) if go else [a[b + i] for i in range(7)]
        if led:
            for i in range(3):
                v[i] += a[k * per + led[0] + i] - a[lo * per + led[0] + i]
        if who:
            d = [a[k * per + who[0] + i] - v[i] for i in range(3)]
            d[1] += float(look.get("up") if look.get("up") is not None else 0.45)
            n = math.sqrt(sum(x * x for x in d))
            if n > 0.05:
                v[3], v[4] = math.asin(max(-1.0, min(1.0, d[1] / n))), _near(math.atan2(-d[0], -d[2]), v[4])
        if size:                                           # a hand: slow and quick waves that never come round together
            t = k / 30.0 * quick * 2 * math.pi
            v[0] += size * 0.025 * (math.sin(0.61 * t) + 0.5 * math.sin(1.47 * t + 1.3))
            v[1] += size * 0.025 * (math.sin(0.53 * t + 2.1) + 0.5 * math.sin(1.71 * t))
            v[3] += size * 0.011 * (math.sin(0.83 * t + 0.7) + 0.6 * math.sin(2.03 * t + 4.0))
            v[4] += size * 0.011 * (math.sin(0.71 * t + 3.3) + 0.6 * math.sin(1.87 * t + 0.4))
            v[5] += size * 0.006 * math.sin(0.47 * t + 1.1)
        for i in range(7):
            a[b + i] = v[i]


def _glide(a, per, frames, o, cut, n):
    """Pictures round a cut made one move: out of where the shot before leads to, into where the next begins."""
    lo, hi = max(0, cut - n // 2), min(frames - 1, cut + n - n // 2)
    if cut <= lo or cut > hi:
        return
    before = [a[(cut - 1) * per + o + i] for i in range(7)]
    after = [a[cut * per + o + i] for i in range(7)]
    for i in range(3, 6):
        after[i] = _near(after[i], before[i])
    out = []
    for k in range(lo, hi + 1):
        p = [a[k * per + o + i] for i in range(7)] if k < cut else before
        q = [a[k * per + o + i] for i in range(7)] if k >= cut else after
        u = _smooth((k - lo) / float(hi - lo))
        out.append([x + ((_near(y, x) if 3 <= i < 6 else y) - x) * u for i, (x, y) in enumerate(zip(p, q))])
    for k, v in zip(range(lo, hi + 1), out):
        for i in range(7):
            a[k * per + o + i] = v[i]
