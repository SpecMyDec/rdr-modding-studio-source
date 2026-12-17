# Changelog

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
