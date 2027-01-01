# Changelog

## 2.6.2 -- 2027-01-01

Setup with only the PS2 version or only the Xbox version of the game.

- **Setup: skip the game you don't have.** The PS2 game and the Xbox game each have a step of their own with a Skip button, so
  only one of the two is needed. With only the Xbox version, the Studio reads that game's files once (about 2 minutes, 1.1 GB) and
  everything works from those: levels, models, textures, sounds, text, new levels and characters, game modes, Build and Play.
  What is about the PS2 disc is put away. The other game can be added later under **Settings**: your mod stays as it is.
- A mod exported with only the Xbox version set up can be imported where the PS2 version is set up too, and the other way round.
  One exception: a level of the game itself whose models, textures or collision were changed stays with the setup it was made in.
  The import names it and keeps its files in the Workbench. Levels of your own go over whole.
- A new level nobody has edited yet goes into the Xbox game too. Build left it out without saying so.
- Fixed: **Reset to stock (Xbox)** with "save my mod first" stopped half way: the game files were put back, the mod stayed.
- **More of a level's textures can be replaced**: the ones stored in tiled order too (they said "not replaceable yet").

## 2.6.1 -- 2027-01-01

One mod file that can bring RDR Online with it, a switch that hides the Zombies options, and fixes.

- **Online** (new tab): tick **Add Online to build** and the `.rdrmod` you export carries RDR Online and your map packs with it. Whoever
  imports it gets the mod in their game and RDR Online in a folder of its own beside it, set up with their own game files. Each Build
  (Xbox) keeps the packs up to date. Game files, online name, password, addresses and server list are never in the file.
- **Settings > Hide Zombies options**: one tick takes every Zombies part out of the pages (the 3D editor's Zombies tab and pieces, the
  Zombies modes, stun, dismemberment). Nothing is deleted: untick it and all of it is back.
- **3D editor: models no object uses can be deleted.** A skybox could stay behind in the level after its object was gone: drawn in the
  editor, never in the game, and Delete did nothing on it. Select it and press Delete, or use the Delete button in the Inspector.
- **Zombies climb over fences** at vaults, with an animation where your mod has one.
- **Music > Game over (escaped)**: its own track for the game over screen when the players paid for the buyable ending and got away,
  for every map or for one map (Xbox). Empty: the Game over track, as before.
- Sound banks that had sounds added can be read and changed again.

## 2.6.0 -- 2026-12-31

Zombies and Survival modes for Showdown, a Game Modes workspace, abilities and weapons of your own, movies and sounds from
any file, mods that install from one file, and a version for Linux.

### Sharing mods
- **Import mod** (top bar) takes every kind of mod file now: a whole Mod (`.rdrmod`), a mod pack (`.zip`) or a saved version
  (`.rdrmod.json`). A `.rdrmod` did not show in its file window before, and could only go in from the Data Editor.
- Importing a whole Mod keeps your current files first (as a Saved Mod), shows the mod's levels and game modes at once, and
  builds it into the game picked at the top. Before, nothing showed until a Build and a restart.
- Fixed: after Reset to stock and an import, Save could write over the Saved Mod that held your files from before the reset.

### Linux (new)
- An AppImage: one file, nothing to install. The whole Studio, with its 3D editor, imports, Saved Mods and both builds
  (PS2 disc and Xbox).
- File names are found whatever their capitals, as on Windows, so mods made on Windows work as they are.
- Finds PCSX2 (AppImage, package or Flathub) and Blender. Deleted files go to the desktop's bin. Settings > Check for
  updates puts the new AppImage in this one's place.
- The Xbox recomp (RDR.exe) is a Windows program: Play starts it through Wine when that is installed; or add it to Steam
  with Proton. This has not been tried in the game yet.

### Zombies (2026-12-27)
- Fixed (Xbox): a map with files of its own lost its weapon name table in the build, so an upgraded gun showed as
  "Old_Pistol_Z". A typed Pack-a-Punch name now shows on the HUD, at the wall, in the mystery box and at the machine;
  with none typed, the gun's own name in + marks.
- The upgraded guns' rows follow the last weapon in the item list: a story save's weapons keep their places. (Its
  other items still move while the upgraded guns are in the list.)
- Xbox: a bought door swings open and debris floats up and shrinks away, in 0.3 s (seven steps). The PS2 keeps its two.
- New: Shield (Xbox) -- on / off, its health, a build table and three parts placed in the 3D editor.
- Downed: "Bullets while down" (32), and a slower crawl (15).
- A custom map without AI rooms gets them, with the view file the AI finds its way by; its paths are made again when
  they are not on its ground (the sky dome counted as ground).
- Doors share their textures, and a build with many doors is several times quicker.
- A map's burning places ("fires" in zombie_maps.json) go into the mode's rules.
- Fixed (PS2): a file the mod has and the working disc has not left every game mode out of the build.

### Saved Mods
- Save / Load Mod also carry the lists kept beside the mods folder: the Xbox's own versions of files, perk icons and
  machines, weapon extras, modes, zombie maps. A save made before this leaves the project's own lists alone.

### Mod files and RDR Online
- Export Mod / Import Mod (.rdrmod) now carry the mod's settings too: Showdown's modes, zombie maps, perk machines and
  icons, sound banks, weapon extras, the Xbox's own versions of files, and every file's date.
- RDR Online: a content pack whose pack.ini says studio=<mode name> is made again by each Xbox build into that game.
- An RDR.exe with online play is never replaced by the Studio's own.
- Fixed: a mod of the four player Coliseum was written twice on the Xbox, and the first half was lost.

### Abilities (new workspace, between Logic and Weapons & Creatures)
- New abilities of your own: on top of the game's move picked, what it does each time it is used -- start a timed
  upgrade (Ignite, Explode, Poison, Knockdown, Ghost, Invulnerable, Speed Up ...), give health back, run faster for a
  while, pay money (Survival). Xbox.
- Lock Blast's most marks now works: both places the game adds a mark follow it, and Lock Blast fires them all when
  that many are placed (it had waited for more and fired one a shot). 12 is the game's own limit (12 slots).

- **Abilities: the special moves.** Each of the game's abilities (Lock Blast, Super Tackle, Eight Knives, Fire Barrier, Cannon, Ghost ...): what it does, which characters have it (as their special or melee special), and its numbers -- every character keeps its own in its .swt (the tackle's speed and time, the knives' speed and damage, the barrier's radius and how long it burns ...), so the table has a row per character; change a box and it is written into the mod (Ctrl+Z undoes it). **Give** an ability to any character, as its special or its melee special.
- **Timed upgrades** (Pistol Ignite, Burning Rage, Ghost ...): how long each level lasts, how many shots, the HUD's glow colour.
- **How the abilities work** (the game's own rules, every character -- data.plyr): Dead Eye (how long, how slow, time between marks, seconds a meter tank holds), locks (how long a lock lasts, re-lock delay, follow-up target delays), the Ricochet and Crazy Shoot stick combos, Sweep Target, how long timed upgrades last. Each ability's page shows its rules above the characters' numbers. Every edit goes into every copy of the file (the level's copy is the one the game reads -- the first Abilities tab wrote only SWAT.DAT's).
- **Your own abilities:** + New ability -- a name of yours, one of the game's abilities to work as, your own numbers (an empty box keeps the character's), the characters that get it. "Save and give" writes the move and the numbers into each.

### Showdown Characters
- Change to another character: two plain choices -- "Its look" (model, face, skeleton, skins, hit areas: the character
  keeps how it plays in Showdown) or "Its look and its settings"; the files one by one under Advanced.
- Change to another character: a character with no Showdown files of its own (a story character such as Daren) gives
  only its look -- the Showdown character keeps its own .cr, tuning, pictures, moves, arsenal and animation map.
- Fixed (Xbox): a Showdown match with a character that has no second look and no mugshot (Daren as player 2) crashed
  as the level started.
- The Xbox build no longer warns about real-time cutscene streams (rt_*.stm) it had nothing to put back for.
- Fixed: changing a character into another and then editing its stats or special made a second, old copy of its
  settings that won over the new character's (a crash in Showdown). The edit now goes into the new character's copy,
  and a change sets older copies aside.

- **Change to another character** (the Showdown editor, a character picked): it becomes a copy of any other humanoid character -- its model, face, skeleton, skins and the files you tick (the Showdown pictures too, or untick to keep its photos); its place, lineup and name on the select screen stay. **Put back its own** takes the change out again. Into the mods folder; Build puts it in the game.

### Weapons (Weapons & Creatures > Weapons: "Studio extras", 2026-12-23)
- **Fire rate ×** per weapon: how fast the firing animation plays while anyone holds it, every mode, both consoles.
- **Dismemberment** (on by default): its shots can take limbs off in Zombies / Survival modes; a leg shot off makes
  a crawler. **Pierce shot**: its shots go on through to the horde enemies behind the one hit.
- Kept in the project's weapon_extras.json, saved as they are changed.

### Zombies / Survival (2026-12-22/23)
- Windows: a barricade ticked "window" gets a sill under its boards, and its zombies climb through it once the boards
  are down, walking or running. The crawling, climbing-in and rising animations are not part of the Studio: a Mod
  (`.rdrmod`) can bring them. Without them zombies come in on the game's own moves and there are no crawlers.
- Each zombie kind has a "Crawler" and a "Dismember" box: untick them for a kind that should never crawl (a big
  character the crawl clips don't fit) or never lose a limb.
- Crawlers no longer lie next to the player without attacking (they turn by crawling, then swing).
- Weapons tab and Pack-a-Punch: Arm %, Leg % and Head % (each limb's own dismember chance).
- Fixed: zombies came in on the room's floor instead of at their windows' spawns (Xbox; the plain call-in went out
  after a window's command too). The windows' keeper can't be hurt any more (dead, doors and boards stopped working).
- Crawlers: every slot of a crawler's animations is a crawl one (it stood up after each attack); a running kind's
  crawling copy crawls fast.
- Special rounds have their own "At once"; kinds only special rounds call don't count toward the regular total.
- Weapons tab and Pack-a-Punch: a Dismember chance % per weapon (empty: the mode's).
- Cleared debris shrinks to nothing as it goes.
- Pack-a-Punch: two Dead Eyes -- "Dead Eye button" (the move the special button does with the weapon in hand) and
  "Dead Eye always on" (a timed upgrade kept on, no meter): explosive rounds with Lock Blast. Older "Permanent
  deadeye" settings become the always-on one. Dismemberment and Pierce shot can come with the upgrade.
- Crawlers: each zombie kind gets a crawling copy of itself (same look, health and voice, half its speed), called in
  where that kind loses a leg (leg shots, at the mode's dismemberment chance) or lives through an explosion.
- Zombies take explosions standing (no more flying through the air).
- A dismembered zombie no longer comes back missing its limbs (Xbox).
- A zombie's second hit plays the punch sound.
- Lock Blast with a clip bigger than 12 fires at 12 marks (it waited for marks it had no room for and never fired).
- Perk machines: a placeholder prop to pick for every perk (barrel, crates, hay bales, pillars, tables ...); an
  uploaded model still goes in its place.
- PS2: a map a Survival-based mode plays gets its textures made smaller when its level is over 4.5 MB -- Zombie
  Test's 5.9 MB level ran the PS2 out of memory while loading (the endless loading screen); at half size it loads.
- 3D editor: a moving part's riding collision is drawn on the part and can't be moved away from it alone (moved by
  itself, the platform had no collision); the build puts back any that was moved off.
- Fire rate fixed: the next shot waits for the character's fire animation, which Double Tap's rate and a
  Pack-a-Punched weapon's rate now speed up (they changed the gun's numbers before, which a pistol ignores). Xbox and
  PS2.
- The ammo display with a big clip: the rounds stack in rows of 12 instead of running across the screen (Xbox and PS2);
  a Pack-a-Punched clip can hold up to 60.
- PS2: Deadshot's Dead Eye refill and top-up, Pack-a-Punch upgrades the weapon in hand, Permanent deadeye, your own
  abilities' effects, Lock Blast's most marks, and a zombie's swing that meets another zombie hits the player instead.
- Crawlers: an enemy AI "Zombie, crawls"; a zombie a player's explosive
  leaves alive becomes a crawler in its place with the health it had left (option, on by default). Xbox.
- Dismemberment: an arm shot can take the forearm (a chance you set), a headshot kill takes the head, an explosion's
  kill takes a limb, a crawler has no shins. Xbox.
- Each enemy kind's Animations: its walk, run, stand, swings, kick and deaths -- any of the game's animations, the
  zombie clips, or your own.
- Voice lines for six more moments: walking around, running at you, close to a player, attacking, at a window, on
  fire (the zombie voice fills them).
- BO Zombie Health has a strength (% of the real formula, 50 by default); Deadshot has two settings (refill a minute,
  tanks a kill); Pack-a-Punch "Permanent deadeye": a timed-upgrade special always on while the weapon is in hand, no
  Dead Eye used, the character's own special kept (Xbox).
- Perks (Juggernog's health) are taken back on Restart Level.
- 3D editor: perk machines, windows, doors, wall buys and the box can be clicked, dragged with the handle and deleted;
  a machine's baked model moves with it until the next Build.
- The Xbox game keeps the last run's log (logs/rdr_previous.log).

- **Pack-a-Punch upgrades the weapon equipped** (Xbox), holstered or not -- the slot the game's own HUD reads (holder +0x4C, else +0x48; a slot is the weapon's place in the list). It used to go by the last weapon fired. The PS2 still goes by the last fired.

- **Deadshot**, a new perk machine (Xbox): Dead Eye comes back slowly (a tank in 50 s) and each kill adds a quarter tank, both times its Settings strength; badge DS. The Dead Eye meter found: the player's record +0x4CC (value in tanks, most = the .swt's MaxNotoriety, 3). Seen in game: 1.00 -> 1.20 -> 1.40 -> 1.60 tanks, 10 s apart. The PS2 sells it and shows it, its refill not yet (the PS2's meter not found).
- **Lock Blast: most marks** (Abilities > How the abilities work / Lock Blast; Xbox): the game lets you mark as many targets as the rounds in your gun(s) -- set a number to allow more, up to 12 (its lock slots hold 12). Not yet tried in a match.
- **PHD Flopper**, a new perk machine: no harm from fire, explosions or your own weapons (purple PHD badge). Both consoles (the PS2 shows its first 6 machines).
- **Kill pay for explosive and fire kills** (with No combo multiplier): a dynamite kill and a Molotov / Snake Oil kill each pay their own amount.
- **Special rounds:** only the ticked enemy types come, at one of the first rounds you list (picked at random each match, e.g. 5, 6 or 7), then every N rounds; how many come (0: as many as that round would have). The round banner says "Special Round".
- **Weapon settings** for each mode: every weapon's damage, least damage, clip, ammo, shots a second, bullets a shot, range, spread, accuracy and blast radius on the mode's maps (changed ones in yellow; Pack-a-Punch multiplies the edited values).
- **Zombified looks:** the build makes a rotted copy of each zombie character's own texture (grey-green skin, faded grimy clothes, blood) as a fifth look, <model>05; a Zombies mode's zombies wear it unless their looks are set (Heads and looks > Zombified). Seen on the Xbox.
- **Bigger hordes on the Xbox:** up to 90 enemies at once (100 AI slots in a Survival match; it was 32). Tested: 48 at 59 fps; at 99 the game stopped -- its physics holds 100 moving bodies ("Too many primitive sets 100") -- so a horde never goes past 90 up at once (the rest wait). The animation frame buffers are 12 times the game's (it ran out at 200 slots). Killing ~90 in the very same frame still upsets the sound system (a test key does that; 48 at once is fine).
- **BO Zombie Health** (a tick box by the health growth): Black Ops' formula, 150 at round 1, +100 a round to round 9, then x1.1 a round (round 10: 1,045). Every enemy of the mode gets it.
- **Special Round banner text** of your own ("Round 2 - Hulk Night"), or empty for just "Round N".
- **More zombified looks:** four styles from each character's own texture -- rotting, pale, bloody, charred -- worn at random (looks 4-7, <model>05..08).
- **Show in 3D Editor** for each perk machine and the mystery box: the map opens in the 3D editor looking at it; the editor's Zombies panel lists the machines (Go / Move / Auto) and "Perk machine spot" moves one where you click.
- **Fixed: a perk machine with no spot on the map could not be bought** (PHD Flopper on Zombie Test): it now stands beside the other machines (or where you place it).
- **Fixed: Weapons tab edits did nothing on a map of your own** (the Old Pistol's damage and clip on Zombie Test): the Weapons tab writes every copy on the disc and your map is not on it; each build now gives the mode's maps the main weapon list as it is, then the mode's own settings and Pack-a-Punch.
- **Cornered against a wall, zombies no longer push you through it:** a zombie standing its ground used to move the player out of its body (through walls when cornered); now only the player's own step into a zombie is undone, and zombies come no nearer than arm's length -- a crowd walls you in (they still reach you, 2.6 m).

- **Fixed (Xbox recomp): changes not showing when the game is kept as an .iso in assets.** The recomp mounted the .iso and read every game file from it, so the archives a Build writes into assets were never read ("0 archive(s) rebuilt ... 62 unchanged": they were there already). A loose file in assets now wins over the image's own copy (runtime kernel/files.cpp). The Xbox build says so when assets holds only an .iso. (A user report, 2026-12-22; the .iso case itself not run here: no Xbox .iso of the game on this PC.)

### Showdown (new workspace, next to Level and Animations)

- **Gamemodes.** Every mode of Showdown's Game Modes list in one place: the game's three (Bounty Hunter, Sundown, High Noon), the new **Survival**, and modes of your own (Add a mode: a name and the rules of one of the four). The built-in modes' option rows (Bounty Limit, Fight Time, Number of Wins, Duel Rules) and Power ups can be changed. Save and apply writes the options screen and every file a mode needs; Build puts them in the game.
- **Survival: a horde mode for Showdown (Xbox and PS2).** Rounds of enemies that come in one after another from spawn points round the map; a break between rounds where a shopkeeper comes and the game's own store opens. Play it alone (picking one character switches to Survival) or with others, everyone on one side -- there the **team colour picks the character's look** (the colours are its own and alternate outfits; the game itself goes by the player's number). On screen: the round and "Enemies remaining", or the time to the next round. Kills pay every player (the $ on screen, which the store spends); money is kept through a death. A **Keep Inventory** row in Showdown Options (Survival only): a player who dies gets his weapons and cartridges back when he respawns. Restart Level starts again at round 1 with no money.
  - **Health, Speed and Hit for each kind of enemy** (empty: the character's own): how much it takes, how fast it walks and runs, what its punch does. The Studio gives such a kind a character type of its own that borrows the model, so nothing else in the game changes. The horde does not hurt its own.
  - **Zombie Horde, ready made** (Add a mode > Zombie Horde): slow zombies in numbers, runners, a few hulks. Two zombie AIs, walking (arms out) and running: straight at the nearest player wherever he is, fighting with bare hands. Any character can be one. Zombies and the shopkeeper come in on the map's main floor, never on a roof or a rock.
  - **Weapons are what they say.** An enemy's weapon is looked up in its character's own list now: "repeater" had been a shotgun, "shotgun" twin revolvers and "dynamite" Molotovs (modes saved with "repeater" keep the shotgun they had). New: twin pistols, rifle, bow, Molotov.
  - **Enemies:** the kinds of enemy (character, AI, weapon, fire rate, accuracy, reward, how many at once), and their **voice lines** -- search the game's lines by their words, play them, pick lines for when it comes in, is hit, dies (a random one each time). Any of the game's lines plays for any enemy on any map: Save and apply adds the lines picked to each map's own list of streams (no sound memory), and takes them out again.
  - **Voice lines from a character's sound bank** too: pick any character's bank in the voice lines window and its sounds are listed by what they are (battle cry, small / big hurt, dying, laugh ...), each take with its own ▶. A kind of enemy with lines of a bank gets that bank as its sound set, so they play (one bank a kind; on the PS2 the horde shares that one bank).
  - **New sound banks:** "New bank (a copy)…" makes a bank of your own from any character's, under a number of its own, on both consoles: after a Build change its sounds in Media > Audio, and the character it came from keeps its own.
  - **The store opens with X (Xbox) / Square (PS2)** beside the shopkeeper, with a prompt; walking up no longer opens it. **The shopkeeper can't be hurt** (killing him and walking up opened the store and left the screen black).
  - **Lives** (Rules: 0 = no limit, 1 = one life): the round panel counts them; a player out of lives stays down (no respawn prompt). **Health comes back** after a set time unhurt, at a set rate (0: off).
  - **Game over screen** when every player is out of lives: on the Xbox the picture fades, GAME OVER and the rounds survived come up over a slow turn round the map (a new angle every 5 s, dissolves between), then each player's kills, headshots, money earned and rounds, the HUD hidden; on the PS2 the same: the same turn round the map in the same shots (cuts between them, no fade), the HUD hidden. Then back to the main menu, as the pause menu's Quit. Its **music** is picked from the game's streams (Find… / Use), with its length. Fixed: the music never played (Xbox: streamed music needs the game's play-on-a-character call; PS2: a map only the mod has, in the mode, made the build drop every mode's music) -- seen starting on both in the test rigs.
  - **Perk machines:** Double Tap (double damage), Juggernog (double health), Quick Revive (health back twice as fast, after half the wait), Stamina Up (runs 1.5 times as fast). A spot on each map (yours, or one of the main floor's spawn points picked for you) where X / Square buys it with the kills' money; lost with a life. **A machine stands at each spot** on both consoles, with collision (placeholder props for now: a barrel, two crates, a weapon barrel; your own models later). Stamina Up works on the PS2 too (Red 4.75 -> 7.125, back to 4.75 when the life is lost).
  - **Round indicator, as Black Ops zombies has it:** "Round N" big and white as a round starts, then the round as tally marks (past 5 its number) at the bottom right above the money, with the enemies left and the lives above them. The PS2's Survival text has the Xbox's colours and sizes now.
  - **Enemies hunt the player** from the moment they come in, and whenever their own AI loses him (the boss stood still). **No infighting:** the horde no longer shoots at its own or at the shopkeeper -- the game's table of who is whose enemy counted the horde as its own enemy; in Survival it is one side now, on both consoles (the horde had been firing at each other, the hits only blocked). The players are one side (CPU allies too). An enemy keeps closing in until it can see the player (it had stopped 10 m off behind walls).
  - **Every kill counts for the combo** (some horde kills were kept out of the game's kill stats, and so out of its kill streak); kills and headshots are counted for the game over screen.
  - **Heads and looks** (Enemies > Looks): tick the heads a character with several can wear (Sev came in with no head: a roster entry had no WhichHead) and the textures (its own, alternates 02-04); several ticked, one at random for each enemy.
  - **Rounds:** each round's enemies (always) and a random pool (a type's weight is its chance) with how many random picks; after the last round its pattern repeats with more. Every heading of the rounds table says what it does when the pointer rests on it.
  - **Store:** items, price, a separate **rebuy / ammo price** for a weapon already owned, cartridges a purchase gives, stock, and the round it comes in. Only the gun shop's weapons (38, upgrades included) can be sold: the game's store shows an item only when its gun shop has a picture of it, so a Molotov, Hot Bath or Strong Drink never showed (stores saved with them get weapons in their place). Checked on both consoles: unlock rounds, prices, the rebuy price. **Walk up to the shopkeeper** and the store opens (a Showdown player can not talk to him); step away and come back to open it again.
  - **Maps:** a new Survival mode is on every Showdown map (on a map a mode is not on, its first round can not start), under the names the game gives them. One to four players fit on every map on the PS2.
  - The Xbox recomp plays it (the recomp's src/game/survival.cpp). **PS2:** the Data Editor's build adds the **Showdown Survival** code mod to the working disc whenever there is a Survival-based mode, with the modes' rules in it (the same director, store prices and unlock rounds, solo play, one team, Keep Inventory and round panel, written in C: 03_Tools/ps2code/survival). **How many at once:** Showdown makes room for 6 AI characters; a Survival match now gets 40 on the Xbox (32 enemies at once, 24 kinds, 99 rounds) and 15 on the PS2 (14 at once, 12 kinds, 16 rounds); Save and apply says when a mode asks the PS2 for more (the rest wait their turn). PS2 limits: 4 Survival modes, 12 kinds of enemy, 16 rounds, 24 store items. Played in PCSX2: solo and two-player Survival (menu, rows, rounds, call-ins, kill money, breaks, shopkeeper, respawn, Keep Inventory giving weapons back). On the PS2 the horde's character types share one voice bank (the smallest of them): the PS2's sound memory could not hold one per type with two players (the level waited for ever). The round panel ("Round N" / "Enemies remaining", the time to the next round) shows at the top of the screen on the PS2 too.
- **Pack-a-Punch settings: every upgradable weapon listed at once**, each with its **upgraded name** (the map's own swat.strtbl: "+Widowmaker+" stock), damage ×, clip ×, fire rate ×, fully automatic, and a **special move and melee special move**: while the Pack-a-Punched weapon is in hand the special button does that move (Lock Blast -> timed pistol ignite, seen on the Xbox), the character's own back when it is put away. 41 moves offered (the game's specials and its timed weapon upgrades: ignite, poison, explode, piercing, fast bullet ...). Both consoles (the character's type +0x20, its NormalSpecialMove +0x2B4 / MeleeSpecialMove +0x274 on both).
- **Zombies, 2026-12-22 (Xbox and PS2):**
  - **Enemies get stronger each round** (Rules: "Enemies' health: each round N % of their health / N health more, up to round M"; Zombies modes start at 10 % a round to round 20). Seen on the Xbox: round 2, a zombie's health 40 -> 44.
  - **No combo multiplier** (Rules: "No combo multiplier: each kill pays $X, a headshot kill $Y"): the game's kill bounty and its combo are left out and every enemy killed pays that much; hits still pay. New Zombies modes have it on ($60 / $100). Seen on the Xbox (+$100 a headshot kill).
  - **Shopkeeper on / off** (Rules): untick it and no shopkeeper comes and there is no store.
  - **One window's boards were never torn:** the hidden character that sets the boards' states stood on window 1's zombie spawn, so that window's zombies never found room. It has a spot of its own now. Seen on the Xbox: window 1 torn bare.
  - **Players no longer shove zombies aside** on a Zombies map (the players' MoverData CollisionAttenuation 0 for the match; their own back after), so a crowd can corner you. Not yet seen in real play.
  - **Double Tap makes guns fire faster** too (its Settings: Fire rate ×, the usual ×1.33): every weapon's CyclicRate up, PullDelay / FireDelay down while you have it (the pump / lever goes by the fire rate). Pack-a-Punch's Fire rate × does the same for its weapon.
  - **Pack-a-Punch clips hold 12 rounds at most** (the ammo display draws a round each and slid right with more).
  - **Game over: the level's music stops** before the game-over music starts (they played over each other): the game's own fade of every stream with the music ID.
  - **Animations > Custom animations:** the Studio's own clips (the zombies' walk, swings, double swing and running lunge) listed by name and played like the game's.
  - **3D editor: a click picks the model, not the AI path under it** (a generated network lies over the whole floor and its lines ranked first: the handle sat on line_navPath_..., and the machine clicked never moved).
  - **The player is not staggered by a zombie's hit:** a hit that does not kill takes the health itself, without the game's damage call and its hit reaction (one that kills goes through the game's).
  - **Game-over music played for no one:** as the game plays a sound with neither place nor character (0x9ACD0) -- on the dead player it started, and was heard nowhere. Its row a music row too (top priority, the music ID, in the middle).
  - **The windows' keeper after Restart Level:** called in again until it is in (its first call came while the game was still putting everyone back), its commands held until then -- the boards fall again after a restart (confirmed).
  - **Pack-a-Punch upgrades only the weapon in hand** (the one last fired); otherwise it says so.
  - **Zombies through a cleared doorway:** the AI paths are made with no door / debris in the way, lined up on the first one, and leaving out shells no node places (old pieces' leftovers, which walled the doorway in).
  - **Running zombies' own attack:** a two-arm slam on the run (zmb_lunge).
  - **Fixed (3D editor): the move / scale / rotate handle at 0,0,0** on a map of your own (and every other level that is no train / tile level), and moves made with it did not stay: every level opens with the track layout on (2026-12-13), and the world surfaces' own handle (at the model's centre, its drags saved as the model's reshape) was switched off whenever that was on. It counts only on a level that has tiles or train cars now.
  - **Faster Build with machine models:** a picture already made for one level (machine, board, box) is used again for the next instead of made again (80 times on Zombie Test alone).
  - **Zombies steer straight to their window** (face it and walk), not by the AI paths, which the windows' hallways do not have; the paths made again round the pieces now leave the windows' boards out, so the hallways join the rest.
  - **Fully automatic fire fixed:** the trigger let go by time (every 33 ms) -- by a count of polls it was let go every time, and a Pack-a-Punched automatic gun never fired.
  - **Pack-a-Punch from the game's own values:** each build multiplied the map's copy of the weapon list -- the one the last build wrote -- again (the Old Pistol+ had a 10,368-round clip, 13,078 damage and a fire rate of billions; the 8-round cap measured against that never held). Now always from SWAT.DAT's list, which Pack-a-Punch never writes.
  - **Fully automatic like the Gatling gun:** fire held lets the trigger go every other frame (was every 60 ms), so the weapon's own fire rate (with Pack-a-Punch's and Double Tap's) sets how fast it shoots.
  - **Zombies can't be pushed around:** a zombie touching a player has every move undone but its own step toward him (it was only the straight-away part: shoved sideways, it slid), and the player is kept off it.
  - **A zombie's swing that meets another zombie hits the player in its reach instead** (and its second hit after): surrounding the player, their swings had landed on each other.
  - **Health a round from each enemy's own:** a slot called in again grew on last round's (60 -> 66 -> 73 in round 2).
  - **Restart Level:** the windows' keeper is called in again (Restart puts every AI character back; no board came down after a restart).
  - **Repair** from anywhere near the window's inside (2.2 m round its inside point, or 1.8 m round the window).
  - **Game-over music (and voice lines) on a map of your own:** its sound set-up is in its own archive, not SWAT.DAT, and the lists were made for the game's own maps only -- the music was added to no list and none played. Now every map a mode plays gets its lines (Zombie Test: snd_5698.csv, code 288).
  - **AI paths made again round the machines and boards** on a map of your own, after they are put in (every 1.5 m where it fits, round the pieces and 8 m more): zombies got stuck on walls and objects.
  - **Fixed: the game crashed on the first board torn off a window.** On a map of your own, the 2-player level's boards were put in again, then the 4-player level's old ones taken out piece by piece -- and the 2/4-player mirror took them out of the 2-player level too (window 2's boards, window 3, the debris, wall buy and box gone; a board torn off one that was not there crashed the game). The mirror is off while the machines and boards go in. And such a level is now made again each time from a clean copy of its own model files (kept in the Data Editor's cache; taken again when you edit the level): taking the old ones out piece by piece had left every old model's pictures behind (Zombie Test's Xbox bundle 6.8 MB -> 2.1 MB).
  - **Fixed: the game crashed after a zombie was killed** (the swing's second step had no command at all; the game's command runner read a list that was not there). Seen fixed: 7 zombies killed at their windows and mid-swing, no crash.
  - **Faster Build:** "applying the saved modes" asked whether the Xbox game was running for every file it read (two programs started each time: 2 minutes of it); the answer is kept 5 s now -- the modes step 128 s -> 5 s, a whole Xbox build of the test project 90 s -> 35 s.
  - **Perk machine models: a picture the .mtl names where it is not** (a picture packed in a .blend is exported as a path to nowhere) is looked for by its name beside the model; an uploaded model with materials that have no picture says so.
  - **Zombies hold their ground** (Xbox; PS2 to come): a zombie touching a player is not moved away by him -- each frame one that slid away is put back and the player goes back instead -- and zombies nearer than 0.7 m to each other are eased apart. (The CollisionAttenuation try alone did nothing.)
  - **The swing is a combo of two:** the right arm, then the left as its follow-through; the left swing (and its hit, 0.5 s after the first) only while the player is still in reach -- step away and it is cut short.
  - **Walk early, run later:** an enemy kind on the walking zombie AI has "Runs from round N": from that round it comes in running (a running twin of it: same character, looks, health, voice). **Runners lunge:** they swing without stopping.
  - **Melee kill pay** with No combo multiplier: a kill by punch, knife or grab throw pays its own amount ($130 for new modes).
  - **Zombie voice from a folder** (Enemies): a folder of WAVs in sub-folders (attack, pain, death, taunt ...) becomes a sound bank of its own on both consoles (a copy of the zombie character's): 3 battle cries, 3 hurts, 3 deaths -- the bank's dying and big hurts play from its own samples now (on the PS2 they were streams) -- and every zombie kind gets it.
  - **Double Tap's fire rate now works:** the game works out the time between shots (1 / CyclicRate, weapon +0x50) as it reads the weapons, and fires by that; it is changed too now.
  - **Game-over music plays:** the level's music is faded once, before it (it was faded each second, which cut the game-over music too).
  - **Pack-a-Punch clips: 8 rounds at most** (12 still slid the ammo display).
  - **Perk machine models from a Call of Duty pack:** pictures the pack names with its own "mtl_perk_" inside the name, "ximage_" pictures and built-in colours ($black_color) are found now (the Juggernog's can, rust, tech details and blood decal were plain grey).
  - **Double hit:** the swing is back to a right then a left swing (the double-swing clip was played twice: four swings); the second hit comes 0.5 s after the first.
- **Zombies' double hit:** every zombie attack is a right swing then a left one (0.8 s), and it **hits twice**: a zombie's hit on a player is done again 0.5 s later by the game's own damage call (the zombie still up and within 2.6 m). Seen on the Xbox; the PS2 keeps the damage call's arguments in its hook and calls it again.
- **Zombies can't be shoved aside** (their RepulsionRate 0, a bump's push gone at once: .cr PushDecay 1000), so a crowd can corner the player; they keep 0.45 m apart. **More reach:** they swing from 2.6 m (2.2 before), the second hit counts within 3 m.
- **Play (Xbox) builds only when something changed** since the last good Xbox build (the mod's files, the settings, the working disc: checked in a quarter of a second); before, every Play ran a whole build.
- **A machine model too big for the game is skipped before it is read** (a Build sat on "applying the saved modes" for minutes a level with the 1.28-million-triangle upload).
- **Buying a perk plays the health pick-up's gulp** (bank 0 "health_gulp"). Seen on the Xbox.
- **Fixed: repairing a board crashed the Xbox game** (the hammer sound was played as a stream on the character; it is played at his place now). Seen: boards put back with the sound, no crash.
- **Trainer: GIVE $10,000** (Xbox trainer tab, and a bindable key / button) for Survival / Zombies tests.
- **Perk machine models from a file on this PC:** type the .obj's path; its objects are listed with their triangles (the one named for the perk ticked), the picked one read with its pictures from where its .mtl says -- TIFF / TGA / DDS too, which the browser could not read -- and, for a Call of Duty export's layered materials, the first colour layer and its tint from the pack's .gdt. Made machine-sized, stood on its base. At most 100,000 triangles (the user's Juggernog upload was the whole scene: 1.28 million triangles, no pictures); such a saved model is left out of builds with a note.
- **PS2 limits no longer stop a Save:** more than 6 perk machines, 24 store items or 4 Survival-based modes are saved and outlined orange (the PS2 uses the first ones).
- **Cancel build stops sooner:** safe points inside the game modes step (it ran a minute and more with none), and the perk models file is read once, not again for every level.
- **Fixed: a Zombies map played as plain Survival (no enemies, no buys).** One player alone is put in the first Survival-based mode, and Survival does not play Zombie Test. Now the game moves to the mode that plays the map picked (each mode's file lists its maps; Xbox and PS2). Seen on the Xbox rig with Survival above Zombies, as in the user's project.
- **Pack-a-Punch** (a machine like the perks', $5000): the weapon in hand is swapped for its upgraded one (only weapons the game has an upgraded version of: 16), made stronger on the mode's maps -- its **Settings** window has, for all weapons and for any weapon on its own: **damage ×, clip ×, fire rate ×, fully automatic** (fire held keeps firing). The upgraded weapons are made stronger in each of the mode's maps' own copy of swat.guns, so on those maps the store's / box's "+" weapons are the Pack-a-Punched ones (the box's default list is the plain weapons now). The weapon in hand is the one whose cartridges last went down; the old one is kept (taken away while in hand, the player was left with nothing in hand). Seen on the Xbox: Widowmaker+ with a 16 clip, 416 cartridges.
- **Speed Cola** ($3000): reloads twice as fast (Settings: how much). The game's weapon table is found in memory (Xbox [0x676210], PS2 [0x79FD84], 1040 bytes a weapon) and its reload time field by the Studio's own values -- none or two fields fit: nothing changes (the log says so). The table is every character's, so the horde reloads faster too while a player has it. Xbox: the field found (+0x80, all 55 weapons agree).
- **Perk badges** above the ammo: DT, JUG, QR, SU, SC in the perk's colour (the game's picture drawing is not known yet: letters for now). Seen on the Xbox.
- **Stamina Up** (was Stamin-Up). The store's and the machines' prompts have the button icon too ("Press [X] for Juggernog", E on the keyboard; Square on the PS2).
- **Zombies, round 2.** Their swing is a quick Black Ops style one (0.5 s: the arm out and back, then raked across at chest height, the body twisting into it) and they walk with their arms out and the back hunched -- a walk made from the game's own (its steps, speed and footsteps kept: a clip without its .gait crashed the level as it loaded), in place of the drag walk that stuttered. They keep the game's 0.45 m apart (they had stood on top of each other), swing from 2.2 m off and step in quicker. At a window they tear a board every 1-2 s; a player who comes within 2 m of the window is swung at, and they go back to the boards once he is 2.6 m off. Holding X / E / Square keeps putting boards back, one a second, $10 each, with a hammer's thunk. Seen in the Xbox game (walk, swing, chasing the player out of a doorway).
- **Zombies maps: doors, wall buys, the mystery box (Xbox and PS2).** Level > Add to level on a Showdown map: **Zombie door / debris** (bought open: its price, door or debris, size; a window can be "behind" one, its zombies come once it is open; debris rises and shrinks away, a door swings open, where the game blends a piece's states), **Zombie wall buy** (a chalk board on the wall: a weapon and its price, then its ammo and how many cartridges), **Mystery box** (a random weapon). Hold X / E / Square beside them. Showdown > Gamemodes, a Zombies mode: the box's price and its **weapons with a weight each** (the chance shown), added and removed there. Perk machines now stand on maps of your own too. Seen on both consoles (box, debris, wall buy; the PS2 wall purchase itself not yet).
- **Perk settings:** each perk machine row has a **Settings** button: how strong it is (Double Tap's damage, Juggernog's health, Quick Revive's health back, Stamina Up's run speed, times 1-10; the usual 2, 2, 2, 1.5). Both consoles.
- **Gamemodes page on a 1080p screen:** the page fits the window (its wide rows had pushed it past the edge, cut off); the enemies table scrolls on its own. **+ Survival / + Zombies** are above Add a mode… and greyed out once the list has one.
- The Coliseum (the Xbox game's own map, not on the PS2 disc): its perk machines can be bought at their spots; the build says no model stands there yet (it had stopped with "KeyError").
- **Zombies swing their arms.** A zombie kind's punches and kick are an overhead arm swing of its own now (the arm up behind the head, then clawing down across, the other arm held out, the hands open), two new clips on the game's human skeleton (made from the game's own punches, arms redone: research/zombie_swing). Seen in the Xbox game and in PCSX2.
- **Gamemodes: Save only saves.** Nothing goes into the game files when you press Save; the **Build applies the saved modes** as its first step (both consoles). Problems are shown before saving: what to change, in a box at the top, and the fields **outlined in red** (a mode in the list with a problem gets a ⚠); what only the PS2 can't do (more than 14 at once, more than 12 kinds) is saved but outlined in orange, with what to lower.
- **Survival only when you add it:** the Game Modes list starts with the game's three; **+ Survival** and **+ Zombies** at the top of the list add one at once.
- **Enemy weapons are real weapons now** (Six Shooter, Widowmaker, Twelve Guage, Owl Rifle, Halcon Rifle ...), not "pistol / rifle / shotgun". A weapon the character's own list doesn't have goes into a list of that kind's own. Saved modes keep what they had.
- **Perk machine models of your own:** each kind of machine can take your own model (an .obj with its .mtl and pictures, or a .glb), with its scale and turn, in the Perk machines section; every machine of that kind on every map gets it (seen in the Xbox game). "Use the placeholder" goes back to the barrel / crates.
- **Survival fixes:** riflemen and brutes on the "All-round" AI (Ugly Chris, the rsd soldiers) walked up and stood there -- the game's Showdown-bot AI only fights an enemy it has noticed, and a horde enemy never notices a Showdown player; they now use the gunman's AI without its pistol-only checks, and shoot. Dead enemies stay where they fell for 20 s (they vanished after 3 s and came straight back in when a round ended). The power-up row is hidden in Survival. The enemies left and the lives are at the bottom middle of the screen; the round's tally sits further right, over the money (both consoles).
- **Build: Cancel build.** While a build runs, the top Build button is **Cancel build**: the build stops at its next safe point, before anything is written to the disc or the Xbox game files.
- **Zombies maps, step 1: windows with barricades (Xbox and PS2).** In the 3D editor, on any Showdown map (the game's or one of your own), Add to level has **Zombie window (barricade)** and **Zombie spawn (out of bounds)**: windows with their boards (how many, width, facing, Flip), and spawns that each send their zombies to one window, listed under "Zombies map" and shown in the view. For a Zombies mode (the + Zombies button), the Build puts every window's boards in the map. Its zombies come in at their window's spawns, walk to it and swing at it, and a board comes off every 2 s; once it is bare they crawl through and come for you. Stand inside and hold **X** to put a board back ("Hold [X] to Repair" with the X button's icon; **"Hold E to Repair"** on the keyboard; Square on the PS2): **$10 a board**. Barricades are Zombies-only. Played on both consoles on a test map (a room with three windows off short hallways): on the PS2 the same director in the Survival code (its table has each mode's windows: up to 8), "Hold [Square] to Repair" with the Square icon, Restart Level puts the torn boards back.
- **Your own Showdown maps** (New level) can be ticked in a Survival / Zombies mode's "Played on".
- **Showdown Characters.** The character select editor (photos, pointers, lineups, backgrounds), Add to Showdown and New Showdown character, in their own tab (also still under Weapons & Creatures).

### 3D editor
- Import a model: "Skybox: follows the player" (names it skydome, no collision).

- **Placed enemies really come when you say (PS2 and Xbox).** "After some seconds" and "when a flag is set" never called anybody in: the rule asked for a timer to be 0, and the game reads a timer nobody has made as -666. The enemies that seemed to come had simply been standing there. Mended, and rules made by an earlier Studio are mended when you build. Checked in the PS2 game: five enemies placed in the Cemetery for 6, 12, 20, 30 and 40 seconds each came in on the second.
- **A behaviour that does not wait is made to wait.** Some (the Cemetery's gravediggers) stand there from the start whatever the moment; an enemy given a moment of its own now gets a waiting copy of the behaviour.
- **Never more people than the game has room for.** The story has room for 15 people at once, Red among them; one more stopped the PS2 as the level began. An enemy now waits until somebody's place is free (as 161 of the game's own scripts do), and the Studio says so when a wave is full.
- **When an enemy comes, changed afterwards.** Select an enemy you placed: "Comes" under its fields (at the start, after some seconds, when a flag is set).
- **Fix: a character brought from another level stood at the level's middle for ever.** The game reads as many numbers off an enemy's WeaponList as that character knows weapons (2 for the Buffalo Soldier, 9 for a gravedigger); with more it lost its place and never read where the enemy stands. The list is cut to fit now, when placing and when changing the character. Seen in the PS2 game: Buffalo Soldiers, the King and Shadow Wolf in the Cemetery.
- **Fix: another character's skin.** A new or changed enemy kept the skin and head number of the one it was made from; they go with the character now.
- **Track window.** On a track level, View settings > Track...: the sets the train runs over, their order and Random, a copy of a piece, the train's speed, and the speeds the level's scripts set (all at once by a factor if you like). Checked in the PS2 game on Railroaded.
- **Train car editor.** Select a zone that belongs to a train car (End of the Line's armoured cars, the handcar, the steam engine, Railroaded's cars): the Inspector's **Train car** section shows the car's driver and its three lists (damage zones, breakable windows, guns), and links the zone to the car as one of them, or takes it off. The game finds each listed zone as zone_<name>_01 (_02 for a second copy of the car) and hangs at the level start if one is missing, so the Studio only links zones it can find. Writes the car's own .veh, one Ctrl+Z.

- **Real spawns show their character models** when View Settings › Characters is ticked (they follow the marker when you drag it).
- **The player's spawns are real spawns too** (from the level's player brain), so you see where Red actually starts when it differs from the level's own spot.
- **Duel spawns.** The duel opponent and the player's duel spot (for example Governor Griffon's in the Mansion roof) show as real spawns, with the same editing.
- **Edit when they appear.** Clicking a real spawn offers "Edit when they appear…" (opens the .stateb that spawns them in Logic), "Edit the action…" and, for duels, "Edit the duel set-up…".
- **Train levels laid out as the game loads them** (Railroaded, Hell Pass, its canyon, End of the Line): the track pieces in one straight line in loading order, the train and everything riding on it in its own lane beside the track, and each real spawn and AI line on the piece it belongs to instead of piled on one chunk.
- **Fix: lines off the map on train levels.** Railroaded's AI paths, rails and tile seams (542 of its 1,132 lines) stood a whole tile-strip further on, off the map; they now lie on their tiles (each rail line on its rails). Dragging a line still moves it by what you drag.
- **Rides with a track piece.** On a track level (Railroaded, End of the Line, Hell Pass), the Inspector of a zone has "Rides with a track piece": pick a piece and the zone is carried with it as the level scrolls -- the piece's own .til lists it (NumAttachedZones), which the game's track manager reads with the piece (it is how Railroaded's breakable fence posts ride their track). "(none)" takes it off. The layout view draws it on its piece. One Ctrl+Z, except a piece's first .til, which is a new file.
- **Random track pieces, as the game does them.** A set's Random (in its .til): 0 in order, 1 a random middle piece, 2 a random middle piece not laid out now; the first and last pieces of a set are fixed. The layout's note now marks the middle pieces of a Random set (it guessed the last ones).
- **Your animations first.** Animations lists the ones you added at the top, under their own heading, then the game's.
- **Save level in the 3D view.** A Save level button beside "Mode: Move (G)" (it is there in full screen too, where the header is hidden) shows how many changes are waiting and writes them all at once.
- **Fix: every change saved and the level reloaded.** Selecting the next object asked the Studio a few questions (its shape, whether it is solid, the Xbox side's state) and each question saved all your waiting moves and rebuilt the level -- a 5-second wait per change, and a drag started meanwhile was cut short. Questions no longer save; only Save level (or Ctrl+S, or leaving the level) does.
- **Fix: a drag ending early.** The move handle could end a drag on a mouse movement that reported no button, dropping the object while the button was still held.
- **Fix: dragged spawns jumping away on train levels.** A real spawn or spawn point dropped on Railroaded's train landed at its car-relative number near the world's middle; it now stays where you let go (on the car). Checked in the game: a spawn moved 4 m along the supply car appears that much further along it.
- **Wheels under the cars.** A car's wheels are modelled once at its middle and placed by the game at the points of the car's wheels line; they are now drawn there (Railroaded's 48, End of the Line's 38), and each passenger car has its own four.
- **Fix: a gap in Railroaded's train.** The second passenger car's pieces went on the first one (`passenger` is the start of `passengerB`), so both were drawn in one place and a car-sized gap was left. Each piece now goes to the car with the longest matching name; the twelve cars sit end to end.
- **Map edit view / Train edit view.** On a train level, View settings › Show: Everything, the map without the train, or the train and what rides it alone. Whatever is hidden can't be clicked, and the camera goes to what's left.
- **Fix: tan shadows.** The Mansion's shadow "gels" (the gazebo's lattice shadow, the fence's and the fountain's) have no texture and are see-through black; they were drawn as solid tan floors. They now darken the ground as in the game.
- **Fix: yellow moving models.** Models that move with the level (stagecoaches, train cars and the like) were drawn a strong yellow; they now take the scene's light like the rest.

### Load screen

- **How much fits on the PS2.** With extra characters and props the window shows how much of the PS2's memory the level has left for them (measured in the game for 31 levels), and asks before saving more than fits.
- **The Xbox's own picture.** With Game: Xbox the preview uses the Xbox's own colours, film, name place and timing (30 of the 35 levels differ from the PS2's); the contrast, tint and light are fitted to pictures of both games.
- **Fix: colours edited here did not reach the Xbox** in some levels (the two consoles' files were merged by line, not by name).
- **Fix (PS2): an animation fitted to another character's skeleton** was saved only for the Xbox with Sync edits off.
- **Bones by name.** A prop's bone is picked from the character's own list (the hands are wrist_r and wrist_l) and checked when saving.
- **More characters and props.** Level › Load screen › More characters and props: up to 4 more characters, each with its own looping animation (fitted to its skeleton like the main one's), and up to 8 props (any model in SWAT.DAT), placed around the main character -- a prop can ride a bone of the main character or of one of the others. The preview draws them; in the free camera, click one and move it with the 3D editor's gizmo (G move, R turn, Esc lets go). Checked in PCSX2 (Railroaded: King beside Red in his own pose, a rifle and a book) and on the Xbox recomp (the same scene; the recomp reads them from rdrstudio_hooks.cfg, written by Sync to Xbox).
- **Free camera like the 3D editor.** Left-drag turns round, right-drag looks round from where you are, middle-drag (or Shift+left) slides, the wheel zooms, W A S D fly the way you look, Q / E down and up, Shift 4x. Click a shot's camera outline to pick that shot. **From shot** puts the free camera where the picked shot looks from; **Set shot from view** makes the picked shot look from the free camera (its numbers go into the Camera shots table, keeping the shot's own Azimuth; Save scene writes them); **FOV** sets the free camera's field of view.

- **Free camera in the preview.** Tick "free camera" under the preview: left-drag turns round the character, right-drag (or Shift-drag) moves, the wheel zooms, W A S D / Q E fly while the pointer is on the preview, ⌂ puts it back. The game's five camera shots are drawn as camera outlines, the current one in gold.
- **Fix: the character's light.** LightDiffuse is the light's colour (red, green, blue), as the game reads it (its load show copies the four numbers into its light and the renderer uses the first three as the colour). The preview read the first number as a strength: most levels' (4.67, 1, 1) -- a strong warm red-orange in the game -- came out bright white, Bridge's even grey a dim blue.
- **Loop smoothly.** A new animation (BVH / FBX) loops without a jump: its last 0.4 s is cross-faded into its start and its drift across the ground taken off (a tick in the preview, on by default). For one you added already: Animations › Smooth its loop. The Fortnite dance's jump at the loop went from 11.7° to under 1°.
- **Fix: an animation you added did not show in the load screen's lists** -- not even after a build and a restart -- with Game: Xbox and Sync edits off (it lives in the Xbox's own files until a Sync). The lists read those too now, and a new animation shows at once.
- **Sounds.** Level › Load screen › Sounds: what the load screen plays as its animations run -- each sound at a frame of the character's or the weapon's animation (the gun's spin and catch, a knife thrown...), named from the game's sound lists, with ▶ to hear it. Change a sound or its frame, add one, take one out, Save sounds. The level gets its own copy of the animation with them (<clip>_snd, in its .dat folder), so other levels that show the same animation keep theirs. Both consoles.
- **Save scene at the top** of the Load screen tab too (beside the level), the same as the one under the Scene numbers.

### Doors between levels (Xbox)

- **Ammo: exactly what the door says.** Each trip through a door added its cartridges to what the player had (Tombstone's shops: 156, 312, 630 ...). Now the player comes out with exactly the amount set; tick **Add ammo on top** on a door for the old way. Coming back through a door with its own weapons gives back what you had, not that on top of it.
- **The prompt's own words.** Each door has **Prompt** and **Prompt while shut**: what the game writes at the door, open and not yet open (a door with conditions shows nothing till they are met, unless you write something for it).
- **Fix: out of a shop and into the saloon.** The player came out at the right door and a second later stood where he had been left in that town before. He stays at the door now.
- **Fix: one press, two doors.** Where the game has a door of its own at the same spot (Tombstone's shops), both answered, and the game could stop on the way out. Only one does now.
- **Fix: ammo growing at doors with no weapons set.** The player kept his old cartridges on top of the ones he came with; he has what he came with now.
- **Fix: train smoke in the shops.** An area's effects stop when you leave it and go on when you come back.
- **Fix: leaving Railroaded for another area could stop the game** (track laid while the screen went black was never taken away).
- **Tombstone's shopkeepers.** In a chain of levels everybody behind a counter was the gun shop's owner: the game's doors change him into the tailor, the barman, the general store's or the bank's man, which a chain can not use. The right one is in each shop's own list now (when the shop is brought in, and checked at every Build).

### Building

- **Building with another copy of the game open.** PCSX2 running another disc (a second copy of Red Dead Revolver) no longer stops a build; only the disc you build into matters.

### Audio

- **New bank (a copy)…** in Media > Audio's Sound effects (banks): a copy of any bank (a character's, say) under a number no file of either game or of your mod has (the games use 200, 298 and 299 themselves, which the Showdown editor's copy did not know), made on the PS2 and the Xbox at once; listed under "Your new banks" with the names of the one it came from.
- Fix: a sound bank edited on the Xbox side with Sync edits off: a second edit started from the old copy, and the Xbox build never gave the game such a bank (a new bank's sounds missing: "Sound bank took longer than 300 frames to load").

### Settings

- **Fix: Reset to stock left the doors between areas** (and their weapons and characters, Showdown's modes, the added animations' list): kept beside the mods folder, the next build wrote them all back into the game. A reset takes them away now (kept, dated, and in the Saved Mod it makes), and a Saved Mod carries them and brings them back when loaded.
- **Xbox builds with another RDR open.** A build into the Xbox game is refused only while THAT game (the RDR.exe set in the Studio) is running; another copy elsewhere no longer blocks it.
- **PS2 original disc / Xbox original disc** together at the top of Settings ("Original disc" is "PS2 original disc" now).
- **Xbox original disc.** Settings › Xbox original disc (unedited game files): the folder Reset to stock (Xbox) puts the game files back from, and the Studio reads the game's own files from -- pick your own unedited copy, or go back to "unedited assets" beside the game files.

### Cutscenes

- **Fix: weapons were yellow cubes in the installed app** (the source showed them). Two imports packed a second, partial copy of the model library into the app, and the cutscene viewer found that one; the viewer says why now when a model can't be read.
- **The Bridge's explosion in the viewer.** An effect made of other effects (the Bridge's fuses, its four blasts and the fire after them) drew nothing; its steps, their waits and what they put out are followed now. Every effect in the game's 120 cutscenes that has files is drawn, and fires, sparks and flashes glow (they were painted on like smoke).
- **The Saloon's dead on the PS2.** The five people lying and slumped in the Saloon's ending (the dancer at the wall, the man by the table, the two at the back ...) are in the PS2's real-time ending now too, as on the Xbox. Seen in the game, with Sheriff Bartlett's office after it.
- **Fix (PS2): a cutscene with people added to it by the Studio drew nothing** (a dark screen with a lamp here and there). The PS2 build put the added people in the scene but not their poses in its motion file, so the camera read someone else's numbers; it writes them now, as the Xbox build always did.
- **Hell Pass's ending, first part, on the PS2** (the wagon at sundown). Its place -- three of Hell Pass's track tiles and their sky, the ground flattened where the people stand, the far hills drawn nearer, as on the Xbox -- goes into the canyon level, cut to what the camera sees (about 5,300 triangles). Seen in the game. Hell Pass slides its world along with the coach; the PS2 now puts it back while a cutscene plays, as the Xbox does (new in the PS2's cutscene code: the world's slide is 0 all through the scene, checked in the game), so the first part's ground stays under its people after a full ride. **The Governor's office (the second part) plays real-time on the PS2 too**, shot for shot as on the Xbox, lit as the mansion is (its own light and fog are put in while it plays, the level's own back after). Hell Pass's last stretch also zeroes the slide without moving what slid, which the office's pieces kept; the PS2's cutscene code keeps what was thrown away and puts all of it back.
- **Sheriff Bartlett's office on the PS2** (after the Saloon and after the Bridge). Its pieces are taken from the office's own PS2 level, moved under the playing level and cut to what the camera sees (about 4,900 triangles, textures at most 64 a side -- at 128 the PS2's video memory overflowed into coloured noise). Seen in the game after the Bridge and after the Saloon. Its cell door comes along with its motion; the chair stands still.
- **Bear Mountain's opening on the PS2.** The camp it was filmed in (from the prototype's SWAT.ZIP, as on the Xbox) now goes into the PS2's woods level too -- only what the cutscene's camera sees (about 4,000 of its 14,900 triangles, the sky whole, textures at most 128 a side), so the PS2 has room for it. Seen in the game: the camp, its rock, trees, fence and sky, the chiefs at the fire, then the level plays on. Without the prototype picked it stays a movie, and the build says so.

### Animations

- **Delete an animation you added.** Animations: pick one of yours (made with New animation from BVH / FBX) and **Delete this added animation…** -- it says first where it is still used (a load screen, a cutscene). It is taken out of your mod (the Xbox's own files, the .dat folder, the build's queue); the game's own animations cannot be deleted.
- **Fix: an FBX of a game character exported from Blender came out all wrong** (arms and legs 60-130 degrees off). The Blender add-on (io_rdr_revolver) builds characters facing -Y, the Studio's skeletons face +Y: the same skeleton half a turn round, so the FBX's rest pose was taken for "not the game's" (33 cm off) and its bones were read the wrong way. The FBX is now turned onto the clip's facing (by the hips) and stood over its root first; then the rest is the game's (0 cm) and the motion comes through exactly. Extra '_end' bones Blender adds on export are still left out. (Add-on 0.31.5's Export Animation for RDR Studio writes a file the earlier Studio reads right too.)
- **Fix: FBX dances from other rigs came out warped** (body twisted, arms bent the wrong way, head turned round). The retarget is now the Blender add-on's own (bones matched by Unity / Mixamo / Biped names, each bone's rest lined up by bone direction, legs fitted with planted feet, hips scaled to the character); the FBX's rig is first turned to face the way the game's character faces. Checked on DanceMoves.fbx: every limb points where the source's does, at every frame.
- **Fix (PS2): a cutscene with an added character the level does not have stopped the game while the level loaded** (Jack Swift added to Sheriff 1870: a black screen). The game's own cutscene-only people are written with "NeedsSound 0" -- the level does not look for that character's own sounds -- and the Studio's added people now are too. Seen in the game: Jack dancing a new animation in Sheriff 1870's ending.
- **New animations.** Animations › Blender round trip: give a name and **New animation from BVH / FBX…** -- the clip picked gives the skeleton, the file the motion and the length (any length; 30 keys a second, a file at another rate is resampled). Checked first, then **Add it** puts it in the archive as a new clip (or into your mod when the archive's table is full: Build puts it on the disc). A Blender BVH (Z-up) is told from a Y-up one by its own skeleton. The game plays it where something names it: a cutscene's Add, a script, a character's moves.
- **Animations from other games and programs (FBX).** A humanoid rig that is not the game's -- Unity's (Hips, LeftUpperArm ...), Mixamo's (LeftArm, LeftForeArm ...), like the Fortnite emote packs -- is now RETARGETED onto the game's skeleton: spine, neck, head, arms, hands, every finger, legs and toes follow their bones, each turned from its own rest (its T-pose lined up with the game's arms-down pose), the two rigs turned to face the same way, the hips' travel scaled to the character. Before, a few names matched by chance and the body came out warped with the head backwards.
- **Facing.** Under the preview of a new animation: As made / Turned around / 90° left / 90° right -- the preview plays it turned, and Add it keeps the choice.
- **Fix: a character added to a cutscene stood a hip height up in the air** with a standing animation (the clip's root height was counted on top of the skeleton's own). They stand on the ground where they are put now.
- **Fix: a cutscene's added character with a new animation still waiting in your mod** was built without it ("no animation named ..."); the build reads the mod's files first.
- **New animations: see it first, then it is there.** After the check the new animation plays in the view on the picked clip's skeleton and model ("Preview of ... (not added yet)"); Add it puts it in the list at once (it only showed after a restart), and in Level › Cutscenes' Add too.
- **Fix: a new animation said "No matching skeleton".** A rig is found by the clip's name (srd_..., akm_...), and a new name says no character: the Studio remembers which clip each new one was made on and finds its rig and its character through it, in the viewer and in the cutscenes. One waiting in your mod (the archive's table was full) is read like any other.
- **Fix: "the skeleton passed for cross-checking has 59 bones ..."** refused importing into a clip when the skeleton picked for the model was not the clip's own size. That check only compares names; a skeleton of another size is now noted and skipped.

- **Import FBX animations.** Animations › Blender round trip: **Import BVH / FBX…** takes an .fbx too. Blender (found by itself, or RDR_BLENDER) reads it in the background: the FBX armature's bones are matched to the clip's by name, its motion sampled at the clip's own rate for exactly its keys (held on its last pose when shorter, cut when longer), and it goes through the usual check and Write it. Bones the FBX moves as the clip does keep the clip's exact values (an FBX's baked curves wobble a little), bones it has not keep the clip's motion, and the report says which bones changed. The FBX must be on the game's skeleton: an armature from the Studio's own BVH or .glb export (File › Export › FBX, Armature, Bake Animation; untick NLA Strips if the action is not in one). A rig from another program is not retargeted.

### 3D editor

- **Save Level: moves stay in the app until you save.** Moving, nudging or turning something used to write the disc and reload the whole level each time (about 5 seconds, and the next move waited for it). Now they are kept here and the new **Save Level (N)** button at the top (Ctrl+S) writes them all at once, with one reload; one Ctrl+Z after it takes the whole save back. Before saving, Ctrl+Z takes back your last unsaved move. Anything else that writes (adding, deleting, a build, another tab) saves the waiting moves first, opening another level saves them, and closing the Studio asks.
- **Real spawns.** Many enemies stand at 0,0 (or one shared point) in their .enm and are put somewhere else by their AI: a state that sends them to a point of a spawn group (.aisp), or an action with a Position (and Teleport). The new layer **Real spawns** (on by default) follows each enemy's behaviour table to those places and shows them as red markers, with a dashed line from where the .enm creates the enemy. Click one to see who appears there and which state sends them. Drag it with the gizmo to move where they appear; Save Level writes it into the .aisp or the action file (a shared SWAT.DAT action is changed for every level, and it says so). Fort's soldiers each have their own spot, Tombstone's shopkeepers theirs, Sheriff 1870's horse robbers their teleports.
- **AI spawn points can be moved** too (the AI spawn points layer): drag one, Save Level.
- **Fix: the trains' armour, cannons and turrets stood at the world origin** (Train, Train End). Pieces of a train car that do not say the car's name follow the car's own file; a cannon's turret stands on its cannon.

### Moving parts

- **Platforms on tracks.** A moving part can **Follow a path**: points (metres from where it stands), how long it waits at each, back the same way or on round to the start, seconds a loop -- in Import a model and in the inspector's Change motion. **Add a moving platform…** (under Import a model) makes a solid plank platform of any size with no model file: click where it starts, write its points. Players ride it.
- **Models keep their animation.** Import a model takes a .glb's own animation: **Its own animation (from the file)**. A model whose objects move apart, or a mesh on an armature, comes in as one moving part per moving piece (each following its object or the bone most of its corners follow; the game moves whole pieces, it does not bend a level mesh), the still pieces as a plain model.
- **Export whole level (.glb) has the skeletons.** Every moving part of the level (flags, washing on the line, signs, birds, doors, the windmill ...) is written with its own bones and its looping clip, so Blender (File > Import > glTF) plays them; edit them and bring them back with Import a model, Keep its own place. The Blender add-on (0.30.0) cuts an armature-bent mesh into moving parts with **Split by bone into moving parts**. (No stock tree moves in the game: the swaying pieces are flags, cloth, signs and the like.)

### Cutscenes

- **Fix (PS2): endless loading after Sheriff 1870.** Quitting to the main menu from the level's reward page loaded for ever. The cause was the dog in the opening scene: an animal brings its own sounds, and a level that never has them leaves the PS2 without room for the menu's. Build (PS2) now leaves out an animal the level has no sounds for and says so in its log; Sheriff 1870's opening plays without the dog there (the Xbox keeps it).
- **Cutscenes on the PS2 hold the level, as the movies did.** While a real time cutscene plays, the level stands still: its people, its vehicles and the player. Hell Pass's coach no longer drives off during its opening (the first checkpoint was missed), and the level's music waits for the scene to end. The screen is black from the scene's end until its people are gone, and on to the reward page when the level ends after it.
- **Fix (PS2): the level's music played on over a cutscene** (the mansion's ending). The script now stops it the way the game's own scripts do.
- **Xbox: black after a real time cutscene and through a sub area door** until the player is in place, then a short fade in: no more moment back in the level before the player is moved, and no second Red as he is rebuilt.

- **Cutscenes: a Sound tick box** beside Play: untick to watch a cutscene without its sound (kept for next time).
- **Cutscenes: one Model list for a thing.** It holds the weapons and then every other model of the game; the separate "or any thing" box is gone.
- **Every type-ahead list shows all of its entries** (the animations for a character in a cutscene stopped after the first few): the whole list opens under the box, narrowed as you type, with the arrow keys, Enter and Esc. In Cutscenes, AI Logic, Logic and the Data Editor alike.

- **Cutscene viewer: the Sev men.** The mansion's hall (mansinta 02) showed none of them: their parts (sev_01 ..) are named for no character, and the viewer now takes the man the level itself puts there (its .enm), with his own head. Battle Royale's opening and ending gave both Jessies one head and the hat: each has his own now.
- **Cutscene viewer: the mansion's chair turns** with Bo (mansintb 03): a piece of two bones, its seat on the second. **The roof's gate** (mansroof 02) is blown: its broken half was never drawn; it comes, and the whole gate goes, at the moment the scene moves it. (The blast's fire and smoke are not drawn in the viewer yet.)
- **Fix: the sheriff's office scene** (tombsher 01) played Tombstone's opening sound: it has its own, brim_close01a, as the game plays it. **theater 01** has no sound in the game at all (no level plays it); give it one with the cutscene's sound picker.

- **Cutscene maps: no more white shadows.** Tombstone's and Fort Mercer's shadows of no picture (under the porches, the hotel, the church) were drawn as white shapes; they lie dark and see-through on the ground now.
- **Cutscene maps: the level's placed pieces where they belong.** What a level keeps at the world's origin and puts in place with its nodes (junk, glass, cannons, the stagecoach) stood in a pile at 0,0 in the cutscene view; it is placed as in the 3D editor now, copies and all.
- **Export scene: "with the map".** A tick box beside Export scene puts the level in the .glb whether or not Map shows it.

- **Cutscenes: the camera flies as the 3D editor's does.** W and S go where you look, A and D to the side, Q and E down and up; it follows View settings › Moving (in Fly the camera turns on the spot), and the new **Fly speed** there is shared by the 3D editor, Cutscenes and the Animations tab.

- **Cutscenes: effects in the viewer.** A cutscene's fire, smoke, sparks and blasts play in Level › Cutscenes and the Animations tab's puppet shows, from the game's own effect files, at the moment the scene sets them off: the mansion roof's fuses burning in Griffon's hand and the gate's blast with its fires, a pistol's flash. They go with "Weapons and things"; a picture is the same played, dragged to or jumped to.
- **Cutscenes: edit the camera's way.** **Points from the scene's camera** makes the shot's own camera move into points along its way, where it bends most; drag them in the view, change their times and lens, add (**A point on the way here**: where the scene's camera is at that picture) or take away. **Speed along it** (¼× to 4×) makes the camera go faster or slower along its way, with or without a gentle start and stop.
- **Cutscenes: Fly turns on the spot.** With View settings › Moving on Fly, dragging with the left button turns the camera where it stands in Cutscenes too (not when you grab a handle; a click still picks). A **Fly** speed slider sits beside Scene camera.
- **Cutscenes: Export scene** sits beside Import scene, to the right of "with the map".

### Movies and the Data Editor

- **Media › Videos/Pictures: watch and replace the movies, PS2 and Xbox.** Every movie is listed with the games it is in; pick PS2 or Xbox and it plays in the page (the Studio makes a copy a browser can play: ffmpeg comes with the Studio now). **Replace this video…** takes any video for the PS2: it is made into the game's own movie (512x448, 30 a second, its sound as the game's) and goes into your mod (Movies) and onto the working disc at once; every PS2 build puts it there again. For the Xbox, give a .bik (the Studio cannot make Bink: RAD Game Tools' free Bink tools can); it goes into your mod and the recomp's mods folder. **The game's own** puts the original back. Tried in the PS2 game: a replaced intro plays to its end and the game goes on to the title.
- **Data Editor › Working disc: Find a file.** Type part of a name (or use * and ?) under "filter folders": every file of that name in the game's .dat files, the PS2's or the Xbox's. Click one to open its .dat with all its files shown, or copy it straight into your mods or the Workbench.

### Reset to stock

- **Fix: Reset to stock left the cutscenes in.** The Level › Cutscenes choices (which movies play in real time, your edits) stayed, and the build right after the reset put them back into the game -- the Xbox's above all. Reset to stock without "keep my mod" now takes them out too; they are kept in the Saved Mod and as "cutscenes before reset <date>.json".
- **With Sync edits on, Reset to stock resets both** the PS2 disc and the Xbox game.

### Level editor and Missions

- **Placing enemies works.** A new enemy only appears when the level calls its group, and the first placements joined a cutscene's performers (they never came). Pick when it comes in the Characters pane (**Comes**): with one of the level's waves, at the start, after some seconds, or when a flag is set. It is copied from a real enemy of the level, never a performer.
- **Any character, in any level.** The Character list of an enemy (Logic › Missions and the level editor) has every character of the game: one from another level brings its files into the level with it (its model, skins, skeleton, moves), straight into the archive where there is room, the rest at the next Build. On the PS2 an animal is refused in a level without its sounds (see the Sheriff 1870 fix).

## 2.5.0 -- 2026-12-16

The game's cutscenes, played by the game itself and yours to change, on the Xbox and the PS2; levels joined by doors into one game; a level select for the PS2.

### Cutscenes

- **Cutscenes: change who and what is in them.** Level › Cutscenes, with someone or something picked: **Played by** swaps a character for any of the game's (the moves stay, matched bone by bone), **Model** draws a weapon or thing as another. **Add** puts in characters with the game's animations (one after the other, speed, loop, blending), weapons in a hand, and things. **Take out of the cutscene** leaves one out. Build puts all of it into the game, PS2 and Xbox, in the movies' scenes and in the shows the levels play themselves.
- **Cutscenes of your own.** **New cutscene** makes an empty one in a level: its length, people, weapons, things, camera and sound are yours, and **In the game** says which of the level's cutscenes it is played in place of. PS2 and Xbox.
- **Cutscenes: a camera editor.** A path through points (a smooth curve or straight lines), speed by the points' times or even all the way, a soft start and stop, its own view angle at each point, look at or follow someone, hand shake, and from one shot to the next a glide, or a dissolve (Xbox). It ends as the scene's own camera values, so both games play it.
- **Real time cutscenes on the PS2.** Build (PS2) now plays the chosen movies as their shows too, by the game alone, where the place is the level's own: Sheriff 1870's opening and ending, the bridge's first and last scenes, the jail, the Saloon's ending (without the dead on its floor), Hell Pass's opening and the mansion's last scene. The others are marked and stay movies there: their place is built for the Xbox, or the level is too full. The PS2 has places for 15 people at once, the level's own and the player among them: a cutscene you add many people to can stop the game there.
- **Real time cutscenes (Xbox).** New tab Level › **Cutscenes**. The pre-rendered movies were made from puppet shows whose motion is still on the disc; tick **All realtime cutscenes**, or single ones, and Build (Xbox) has the game play them itself, with the movie's own sound. The level gets the show's files, its performers and the sound it was shipped without; untick and build to have the movies back. The player is not moved by it: performers play every part. All 19 have been played through in the game. Many were filmed in a place the level does not have; those places are put in too, with their own light, sun and fog: Brimstone's sheriff's office, the Governor's office with its porch, Red's childhood home (the flashback in Battle Royale's ending, with the movie's dissolves), Diego's armoured car, the dusk road of Hell Pass, the station with its platform, track and the train pulling in. The Bridge blows up piece by piece, Sunset Canyon's coach burns, and the Saloon has its dead. Two places come from the 2002 prototype: give its SWAT.ZIP in the tab for Bear Mountain's camp (its river, fish and water wheel too) and the inside of the station.
- **Cutscene viewer and editor.** The same tab plays any of the 356 shows with their characters, weapons, the level around them, scene camera or a free look, and the movie's sound where there is one. Move or turn a character, a prop or the camera over a stretch of time, change the camera's zoom, and choose who is shown in each shot. Edits are kept apart from the game's files; Reset puts a cutscene back. Build puts them in the game.
- **Puppet shows in Animations.** Animations › archive list › **Puppet shows (cutscenes)**: the cutscenes by level, each with its people, its weapons and things, and its camera. Open any part on its own skeleton and model, and add what you want to see around it: **Rest of the scene**, **Weapons and things**, **Map** (the level it was filmed in), **Scene camera**. Each part goes to Blender and back like any clip (Export BVH, Import .bvh); **Put back** gives the game's own again, **Move or turn** opens it in Level › Cutscenes. Build puts the edits in the game.
- **Faces in cutscenes.** The viewer plays the facial animation: every face moves as the show has it, teeth and all (each face's own source file says which points its expressions move). The talking faces (`fac_…`), which did nothing when picked, show the character whose face it is and play on it, in Level › Cutscenes and in the Animations tab.
- **Cutscenes: fly, pick and edit in the view.** Level › Cutscenes: fly freely (W A S D, Q and E, Shift for fast, right mouse to look, wheel), click a person or a thing to pick it, and drag it with the Move or Turn handles. The change holds for this shot, the whole show, from here on, or a stretch of your own, and can ease in and out. The camera takes a path of points, or the place you are looking from (**Look from here**). **Cut here** makes a new shot, **Join** takes it away. Undo and redo (Ctrl+Z, Ctrl+Y), Space plays.
- **Puppet shows in Animations: the map, and Edit.** The **Map** tick shows the level around the show (it stayed empty when Cutscenes had the same level open). **Edit** opens Level › Cutscenes at the same part and time. The Saloon's shows are drawn with both its halves, the bar and the theater, and both are listed under the Saloon. Hats sit where the game has them: one man in the bank wears his on his back.
- **A whole cutscene to Blender and back.** Level › Cutscenes › **Export scene**: one `.glb` with every character on their own bones, their faces, what they carry, the scene's camera, and the level when Map is ticked. Change anything in Blender, export it as glTF again (Include › Cameras ticked) and **Import scene**: the Studio says which parts are different and puts only those in the cutscene. What you did not touch keeps the game's own numbers, whatever Blender's frame rate was.
- **Cutscene viewer: sounds, places, voices.** 282 more shows have their voices and sounds (the streams the game's own scripts start with them); the picture keeps step with the sound, and pausing no longer starts it over. Bear Mountain's camp and the station, with its train, are drawn as the game has them after a build. Ralph Clover, Hanz Kenyon (the barman), Carnaby and Fitch talk with their own faces.
- **Animations tab: fly the camera** as in Cutscenes (W A S D, Q and E, Shift, right mouse button, wheel) while the mouse is over the view. Cutscenes has **Show in Animations tab** for the one picked, next to the Animations tab's Edit. The map there is no longer dim.
- **3D editor: Edit in Cutscenes** on a picked camera opens the cutscene of that level whose own camera comes nearest to it, at that moment, with the camera picked.
- **Real time cutscenes: more of the movies' details (Xbox).** The train at the station has its steam and smoke. Sunset Canyon's burning coach has its gun turret and armour plate and stands where the movie has it. Red, Diego and Growling Wolf carry the guns they have on their backs and hips in the movies. The mansion's last scene has the fountain's water, and its last shot of the sheriff, Annie and Buffalo Soldier is seen: its camera stood inside the fountain's stone, which the movie did without.
- **Free cam and freeze world in cutscenes (Xbox).** The recomp's trainer works in every cutscene the game plays itself: **Free cam** takes the camera off the show and flies, **Freeze world** holds the people, the effects and the sound until it is switched off. (The pre-rendered movies are video: no camera to fly.)
- **Fix: the mansion's last scene** plays in the Mansion's own garden, where it was made; the roof level's is four fifths as large, with hedges in the camera's way. On the PS2 the roof level's garden is drawn at that size while the scene plays.
- **Fix: the cutscene slider** jumped back when dragged. **Fix: the camera** stuck after picking another cutscene with Scene camera off: a free look now starts where the scene's camera stands.

### PS2 trainer

- **PS2 trainer: Level Select and Turbo.** With Script Hooks › Trainer on, every chapter of the story book can be opened and started on any save (Story › New or Bounty Hunter, left / right turn the pages), and R3+X runs the game at twice the speed (Script Hooks › controls changes the buttons).

### Doors, sub areas and level chains

- **Door conditions and checkpoints (Xbox).** Sub Area Links › Doors between sub areas › a door › **Conditions**: the door (and its prompt) is there only once each condition has happened: a character of that area (or the player) in a chosen AI state, or a level flag set. The choices are read from the area's own files. Two more boxes per door: **Checkpoint for Restart Level** and **Checkpoint for Retry**: once the player has gone through it, the pause menu's Restart Level, or Retry after dying, comes back to where this door leads, also from areas further on. Each works on its own. Without one, the area in use starts over, as before. Written as `cond=state:<who>:<hash>`, `cond=flag:<hash>`, `ckrestart` and `ckretry` on the door's line for the recomp.
- **Doors between sub areas, simpler (Xbox).** Sub Area Links › Doors between sub areas is now one card per door with just what matters: **Character** (who the player becomes going through; empty: stay as you are), **Weapons** (what they arrive carrying, like `Scorpion:150, Knife:20`; empty: keep what they carry), **Keep same bank amount** (the money goes with the player whatever character they become; off: that character's own money there) and **Unlock after this level's goal** (the door and its prompt only once the area's own ending has run). The door spot and chapter numbers are under **More**; adding a door is under **Add a door**.
- **Door prompts in every chain area (Xbox).** At an open door between sub areas the game now shows "Press X / E to go to Sheriff 1870" (the area's own name), drawn by the recomp, so it shows whichever area's player brain is running. Before, the prompt was only in the main level's player script: in hng no door to Sheriff 1870 ever showed. The door prompts are made again by themselves whenever a door is added, changed or removed.
- **Graph of the chain.** Sub Area Links › Graph of every link draws the level chain as it is played (perfnew › Bounty Hunter › Sheriff 1870 › Traincar › ...), each step with who you become and whether it waits for the level's goal; levels loaded in full are dashed, ways back are listed under it.
- **Level chain trips (Xbox).** A sub area door can load its level in full (the door list's `full_load`, written as `load` for the recomp): the moving levels -- trains and scrolling tiles, which work only as the loaded level itself -- are played as their own levels, and when one ends the chain comes back into its main level and on through that level's own door. The full game chain now has Railroaded (traingood), Hell Pass (msn, msncyn) and End of the Line (train) this way.
- **Character per sub area.** Sub Area Links › a door › **Character in here**: going through, the player is drawn as that character (their own moves stay); coming back out, as themselves again. This is the game's own model swap through a door (the door file's SubstitutionType / SubstitutionModel, which Tombstone's tailor uses for its shopkeeper), so it is the same on the PS2 and the Xbox. On the Xbox the recomp also gives the player that character's proportions while inside (its skeleton's bone offsets, by name; the player's own come back on the way out), so the model is not stretched; the picker ranks characters by how well they fit.
- **Weapons per sub area (Xbox).** Sub Area Links › a door › **Weapons given going through (Xbox)**: the weapons and ammo the player is given as they go through that door into its sub area. The recomp (src/game/subarea_loadout.cpp) sees the player's room set change and gives them the way a weapon pickup does. The door's weapons replace what the player carries (the game's own give, with its take-away switch), and coming back out to the area they came from gives back the weapons and ammo they had there. Confirmed in game: weapons given. The PS2 comes later.
- **Player loadout per chapter.** Sub Area Links › **Player loadout**: for each chapter of the level, the character the player starts as, the weapons (added or taken out) and each weapon's ammo. Character and weapons go in the chapter's levelflow.csv row; ammo in the level's own swat.guns, so it applies in that level only. With the Xbox's Remove load screens, chapters linked by exits play on as one, each with its own player.
- **Level exits in the 3D editor.** A level exit's room is drawn as its own volume type, **Level exit** (amber, with its prompt), instead of an unmarked AI room that was often hidden. Move it like any volume.
- **Remove load screens for Xbox.** Sub Area Links › **Remove load screens for Xbox**: on the Xbox recomp a single player level's end (its own, or a Level exit) goes straight on to the next chapter, with no results, save or shop screen, and every load screen is black, so only a short black screen is left while the next level loads. Build (Xbox) puts the black load screens in. Needs the recomp with src/game/seamless.cpp. The PS2 is left as it is (its disc loading would still be a long black screen).
- **Added sub areas.** Sub Area Links lists the levels brought into the archive (their files and how many doors go to them): **Remove** takes a level's files out of the mod (files another added level needs stay), **Add** brings another level in.
- **Remove a door.** Sub Area Links › a door › **Remove door**: the door goes, with its rooms and player AI rules (a room a level exit also uses stays). When no other door goes to its level any more, it asks whether to remove that level's files too (the ones brought in for the door; files another linked level needs stay). Ctrl+Z puts the door back; the removed level files can be brought in again with the door's Bring in.
- **Door names.** Sub Area Links › a door › **Name**: rename the door (its name in the game's door file, shown in the list and the level editor).
- **Chain exit (one click).** Level › 3D editor › Add › **Chain exit**: click a spot and give its prompt. In one go it turns off all of the level's own end triggers, puts a level exit there, takes the stats screen away (levelflow.csv *Show Reward* 0 for the level's chapters) and makes the next chapter's load screen plain black. What is left between the levels: the game's short save screen and a black screen while the next level loads. Tested in PCSX2 (Tombstone).
- **Turn off a level's own end.** Level › Sub Area Links › **Ends by itself**: untick it and the level no longer ends on its own (after its last cutscene, boss or chapter scene); only its level exits end it. The cutscene still plays and you keep playing afterwards, and the screen comes back from black. Tick it again to get the game's own end back. Tested in PCSX2 (Tombstone's sheriff cutscene). With it off, two more options: a **hint** ("When you're ready to leave town, head to the Station") shown in the game's tip box once the level's own end has gone by and the player is back in the main level, again every 2 minutes like the game's own tips; and **Level exits open only after that**, so a level exit (say the station door) only works once the chapter's last cutscene has played. A new level exit placed on a spot that already has an unused door room now reuses it (an old room there hid the new exit). Tested in PCSX2 (Tombstone: station exit, hint, lock).
- **Level exits.** Level › 3D editor › Add › **Level exit (Square ends the level)**: click where it goes and give its prompt ("Press □ to leave Bear Mountain"). Standing there and pressing Square ends the level as finishing it does: its stats screen, then the next chapter in the story order. Tested in PCSX2 (Bear Mountain). The first step of chaining the single player levels; turning off a level's own automatic end and a plain fade in place of the load screen come next.
- **Sub Area Links: a new destination is brought in on Apply.** Picking a level of another archive as a door's destination and pressing Apply offers to copy that level in first (it only looked at the door's old destination before).
- **Sub Area Links: one Apply.** The door's numbers, **Works in game** and the prompt's name ("Press □ to enter …") are all written by Apply; the separate button is gone. The panel says whether the door works in game and shows its prompt. Changing the name and applying again changes the text (it used to add another set of rooms and rules each time, and the first set's old text kept showing).
- **Doors in every level.** A level with no doors yet (most of them) gets its door file when its first door is added (Level › 3D editor › Add › Door to another area): `lvl_<level>.sub`, which the game reads for any level. The new door leads to another level of the same archive if it has one, else to the level itself until a destination is picked (Sub Area Links › Goes to, then Bring).
- **Doors that work in game.** A door in Sub Area Links (now under **Level**, right of Load screen) has an **In game** section: **Make it work in game** gives it the game's own "Press □ to enter <name>" prompt and the Square press, and a "Press □ to leave <name>" at its way out inside, in any level, even one that never had doors. (A `.sub` door alone does nothing: the game's doors work through the level's player AI. The Studio adds the rules there, a small room at the door and at its way out, the prompt texts in the level's own text table, unlocks the door and gives it a 2 m reach.) Tested in PCSX2: a new door from Tombstone's street into the General Store and back out. Leaving Bear Mountain's Waterfall back to Bear Mountain goes black: the game never leaves that fight.
- **A door can lead to any level.** When a door's destination is a level of another archive, **Bring <level> into this level** copies that level's files into this level's part of your mod (Build puts them on the disc); the game loads a door's level from the archive the door is in. It warns when the level is big enough not to fit the PS2's memory next to this one (Bear Mountain inside Tombstone did not); the Xbox has room.
- **Sub Area Links: Show in the level editor** opens the level with the door selected.
- **Fix: a character door swapped the player without going through.** The swap reached 2.9 m around the door's room while the game's own door only runs within its 2 m: pressing in between made the player the new character and the door had to be pressed again. The swap now reaches exactly as far as the door (its .sub Enter point and distance).
- **Fix: money across characters (Xbox).** The money in hand belongs to each character (a new one had $0); it now goes with the player through every swap and door, and an area's own start no longer empties it.
- **Fix: Stagecoach in a chain (Xbox).** Its own player brain crashed the game on a player rebuilt mid-chain: the player keeps the brain they come in with there.
- **Fix: a door added to a level whose doors were all removed** said "this file has no door to copy". It is made as a first door again (to an added sub area first).
- **Fix: removing a door's level.** A level brought in and built was taken for its own home, so removing its door never offered to remove it. Removing a door (or a level) now also refreshes the 3D editor, and Build lights up for files taken out of a .dat folder and for Game: Xbox edits.
- **Fix: Game: Xbox.** "Ends by itself", level exits, hints and the black load screen read the PS2 copies of a level's scripts on the Xbox side (the shared mods folder came before the Xbox's own edits), so unticking "Ends by itself" snapped straight back on (perfnew). They read the Xbox's own copies now.
- **Fixed: moving a door refused when its file grew a little** ("lvl_perfnew.sub needs 805 bytes of a 803-byte slot") while the marker moved anyway. It is written now; the archive is made again with room on the next Play or Build.
- **Fixed: Sync to PS2 left a level out when the Studio had edited it on the PS2 since its last build** ("changed in the Studio after the Data Editor built it: left alone", one line in the log). When every such change is in your mod already (the Studio's own edits are), the build now goes ahead over it and says so; the doors, sub areas and levels brought into it reach the PS2.
- **Fixed: an added door did not show.** With Game: Xbox picked, the level editor read its doors past the Xbox's own edits, so a door added there showed in Sub Area Links but not in the editor; and Sub Area Links only read the doors again when another level was picked. Both see a new door at once now.
- **Fixed: a door moved in the level editor jumped back.** Dragging a door marker moved it on screen and wrote nothing, so switching Game: PS2 / Xbox (or any reload) put it back. It is written now, its way back out moves with it, and so do the rooms "Make it work in game" put there. A door added in the level editor now also comes back out where it was added.

### Load screen

- **Load screen preview: Loop / End.** The preview can play the load screen's end animation (body and weapon) as well as its loop.
- **Load screen preview.** Level › Load screen has a live **Preview** beside the settings, drawn from the level's own numbers the way the game draws them: the background, the sun (moving as the level loads, shaded top to bottom), the horizon and the three cloud / mountain shapes, the character playing its loop animation through the five camera shots, the level's film colours (its .film colour filter and screen-edge darkening), and the name with its extra lines in the game's own font. Typed numbers, the name and the lines show at once; a newly picked character or loop animation shows before it's saved. Pause, restart, a single shot, how far the level has loaded, widescreen and the film colours can be set under it. The weapon is drawn in the hand (or at the belt) playing its own load screen animation, two for two pistols; the character is lit by the level's light. The colours follow Game: PS2 / Xbox (the Xbox draws the load screen much brighter). The preview has its own column that stays put while the settings scroll, and the name can be dragged on it to move it (Save scene keeps it). Holsters aren't drawn, and the colours and the name's placing are close to the game's rather than exact.
- **Load screen: more lines under the character's name.** Level › Load screen › Name has **+ Add a line** (up to 8 lines of up to 31 characters, with ↑ ↓ ✕ to reorder or remove), plus a **gap** (blank = the line height) and a **size** for the lines. They're drawn in the name's font, colour and fade. Both consoles: on the PS2 they're drawn by the Load Screen Time code mod (built in automatically), on the Xbox Sync to Xbox passes them to the recomp.
- **Fixed: the load screen preview's camera jumped on the end animation.** The character stood on the end clip's own lowest point; it keeps the loop's now, as in the game.
- **Fixed: the load screen preview's weapon ran at the wrong speed.** A weapon's clip is often half rate where the body's is full rate; it is timed by the clock now, so it moves with the hand.

### Level editor

- **Moving parts.** Level › 3D editor › Add › Import a model… › **Moving part**: the model **spins**, **swings** or **slides there and back** in the game, looping (axis, seconds a loop, degrees or distance, reverse, pivot). With **Solid**, its collision moves with it and players ride it: a lift, a turning platform. Selecting any moving zone (one with "anim" in its name, the game's windmills, birds and flags too) shows what it does and **Change motion** makes it again (Ranch's windmill faster, say). The 3D view plays the moving parts; the selected one stays still to edit. Moving, turning or scaling a moving part takes its motion and pivot with it. How the game does it: a zone named *anim* plays the animation and skeleton chunks right after its model, looping at 30 frames a second; a zone_platform one with a .plat moves its collision with the bone. Tried in the Xbox game (Ranch): parts spin and swing, and the player rides the lift up and down. The PS2 uses the same chunks.
- **Added objects are picked.** Level › 3D editor: what Add (volumes, splines, spawns, enemies, glows, AI spawn points, cameras, doors, level exits, chain exits) or Place copies puts in is selected on Move straight away, and shown even when its layer or volume type was hidden.
- **Switching Game: PS2 / Xbox switches the level editor too.** The open level (and its area) is read again from the game picked, so it shows that console's counterpart, with the camera left where it was; the level list keeps it selected, and a message says which game it now shows.
- **Fix: Build (Xbox) of a PS2 level edit kept moving parts' animations.** A new model followed by its animation lost the animation when the PS2 level was made for the Xbox, and an edited animation of a stock part (the windmill) was left out.
- **Fixed: an opened level kept the first game's models after switching.** The level editor kept one drawn copy of a level for both games, so a level opened with Game: PS2 picked still drew the PS2's models after picking Xbox (and the other way round) until the Studio was restarted. Each game now has its own.

### Other changes

- **AI Logic: a state's event line has to stay its first line.** Saving refuses a state with lines above its event line (the game hung on the level's load).
- **Stats is now Weapons & Creatures**, with two buttons of its own: **Weapons** (the weapons page) and **Creatures**. **Body & Rig** is a sub-tab of Creatures. **Find setting** is removed (from the nav and from Ctrl+K).
- **Creatures: Show animals.** A switch under the filter shows or hides the animals (the horses, the bull, the wolves …: the creatures that move with an animation set of their own rather than the people's, 7 of the 181 on the disc). Animals are marked "animal" in the list, the heading says how many are shown, and the switch is remembered.

## 2.4.10 -- 2026-12-09

- **Press a letter in the AI file lists.** Click a file (or anywhere in the list) and the keys go to the list: a letter jumps to the first file starting with it (the same letter again: the next one), letters typed quickly jump to that start ("defaultbot_s"; a letter that would make a start no file has begins a new jump), arrows / Page Up / Page Down / Home / End move, and Enter opens the highlighted file. Jumping only highlights, so nothing is opened (or asks about unsaved changes) until you press Enter or click.
- **The AI file lists and the ▾ lists show every name**, all drawn when they open (so a letter jumps straight to any of them): all 5,778 state files, 2,706 logic tables, 8,611 action files and 619 action tables in SWAT.DAT (they used to stop at the first 600).
- **← Back in the AI editors.** Following a link from one AI file to another (Open on a Run line, ↗ in an Action Table, Open in a Logic Table, a double-click in the Bricks view) remembers where you were; **← Back** (beside the file name, in all four editors) returns to that file in its own tab, scrolled to where you were. Several jumps go back one at a time. The mouse's back button and Alt+← work too.
- **Drop-down lists: press a letter to jump.** Clicking **▾** opens the list with the keyboard on the list: a letter jumps to the first name starting with it (the same letter again goes to the next one), and letters typed quickly jump to that start ("sur"). Arrows, Page Up/Down, Enter to pick, Esc to close. The box itself doesn't change until you pick; to type a name, click into the box.

## 2.4.9 -- 2026-12-08

- **"Who" spelled out in the AI editors.** Every who box in Action Files (the subject of Target, Face toward, Duel target …) shows who it means beside it, and has a **▾** list of the common ones; conditions list their whos on hover ("Who is who here"). Read from the game's code where it decides who a who is, and from how the shipped files use each one, e.g. `who1(0)` itself, `who2(3,1)` its target, `who1(11)` the player, `who1(9)` whoever hurt it last, `who1(10)` its duel opponent, `who1(12)` its partner, `who1(5)` its leader, `who1(4,"Name")` the character named Name, `who0(17)` where it is heading, `who0(18)` what it is facing, `who0(25/26/36,…)` a local value / a global value / a timer, `who12(n)` controller button n, and the `who2(category, …)` searches (an enemy, its own group, a dead body, a horse …). Ones nobody has worked out yet say so. The Bricks view shows them too.
- **The drop-down lists show every name**, loading more as you scroll (they used to stop at the first 400, around "avoid_test"). Opening a list with ▾ jumps to the name the box holds.

- **Logic > Scripting removed** (the read-only mission script browser; the AI Logic and AI Action tabs edit those files now).
- **Missions > Game Rules: research notes removed**: "What this screen found", "Can this tool just unlock Hard for you? No.", the two dead "???" column boxes, "Bounty Hunter is a mode flag, not a fifth difficulty" and the unused unlock conditions box. The editing tables are unchanged.

- **Drop-down lists for actions and commands in the AI editors**, while you can still type. Each box has a **▾** button; the list also opens as you type and narrows to what you've typed (arrow keys and Enter pick).
  - **Run lines** (State Files) list every action the file can reach: action files (`.actb`), weighted tables (`.acttbl`) and choice tables (`.csv`), from its own archive and SWAT.DAT, each marked with its kind.
  - **Commands** (Action Files) show by name with the number beside it, e.g. "Kick (1122)" or "Go to (1170)", instead of a bare number. The list has every command, named ones first, most used first. Type a name or a number.
  - **Go to action** commands list the named actions in the same file.
  - **Action Tables** cells and `.csv` choice names list every action too.
  - A typed value is applied when you pick, press Enter or leave the box, so typing a number no longer redraws the editor after the first digit.

- **Logic Bricks: the AI files as a node graph**, like a blueprint. A **Bricks** button beside **Text view** in all four AI editors switches between it and the list editor; it stays on as you open other files and editors. Drag bricks by their title, drag the background to pan, use the wheel to zoom; **Fit** and **Auto layout** in the corner. Brick positions are remembered per file.
  - **State Files:** a brick per state, with its setup and its Run lines (click one to open the action). Each Go to line is a wire to the state it goes to. **Drag from the ● at a brick's foot onto another brick to add a Go to**; click a wire to change its condition or priority, or delete it; double-click a brick to edit the whole state in a side panel. A state of another file shows as a grey brick.
  - **Action Files:** the actions top to bottom in the order the game runs them, each command by name; Go to action commands are wires to the action they jump to. Double-click to edit an action in the side panel.
  - **Action Tables:** the table wired to every action it can pick, with its chance. Click to open an action.
  - **Logic Tables:** the whole machine: each slot wired to its state file's first state, every state of every file on one board in a column per file, Go to wires across files. Double-click a state to open its file in State Files.
- Logic Tables: the note about Showdown bots now says they get their table from `postermultiview.swui` (defaultbot, or bigbot for the big characters).

- **Action Tables: choice tables (`.csv`)** are listed next to the `.acttbl` files. The game looks a name up as `<name>.csv` first, then `.acttbl`, then `.actb`. A choice table is 16 rows (one per difficulty level) of 32 names, and the game picks one of the 32 at random, each the same chance. The editor shows each level's names with how many of the 32 cells they fill and their chance, and says when a level doesn't add up to 32. All 100 on the disc save back byte-for-byte unchanged; lines after the 16th, which the game never reads, are kept. Other `.csv` files (sound lists, fire and accuracy tables) are not listed. **New action table…** accepts a name ending `.csv`.
- **Action Tables rows are the difficulty level**, now confirmed from the game's code: row 0-15 is the difficulty level, **Showdown always uses level 7** and **Bounty Hunter mode level 5**. The rows are labelled "level 0" to "level 15", with those two marked.
- **AI Action: named commands.** 91 of the 296 commands now show a name beside the opcode, in its tooltip (with how it was worked out: traced in the game's code, or seen in how the shipped files use it) and in the opcode list. Among them:
  - the duel set: 1518 Duel timing table, 1519 Start duel, **1564 Pause duel**, **1565 Resume duel**, 1538 Duel value, 1539 Duel damage table, 1540 Duel target. Start duel does nothing in Showdown (no duel is set up there).
  - 1019 Target, 1018 Face toward, 1015 Go to action, 1003 Fire table, 1170 Go to, 1172 Go to cover, 1080 Hide in cover, 1004-1007 Move (speed, direction), 1032 Position, 1326 Teleport, 1407 Change health, 1122 Kick, 1245 Throw, 1556 Jump;
  - text and camera: 1050 Text line, 1555 HUD text box, 1560 HUD command, 1375 Tutorial prompt, 1442 Screen effect, 1311 Camera shot, 1315 Camera setting, 1381 Camera on, 1061 Play puppet show, 1343 Speak, 1206 Face animation, 1523/1524 Effect;
  - values: 1386 Set global value, 1387 Set local value, 1508 Timer;
  - 56 commands that set the AI's action type to a fixed number show as "Action type N" (what each type does is not known yet).
- **Changing a hat or face no longer leaves the old one's texture behind.** Each hat tried on a character (**⇄ copy**) left the previous hat's texture in the file, unused but still loaded into the PS2's video memory. The textures that only the replaced part used are now taken out (only ones the copy tool added; the character's own named textures are always kept), and the message says how much was freed. Changing a hat a second time cleans up after the first.

## 2.4.8 -- 2026-12-07

- **Logic > Links is now called Sub Area Links.**
- **Logic > AI Logic and AI Action have sub-tabs**, as Missions does:
  - **AI Logic**: **State Files** (`.stateb`) and **Logic Tables** (`.tbl`).
  - **AI Action**: **Action Files** (`.actb`) and **Action Tables** (`.acttbl`).
- **Logic Tables: behaviour tables (`.tbl`)**, which say which state file a character uses for each of its slots (StartState, AttackState, DodgeState, SearchState, … UniversalState, DeadState). All 3,275 on the disc save back byte-for-byte unchanged; comments and spacing are kept.
  - One row per slot, with the state file suggested from the disc. **Open** goes to that state file in State Files.
  - Shows which level enemy lists (`.enm`) give an enemy the table.
  - Warns about a state file that doesn't exist, a slot given twice, or a missing StartState.
- **Action Tables: weighted action tables (`.acttbl`)**, read from the game's own loader: the word `columns` and a count, one weight per choice, then 16 rows of action names. When a state runs one, the game picks a choice by weight from one of the 16 rows (the row likely comes from the character's difficulty level), and runs that action. All 831 working tables on the disc read and save back unchanged.
  - The editor is a grid: the weights across the top (it says when they don't add up to 1), then the choices for every row, or all 16 rows separately. Add or remove choices, and use **↗** to open an action.
  - Warns about a name with no `.actb` (that choice gives no action).
- **Open** on a "Run" line in State Files follows the game's own lookup order: `<name>.acttbl` (Action Tables) before `<name>.actb` (Action Files).
- PS2 and Xbox use the same `.tbl` and `.acttbl` files. Saving, undo, Sync edits and new files work as in the other AI tabs.

## 2.4.7 -- 2026-12-07

- **The Xbox disc image refused as the game disc**: the first-run and Settings disc check took an Xbox ISO of Red Dead Revolver as the game disc ("likely", with no archives), and the Studio then opened with none of the game's files. Balance > Weapons & stats (Weapons, Creatures) would not open, and other tabs showed nothing. The check now recognises an Xbox image and says the game disc is the PS2 ISO, and that the Xbox game is set with the Xbox switch (Game: Xbox). It also refuses any image with neither the PS2 boot file nor SWAT.DAT. If such a disc is already set, the Studio says so in a banner at the top, with Open Settings.

## 2.4.6 -- 2026-12-06

- **Logic > AI Logic: edit and add `.stateb` files**, the state machines behind each character's AI. The format was read from the game's own loader. All 6,918 working files on the disc decode, and each one saves back byte-for-byte unchanged. PS2 and Xbox use the same files.
  - Each file is a list of **states**, each with its lines in order:
    - **Event**: how the character is set up in the state, for example the fire, accuracy and body-region tables, or a talk menu.
    - **Go to**: another state, when a condition holds.
    - **Run**: an action (`.actb`), when a condition holds.
  - Conditions are typed as text, for example `who2(3,1).dist <= 3 and time > 10` (< > == != <= >=, and / or, brackets).
  - **Check** reads every line the way the game will. A line the game can't load is refused, with its state and line number. An unknown line type would freeze the game on load.
  - **Save** goes where every edit goes for the game picked: the PS2 working disc, or the Xbox side. Ctrl+Z works, and Sync edits applies.
  - **New state file…** makes a blank file, or a copy of the open one. With Game: PS2 picked it's added to the archive on the working disc (if there's no room, to your mod for the next Build). With Game: Xbox picked it goes to your mod. A file added to an archive can't be taken out again; only Reset to stock removes it.
  - Shows which behaviour tables (`.tbl`) use the open file. A table's state files make one machine, joined by state names.
  - Tested in game: a new `attack` state written from scratch, swapped in for the Showdown bots, ran on PS2.
- **Logic > AI Action: edit and add `.actb` files**, the actions that state files run. The format was read from the game's own loader. 13,353 of the disc's 13,403 files decode, and each one saves back byte-for-byte unchanged; the other 50 are test files and leftovers (`crap.actb`, `crash.actb`, …). The Xbox uses the same files.
  - Each file is a list of **actions**. Each action runs its **commands** in order while its condition holds (`acttime` is how long the action has been running).
  - A command is an opcode (1001–1571) plus its arguments: numbers, names, `x, y, z` positions, who (`who1(0)`), values, conditions. The editor fills in the arguments each opcode takes; that layout was traced from the code.
  - The opcodes have no names on the disc, so hovering the number shows how the shipped files use it: how often, in which files, and each argument's commonest values. Opcode 1560 shows its HUD command name.
  - **Check** and **Save** read every command back the way the game will; a command whose arguments don't fit its opcode is refused.
  - Saving, undo, Sync edits and new files work as in AI Logic.
  - In AI Logic, **Open** on a "Run" line opens that action file in AI Action.

- **Check for updates** (Settings, at the top): looks on GitHub for a newer RDR Modding Studio and says which version is out and which one you have. Yes downloads it (checked against its published checksum), closes the Studio, puts the new version in place of this one and opens it again -- no trip to the GitHub page. Your mods and settings are kept (they live outside the app's folder).
- **Each console its own edits**: with Sync edits off, an edit made with Game: PS2 picked no longer shows on the Xbox side (and an Xbox edit not on the PS2), and the other console's build leaves it out. The Xbox keeps its own version of each such file beside the mod (data_editor\xbox_only). Sync to Xbox / Sync to PS2 copy the edits across (the buttons count them), then build. Limits: the Data Editor's own tools (Creatures, Showdown and the like) still write both consoles' shared mod, and mod packs / Saved Mods carry the PS2's version. Xbox Reset to stock clears the Xbox's own versions too.
- **Sync edits** (a switch under Reset to stock): on, every change is copied to the other console by itself. A few seconds after you stop editing, the Studio runs Sync to PS2 (when modding the Xbox) or Sync to Xbox (when modding the PS2). Turning it on with edits already waiting for the PS2 syncs them first. A PS2 sync waits while PCSX2 has the disc. If a sync fails, the switch turns itself off and says so. The switch is remembered between sessions.
- **Level editor, Game: Xbox: the Xbox's own models**: the 3D view drew every level from the PS2 files, whichever game was picked. With Game: Xbox picked, each model the mod left unchanged is now drawn from the Xbox game's own level bundle (its meshes and textures, matched to the PS2's by node name), and a changed or new model from the mod (what the Xbox build converts). This is what the Xbox game shows. Editing is unchanged.
- **Xbox Reset to stock: loose files in the recomp's mods folder**: the recomp loads any file in its `mods` folder in place of the game file of that name, so a hand-placed level file (an old `lvl_tomb.xrsc` with a cube in tomb5) stayed in game after Reset to stock. The reset now moves such files (names the game has) to `mods_put_aside\<date>` beside the mods folder; nothing is deleted. New content there (a custom character's own files) is left as it is.

## 2.4.5 -- 2026-12-02

### Level editor
- **Load screen name, animations, weapon and scene** (Level > Load screen), for each single player level:
  - **Name**: any name (letters, digits, spaces and . , ' ! ? & -), drawn as the game draws its own.
  - **Animations**: any body animation in the game (3,679) as the loop (while the level loads) and the end (as the screen closes), with a filter; ★ marks the game's load screen poses (the seven characters' and Red's second pistol pose, srd_load_a, on the disc but in no level). Saving one of them asks whether to change the weapon to the one made with it.
  - **Fitted to the character's skeleton**: an animation's channels go to bones by position, and Annie's and Shadow Wolf's skeletons (and a few others) put their bones in another order, so a man's animation on them (or theirs on a man) twisted every bone after the neck. An animation made for another skeleton is rebuilt for the character's when saved: each bone by name, the bones it lacks (hair, coat tail) from the character's own animation, the hips moved for the skeletons' heights, the timing unchanged (cm2, as the game's own; read back to check). It is a NEW clip ("chr_load_a_ani") in the level's .dat folder with the .lsh -- the game's own is left as it is for every other scene; Sync puts them in the game.
  - **Weapon**: the weapon of any of the game's load screen poses, with its own motion. The game needs one: "<none>" weapon animations crashed the load screen and no weapon froze it (checked in PCSX2).
  - **Weapon animations**: the weapon's own loop and end (and the left hand's, for two pistols), any of the game's 98 weapon animations; one made for the other kind of weapon (one bone or two) becomes a NEW animation for it.
  - **Scene**: every other setting, as numbers -- the five camera shots (a table: field of view, distance, angle round and up, the character's turn, height, how long each holds), the light, the sun, horizon and clouds (colours with a picker), how the name is drawn, the holsters, the fades.
  - **Several changes, one question**: saving one section when others were changed too asks whether to save them all.
  - **Character**: any human character in the game (174) and any your mod adds (listed first, marked "your mod"; a character an earlier build put on the working disc counts too, with either game picked); ★ marks the seven load screen characters, which can bring their own pose and weapon ("own pose").
- **Another character's hat, textures once**: Stats > Creatures > Edit the model > ⇄ change copied the hat's textures into the bundle again on every change, so trying a hat a few times left young Red with five extra textures (zzt01, srd01) -- the PS2's video memory overflowed and the level drew garbage. A texture the bundle already has is now used as it is.
- **Xbox: a changed character keeps its face morphs**: converting a character bundle for the Xbox rebuilt only its textures and meshes, so its face morphs (MPH0) were lost -- a talking character with a changed model (young Red with a new hat, on perfnew) closed the game at the first talking scene. The conversion now carries the Xbox game's own face morphs over (and its own face mesh, when the face itself is unchanged); earlier conversions are made again.
  - Checked in PCSX2: Shadow Wolf in Red's second pose and young Red's end; Shadow Wolf flipping Red's pistol, rebuilt for his skeleton (and in the user's own game); Annie's rifle motion on Red's pistol; a running loop and a death-fall end, named "Hello There".
- The Load screen tab's level list is labelled as the other level pickers ("SNG / SHER70"): the build's 3D check picked it for the editor's and failed.
- With Game: Xbox picked, characters an earlier build put on the working disc were missing from the Load screen tab.

## 2.4.4 -- 2026-12-02

### Level editor
- **Load screen tab** (Level > Load screen, beside Music): how long a single player level's load screen (its 3D load show: the character, the camera shots) plays at least, so its animation is seen through -- the game ends it the moment the level has loaded, or skips it on a quick load. "One round of its shots" sets the time its camera shots take; 0 = as the game does it. The level always waits for its own loading too, and the character's end animation and the level's cutscene follow as before. Single player levels only (Showdown maps keep theirs). The PS2 reads it with a new Script Hook, Load screen time (MinLoadTime in the level's .lsh; checked in PCSX2: Bear Mountain's Shadow Wolf screen held 40 s, then his end animation and the cutscene); the Xbox recomp gets the seconds in rdrstudio_hooks.cfg.

### Fixes
- Level > Music: opening the tab hid the Level row of tabs (only clicking "Level" brought it back).

## 2.4.3 -- 2026-12-01

### Fixes
- App setup: **Choose folder…** for the Xbox recomp (and the Xbox game files) said "Choosing a folder needs the Studio app" in the session that began with first-time setup (restarting the app made it work).

## 2.4.2 -- 2026-11-30

### Level editor
- **Music tab** (Level > Music, beside Textures): a level's songs. Pick a music stream for each cue (a Showdown map's song and its end; a story level's waves), ▶ to hear it, and set its volume. A cue the game picks at random from several songs (Coliseum's Showdown song is one of three) shows each of them. The game reads a sound list from SWAT.DAT when SWAT.DAT has it (a level's own copy is then never read), so a New .dat level gets a sound set of its own the first time its songs change: a free sound number, copies of its sound lists and its bank on both consoles (sound memory stays the same), its own songs (checked in PCSX2: the mansion loaded with its own Showdown song in the game's music table). A stock level's list is SWAT.DAT's, shared by every level of its number, and the tab says so. **Main menu (FRONT)** lists the menu's songs (snd_99.csv, its PS2 and Xbox rows), changed in SWAT.DAT and FRONT.DAT alike. Works with Game: PS2 or Xbox.
- **New level asks for the level's files**: after "+ New level…" makes a blank level, pick the files the Blender add-on exported (files or their folder) and they go into the level's .dat folder -- for a Showdown map one set for 2 players and one for 4 (or the 2-player files for both). An export made under another level's name is renamed to the new one (inside its text files too); a PS2-only export gets its Xbox level bundle made from it. No more dropping files into the .dat folders in the Data Editor.
- **Collision .obj lines up with the Blender add-on's level**: the export is laid out as the add-on lays a level out, so File > Import > Wavefront puts it right on the level (it came in turned half round). "Game space" is still there, to line up with the Studio's own level .obj. An import reads the layout the file says; a file saved from Blender (comments gone) is read in the layout that lines up with the level's collision, and each object takes the flags and collision file of the level's node of its name.
- **Floors facing down made two-sided on import**: the game stands on a collision face only from its front, so a new floor whose face looks down is walked through (the player slides or falls). The import names such faces and offers to make them face both ways -- the face kept, plus a copy facing up. The level's own ceilings and undersides are left alone. Checked in game on the mansion.

### Fixes
- **A level too big for the PS2's memory is always made smaller**: the PS2 game loads a level bundle into its 19.6 MB main heap with the characters and the rest; the mansion's 8.96 MB bundle ran it out while the characters loaded ("FATAL: Heap overrun", found in PCSX2) -- the endless loading screen. Sync to PS2 now makes the textures of a bundle over 8 MB half size (a quarter if that is not enough) even when "keep full size" was chosen. With half-size textures the mansion loads and plays on the PS2 (checked in PCSX2, 2.5 MB of memory to spare).
- Animation viewer (and the archive list) on an archive a .dat folder adds files to -- SWAT.DAT with a new character -- failed with "'_SideEntry' object has no attribute 'headroom'", on both consoles.
- New level's files: an export's copies of its base level's boxes, lines and AI files (the add-on writes Ranch's) no longer replace the blank template's -- the level starts with only its spawns.
- Collision of a level whose PS2 bundle is New .dat's placeholder beside the add-on's Xbox one: export finds it, an import keeps the Xbox numbers for both games, and an import that fails changes nothing (it had left the level with no collision).

### Audio (Media > Audio)
- **Replace a voice or music stream** ("replace" beside each stream): opens the loop editor on the stream -- its rate, channels and loop to start from, a **Volume** slider with **Normalize**, the loop start and end -- and puts the result in the stream's place (it has to fit; lower the rate if not). With Game: Xbox picked it replaces the Xbox game's stream -- Sync to Xbox writes it into stream0-4.dat -- and the PS2 gets it too when it has room. A stream replaced on the PS2 now reaches the Xbox as well, and a replaced stream plays replaced in the Studio.
- **Loop editor (Create a stream)**: the playhead follows the music while it plays (it stopped after a restart); a click moves the music there; Volume / Normalize.
- **Sound memory check before a PS2 build**: Sync to PS2 / Build warns when a level's sound banks no longer fit its sound memory (whatever changed them) -- the banks a level loads share it, so two that each fit can be too much together. Such a level may not load.

## 2.4.1 -- 2026-11-30

### Level editor
- **Collision as .obj**: export a level's collision by itself (one object per collision node, in game space, lined up with the whole-level .obj export) and import an .obj back as the level's collision -- replacing it, or added to it. An exported file keeps each node's flags (bullet-only walls, single-flag nodes) and the collision file it lives in, so editing the shapes in Blender changes nothing else; any other .obj comes in as solid collision. Warns when the PS2 may not have room. Checked: perfnew exported, edited and imported back.

### Audio (Media > Audio)
- **Each console's own sounds**: with Game: Xbox picked, Sound effects lists the Xbox game's own banks (with the three only it has) and their sounds by their Xbox names, each with its PS2 match; Voices & music reads the Xbox's streams (stream0-4.dat). Switching consoles reloads both.
- **PS2 sounds on the Xbox**: "ps2" on an Xbox sound puts a PS2 game sound in its place (the paired one marked), "replace" puts a WAV there -- written to the mod's own copy of the Xbox bank (the game's sound data is kept as it is; the new sound goes on its end). On the PS2 side each sound keeps its "xbox" link.
- The mass "Xbox sounds → PS2" button is gone (it copied the Sony banks the Xbox never plays).

### Fixes
- Undo no longer removes the mod's (empty) Master folder.

## 2.4.0 -- 2026-11-30

### Xbox sounds on the PS2 (Media > Audio)
- **The Xbox game's own sound banks** are read: its sounds are a different set from the Sony banks it also ships (which the Xbox never plays), decoded from Xbox ADPCM and named from the game's own lists.
- **"xbox" on any PS2 sound**: hear the Xbox bank's sounds (stereo pairs as one) and put one in that sound's place, made mono and fitted -- the Xbox Scorpion revolver plays on the PS2 (checked in game).
- **Xbox weapon sounds…** (and **Xbox versions of this bank…** on any bank): every PS2 sound paired with its Xbox one by the game's own sound table (each snd_<n>.csv lists the PS2's and the Xbox's keys), ▶ PS2 / ▶ Xbox to compare, the ones the Xbox recorded anew ticked.
- **Fit the game's own bank size** (the default): the PS2 keeps a level's sound banks together in its 2 MB of sound memory and the game's own banks fill it (Ranch to the last byte), so the picked sounds share the bytes the bank already has and the bank is never bigger than the game's own -- all 60 Xbox weapon sounds in, the Sheriff's Office loads (checked in game; with them at full rate it did not). Growing a bank is still offered, with a warning naming the fullest level.
- **Sync to PS2** beside **Xbox sounds → PS2**.

### Fixes
- banks.dat and streams.dat are rebuilt with plain names, as the game ships them: rebuilt with packed names the PS2 game hung loading into the main menu.
- Undo of a file put there by Sync (or an edit from before this session) goes back to your mod's copy, not to the game's original -- it no longer takes your version out of the mod.
- Media > Audio lists and plays the mod's copy of a bank, so a second change builds on the first.

## 2.3.0 -- 2026-11-29

### PS2 and Xbox side by side
- **Edit one console at a time**: with Game: Xbox picked, your edits go into the mod only -- the PS2 disc is not touched, so PCSX2 can stay open. The header shows **Sync to PS2** (or **Sync to Xbox**) to bring the other console up to date.
- PS2 changes are allowed while PCSX2 is running **another game**; only a PCSX2 running Red Dead Revolver's working disc blocks them.
- **Data Editor per console**: each console's own files and base rows; **Match to the other console** for any file; an edit to an Xbox file remakes its PS2 copy.
- **+PS2** on Coliseum in the Data Editor: the Xbox-only Showdown map (both halves) is converted for the PS2 and shown in the PS2 Showdown menu -- checked in game.
- **Xbox levels made to fit the PS2**: back-to-back triangle copies (the Xbox's two-sided walls) are left out and collision is trimmed to the PS2's budget (floors first) -- a full-detail Xbox level that hung the PS2 now loads. A placeholder PS2 bundle with no models is replaced by the converted level.
- **Levels too big for the PS2** get a yellow warning sign (PS2 picked), and Sync to PS2 asks: make the textures half size, keep full size, or keep all full size and don't ask again (Data Editor > Settings asks again).
- **Copy button icons to the other console**: the PS2's face-button icons on the Xbox, or the Xbox's on the PS2, in every archive.

### Flash screens (.pck / .xck)
- **Xbox screens** shown and edited: their pictures (DXT and font atlases) decoded, timelines and colours read right (pages were black); text edits made to one console's copy are made to the other's.
- **Match all screens to the other console**: texts, pictures or both, every screen at once.
- **Fill fonts** on Xbox screens too (and in "Fill fonts in all screens").
- **Import image** on Xbox screens.
- **+ Add a line** to a text (Pages view and Text view): in its font, size and colour, one line spacing down, lined up as the text is.
- **Opacity** for a selected picture or text.
- A text picked in the tree shows its lines to edit.

### Characters
- **Add Character** from a loose model: a .mod or .xmod with its textures (the Workbench's Xbox copies) is built into a bundle; a model already in the target's space is left as it is.
- **Hats and faces**: **⇄ change** to another character's (its textures with it; a face brings its expressions), and **✥ move** in 3D -- drag arrows on the part in the preview or type centimetres; a moved face's expressions move with it -- checked in game.
- Edit the model: body parts download as OBJ (the body comes in whole as an .rsc); hats and faces can also be imported back.
- **Alternate looks for players 2-4**: working on the Xbox (alternates named as the recomp looks them up) and on the PS2 again (a code mod's memory clash fixed; alternates too big for the PS2's video memory made 128 x 128 for the PS2 only).

### Showdown
- Lineup 2's own background shows on the Xbox.
- Showdown 2 and 4 edits are made to both halves; Blank template keeps only the spawns.
- The Showdown editor's select screen drew an error ("dict has no lower") -- fixed.

### Level editor
- **Auto nav**: avoid cliffs steeper than an angle you set (the angle now does what it says).
- A new level with an Xbox bundle dropped in shows its models in the viewer.

### Fixes
- The Load dialog always saves your current files first.
- Sync to PS2 no longer stops on a folder holding only Xbox files ("an archive with no entries has no valid TOC").
- Code mods are checked address by address for overlaps.

## 2.2.0 -- 2026-11-24

### Level editor
- **Collision editor**: add shapes (box, ramp, wall ... or draw your own outline: Shift+click points, Ctrl+click to join), edit a shell's corners (any number of points) or its faces (select, move, turn, scale, delete), remove a shell; box select (B) and Ctrl+click to edit several at once; G / R / Shift+S / T keys and a mode box; Ctrl+Z for every collision edit. Collision is written for both games (the PS2 .rsc and the Xbox .xrsc, each at its own chunk numbers).
- **Auto-generate collision** from the level's models at any time -- it skips models that have collision already.
- **Import models** into a level: .obj, .glb, .rsc, .xrsc, .mod, .xmod -- with their textures, and collision made from them.
- **Library**: every asset listed before searching; a level filter; "N maps" lists every map an asset is in, each copy placed by its own button ("Place this") and previewed in the Inspector on hover (each map's model and textures can differ). Models from other levels are copied into the level with their textures.
- **Placed models move, turn and scale with their collision**: the collision is rebuilt from the model as it now stands, as the Blender add-on builds level collision (corners welded, cut into pieces of at most 2,500 faces) -- checked in game. Copies of a model are separate objects (moving one moved them all).
- **Delete** a selection in one step (one Ctrl+Z); a model with its own collision asks whether its collision goes too; a deleted model's chunk is emptied so it is not left drawn. The last spawn point of each player count is kept (the game needs one).
- **AI nav paths generated** over the walkable ground (lines meeting at their ends, as the game's own), and the level's **AI nav graph** (lvl_<name>_nav.rsc) made again with them -- a level kept its template's graph and froze the moment the AI started. Every build also checks the graph against the paths.
- Objects list: **Shift+click selects a range**, Ctrl+click adds or takes away one. **Number pad Del/.** frames the selection (it never deletes).
- Flying: G / R / Shift+S / T do nothing while a mouse button is held, while you fly, or on key repeat; Shift+S on its own switches to Scale without moving the camera, and keys held when a button goes down start flying at once.
- "Edit both Multiplayer level variants": an edit to one half of a Showdown map is made to the other when the two are the same.

### New levels
- **New .dat: Blank template** (no mesh, no collision, its spawns to start) or the whole map; the level gets its Xbox bundle (lvl_<name>.xrsc) beside the PS2 one, and the editor keeps both -- the PS2 build packs the .rsc, the Xbox build the .xrsc.
- **"+ New level…"** above the level list; levels kept in the mods folder open and edit in the 3D editor like the game's own.
- **Data Editor: Delete .dat…** -- a level made by New .dat goes whole (both halves, its menu row, thumbnail and unlock) and comes off the working disc if it was built.

### Xbox
- Crashes loading a new level on the Xbox fixed: zone numbers written as 0, AI-room records with no room (placeholder rooms added in the build), a sneak-box count with no boxes (made to match in the build), and the nav graph above.
- **Xbox saves in the save editor**: the recomp's swat.sav (hdd\E\UDATA\5454001a\...) opened and edited like a PS2 card, and signed again on writing (the game skips a save whose signature does not match) -- checked in game.
- Xbox set-up asks for a backup of the game files at once, and can use a backup you have already.

### Data Editor and saving your work
- **New Mod…**: start a mod from scratch under a name -- your current files saved first, both games put back to the base game, an empty Saved Mod made the current one.
- **Reset to stock** asks what happens to your mod: kept and built again, or saved first under a name of your own (with or without the new .dat files), or not saved. Saved Mods are listed newest first, with the levels each holds.
- Undo is all-or-nothing, refuses rather than put back a file changed outside the Studio, and survives the disc being reopened (the step counter and the files' earlier copies were lost there).

### Also in 2.2.0 (worked on since 2.1.0)

- The Xbox build gives a new level whose .lvl lists no lines or boxes its base map's (the Xbox crashed loading a level with none).
- Collision written by the Studio stores triangles as the game does (four corners, the fourth repeating corner 0 -- an unused fourth slot was read as a corner past the end of the points) and concave four-corner faces as two triangles.
- **New levels imported for the Xbox only show in the 3D level editor**: a .dat folder with lvl_<name>.xrsc and no .rsc is listed and shown from a PS2 copy made in the cache (the mods folder is left as it is). With Game: Xbox picked, a level that has both bundles is shown from its .xrsc (the full Xbox level); switching games reloads the open levels.
- **Xbox: a level exported for both games is the mod's own on the Xbox** (it crashed loading, "datResourceHeader::Translate - Expected BND0"): an old "made by the Studio" stamp on the level's .rsc had the Xbox build convert the PS2 level over the mod's .xrsc; a stamp older than the Xbox file no longer counts. A bound file packed for the Xbox gets the chunk numbers that name collision in the level bundle that goes with it.
- **Nothing is converted on the way in**: Xbox and PS2 files dropped into the Data Editor (files, folders, .zip, .dat, from the Workbench) are kept exactly as given, each for its own game, with no conversion window and no alert. The PS2 build makes a PS2 copy of an Xbox file only where the mod has no PS2 file of its own (the background conversion on every page refresh is gone).
- **A level's .rsc and .xrsc dropped in are both kept**, each for its own game: dropping an Xbox level folder no longer swaps its .xrsc for a PS2 copy (it never reached the folder, and the Xbox build converted the PS2 .rsc instead). An Xbox file gets a PS2 copy only where the mod has no PS2 file of its own.
- **PS2 levels converted for the Xbox no longer spike**: the meshes (triangle lists) were written as one strip, joining corners of different triangles. A brand-new level (no level of the game is its base) is converted chunk by chunk instead of as an edit of a stock level. Earlier conversions are not reused; the Xbox build rebuilds the modded archives once.
- PS2 level meshes converted from the Xbox: a triangle whose texture repeats past the PS2's range (-8 to 8) is moved by whole repeats into it instead of being clamped (smeared textures). New level collision is written with bigger octree leaves (about half the bytes).
- Data Editor: **All files shown** (beside the summary) lists every file of the selected .dat, the game's own too, with the status **Base**; double-click a Base file to copy it into the mods folder to edit.
- The Xbox build used a stale "made by the Studio" stamp on a level's .rsc and converted it again over the mod's own .xrsc; a stamp now counts only while the file is the very one the Studio wrote, and an .xrsc as new as its .rsc is always used.
- **A level's own .rsc and .xrsc are both kept** (the Blender add-on's export for both games): neither is made from the other -- the PS2 build uses the .rsc, the Xbox build the .xrsc. The Xbox build no longer converts a new level archive that brings its own .xrsc (it remade the level from Ranch's and wrote over the mod's bundle: broken geometry), and nothing it converts replaces a file the mod gives for the Xbox.
- Build is greyed out when there is nothing new to build for the game picked (its own build record; for the Xbox also the working disc's edits since its last build).
- Reset to stock: "Keep my mod and build it again into the reset game" (on by default) -- the game's own files come back and the mod is rebuilt into them; unticked, the mod files are kept as a Saved Mod and taken out, as before. The Xbox reset forgets its build record, so everything is built again.
- A Blender level export inside a level .dat is found at any depth (an export for both games: its PS2 and Xbox folders).
- The Data Editor's statuses (Built / changed / new) follow the Game picker at once: each game's own (switching to Xbox kept showing the PS2 build's "Built").
- Reset to stock: **Both** (PS2 and Xbox, each rebuilt after). The levels list no longer shows the new level archives the Studio's own Xbox build wrote as custom Xbox levels (they stayed listed after a PS2 reset).
- A level export in a folder of any name (renamed lvl_mantomb2 with lvl_manstomb2's files in it) is found too: the level is the bundle's inside.
- **Build (Xbox) makes new level archives whole**: a .dat folder's subfolders' files go at the archive's top (as on the PS2), and a new level archive gets the Xbox game's own base files (a Showdown half: what every Xbox Showdown map of its player count shares and Ranch's others; a single player level: the saloon's), renamed, its own files kept. It had only the export's files, in their folder, and the game stopped: "lvl_<name>.lvl doesn't exist".
- **A Blender level export put into a level .dat under another name is that .dat's level**: its folder pasted in (mantomb2.dat/lvl_manstomb2/...) or its files loose, the files are renamed to the .dat's level name (inside the text files too) over the base's, at import and before every Build. Pasted as it was, the export was never loaded and the map stayed Ranch.
- **Reset to stock rebuilds by itself** (PS2 or Xbox), so the Studio's own changes (Script Hooks ...) are back in the reset game.
- Fixed: Build (Xbox) stopped with 'lvls_m2/colseum2.dat' when the mod has files for an archive only the Xbox game has (Coliseum).
- **Importing a new level completes its .dat** (a Blender add-on export, or any .dat folder the disc has not with its lvl_<name>.rsc): a Showdown half gets the files every stock Showdown map of its player count shares, Ranch's other files and any of Ranch's level files the export did not make (renamed, its geometry, zones and collision left out), and with both halves in the map's menu row, unlock and thumbnail; a single player level gets everything saloon.dat has (the unused, bare level), renamed. The level's own files are never replaced, the sound setup is renamed with it (snd_cfg_<level>.csv), and the finished .dat folder is copied to the Workbench (Levels) to share. A folder named lvl_<name> (the add-on's) imports as <name>.dat.

## 2.1.0 -- 2026-11-17

- **Build (Xbox) builds into the Xbox game's own files**, as the PS2 build builds the working disc: each changed archive of the recomp's game files (assets) is rebuilt from its unedited copy ("unedited assets", backed up the first time) with the mod's files in it, laid out as the game's own (each file stored or compressed as the original's -- the Flash screens are read as stored, no file across a sector). An archive no longer edited goes back to its unedited copy; Reset to stock (Xbox) puts them all back.
- **Builds do only what changed**: the working disc is compared with the stock disc only where an archive changed since the last build (a CRC per archive), an archive whose result is the same is not written again, and Play on the Xbox builds first, then starts the game.
- **Converted files** (Workbench > Converted files > To Xbox / To PS2): every file a build makes the other game's is kept there and used again the next time the same input comes up, so each is converted once. A PS2 file that is the PS2 game's own (in any archive) becomes the Xbox game's own file of that name, unconverted (a conversion would lose what only the Xbox's has: a character's face morphs).
- **Replace All Characters** (Creatures): every humanoid character becomes a copy of one character -- its .cr points at that character's model and skeleton (also when ".cr" is unticked), its model, face, skeleton and LOD files go into every archive that loads a replaced character, and the skins (<model>01-04), the Showdown pictures (mp_ / ui_mphoto_) and the ticked character files (.cr .swt .msd .dam .hot .sphs .rep .ars .tail .acc) are copied. Humanoid: every standard joint, in any order (the women included; animals left alone); male / female (.swt Male) stays each character's own; a coattail or accessory file naming bones the new skeleton has not is emptied. It writes to the mods folder (an earlier run's files taken out first), so Build puts it in either game. Replaces "Replace model (.rsc / .xrsc)".
- **Script Hooks tab** (beside My mod): the code the Studio puts into the games, each on or off per game -- the trainer (Noclip, Freeze World, Camera Lock, Slow-Mo on the PS2 / Free Cam on the Xbox, by controller combos) and the unlock of maps and characters mods add (now on the PS2 too). The trainer's controls are mapped there (PS2 button names with the Xbox's beside them, or pressed on a controller). The second lineup, its background, own textures for players 2-4 and Coliseum on the PS2 are always on.
- **Players 2-4's own textures work on the Xbox**: the recomp draws the creature with its model's materials and each texture's alternate (the draw that binds one texture for every part is sub_00274090).
- **Logic > Missions**: the bottom half is the mission's level enemy roster (.enm) -- every enemy, and its behaviour .tbl, weapons, drops, skin and the rest in the same editor as the 3D editor's, Apply beside the enemy count.
- **Stats > Weapons & stats > Weapon model**: Export .mod / Export .xmod, and Import .mod / .xmod (an Xbox model made the PS2's), checked against the space of every copy first.
- Xbox game crashes fixed on the way: a character's tail / accessory naming bones its skeleton has not, a converted character bundle without its face morphs, a rebuilt archive with its Flash screens compressed.

### Also in 2.1.0 (worked on since 2.0.0)

- **Xbox text formats convert for the PS2**: .xfilm, .xhud, .xlsh, .xshadows, .xmmb, .xflares, .xrain (read from every file of each type on both discs: the same syntax and key order, values tuned per platform). An edited one is merged BY KEY onto the PS2 game's own file (the mod's changes placed, the PS2's tuning kept: 124 test edits); an Xbox-only one keeps everything but the keys the PS2 never reads (.xshadows' ShadowAlpha / ShadowBase, .xrain's Lightning_Flash_*). Converted on their own, with a level, and in whole-mod conversions.
- Xbox level textures in the 8-bit formats without a palette (A8, L8 -- the levels' sun00 glow) are read and converted (they were left in the Xbox's format; converted Xbox Ranch hung loading). Fixed in every copy of the format reader. Animated level objects (SKE0 / SAN0) are the PS2's data plus the Xbox's padding: kept as they are.
- Data Editor: the Xbox game's own levels the PS2 disc has not (Coliseum: lvls_m2/colseum2.dat, lvls_m4/colseum4.dat) are base game folders, "(Xbox game)", whether a mod has their files yet or not.
- The Xbox build carries the Studio's edits from the working disc (checked end to end: an edit to srd.swt came out in the recomp's mods folder), and now puts the queued ones -- edits that did not fit their place, waiting for a rebuild -- on the working disc first, whichever Build starts it.
- **Reset to stock knows both games.** With no Xbox backup it is the PS2 reset, as before. With the unedited Xbox game files backed up ("unedited assets"), it asks which: PS2 (the working disc copied again from the stock disc) or Xbox (the recomp's game files put back as the backup has them -- a changed file copied back, contents compared; one the backup has not to the Recycle Bin -- and the Studio's folder taken out of the recomp's mods folder). Either way the Data Editor's mod files are kept as a Saved Mod and emptied.
- Add to Showdown: the name shown can be two lines, stacked (as the game's own "Pig" over Josh): a second line field under the first.
- **Players 2-4's per-texture alternate looks on the Xbox.** The Xbox build names each alternate after the texture it replaces (gbw02_vest.png.xtex, from the Showdown editor's gbw02_<k>.tex: k = the texture's place in the order the model's parts use them); the recomp's new alttex hook (RDR-XBERecomp src/game/alttex.cpp: the creature's alternate lookup 0x1EB3D0 and its draw 0x96DB0) looks each texture of the model up by that name when the game finds no single alternate, and draws the creature with those swapped in -- the textures with none stay the model's own.
- App setup (Settings): Xbox recomp -- the folder with the recomp's RDR.exe, and its game files (the Xbox side's working disc) -- each chosen in the system's folder dialog.
- Data Editor with Game: Xbox: a file's built / changed / new is against the last Xbox build (it keeps its own record), so building for the Xbox clears them; the PS2 build keeps its own.
- The Xbox build says what it cannot carry yet instead of writing it where the game never looks: Flash screens (.pck -- the Xbox's are .xck, the same objects at Xbox addresses with its own picture formats).
- Game: PS2 is blue over the theme's accent (Xbox green).
- Fixed: declining the Xbox backup closed the app (the window's own confirm dialog). It is asked in the page now -- Back up now / Not now / Don't ask again (only that one is remembered) -- and so is the recomp's place.
- The first time the Xbox game is edited (Game: Xbox), the Studio asks to back up its game files: the recomp's assets copied as they are to "unedited assets" beside them (a job, its progress in the log bar), which becomes the unedited Xbox game the Studio compares against when none is set. Declined once, it is not asked again.
- The recomp's state (RDR.exe ready / running) is in the status bar where PCSX2's is on the PS2 side; Game: PS2 is blue, Game: Xbox green. The Xbox side's levels are named as the game's own (COLSEUM2, COLSEUM4).
- Levels > Export whole level: Format -- the 3D model set as before, or the level's own files for the PS2 (.rsc, .znes ...) or made the Xbox's (.xrsc, .xznes ...), zipped. An Xbox level the PS2 disc has not (Coliseum) exports the Xbox game's own files (the mod's where it has them); a level of both games is converted as the Xbox build converts it (unchanged files: the Xbox game's own).
- **The Studio reads the levels of both games.** The Xbox game's own levels the PS2 disc has not (Coliseum) are listed with the game's Showdown maps (Showdown 2P / 4P), from the mods folder when a mod has them, else read from the Xbox side and made the PS2's in the cache (as an import does: about a second, once); levels only the recomp's game files have (an older tool's maps) are listed as custom (M, Xbox).
- Settings: Xbox working disc -- the recomp's game files (its assets folder, by default beside RDR.exe), and the recomp's RDR.exe.
- Showdown editor: the full portrait is placed in its 128 x 256 frame by hand -- a new picture opens the placer (drag it into place, the mouse wheel sizes it), and Adjust in its frame… does the same with the one it has.
- Build (top bar) says which game it builds for -- Build (PS2) / Build (Xbox) -- and is always there (PS2: the queued Studio changes and the Data Editor's build into the PS2 game). The Data Editor's button is Build into the PS2 game / Build into the Xbox game.
- Levels: a new level in the Data Editor's mods folder that the working disc does not have yet -- an imported Xbox level like Coliseum (the Xbox game has it, the PS2 disc not), or a New .dat map before its first Build -- is listed with the others ("(M, mods folder)") and opens from its folder, so a mod made on the Xbox side shows its Coliseum on either side. A Build puts it on the disc, where it is edited like the others.
- Showdown editor: the pictures are called Full portrait (ui_mphoto_) and Mugshot (mp_), in Add to Showdown too, and Add to Showdown has Edit… for a character already in Showdown (the Showdown editor opened on it).
- **Build (top bar, beside Play) builds for the game the picker says**: PS2 -- the .dat files queued with Studio changes, then the Data Editor's build into the working disc; Xbox -- those queued files first (so the Xbox build sees them), then Build into the Xbox game. No more full-screen wait: the build runs behind the app, its progress in the log bar at the bottom, a green Done! when it finishes. Meanwhile everything can be looked at but nothing changed: write buttons are greyed out and requests that would change something are refused ("A build is running") until it is done -- the Data Editor's own Build too.
- Showdown editor: Pictures -- change the select screen photo (ui_mphoto_) and the portrait (mp_, which the end-of-match mugshot is made from at the next Build), each with its transparency; the photo can take the other photos' colouring. The portrait's "Colour like the other portraits" is gone (Add to Showdown too).
- **Fixed: PS2 characters converted for the Xbox had holes.** A PS2 mesh's strips read back with about a sixth of their triangles wound the other way (the PS2 draws them anyway); the Xbox culls back faces, so they vanished (gbw: 24% of 14,062). Every triangle is now turned to face the way its normals do when a model goes to the Xbox (modconvert.face_out; gbw 0%, as the shipped characters).
- Fixed: the Xbox build wrote a file twice when the mods folder keeps it in a subfolder of its .dat folder (swat.dat/gbw/...): the working disc's copy (the PS2 build puts subfolders' files at the archive's top) was converted again and, being shallower, took over.
- Add to Showdown: "Versus tuning from" lists every Showdown character, alphabetically by name (Red included); one on another skeleton is marked, and the best skeleton match is still the default.
- Add to Showdown: the voice line's "A stream of the game's" has Browse streams…: search the streams by name or by what is said, listen, and Use one.
- The Data Editor's status bar (status line, Cancel, Log) is under every tab now, and its "Game: PS2" is the PS2 / Xbox picker (it replaces the status-bar switch). A running build's status keeps updating on other tabs.
- Media > Cutscenes is called Videos/Pictures.
- Body & Rig edits .swt too: every field of the SWAT creature type (557 in a typical file), the Creatures tab's 40 first in their groups, the rest grouped by name.
- Logic > Cast > Behaviour tables lists every table (SWAT.DAT's 2,705; it stopped at 400).
- Deleting asks Recycle Bin or Delete permanently (Data Editor Remove, Delete new files, Workbench Remove, saved Mods). Data Editor Remove used to delete outright although it said Recycle Bin.
- **The PS2 / Xbox switch (now the Game picker in the status bar).** One mod, both games: on Xbox, the Data Editor's Build makes the mod the Xbox's files and writes them into the recomp's mods\RDR Modding Studio folder (the Studio's own, written again each build; nothing else in mods is touched), and Play starts the recomp's RDR.exe (found at Desktop\RDR.exe, or asked for). File by file (rdrstudio/xboxmode.py): an Xbox file the mod brought in goes as it is unless its PS2 copy was edited after the Studio made it (the Studio now stamps every PS2 copy it makes from an Xbox file); a PS2 file that is only the PS2 game's own (or the base map's filler in a new archive) is left out; everything else goes through the converter (textures, models, bundles, levels, text merged over the Xbox's own); a result the same as the Xbox game's file is left out. Edits the Studio's other editors made on the working disc go too (the mod pack's comparison with the stock disc). The recomp matches loose files by name, so a level archive with a file other archives also have (each level's data.plyr: the same in all 64) goes as a whole archive, as does an archive the Xbox game has not.
- Reading many files from one archive is much faster: an archive's table is parsed once while it is among the last eight read (ps2build.read_entry; the Xbox build went from 89 s to 11 s).
- **Converted Xbox levels play their own sounds and music.** A level's sounds are its snd_cfg_<level>.csv (SndBegin N: bank snd_N in banks.dat) and its lists snd_N / snd_<N+98> (ambience streams) / snd_<N+99> (music streams). Every bank an Xbox level carries as .xbd / .xhd is in the PS2's banks.dat but three (snd_5900 / 6000 / 6100: shernit, ghost, coach), which the Xbox's own banks.dat holds in the PS2's format; every stream the lists name is in the PS2's streams.dat; the PS2's swat.dat even keeps Coliseum's whole setup. A converted new level now gets the PS2 disc's copy of its sound files (or its own when the mod edited them), a missing bank copied from the Xbox reference into banks.dat; only a bank on neither disc falls back to the base map's sounds. Coliseum: its own bank 4900, ambience and music (FreakShow, RdwlfMineB, Bullseye) instead of Ranch's.
- Xbox music and speech streams: the Xbox's stream0-4.dat hold the same 8,361 .stm files as the PS2's streams.dat, byte for byte. An imported stream0-4.dat now goes into streams.dat (its edited streams kept, the rest left out as the disc's).
- Xbox banks.dat's .hd / .bd are Sony's own format (IECS headers, PS-ADPCM): the same-name ones are like any other same-format file. .xalpha (the Xbox renderer's alpha-test settings for vegetation zones) has no PS2 counterpart and no code reading it: noted, never packed.
- **Xbox mods: files both games have under the same name.** Every such pair on the two discs (531: .cam .arfx .plyr .csv .bnds .swui .nav .actb .stateb .strtbl ...) is the same format with values tuned per platform; an Xbox .dat's EDITED copy now gets its changes laid over the PS2 game's own, key by key (modconvert.same_name_to_ps2), instead of bringing the Xbox's tuning along. With no Xbox reference set, the only keys no PS2 file uses are taken out (.plyr's second gun-aim ramp, four .arfx keys, .veh StartRail). Binary ones are kept as they are.
- **Xbox mods of a shared level keep the level whole.** When an imported Xbox .dat edits a level's geometry (lvl_<name>.xrsc), every file of that level's place stays the Xbox's, unedited ones and ones identical to the disc too: its zone, nav and bound files match the Xbox's chunk numbers, which the converted bundle keeps (PS2 Ranch's differ by up to 5). Bound files of a converted level take the Xbox field (325 of the PS2 disc's 4,039 bound references differ: train, traingoo, saloon).
- **Converted Xbox levels get their ground and wall shadows.** An Xbox level mesh can carry a second texture layer, a baked shadow map on its second UVs (Ranch's ground: ranch_GRNDshadow2, the barn: ranch_BSshadow), drawn in one pass. The PS2 cannot, so its own files have a copy of each such mesh drawn over it (zone node <name>_2p_NN): every triangle black, the layered ones textured with the shadow map on their second UVs (material colour 0.8), the rest untextured. The converter now makes these second-pass meshes (added at the end of the bundle, so every other chunk keeps its number) and their zone nodes. Converted Xbox Ranch gets the same three PS2 Ranch has (UVs equal to within 0.01). ps2rsc.mod0 gained `diffuse=` (a colour block per material), in every copy.
- Xbox levels converted by an older version are converted again by the next build (modconvert.level_outdated: animated meshes written static, shadow layers with no second pass). A PS2 bundle of the level's own is never touched.
- **Converted Xbox levels keep the PS2's shadows and shading.** The PS2 bakes its shading and shadows into the level meshes' vertex colours; the Xbox's copies are flatter (lit at run time: on Ranch 8% of the corners are near black on the PS2, 0.93 on the Xbox). When the PS2 disc has the level, each converted mesh is paired with its PS2 twin and every triangle the PS2 has takes the PS2's colours (Ranch: 9,216 of 9,216); a mod's new or moved triangles keep the Xbox's. Textures in a format both games share (all but DXT1/3/5: 1,417 .xtex/.tex pairs byte-identical) are now copied as they are, not re-encoded to 256 colours (the levels' shadow boxes came out changed).
- **Fixed: converted Xbox levels with animated objects black-screened after Start** (Ranch's windmill blades, doors, the train ...). Their meshes are skinned (MOD0 bone count > 0) and were written as static level meshes. They are now written as skinned PS2 meshes, in world space with float positions and the skeleton's full bone count, as the PS2's own are: all 80 in the 28 Xbox level bundles convert to the PS2 disc's own geometry exactly (ps2rsc.mod0 gained `floats=`, in every copy).
- **Importing a .dat the mods folder has already** (dragged from Explorer or the Workbench) asks: Replace (the old folder's files to the Recycle Bin, then the new .dat's) or Merge (the new files over the old, files only the old one has kept) or Cancel.
- Fixed: Restore defaults could list nothing -- it showed the page's last copy of the build record, taken before a build, import or reset; it reads the record afresh when it opens.
- **Import a .dat by dragging it from the Workbench** onto the mods folders (as a .dat dropped from Explorer is: unpacked, placed, Xbox files converted). A name ending in 2 or 4 asks whether it is a Showdown map's half for lvls_m2 / lvls_m4 (else the folder dropped on, or lvls_sng); Explorer drops ask too. A .dat folder of files dragged from the Workbench is still copied as it is.
- **Fixed: converted (and Blender-exported) PS2 levels drew black or as noise.** Two more writer faults, found with a test harness that boots the game in PCSX2 and bisects the level (all meshes emptied: the game drew; meshes 0-2 alone: black): (1) every shipped level texture has 0x00010000 at TEX0 +0x70 (494 of 494; character textures: 0) -- the writer made them the character way, so they drew as noise and the gameplay view stayed black; (2) mesh batches are padded to end 8 bytes past 16 with their REAL length stated (the original padding was right; only its stated 6n + 36 was wrong). Fixed in the Studio's writer and every copy of the add-on's. The build re-converts a level the Xbox converter made before and warns about any lvl_*.rsc the game cannot draw (re-export old Blender levels with the updated add-on). **The Coliseum now plays on the PS2.**
- **Fixed: a converted (or Blender-exported) PS2 level could hang the game while loading.** The game walks a level mesh's batches by the length in each batch's first qword (6n + 36 words; 0x3B05D8 expects the next batch's STMASK there); the level writer padded to 16 bytes from the stream's start instead, so every batch with an even vertex count came out 8 bytes short, the walk lost the rest of the mesh and the game hung reading its vertices (Coliseum: 41 of 130 mesh parts; found from a savestate of the hang, pc 0x3B02F0). Fixed in the Studio's writer and in every copy of the add-on's (installed Blender add-on, RDR-ModTools, the toolkit, the GitHub folders). A level the Xbox converter made before is converted again by the next build, and the build warns about any lvl_*.rsc in the mods folder the game would hang on (re-export it with the updated add-on). The shipped levels pass the same check.
- Faster Xbox imports and conversions: the Xbox game's archives are opened once for the reference comparisons (a Coliseum half: 50 s -> under 1 s).
- **Fixed: The Coliseum never showed on the PS2.** The game's "is this stage available" check (0x131E08) turns lvl_colseum down by name (strcmp, then "not available"), whatever the menu table, unlocks or save say. A new automatic code mod (Coliseum On The PS2: one branch at 0x131E48 made unconditional) is put on by the Data Editor's build when the mods folder has Coliseum's map.
- **Cancel a build** (the Data Editor's status bar): it stops at the next safe point -- between steps, between archives, in the Xbox conversions -- and nothing is written to the working disc. Once it writes the disc the button is greyed: that part finishes.
- The build's log names every automatic code mod it puts on or takes off the executable.
- Fixed: the Studio loaded no data with a freshly imported Xbox map in the mods folder. The Data Editor's folder overview converted every Xbox file inside the page's request (minutes for a whole map); the page asked again and again, the conversions piled up on the same files and every other request waited behind them. The sweep now runs on a thread of its own, one at a time, and an import or a build waits for it instead of racing it.
- Fixed: Convert images opened empty (a script error: its Crop button was used before it was made).
- **Xbox levels convert for the PS2 with no Blender** (Coliseum, a mod of any level, a new map): a level folder holding lvl_<name>.xrsc is converted when it is imported and by every build. Read from the two games' copies of the levels they share: the level's text files are the same on both, the bundles hold the same chunks in the same order with the Xbox's padded (BND0 trimmed by align16(u32@0x80 + 4*ceil(faces/32)), 404 of 470 shipped shells identical; PMT0 the PS2's 64; view/nav as they are), so every chunk keeps its number: meshes and textures encoded for the PS2 (modconvert.convert_level_xonly), zone files given the PS2 field, bound files too. A map the PS2 disc does not have first gets the PS2 base a new map gets (Ranch / the unused saloon: the files every map shares, sound banks, sound setup), its own place left out. Coliseum: 3.3 MB a half (the Blender route made 15-19 MB).
- **The Xbox game as a reference** (Data Editor > Settings > Xbox game): folders of the unedited Xbox game (its .dat files or extracted archives), indexed once. An imported file that is one of the Xbox game's own unedited files is not a mod: left out for an archive the PS2 disc has (its own is used), the PS2 counterpart for a new one (berryliumx_00.xtex -> berrylium_00.tex ...). This also catches Xbox files under PS2 names (banks.dat's Snd_N.bd / .hd are in the Xbox's audio format). Only what a mod changed is converted.
- Importing a .dat with Xbox files converts them at once (the level whole, then every other file), the Xbox files kept.
- Fixed: the Coliseum stage unlock (an "xbox" marker taken off unlockables.csv) only reached the disc at the build after; the mod files are listed again when it is written.
- **Showdown characters' textures at 128 x 128 on the disc, by default** (Showdown editor, a character's Alternate looks: two checkboxes, both on unless unticked): its own model textures and its players 2-4 alternates are made 128 x 128 at most when the build writes the disc (gbw's bundle 812 KB -> 516 KB), to stay inside the PS2's 4 MB of video memory with several custom characters. The mods folder keeps them full size, so unticking puts the full-size ones back at the next build (the options are part of swat.dat's build key). Alternates are now written full size.
- Fixed: per-texture alternates for three players filled the screen with noise -- 18 textures at 256 x 256 ran past the PS2's 4 MB of video memory (the last ones were placed beyond it). Now only changed textures are written and loaded (a missing number keeps the model's own), at 128 x 128 at most; the build removes plain copies and shrinks bigger ones already in the mods folder.
- Fixed: the Data Editor's build left an automatic code mod at an older version when the disc already had one of that name (it compared names only); it now compares the executable it would write with the disc's.
- **Fixed: an added Showdown character was drawn blank as player 2, 3 or 4.** For those players the game loads <model>02 / 03 / 04.tex (0x185340) and draws the WHOLE model with that one texture, skipping its own (0x21CB08 -> 0x3B6528(model, 0, 0)); with no such file it gets the blank default texture. A new automatic code mod (codemods_alttex, added by the Data Editor's build when the mods folder has a character model) drops the blank default, so those players wear the model's own textures. Characters with an alternate are unchanged.
- **Alternate looks for players 2-4, every texture** (Showdown editor, under a character's stats). A model with several textures: a grid of players 2-4 x each texture -- a picture, a recolour (hue / saturation / brightness, previewed) or reset per texture, "Recolour all" per player; each of player 1's textures can be saved as a PNG to paint on. Written as <code>0N_<k>.tex (k = the order the model's parts first use the textures; all of a player's written once any is changed). The alttex code mod (now in caves 0xFA000 / records 0xF6000) loads them when the character is made and draws the model with a part list of its own (both model draws: 0x21CB08, 0x21C790); a single-texture model keeps the game's own <code>0N.tex. Layout read from a savestate of a four-gbw match.
- Showdown editor: the Deadeye field (CharSpecialTable, only the select screen's label) is gone; the special move and melee special list every spmove the game has (55).
- Fixed: end-of-match mugshots were added to mprewards.pck, which the game never loads: the end screen is mprewards_new3.pck ("Rewards_new3", read from a savestate of the screen). The mugshots now go there (its clip is "bossList").
- **Showdown editor, stats**: click a character's photo on the select screen to pick them (no list); their stats underneath -- health, the dodges (Mr Kelly's, Pig Josh's, Dan's), weapons (one or two; the .ars follows), deadeye, special moves, bot brain, damages, and every other value of their .swt.
- **Xbox files are kept**: converting no longer deletes the Xbox originals; their PS2 copies are made beside them (a file that has its PS2 copy is left alone), and the build never packs an Xbox-only file into a PS2 archive.
- Fixed: the end-of-match mugshots still showed squares -- the screen's script copy pointed its code pointer at itself, so the game ran none of it. Fixed, and copies made before are repaired by the next build.
- **Showdown map halves placed by name**: a .dat named <name>2 / <name>_m2 goes to lvls_m2, <name>4 / _m4 to lvls_m4, on import (even dropped on the other folder) and before each build (one already in the wrong folder is moved).
- **End-of-match mugshots for every Showdown character** (mugshots.py): the end screen (swat.dat mprewards.pck)
  finds a player's mugshot by code in two fixed lists and showed a team-coloured square for any code they miss --
  every added character and 13 of the game's own (tcb, gwk, tck, ydr, mon, twg, mom, mdg, shp, msk, mrd, kti, elt).
  Each build now gives every character on the select screen without one its mp_ portrait as its mugshot: the
  screen's first script copied to the end of the file with the codes added, the mugshot clip given a frame per code.
  Nothing in the file moves. Not yet seen at the end of a real match.
- **In-match sounds** in Add to Showdown, beside the voice line: the character's sound set (its .swt
  CreatureSoundSet: voice, injuries, deaths ...) the same as another's, or **a new sound bank copied from another's**
  (the next free number, its rows renumbered, into swat.dat and banks.dat, to change in the Sound tab); and its
  footsteps (StepType).
- **Imported Showdown maps**: the build warns about a map half in the wrong folder (<name>2.dat goes in lvls_m2),
  a level with no geometry (an Xbox level's .xrsc has to be converted in Blender), and Xbox sound banks; and takes
  the "xbox" marker off the map's stage row in unlockables.csv (lvl_colseum), which made the PS2 game skip it.
- The packaged window opens at RDR_WINDOW_POS ("x,y") when it is set (test runs).
- **Showdown editor** (Creatures tab): the character select as it is -- move any character's photo and pointer,
  change its layer or its lineup, change either lineup's background, without adding a character.
- **Play waits for a build**: greyed out while a Data Editor build, a .dat rebuild or a Code Mods build is writing
  the working disc.
- **Fixed: no head shots on an added Showdown character.** Hit zones are <FileNameRender>.hot, the head zone is
  hot11 (186 of the game's 190 .hot files); a character made from Mr Kelly's files has none (mrk.hot), so a head shot
  paid as a body shot. Add to Showdown now adds the game's head zone (Red's) when the character has none and its
  skeleton has a head bone.
- **Second Showdown lineup**: a second page on the Showdown character select. L1 / R1 (any controller) pan
  between the two lineups with the "Move between books" sound. Add to Showdown has a Lineup 1 / Lineup 2 choice;
  the placer shows that lineup's background and characters, and layering works within it. **Change background**
  for either lineup (a picture, cropped, cut into the two 512 x 256 halves the game loads; lineup 2's appears once
  it has a character). A code mod (codemods_lineup.py) that the Data Editor's build puts on the working disc by
  itself while a character is on lineup 2, and takes off when none is; it keeps any other code mods. Seen working
  in PCSX2 on a disc built by the Studio: the lineup built from the file, the pan, the pick limited to the lineup
  shown. Lineup 2 is built once, with the game's own, so switching uses no new memory.
- **Fixed: an added Showdown character never appeared on the select screen.** The screen's list of characters is
  the `<FONTGRIDDATA:y:<code>:0>` lines of postermultiview.swui, not the roster table. Add to Showdown now writes the
  character there too (both copies), with the weapons, special and bot brain of the character its tuning comes from.
  The build warns about a roster character missing from that list.
- **Layer on the select screen**: the game draws the photos in that list's order (later over earlier), so the
  placer's front / back choice now is a layer slider (in front of X, behind Y) drawn live with everyone's photo,
  and both files take the character at that place, in one order.
- **Fixed: every Showdown character said the wrong line on the select screen after adding one.** snd_98.csv
  numbers each character's voice line by its place in the select screen's list, so one put in the middle moved
  everyone after it. The rows are now numbered by the list whenever it changes (and before every build).
  **Voice line** in Add to Showdown: none, the tuning character's, any stream of the game's, or your own .wav /
  .stm (added to streams.dat).
- **Colour like the other photos / portraits**: an option beside the transparency of Add to Showdown's pictures.
  It recolours a picture with the colour gradient and contrast learnt from the game's own 48, keeping its
  transparency.
- **Xbox files in the mods folder are made the PS2's** before every build and whenever the Data Editor lists its
  folders, however they got there. One with a PS2 copy already beside it is deleted instead (a duplicate bundle with
  its exported parts), and the build log lists what was done.
- **Faster Data Editor builds**: an archive is built in memory from its base and the mods, instead of through an
  extracted copy hard linked into a work folder and read back. swat.dat is 47,115 files, so every build touched
  ~190,000 files: about 27 s from source, and around three minutes in the packaged app. Now about 16 s, with the
  same archive out. The Studio's own "no room, rebuild the archive" edits work the same way. The extracted copies
  earlier versions left in data_editor/cache (base_*, one per archive version) are deleted in the background.
- Fixed: a file added from a subfolder of an archive with no folders (swat.dat/gbw/...) went in as gbw/<name>
  although the log said it went in at the top. It goes in at the top now.
- **Xbox files import as the PS2's**: .xtex, .xmod and character .xrsc + .xrnt dropped or picked anywhere (a .dat
  folder, an imported folder or .zip, the Workbench into the mods folder, Add Character, the Showdown pickers) are
  converted with the Data Editor's converter -- textures in the PS2 game's format for that name, with the image
  converter's transparency choices; skinned models moved bone relative with the character's skeleton; bundles rebuilt.
  An Xbox level's files are refused, with how to convert it (Blender: import the .xrsc, export Level as .rsc).
- Dropping a character (its .cr, or a model with no character files) into swat.dat offers to make it a Showdown
  character at once; the Showdown photo and portrait pickers open a crop window fitted to their textures.
- **Showdown select screen**: the character select is a group photo (characterlineup.swui: the town background
  plus every character's ui_mphoto photo laid at its hotspot, back row first; the hotspot is the face the pointer
  goes to). Add to Showdown now places the character there with a **visual placer** (drag the photo, size the
  figure, click the face for the pointer), as a **fresh entry** (all 48 stay) or in place of one (taking its
  hotspot). **New Showdown character...** starts from Add Character (your own model, character files and .tex).
- **Add to Showdown** (Creatures, and a tick box in Add Character): makes a character playable in versus with the
  game's naming worked out for you -- roster code m + its code, its own m<code>.cr with the versus tuning of the
  Showdown character it matches best (same skeleton, then the one it was copied from), the roster and unlock rows,
  its name, and its portraits (mp_<code>.tex, ui_mphoto_<code>.tex) in swat.dat and front.dat.
- **A .tex of another size over one of the game's** opens a crop window, then is made the game's size, format,
  mip count and flags (dropped on a .dat folder or copied from the Workbench).
- **Convert images**: Crop... for every picture and every mode; an **mp photo** preset (ui_mphoto_, 256x128, in
  colour, stored on its side as the game's are); one Ink transparency option with a black / white ink choice.
- The build log warns about a texture that does not match the one it replaces, and about Showdown roster entries
  that break the game's naming.

## 2.0.0

The first release of this fork of [RDR Modding Studio 1.4.0](https://github.com/pop123321pop/rdr-modding-studio).
Everything 1.4.0 does still works. The download is the **Full** edition (every tool, the original's gated ones
included). Details and the measurements behind each change: `05_Docs/RESEARCH/FORK-CHANGES.md`.

**Download:** `RDR-Modding-Studio-2.0.0-full.zip`, unzip anywhere, run `RDR Modding Studio.exe`. Windows, with the
Microsoft Edge WebView2 runtime. You need your own Red Dead Revolver (PS2, USA) disc image; nothing from the game is
included.

### Added

- **Data Editor tab**: a mods folder of loose game files built into the working disc; archives rebuilt (in the
  game's own layout and disc order) when an edit needs more room instead of refusing it; **Build** button; saved
  Mods, Workbench, HUD text editor, image converter; **New .dat** for new story levels and Showdown maps (with their
  menu row, unlock and thumbnail); Add / Delete Character; `.dat` folders exported with a file naming the disc folder
  they belong in, and imported back there.
- **Flash screens (`.pck`)**: drawn as the game draws them, every object in a tree; edit text (no length limit),
  positions, colours, buttons; replace and add pictures of any size; fill fonts that lack letters from the same font
  elsewhere on the disc or a TTF; list and replace a screen's sounds.
- **Audio**: banks and streams organised and named; sounds traced to the right wave; add streams; a **stream
  creator** with a loop editor (shift + click sets the loop).
- **Animation**: *Export animation with current model* (`.glb`), and Export all animations with the current model;
  preferred skeleton / model.
- **Level editor**: a Showdown map's name and sub text.
- **Profiles** in Settings; **New mod** and **Import mod** beside Build & share; Build complete in the log.

### Fixed

- Swizzled 4-bit textures (a third of some levels') drew as noise.
- A Blender BVH round trip came back as a different motion (Blender writes Z-up) and was refused as too big.
- An edited animation did not reach a level that plays its own archive's copy (now every copy is updated).
- A Flash screen font filled with new letters drew garbled in game (texture header upload fields).
- Sounds played the wrong wave (the bank tables' key -> split -> set -> sample -> wave chain).
- Slow launch (Versions diff now cached) and slow Audio tab.
- Files added in a sub-folder of a game `.dat` folder were never found by the game; Showdown maps filed under
  `lvls_sng` were never loaded (both now handled or explained).
- The self-check no longer fails on a working disc that has new levels.

### Changed

- The **Disc** tab group is now **Data Editor**; **Boot test** removed; the Settings window scrolls.
