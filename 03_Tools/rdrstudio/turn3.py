"""A model's whole turn, in the numbers the Shape boxes show (2026-12-27, the user: "I can't rotate the train in all
directions"). Any turn is one lean and then one spin: R = Ry(rot) . Tilt(rx, rz), the tilt about the level axis
(rx, 0, rz) by its own length, all in degrees. With no tilt it is the turn about Y every edit had before."""
import math


def tilt(rx, rz):
    """3x3 (rows) of the lean: about the level axis (rx, 0, rz), as many degrees as it is long."""
    a = math.hypot(rx, rz)
    if a < 1e-12:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    x, z = rx / a, rz / a
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    k = 1.0 - c
    return ((c + x * x * k, -z * s, x * z * k), (z * s, c, -x * s), (x * z * k, x * s, c + z * z * k))


def spin(rad):
    c, s = math.cos(rad), math.sin(rad)
    return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))


def mul(p, q):
    return tuple(tuple(sum(p[i][k] * q[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def put(m, p):
    return tuple(m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] for i in range(3))


def turn(rot, rx=0.0, rz=0.0):
    return mul(spin(math.radians(rot)), tilt(rx, rz))


def parts(m):
    """(rot, rx, rz) in degrees of a turn's 3x3."""
    # its quaternion (the largest part first: exact near a half turn too)
    t = m[0][0] + m[1][1] + m[2][2]
    q = [1.0 + t, 1.0 + m[0][0] - m[1][1] - m[2][2], 1.0 - m[0][0] + m[1][1] - m[2][2], 1.0 - m[0][0] - m[1][1] + m[2][2]]
    i = q.index(max(q))
    r = 2.0 * math.sqrt(q[i])
    a, b, c = m[2][1] - m[1][2], m[0][2] - m[2][0], m[1][0] - m[0][1]
    d, e, f = m[0][1] + m[1][0], m[0][2] + m[2][0], m[1][2] + m[2][1]
    w, x, y, z = {0: (r * r / 4, a, b, c), 1: (a, r * r / 4, d, e), 2: (b, d, r * r / 4, f), 3: (c, e, f, r * r / 4)}[i]
    w, x, y, z = w / r, x / r, y / r, z / r
    n = math.hypot(y, w)
    cy, sy = (w / n, y / n) if n > 1e-9 else (1.0, 0.0)
    # the lean = the spin taken off again (it has no part about Y)
    lw, lx, lz = cy * w + sy * y, cy * x - sy * z, cy * z + sy * x
    if lw < 0:
        lw, lx, lz = -lw, -lx, -lz
    h = math.hypot(lx, lz)
    k = math.degrees(2.0 * math.atan2(h, lw)) / h if h > 1e-12 else 0.0
    rot = math.degrees(2.0 * math.atan2(sy, cy))
    return (rot + 180.0) % 360.0 - 180.0, lx * k, lz * k


def about(m, c):
    """fn(x, y, z): the turn m about the point c."""
    cx, cy, cz = c

    def fn(x, y, z):
        q = put(m, (x - cx, y - cy, z - cz))
        return (cx + q[0], cy + q[1], cz + q[2])
    return fn


def fit(a, b):
    """The turn (3x3) that takes the centred points a nearest to b (Horn's quaternion, by Jacobi)."""
    S = [[sum(p[i] * q[j] for p, q in zip(a, b)) for j in range(3)] for i in range(3)]
    N = [[S[0][0] + S[1][1] + S[2][2], S[1][2] - S[2][1], S[2][0] - S[0][2], S[0][1] - S[1][0]],
         [0, S[0][0] - S[1][1] - S[2][2], S[0][1] + S[1][0], S[2][0] + S[0][2]],
         [0, 0, -S[0][0] + S[1][1] - S[2][2], S[1][2] + S[2][1]],
         [0, 0, 0, -S[0][0] - S[1][1] + S[2][2]]]
    for i in range(4):
        for j in range(i):
            N[i][j] = N[j][i]
    V = [[float(i == j) for j in range(4)] for i in range(4)]
    for _ in range(60):
        big, p, q = max((abs(N[i][j]), i, j) for i in range(4) for j in range(i + 1, 4))
        if big <= 1e-15 * max(1e-300, max(abs(N[i][i]) for i in range(4))):
            break
        th = 0.5 * math.atan2(2 * N[p][q], N[q][q] - N[p][p])
        c, s = math.cos(th), math.sin(th)
        for M in (N,):
            for k in range(4):
                M[k][p], M[k][q] = c * M[k][p] - s * M[k][q], s * M[k][p] + c * M[k][q]
            for k in range(4):
                M[p][k], M[q][k] = c * M[p][k] - s * M[q][k], s * M[p][k] + c * M[q][k]
        for k in range(4):
            V[k][p], V[k][q] = c * V[k][p] - s * V[k][q], s * V[k][p] + c * V[k][q]
    i = max(range(4), key=lambda k: N[k][k])
    w, x, y, z = (V[k][i] for k in range(4))
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
            (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
            (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))
