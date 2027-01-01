"""The zombies' own clips (2026-12-21) on the game's human skeleton: zmb_swing_r / _l (0.5 s: the arm out and back, raked
across at chest height, the body twisting into it), zmb_swing_double (0.8 s: the right swing then the left, 2026-12-22),
zmb_walk (the game's walk, its steps kept, with the arms held out and the back hunched) and zmb_lunge (0.5 s: a running
zombie's two-arm slam on the run's legs, 2026-12-22). A zombie kind's .rep plays them (survival.py SWING_ZOMBIE, WALK_ZOMBIE).

Here is only what was made by hand: the spine, the head and the arms (keyed in research/zombie_swing/zanims2.py). The
steps, the standing legs and the open hands are the game's, read from the user's own disc when the clips are asked for."""
import base64
import struct
import zlib

CHANNELS = 162                  # 54 bones
HANDS = ("red_grb_for_wlk", (27, 28, 29, 30, 31, 33, 35, 36, 39, 40, 41, 44, 49, 50, 53, 57, 58, 59, 62, 66, 67, 68, 84, 85, 86, 87, 88, 89, 90, 92, 93, 96, 97, 98, 101, 105, 106, 107, 110, 114, 115, 116, 119, 123, 124, 125))
# clip: (the game's clip under it, only that one's first pose, keys, channels of ours, zlib: channel numbers, then each one's keys)
OWN = {
    "zmb_swing_r.anim": ("red_stn_idl_01", True, 16, 27, (
        "eNqlyv9T03UcwPG7BAZKCOQGjjRE0DxTkSRk7v16LzhNtJNhmIRAIBCIwOG5zYknIZBIFBzHF22mgBZfgsl13DzEvT4fA0QaXzwZizA6YTgimr"
        "IFHeXBrPYvfH54/PC8ezrxnF1Wrlrt7sEXeHnv2P3uewcORUqj0k/l5hfOPhtEQVgf8gu6UKbW4kD3beQzPbgtfxoLHByYSPUapmJPALOw7MfM"
        "aLyZpRNuTP28IyNULKFs2oxJYZVwfbEI8mKz4FKvFKLf3gUNd4i97+WVQWxUA3gGMJC52A/GTw1Q7PwEcHYEqpO6QDjWBt+rAlDH88XlaCGeKV"
        "yDMVVuaKlwt3dL10ZsN7yFr5UEY1CaCFNuEdQ9lWDNOYLNK0MwLS4QReUeKB/i43Z/IQqL16P+mR/6ykMxwfc4+ig/w0meCodGbmHKqZv4IPRz"
        "dAk4jrdfRGBPEsHawJ1YbTJq/bzKUXnGhM3mdczDdRGMT4eI+b9nHbdiY/3vYtNeHckedYOCK1th8Oh+6PhpC5SPTpEwcxpRqJ7j34Y5PPitBV"
        "2drehms+DZV632rl09h/mHzHghdQYPXjVhjGIKJzZOYvBXUzhX9Rsem5xFp94M6C1Ng8rgFMjpSYS00Hgoz0iw9wPNCbg4nQ253aehLEsBHwUp"
        "4cLMWVjrpYQ7l2WgM+ZA7IcuMCjYBjHjUrA2yGDvni/APfyivVUSPrxMbSfVV63iG+4ldy05E9rofZFIhke0Jc7XxOk/FpLMfzQkPFxLmg53kd"
        "aAPqLsHCQiU7+90707SBFVk4JH9cTRoiJLghrywZYKkp1c899XS+RME8mrHqZcvGIeAy46W86zXCS2xAEX48njlIvNL22cWEWPOQm7Z+DEr3OM"
        "k/4plt7Q3KeiXaPUFvwnvSlbIQnNc5AU77fRtcYZ2un6Djv0TQxNNrI0cbOHpDXkdcnznzdIslcQSvvq6ICez/zR+DXzpquUHZBcY+W0jc1pV7"
        "ONb1xmUyNy2aOBL2h+tID+8N0v4g1lemZAXcnE/TXPrOrLpFrxEdi00596anZQvSwe7r6/m60qlbMLGUp2Xi5lrdsXIMrrMX3CG6Y2lxGqqHhK"
        "pWSeaprmqA+viWbWFlNTUTxcP6yCyPvrqdYpi2bIjtAv3Y7RxVkV3XfOTP1LVZT/62kadOUk/aQ1iibkhlDd+U3UtvwQPlY0Q3ednuVCP2DgZO"
        "rABCcnPY2ctNU94uRf6mO5Lg==")),
    "zmb_swing_l.anim": ("red_stn_idl_01", True, 16, 27, (
        "eNqlx2tPk2cYAGCHoZwEyqEycCNaQGCwsCw2U+C5n65WWJgphyFWUBBRMDJclZPgVBAx2FrNhjJWgoKyKYFKNqaZ0Pt5y0A5KDpSmANhm5ASV1"
        "nXjkTiAmyRv/B+uD5cAidnF1c3T6GXaK3fm1GbP4xPUCQmJR88Ul5RZflrGEXXe3FZfhf9R2+hJakFd5k6ce3WKUymq9lsjx+DsEj2ICiSpeQE"
        "McGVABZ8TsiUvzgyTdBLzJbVglrbDAHjHeAdwkB15CHE6ftX7iGoh8BNFVBzPwnCQiXQEyAGvYcncPIgWFR8BCfTC+A7XQjWr4nAvN3voc85CW"
        "q+iEbx880rd/8sFB1CArG0yheL+z3w815XjOkUYKuDG+b0eeNSagBGX/TCvz95ash7WmuQXfA3qMXbuhrk6wwzf3rhI+0JlA/+gF/OWjDk9j+4"
        "4cYsausmcHujEZduNKG2swIvm6cNOseCWNlcHjFvGyJn44VwYPYNeP2XlVmG9mdt2Dr3NiP6eKY+tp/da65gvnf2sYkf32HHSs1YorNi6vwcZj"
        "yzYOWB52itMOPOqtmVp/lbcX2oDdc42zF4lR3LOBtWK2z4uM+Gh4V2/PgbGwruHwLlTAEMTaugvLcQ1GdKQNRYvHJPUz74H80FVd9ecFPuAXdr"
        "OuwqU8IG3wzY0ZUFtZL9kJ7mAouSB+TgYBW53GCPTVzX0X08bTjm9VPH/yU9DlvA/m0RqK5p4GrtVzBTfR16f60Do+wUKCeT4NNXt4m4tIMUs5"
        "vk9EgzKfteRy75Na48fLSTLCoYaQ8ZIFOaYZIpHiHzDaNE+OJnUmcaJDdTfiL25n5a/tYYDdRbqV7tKk0nW7i4nZs4yVEvqbxwtbQyUExPkRYa"
        "5W6kp7c6SE/W+0hrVD7SKNFFFj6mpUGKLthY5EVTkqqp83QjLWizcxFD89yT6Ev07tI16jtgZlYXfazxhT+cX+iG7fZbEK6ZgbCI3znNwLssIy"
        "GTm5/M5bL7u9kj23oae1gofWLxlEaihDY7+XGaUjOHNVZOdtXOuexbZcx+5WQcOu9o7PhNzy0oWzjzmT1wJUUHifcCqUFQQA8V7aBajwy6YNHR"
        "uONzNFijo6KpQvp+fT7NbU+mmeUf0KETG+ny0mPIKmmFyZxJykfof8u82KMneJEZx3gRd43zcudsPy9fx8QwPhSRcsrH3rbdwEdvk4njw/RwjJ"
        "eZhD94yfee5qWjaYSX/wGLF5fx")),
    "zmb_walk.anim": ("red_for_wlk", False, 49, 26, (
        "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")),
    "zmb_swing_double.anim": ("red_stn_idl_01", True, 25, 27, (
        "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")),
    "zmb_lunge.anim": ("red_for_run", False, 16, 25, (
        "eNql0v9T03UcwPGZbeiGcK2QKdAFCAuF2AEO5vZ+vz8qnorfADEcxtSzsuUPBRcgwoUkINJM6YhDGbi+AcVKmTi6be/X59NpDBNNY1xTQDHzDO"
        "34VrsFddB9/KU/4PPD48fnb09JwKLFUllwyNJQRWLa2o0Z23dkZr1VcOToscDsU3A27Eu4aDkN8xG10DCug5c903SfIxliqjsgwOiGiSAJW18i"
        "YhPFbhg/1wDqkFootVfCtk1VcOHxM/ibi5d1Rlsd5ZnMCpAuV4GzKg7GSn6jvMI/51zGcAZ92upH45/EY579vVfwEk8YrijJQjTXhGzWoqciZY"
        "Fo1dcLddvaTri6fPGUpzQcpjmHS2h6zfP0UtCgk5f/ItWJr4ejf/yjtHXoNq0va6Ef3C+mVwJtrptmotXcyKavYxnESTaD/7kPwX26FnIf7Qf9"
        "DRU8/i4U6prEYLg7TruUzainMVK33nyQ8izTXqq8Pke91SJQr+imvNLXrK6B7WsRq+pDWCPCvMruMfSstxcNTqxGBV49mn6ifSrWcl8XHdulbf"
        "+o3BUzpqC8Uzv309n2XVSbN+e6N3HJyfvjZqPOX78ATR2yYSFMA5SM9fxIjCMLGLFegd9JGkLlmQ5N3E925FtOyI6rLLuStrD35Ga2sK6ZPXrr"
        "LPvCSDPb+Ms0cdgpyXljL9YktmGRbwvZmxvFqrTroLmH0nCFleaHzqI3E1M410tq7t1GNbeoOpULaEvjarLTuLQf/sJvZ+nx5M/BbF65nF3WtZ"
        "PVPAnhwvpXclc2qDhpZzwnnYnhgicbYKh9MxTVpEOqcg8YUkvBB5WQ7FjCZXcGsQ+r8vG1A3lY/VCDj+l3Y9d8KzZuOI9HrR3425Ot2B3xO/bF"
        "zWLPZ/8LqpjCZUGhmG+HDwwTIZTzc4JMrbkjyDpuUJAox21BejMp+Sq/n2xKkDCaxTl4Y88Ecp75fk1xgR19fpeQsoMeIrrqJ4F9M2TXnhmy1f"
        "Y3mb3gJ72PfGRSQklM1BHwjHTDSIaBXWqSky/EkThhtAWt7+hFJ81uWrzKDL6Pm0BRdw66tSYofLUKamXHoU8rZnc/KASvVUq2RkeQLQv3EWvs"
        "MkYuTWD+PaNiit6PZ65NRjLO40nMivQUprMpmUkypTCGaDUzXLGasdyRMUxHABH6z2XLACvEQP+gIA8yRgU5JP9VkPOWW4L8B2J5dc4=")),
}

READ = None                     # a file of SWAT.DAT on the clean disc: studio.Studio sets it
_made = {}


def _make():
    import numpy as np
    from . import animbatch as AB
    got = {}

    def game(name):
        if name not in got:
            got[name] = AB.decode_clip(READ(name + ".anim"), name)
        return got[name]
    hands = list(HANDS[1])
    held = np.array(game(HANDS[0]).at_key(0), np.float32)[hands]
    for clip, (under, pose, keys, n, data) in OWN.items():
        a = game(under)
        v = np.array([a.at_key(0) if pose else a.at_phase(k / (keys - 1)) for k in range(keys)], np.float32)
        v[:, hands] = held
        raw = zlib.decompress(base64.b64decode(data))
        v[:, list(raw[:n])] = np.frombuffer(raw[n:], "<f4").reshape(n, keys).T
        _made[clip] = struct.pack("<4IB", 0, keys, CHANNELS, 0, 0) + v.astype("<f4").tobytes()


def clips():
    """{file name: bytes} -- with the clips the project's mod brought laid over these (zombieclips.py: zmb_run, zmb_dth_f,
    zmb_dth_b, the crawl ... besides other walks / swings / lunge)."""
    if not _made and READ is not None:
        _make()
    out = dict(_made)
    from . import zombieclips
    out.update(zombieclips.clips())
    return out
