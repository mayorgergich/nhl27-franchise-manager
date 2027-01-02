# Mods

Change how the game plays and looks. Your installed game is never changed.

- [Presets](#presets): gameplay changes you switch on and off
- [Tuning](#tuning-make-your-own-preset): make your own preset
- [Jerseys](#jerseys): see them all, unlock the hidden ones, sort a team's menu
- [Design your own jersey](#design-your-own-jersey): the game's own designs, your colours, your logos
- [Scorebugs](SCOREBUG.md): a guide of their own
- [Headshots](HEADSHOTS.md): a guide of their own; you make them under **Rosters**
- [Files](#files): look into the game's pictures, sounds, videos and tables

Everything here is **for offline play only**. When the next start would go online, the app asks first: play offline, or go online without the changes. That also counts for scorebugs, headshots, new team names and jerseys of your own. On Windows, choose your normal game folder in Faceoff again before you go online. Your own [music](MUSIC.md) can go along.

## Presets

![Presets: two gameplay presets with their switches, and the start of the game](mods-presets.jpg)

1. Open **Mods**, then **PRESETS**, and switch on what you want. Several can be on together.
2. Press **START NHL 27**.
   - **Windows:** Faceoff opens. Press **PLAY** there, and keep this app open until the game runs.
   - **Linux:** the game starts at once.
3. The page shows what Faceoff says it loaded.

Started in another way, the game plays as always.

- Two presets are included: **Bounce only** and **Bouncy puck**. Their values come from SonkuModz, the creator of [HMS (HockeyModdingSuite)](https://github.com/SonkuModz/HockeyModdingSuite), and
  are included with permission.
- When two presets set the same value differently, the page says so.
- **Share:** **EXPORT** saves a preset as one small `.nhl27preset` file with names and numbers, nothing of the game. **IMPORT PRESET** shows what a file changes before you add it, and adds it switched off.
- **Import tuned game:** did you tune a copy of the game with another tool? The app compares its `eboot.bin` with yours and makes a preset of the differences.
- **After a game update** open a preset with **EDIT**, check it and save it again. It belongs to one version of the game.

## Tuning: make your own preset

![Tuning: the puck settings with their sliders, and a new preset with changed values](mods-tuning.jpg)

1. Open **TUNING** and pick an area on the left.
2. Drag a slider, type a value, or switch something on or off. The game's normal value is in the middle.
3. Give the preset a name and press **SAVE AND SWITCH ON**.
4. Press **START NHL 27** on the **PRESETS** page.

- **BASICS** has about 250 settings with clear names, from puck bounce to line changes. Point at one to see what it changes.
- **ALL SETTINGS** has about 17,700, read from your copy of the game. **NOT MATCH PLAY** adds about 6,800 that have nothing to do with a match.
- The star makes a setting a favourite. **IN THIS PRESET** shows only what you changed.
- Values outside the allowed range can't be saved.
- Most names and tips go by what the game calls a setting, so the effect can differ. Try a preset before you share it, then tick **TESTED IN THE GAME**.
- Some settings have two names in the game. The search finds both.

## Jerseys

All 1,972 jerseys in the game, by league and team. 531 of them are in no menu of the game: **HIDDEN** shows those.

### Unlock hidden jerseys

1. Close the game. Open **JERSEYS** and click **HIDDEN**.
2. Pick a jersey, choose the team that gets it, and click **UNLOCK**. One by one, or all of a team at once.
3. Click **SAVE NEW ROSTER**, or **SAVE OVER** to replace the roster you started from.
4. In the game choose that roster under **Customize > Active Roster**. The jerseys are at the end of the team's list, in Play Now and in new and existing franchises.

- The game calls an unlocked jersey **ALTERNATE**. Helmet and gloves keep the team's own colours.
- Your other rosters and your franchises are not changed. To undo it, choose another roster, or take the jerseys out on the same page.
- 26 of the 531 can't be unlocked: the game's menus have no way to point to them.

### Sort a team's jersey menu

**MENU ORDER** on the same page. The first two are the home and away jerseys. A jersey with a name of its own keeps it.

### Give a jersey its own logo in the scorebug

**SCOREBUG LOGO** on the same page.

- **FIT ALL TEAMS** gives the game's older jerseys the older logos the game has for them, for example the St. Pats logo.
- For another choice click a jersey, then a logo. The first one is the club's own.
- Save the roster and choose it in the game under **Customize > Active Roster**.
- **PAUSE MENU TOO** shows the same logos in the pause menu. It uses the second game folder, so start the game from NHL 27 Manager. Offline only.

## Design your own jersey

![Design: a jersey with a lightning logo, its colours and the game's designs](mods-design.jpg)

1. Close the game. Open **DESIGN** and click **+ NEW JERSEY**. Give it a name and a team.
2. **DESIGN**: pick one of the game's 89 designs and click a colour to change it. **NUMBERS**, **SOCKS**, **PANTS** and **GEAR** (helmet and gloves) work the same way.
3. **LOGOS**: click one of the game's logos, or **+ OWN PICTURE** for a PNG of yours. Drag it where you want it: chest, shoulders, sleeves, back. The mouse wheel makes it larger or smaller.
4. Choose the roster, click **ADD TO ROSTER**, then **SAVE NEW ROSTER** or **SAVE OVER**.
5. Start the game from NHL 27 Manager (**START NHL 27** on **PRESETS** or **SCOREBUG**) and choose that roster under **Customize > Active Roster**. On Windows, choose the folder that the page shows in Faceoff once. The jersey is at the end of the team's list and is called **ALTERNATE**.

- **COPY** and **TO OTHER SIDE** repeat a logo, for example down both sleeves. Arrow keys move the chosen logo in small steps, **Ctrl+Z** undoes.
- To wear it at home or away, sort the team's menu: **JERSEYS > MENU ORDER**.
- Later changes of colours and logos on the jersey itself only need **UPDATE GAME**. Changes of numbers, socks, pants and gear are saved with the roster.
- The game draws the name, the numbers and the captain's C itself. Their places belong to the design.
- A jersey in plain red, green and blue means the game was started without its pictures: start it from NHL 27 Manager, after a game update click **UPDATE GAME** once.
- Each jersey has its own folder in the app's folder, under `custom/jerseys`, with your pictures in it.

## Files

Look at the pictures, sounds, videos and tables of your own copy of the game, and save them as PNG, sound, video or CSV files. Nothing in the game is changed.

## Good to know

- On Windows the app adds one option to Faceoff's settings for NHL 27 while it waits for **PLAY**, and takes it out again when the game runs.
- Played with so far, on Linux: both included presets, own decimal values, **Bouncy puck** together with own music, **Puck hops** switched on together with own music, and unlocked jerseys in Play Now
  and in new and existing franchises. Own whole numbers have not been played with yet.
