"""BOZ Weapon Balancing (2026-12-28, the user: "I have this layout of weapons with their base values and their Pack a punched
versions for values. I'd like a button for BOZ Weapon Balancing that follows it's formula").

Every gun of a Zombies mode plays like one of Black Ops' (the Call of Duty Wiki's "Upgraded Weapons/Black Ops" page, read off the
user's recording of it): damage near and far, head / chest / limb, clip, ammo, pellets, plain and Pack-a-Punched. A mode has it as
sv["boz_guns"] = {"on": bool, "like": {weapon in lower case: gun id, "" none}}; the user's own numbers stay where they are and
count again with it off. Nothing here reaches the PS2 (the damage a bullet does is the Xbox game's code: "bozgun" lines)."""

INCH = 0.0254

# id: (name, upgraded name, (metres the damage falls from, to), plain, upgraded)
# plain / upgraded: damage, far damage, pellets, head x, chest x, limb x, rounds a minute, automatic, clip, ammo besides the clip
_R = lambda a, b: (round(a * INCH, 1), round(b * INCH, 1))
GUNS = {
    "m1911": ("M1911", "Mustang and Sally", _R(500, 1300), (20, 20, 1, 3.5, 1.25, 0.85, 625, 0, 8, 80), (1000, 1000, 1, 1, 1, 1, 300, 0, 6, 50)),
    "cz75": ("CZ75", "Calamity", _R(700, 1800), (150, 100, 1, 3.5, 1, 1, 625, 0, 15, 135), (300, 200, 1, 3.5, 1, 1, 535, 1, 20, 240)),
    "cz75dw": ("CZ75 Dual Wield", "Calamity and Jane", _R(700, 1800), (150, 100, 1, 3.5, 1, 1, 625, 0, 12, 228), (300, 200, 1, 3.5, 1, 1, 535, 1, 20, 320)),
    "python": ("Python", "Cobra", _R(384, 1200), (1000, 300, 1, 1.5, 1.5, 1, 625, 0, 6, 84), (1000, 600, 1, 3, 1.5, 1.25, 625, 0, 12, 96)),
    "aug": ("AUG", "AUG-50M3", _R(1600, 3000), (140, 90, 1, 4, 1, 1, 937, 1, 30, 270), (200, 140, 1, 5, 1, 1, 937, 1, 30, 390)),
    "commando": ("Commando", "Predator", _R(1600, 3000), (150, 100, 1, 4, 1, 1, 750, 1, 30, 270), (210, 150, 1, 5, 1, 1, 750, 1, 40, 360)),
    "famas": ("Famas", "G16-GL35", _R(1600, 3000), (100, 70, 1, 4, 1, 1, 937, 1, 30, 150), (150, 100, 1, 5, 1, 1, 937, 1, 45, 225)),
    "fnfal": ("FN FAL", "EPC WN", _R(1600, 3000), (160, 130, 1, 4, 1, 1, 625, 0, 20, 180), (240, 180, 1, 5, 1, 1, 368, 1, 30, 360)),
    "g11": ("G11", "G115 Generator", _R(1600, 3000), (100, 70, 1, 4, 1, 1, 523, 0, 48, 144), (150, 100, 1, 5, 1, 1, 1250, 1, 48, 288)),
    "galil": ("Galil", "Lamentation", _R(1600, 3000), (150, 100, 1, 4, 1, 1, 750, 1, 35, 315), (220, 150, 1, 5, 1, 1, 750, 1, 35, 490)),
    "m14": ("M14", "Mnesia", _R(1400, 2500), (105, 80, 1, 3, 1.25, 1, 625, 0, 8, 96), (200, 150, 1, 6, 2, 1, 625, 0, 16, 192)),
    "m16": ("M16", "Skullcrusher", _R(1600, 3000), (100, 70, 1, 4, 1, 1, 459, 0, 30, 120), (150, 100, 1, 5, 1, 1, 937, 1, 30, 270)),
    "g43": ("Gewehr 43", "G115 Compressor", _R(1400, 2500), (90, 50, 1, 2.7, 1.25, 1, 480, 0, 10, 120), (200, 150, 1, 6, 2, 1, 480, 0, 12, 170)),
    "m1carbine": ("M1 Carbine", "Widdershins RC-1", _R(1400, 2500), (120, 80, 1, 2.7, 2, 1, 444, 0, 15, 120), (200, 150, 1, 6, 2, 1, 600, 1, 15, 150)),
    "stg44": ("STG-44", "Spatz-447 +", _R(1600, 3000), (100, 70, 1, 4, 1, 1, 588, 1, 30, 180), (150, 100, 1, 5, 1, 1, 750, 1, 60, 300)),
    "ak74u": ("AK-74u", "AK-74fu2", _R(800, 1800), (120, 80, 1, 4, 1, 1, 750, 1, 20, 160), (190, 140, 1, 5, 1, 1, 750, 1, 40, 280)),
    "mp5k": ("MP5K", "MP115 Kollider", _R(800, 1800), (100, 50, 1, 4, 1, 1, 750, 1, 30, 120), (140, 80, 1, 5, 1, 1, 750, 1, 40, 200)),
    "mp40": ("MP40", "The Afterburner", _R(800, 1800), (100, 60, 1, 4, 1, 1, 535, 1, 32, 192), (200, 120, 1, 5, 1, 1, 600, 1, 64, 192)),
    "mpl": ("MPL", "MPL-LF", _R(800, 1800), (100, 60, 1, 4, 1, 1, 937, 1, 24, 120), (140, 90, 1, 5, 1, 1, 937, 1, 40, 200)),
    "pm63": ("PM63", "Tokyo and Rose", _R(800, 1800), (100, 60, 1, 4, 1, 1, 937, 1, 20, 100), (140, 90, 1, 5, 1, 1, 937, 1, 25, 225)),
    "spectre": ("Spectre", "Phantom", _R(800, 1800), (90, 50, 1, 4, 1, 1, 937, 1, 30, 120), (130, 80, 1, 5, 1, 1, 937, 1, 45, 225)),
    "thompson": ("Thompson", "Gibs-O-Matic", _R(800, 1800), (120, 80, 1, 4, 1, 1, 750, 1, 20, 200), (200, 120, 1, 5, 1, 1, 923, 1, 40, 250)),
    "type100": ("Type 100", "1001 Samurais", _R(800, 1800), (100, 60, 1, 4, 1, 1, 750, 1, 30, 160), (200, 120, 1, 5.5, 1, 1, 923, 1, 60, 220)),
    "hk21": ("HK21", "H115 Oscillator", _R(1024, 2400), (150, 110, 1, 3, 1, 1, 535, 1, 125, 500), (210, 150, 1, 3, 1, 1, 535, 1, 150, 750)),
    "rpk": ("RPK", "R115 Resonator", _R(1024, 2400), (130, 90, 1, 3, 1, 1, 750, 1, 100, 400), (180, 130, 1, 3, 1, 1, 750, 1, 125, 500)),
    "fg42": ("FG42", "420 Impeller", _R(1024, 2400), (100, 85, 1, 2.7, 2, 1, 937, 1, 32, 192), (110, 100, 1, 3, 2, 1, 1000, 1, 64, 400)),
    "dragunov": ("Dragunov", "D115 Disassembler", _R(4000, 5000), (300, 300, 1, 10, 1.5, 1, 234, 0, 10, 40), (1000, 1000, 1, 10, 3, 1, 234, 0, 10, 80)),
    "l96a1": ("L96A1", "L115 Isolator", _R(4000, 5000), (500, 500, 1, 10, 1.5, 1, 50, 0, 5, 45), (1000, 1000, 1, 10, 3, 1, 50, 0, 8, 72)),
    "kar98k": ("Kar98k", "Armageddon", _R(4000, 5000), (100, 100, 1, 3.5, 1.7, 1, 48, 0, 5, 50), (200, 200, 1, 10, 6, 1, 48, 0, 8, 60)),
    "hs10": ("HS-10", "Typhoid and Mary", _R(256, 800), (160, 15, 8, 1, 1, 1, 340, 0, 6, 36), (300, 30, 8, 1, 1, 1, 340, 0, 8, 80)),
    "olympia": ("Olympia", "Hades", _R(300, 900), (80, 15, 8, 1, 1, 1, 212, 0, 2, 38), (200, 25, 12, 1, 1, 1, 212, 0, 2, 60)),
    "spas12": ("SPAS-12", "SPAZ-24", _R(256, 800), (160, 15, 8, 1, 1, 1, 312, 0, 8, 32), (300, 30, 8, 1, 1, 1, 312, 1, 24, 72)),
    "stakeout": ("Stakeout", "Raid", _R(256, 800), (160, 15, 8, 1, 1, 1, 63, 0, 6, 54), (300, 30, 8, 1, 1, 1, 71, 0, 10, 60)),
    "doublebarrel": ("Double-Barreled Shotgun", "24 Bore Long Range", _R(300, 900), (200, 15, 8, 1, 1, 1, 212, 0, 2, 60), (400, 30, 8, 1, 1, 1, 212, 0, 2, 60)),
    "trenchgun": ("M1897 Trench Gun", "Gut Shot", _R(256, 800), (160, 15, 8, 1, 1, 1, 55, 0, 6, 60), (300, 30, 8, 1, 1, 1, 55, 0, 10, 60)),
    "crossbow": ("Crossbow", "Awful Lawton", _R(4000, 5000), (750, 750, 1, 1, 1, 1, 0, 0, 1, 12), (2500, 2500, 1, 1, 1, 1, 0, 0, 1, 12)),
    "raygun": ("Ray Gun", "Porter's X2 Ray Gun", _R(4000, 5000), (1000, 1000, 1, 4, 1, 0.7, 181, 1, 20, 160), (1000, 1000, 1, 5, 1, 0.7, 181, 1, 40, 200)),
}

# which one each of this game's guns plays like, until the user picks another
LIKE = {
    "old_pistol": "m1911", "black_pistol": "m1911", "showstopper": "cz75", "six_shooter": "cz75", "pacificador": "cz75",
    "revolver": "python", "inquisitor": "python", "scorpion": "python", "widowmaker": "cz75",
    "twin_revolvers": "cz75dw", "showstoppers": "cz75dw",
    "repeater_rifle": "m16", "halcon_rifle": "galil", "carlos_rifle": "m14", "owl_rifle": "m14", "high_calibre": "fnfal",
    "oppressor": "commando", "bayonet_rifle": "kar98k", "faith": "l96a1", "dios_martillo": "dragunov", "rifle_testudine": "dragunov",
    "breech_loader": "olympia", "sawn_off": "olympia", "twelve_guage": "doublebarrel", "the_lion": "stakeout", "escopeta": "hs10",
    "zwei_fasser": "spas12", "sacred_bow": "crossbow", "lightning": "raygun",
}
CLIP_MAX = 60         # the ammo display's (survival.PAP_CLIP_MAX)
KEYS = ("dmg", "far", "pellets", "head", "body", "limb", "rpm", "auto", "clip", "ammo")


def on(sv):
    b = sv.get("boz_guns")
    return bool(isinstance(b, dict) and b.get("on") and sv.get("zombies"))


def like(sv, weapon):
    """The gun id a weapon plays like (its _u / _Z copies: as it), None for none or with the balancing off."""
    if not on(sv):
        return None
    n = str(weapon or "").lower()
    n = n[:-2] if n.endswith(("_u", "_z")) else n
    own = sv["boz_guns"].get("like")
    g = own[n] if isinstance(own, dict) and n in own else LIKE.get(n)
    return g if g in GUNS and n in LIKE else None


def values(sv, weapon, up=False):
    """{dmg, far, pellets, head, body, limb, rpm, auto, clip, ammo, near_m, far_m} for a weapon, or None."""
    g = like(sv, weapon)
    if not g:
        return None
    row = GUNS[g]
    v = dict(zip(KEYS, row[4 if up else 3]))
    v["near_m"], v["far_m"] = row[2]
    v["clip"] = min(CLIP_MAX, v["clip"])
    return v


def share(sv):
    """The zombies' health here is this much of Black Ops' (bo_pct): a bullet's damage is too, so a zombie takes as many."""
    try:
        return max(5.0, min(500.0, float(sv.get("bo_pct", 50) or 50))) / 100.0
    except (TypeError, ValueError):
        return 0.5


PISTOLS = ("old_pistol", "black_pistol", "showstopper", "six_shooter", "pacificador", "revolver", "inquisitor", "scorpion",
           "widowmaker", "twin_revolvers", "showstoppers")     # (their CyclicRate is 2 shots a second, a long gun's 1)


def rate(weapon, rpm):
    """The "Fire rate x" that gives a weapon `rpm` rounds a minute (Pack-a-Punch's own bounds: 1 to 10)."""
    return round(max(1.0, min(10.0, rpm / 60.0 / (2.0 if str(weapon).lower() in PISTOLS else 1.0))), 2)


def stats(sv, names):
    """{weapon: {swat.guns field: value}} the plain guns' clip, ammo and pellets."""
    out = {}
    for n in names:
        v = values(sv, n)
        if v:
            out[n] = {"FullLoad": v["clip"], "StartTotalCartridges": v["clip"] + v["ammo"], "BulletsPerShot": v["pellets"]}
    return out


def line(sv, weapon, index, up, own_damage):
    """The game's "bozgun" line of one weapon, None for none. own_damage: its swat.guns Damage (a head hit is 100 times it)."""
    v = values(sv, weapon, up)
    if not v:
        return None
    s = share(sv)
    most = own_damage * 102.0 if own_damage and v["pellets"] == 1 else 0.0
    return "bozgun %d %.2f %.2f %.1f %.1f %.2f %.2f %.2f %.1f" % (index, v["dmg"] * s, v["far"] * s, v["near_m"], v["far_m"],
                                                                v["head"], v["body"], v["limb"], most)


def catalogue():
    return dict(guns=[[k, r[0], r[1], dict(zip(KEYS, r[3])), dict(zip(KEYS, r[4]))] for k, r in GUNS.items()], like=LIKE)
