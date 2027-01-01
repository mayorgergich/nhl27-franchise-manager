# NHL 27 Manager

**Franchise, Be a Pro, roster and gameplay editor for NHL 27, with your own music in the game.** Until version 0.7.0 it was called NHL 27 Franchise Manager.

A desktop app for your NHL 27 saves, for people who play the PS5 version on PC with
[Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff) or another build of the same emulator. It has five modes; click the
name next to NHL27 at the top left to switch:

- [**Franchise**](#franchise-mode): see what the game keeps from you, and change your franchise.
- [**Be a Pro**](#be-a-pro): see where your career stands, and edit your pro.
- [**Rosters**](#roster-editor): edit rosters for the game and for new franchises.
- [**Mods**](#mods): change how the game plays, make your own scorebug, and unlock jerseys the game leaves out of its menus.
- [**Music**](#music): your own music, horns and goal songs in the game.

**New here?** The [quick start](docs/QUICK-START.md) shows the first steps. There are also guides for [scorebugs](docs/SCOREBUG.md), [headshots](docs/HEADSHOTS.md) and [teams](docs/TEAMS.md).

**Status: test version.** Linux works. The Windows zip works under Wine and has not been tried on a Windows PC yet.

## Franchise Mode

It opens your save and shows what the game keeps from you: trade values, growth and ceilings, contract demands, cap years,
line chemistry, morale, the draft board, the owner's goals, the whole league. You can also change things: ratings, potential,
names and looks, trades, signings and league rules.

**History** keeps the past seasons together: Cup winners, final standings, awards, every season of your club, what became of each
draft class, and the trades.

**Jerseys**, on the team page, shows every jersey of a club and its farm team, also the ones the game has but leaves out of its menu. [Mods](#mods) has those of every team.

<!-- pictures -->
![Home: today's game, league leaders, what needs you, standings and award races](docs/home.jpg)

| | |
|---|---|
| ![Team page: lines with their chemistry, cap and top scorers](docs/team.jpg) | ![Player page: every rating, the growth target and the labels](docs/player.jpg) |
| ![Draft board: what a prospect can become, where they go and who is a steal](docs/draft.jpg) | ![Contracts: cap hits, clauses and the years ahead](docs/contracts.jpg) |

![History: the season book with the champion, the final, the division winners, your season and the awards](docs/history.jpg)

<!-- /pictures -->

## Be a Pro

Save in the game, press **REFRESH** in the app, and see where your career stands and what to do next.

| Page | What it shows |
|---|---|
| **Home** | The three best trait points to buy next, the ratings closest to going up, your line and form, this week's energy |
| **Ratings** | Every rating: at the start, now and projected, with its EXP and how much is missing for the next point |
| **Edit** | Change your pro: ratings, X-Factors and their tiers, trait points, X-Factor points, energy and trait nodes |
| **Skill Points** | Every node you can buy now, which ratings it raises and how much it helps per point, and a plan for 3 to 40 trait points |
| **Talks** | What each tone usually brings, and what every answer does in the talks with your coach, GM, agent, teammates and the media |
| **Line & Grades** | Your line score, how far the next line or the NHL is, how close you are to moving down, and the EXP for each game grade |
| **Energy** | A weekly plan: choose how you spend your energy and see the trait points, X-Factor points and health after some weeks. Also what each X-Factor costs |
| **Sim Check** | What to settle before you simulate, and how far you can sim before weekly energy is lost |
| **Career** | Your overall over time, the coach's goals and what your next games must average, season totals and every game with its form |

<!-- pictures -->
![Edit: every rating with its buttons, the three X-Factors with what they need, points and trait nodes](docs/beapro-edit.jpg)

![Be a Pro home: the next trait point, your line and form, the week's energy and the ratings closest to going up](docs/beapro-home.jpg)

| | |
|---|---|
| ![Ratings: every rating with its EXP and the way to the next point](docs/beapro-ratings.jpg) | ![Skill Points: the nodes you can buy, ordered by what they bring, and a plan](docs/beapro-skill-points.jpg) |
| ![Line and Grades: the line score, the limits of every line and the EXP for each grade](docs/beapro-line.jpg) | ![Energy: the weekly plan and what it brings](docs/beapro-energy.jpg) |
| ![Career: the overall over time, the coach's goals, season totals and every game](docs/beapro-career.jpg) | ![Sim Check: what to settle before you simulate and how far you can go](docs/beapro-sim.jpg) |

<!-- /pictures -->

- **Editing** changes what develops in a career. Position, build and the ratings your pro started with stay as they are.
- Close NHL 27 before you save an edit. The app makes a full backup first, and **UNDO LAST SAVE** puts the old save back.
- All-Star and Elite X-Factors need high ratings. Without them your pro owns the X-Factor, but the game doesn't equip it; the
  page shows what is missing.
- Edits were loaded, played on and saved again in the game with two careers, both centres.
- Not possible yet: editing goalies or Health. Speed, strength and the other ratings that depend on Health can be changed only at
  100% Health.
- The game forgets its older saves and last season's games. The app keeps its own small record of every save it opens, so the
  Career page grows as you play.
- Numbers marked **UNVERIFIED** or **ESTIMATE** were worked out from the game and not yet confirmed in a played career.
- So far it has been tried with forwards only. Goalies and defensemen are read by the same rules, and the pages say so.

## Roster Editor

Start from the default roster of your own copy of the game or from a custom roster you saved.

- **Find anyone:** search by name or team, or filter by league, club and position. The organisation view shows a club with
  its farm team, the players it holds the rights to and its contract count.
- **Ratings and potential:** change single ratings, or set the overall and let the app raise or lower the ratings that move it
  most.
- **Next season:** see how likely a player is to grow in the first year of a new franchise, set a target, and see which change
  makes it likely.
- **Moves:** put a player on any club in the NHL, AHL, ECHL, PWHL, junior or Europe, or swap two players. A
  spare takes the free place in the old club's lines.
- **New players:** copy a similar player, then choose the name, the club and whether to keep the X-Factors.
- **Teams:** change a club's names, colours, helmets, gloves, goal horn and arena, with a picture of the equipment as you pick colours. [How it works](docs/TEAMS.md)
- **Headshots:** give any player your own photo. The app cuts out a plain background and places it like the game's portraits. [How it works](docs/HEADSHOTS.md)
- **All fields:** every value the roster holds for a player, with a search. Most of them can be changed.
- **Spreadsheet (CSV):** export every field of every player, or of one league, and open the files in Excel, LibreOffice or
  Google Sheets. Skaters and goalies get a file each, sorted by league and team or by name, and a third file says what every
  column takes. Import the changed files and the app lists every difference before you save:
  - Change any cell. Empty cells change nothing, and a value that isn't possible is named and left out.
  - Change **Team** to move, release or sign a player.
  - Add a row without an ID for a **new player**. First, Last and Pos are enough: the rest comes from a similar player. Or copy
    a whole row and empty its ID.
  - A player who joins an NHL or AHL club without a contract gets one year at $850,000, unless you fill in another.
  - Keep the ID column. Age, League and the columns marked "(calc)" are for reading.
- **Save:** check the list of your edits, take single ones out, and save them as a new custom roster or over the one you opened.

<!-- pictures -->
![Players: the default roster with a changed player, ratings, potential and next season](docs/roster-players.jpg)

| | |
|---|---|
| ![Organisation: a club, its farm team and the players it holds the rights to](docs/roster-organisation.jpg) | ![Save: the list of edits, the name of the new roster and the spreadsheet buttons](docs/roster-save.jpg) |
| ![Headshot: a photo with its background cut out, placed on a player](docs/roster-headshot.jpg) | ![Rosters: your rosters, the one the game uses and the players of every league](docs/roster-library.jpg) |

<!-- /pictures -->

- **SAVE NEW ROSTER** makes a new custom roster (the game has room for 11) and leaves the others alone. **SAVE OVER** replaces the one
  you opened: the app asks first and makes a full backup, and **PUT BACK THE ROSTER FROM BEFORE** brings the old one back.
- The game shows only the number, such as "Custom Roster 2"; the app tells you which one is yours.
- To use it, load it in the game. A new franchise can then start with it (choose Custom).
- A roster made this way on Linux, with changed ratings, moves and new players, has been loaded in the game, played with, and
  used to start a new franchise.
- Rosters the game downloads are encrypted and can't be opened. Free agents are signed through the spreadsheet only.

## Mods

Change how the game plays: the bounce of the puck, how players tire, what goalies do and much more. Changes are kept in
**presets** that you switch on and off. Your game files are never changed.

<!-- pictures -->
| | |
|---|---|
| ![Presets: two gameplay presets with their switches, and the start of the game](docs/mods-presets.jpg) | ![Tuning: the puck settings of BASICS with their sliders, and a new preset with three changed values](docs/mods-tuning.jpg) |
| ![Scorebug: an own one with a logo, colours and two texts](docs/mods-scorebug.jpg) | ![Scorebug on one line, with a gold score](docs/scorebug-line.jpg) |

<!-- /pictures -->

- **Presets:** two are included, **Bounce only** and **Bouncy puck**. Their values come from SonkuModz, the creator of
  [HMS (HockeyModdingSuite)](https://github.com/SonkuModz/HockeyModdingSuite), and are included with permission. When two
  presets set the same value differently, the page says so.
- **Tuning:** make your own. Drag a slider or type a value; the game's normal value is in the middle. **BASICS** has about 250 settings with clear names, from puck bounce to line changes; hover over one to see
  what it changes. **ALL SETTINGS** lists about 16,000 from your copy of the game, by area, with a search and favourites; a button adds
  about 4,000 that have nothing to do with match play. You see the normal value and the allowed range, and values outside it can't be saved.
- **Share:** **EXPORT** saves a preset as one small `.nhl27preset` file with names and numbers, nothing of the game. **IMPORT PRESET**
  shows what a file changes before you add it, and adds it switched off.
- **Jerseys:** every jersey in the game by league and team, also the ones that are in no menu. **UNLOCK** puts those into a team's jersey menu,
  one by one or all of a team at once, and **SAVE NEW ROSTER** saves that as a new custom roster (**SAVE OVER** replaces the one it came from, after a backup). In the game choose
  **Customize > Active Roster** and that roster: the jerseys can then be picked in Play Now and in new and existing franchises.
  - Your other rosters and your franchises are not changed. To undo it, take the jerseys out on the same page, or choose another roster.
  - The game calls an unlocked jersey **ALTERNATE**. Helmet and gloves keep the team's own colours.
  - 26 of the 531 hidden jerseys can't be unlocked: the game's menus have no way to point to them.
- **Jersey order:** **MENU ORDER** on the same page sorts a team's jersey menu. The first two are the home and away jerseys; one with a name of its own keeps it.
- **Scorebug:** build your own from a logo, colours and texts, on two rows, one line or a bar along the whole lower edge, give it to clubs so that it shows in their matches, share it as a file, or import a finished picture (PNG), a `.swf`
  or a `.nhl27mod`. It goes into a second game folder beside your game. [The guide](docs/SCOREBUG.md) shows every step.
- **Files:** look at the pictures, sounds, videos and tables of your own copy of the game, and save them as PNG, sound, video or CSV files.
- **Import tuned game:** if you tuned a copy of the game with another tool, the app compares its `eboot.bin` with yours and makes a
  preset of the differences.
- **Start:** on Windows **START NHL 27** opens Faceoff; press **PLAY** there and keep this app open until the game runs. On Linux the game starts
  at once. The page then shows what Faceoff says it loaded.

Good to know:

- For offline play only, the unlocked jerseys and scorebugs too. When the next start would go online, the app asks first: play offline, or go online
  without the presets. Your own [music](#music) can go along.
- Most names and tips go by what the game calls a setting, so the effect can differ. Try a preset before you share it, then tick
  **TESTED IN THE GAME**. The game's own name is always in the tip.
- A preset belongs to one version of the game. After a game update open it with **EDIT**, check it and save it again.
- On/off settings work both ways, also the ones that are off in the normal game, such as **Puck hops**, and numbers that are 0 can be changed too.
- Some settings have two names in the game. The search finds both, and the tip shows them.
- Your own music from the [Music](#music) mode starts together with the presets.
- On Windows the app adds one option to Faceoff's settings for NHL 27 while it waits for **PLAY**, and takes it out again when the game runs.
- Played with so far, on Linux: both included presets, decimals made on the Tuning page, **Bouncy puck** together with own music, and **Puck hops**
  switched on, started with **START NHL 27** together with own music. Whole numbers have not been played with yet.

<!-- pictures -->
In all pictures club logos and faces are left out on purpose. The app shows them from your own copy of the game.
<!-- /pictures -->

## Music

Choose what plays at each moment of a game: in the menus, at whistles, for a goal, after a win and more. This is the engine of the
[NHL 27 Music Manager](https://github.com/mayorgergich/nhl27-music-manager), now inside this app. Your game files are never changed.

<!-- pictures -->
| | |
|---|---|
| ![Soundtrack: the tab for the home team's goals, with the finer moments, the fades and the start of the game](docs/music-soundtrack.jpg) | ![Teams: the music in one team's arena, with two lines of its own](docs/music-teams.jpg) |

<!-- /pictures -->

- **SOUNDTRACK:** click a line, then choose **MY PLAYER** (the music player or browser that is open), **FILE**, **FOLDER**, **SILENCE** or **GAME**.
  Goals, horns and other short moments take files only. The lines stand on seven tabs, from the introductions to the menus.
- **Moments within a line:** whistles in a home power play, on the penalty kill, in the last two minutes, in overtime, with a goalie pulled or
  after a fight, and goals that tie the game, take the lead, or come on the power play, short-handed or in overtime; the same for goals against. What you don't set plays as the line above it.
- **Penalty songs play on:** the game's own penalty song is short, and a whistle song follows. Yours goes on in it until the puck is dropped,
  unless **Home power play**, **Home penalty kill** or another moment that is true then has its own setting.
- **Horn and goal song in one file:** choose it for **Goal horn** and switch on **GOES ON AS GOAL SONG**. After a goal the file plays on until the puck is
  dropped. A goal song set for a team, a player or a moment like **Tying goal** goes first. In the introduction only the horn's part is heard.
- **FADE IN** and **FADE OUT:** a song ends softly before the puck is dropped, and none of your music plays while the puck is in play. **UNDER THE HORN:** how
  loud the intro song stays while the arena's horn sounds.
- **TEAMS:** other music in one team's arena, for every team of the game. What you set there is marked **ITS OWN**; the rest plays as in SOUNDTRACK.
- **PLAYERS:** a goal song for a single player, also for your own pro. It is heard in every arena.
- **GAME SONGS:** every song of the game, and of your own folders: listen to it, or switch it off.
- **START NHL 27** starts the game with your music and with the presets that are on. Changes you make while the game runs are heard at once.
- **MATCH LOG:** off until you switch it on. While it is on, every start of the game writes a text file: goals, whistles and penalties, each song of
  the game, what was heard in its place, and why. Something sounds wrong? Switch it on, play until it happens, press **OPEN FOLDER** and add the
  newest file to your [issue](https://github.com/mayorgergich/nhl27-franchise-manager/issues). It names your song files, your settings and the
  players who score, but no folders. The last 20 files are kept, and only on your PC.

Good to know:

- **Online too**, with Faceoff 0.73 or later: what you hear is only on your PC. On Windows **START NHL 27** opens Faceoff, which goes online when it has an
  online ID. On Linux switch on **ONLINE PLAY**. Presets stay out of online play. An older Faceoff plays your music offline only.
- Start the game with the button here. Started in another way, it has its own music. You can close the app while you play: the music goes on, and ends
  with the game. On Windows wait with that until the game runs.
- Own songs need FFmpeg, a free program by other people. When it is missing, a button at the top right gets it: on Windows **INSTALL FFMPEG** has
  Windows' own installer (winget) fetch it; on Linux the button copies the command for your system.
- **Coming from the Music Manager?** Its settings are copied the first time you open this mode; its own stay as they are. Use one of the two: while
  the Music Manager is open, this page asks you to close it.
- A moment that you set plays before the line above it, also before a team's own line, unless that team has the same moment set. The goal song of a player comes first.
- Played with so far, on Linux, with Cider as the music player: songs in the menus, before the game, at whistles and penalties, and a goal horn of
  one team. Music at the intermission was heard with the separate Music Manager.
- Online, on Linux: signed in, with music from a player in the menus. Not yet in an online match.
- Checked in two full matches of the computer against itself, on Linux, with test sounds from files: goal songs, go-ahead and short-handed goals, goals
  against, power play, penalty kill and goalie pulled, the intro under the horn, and the fades. Not in a match yet: overtime, shootout, fights,
  goals that tie the game, a music player on the new moments, and goal songs of single players.
- On Windows nothing of this mode has been tried on a real PC yet. Taking the sound of a music player there is experimental.

## Start

**Windows 10 or 11 (64-bit):** get the zip from the [releases](https://github.com/mayorgergich/nhl27-franchise-manager/releases),
unpack it (right-click, **Extract All**) and double-click `NHL 27 Manager.exe`. Nothing to install, no Python
needed. The app is not signed, so Windows may ask before it starts: **More info**, then **Run anyway**.

**Linux (64-bit):** get the `.AppImage` from the same page. Right-click it, **Properties**, allow it to run as a program, then
double-click it. Nothing to install, no Python needed. It runs on Ubuntu 22.04, Debian 12, SteamOS 3 and newer systems.

From the source, on any Linux with Python 3.12 or newer: `python -m pip install -r requirements.txt`, then
`./nhl27-manager`.

The first start asks for two folders:

- **Saves**: your Faceoff folder (or its `_SaveData`)
- **Game**: the NHL 27 folder Faceoff starts, with `Data` and `Patch` in it. A packed game (`ampr_zstd` files) works too

The app then reads the game's tables and texts once, which takes a few seconds, and again after a game update.

## Your saves

- Nothing is written until you press **APPLY** (for a roster **SAVE NEW ROSTER** or **SAVE OVER**, for your pro **SAVE** on the Edit page).
- Before every change the app makes a full backup, builds the new save next to it, checks it, and only then swaps the two.
  **SAVES & BACKUPS** puts any franchise backup back; for a roster the button is on its **SAVE** page.
- **APPLY** waits until NHL 27 is closed, or until you confirm that you are at the main menu. A roster or a pro is saved
  only while it is closed.
- The app goes online only when you press **CHECK FOR UPDATES** in the **NHL27** menu, or **INSTALL FFMPEG** in the Music mode (then winget
  downloads FFmpeg). For updates it asks GitHub for the newest version; nothing about you is sent.
- With **ONLINE PLAY** on (Linux), **START NHL 27** has Faceoff's own script sign in to Faceoff's online server. This app does not read your online ID.
- **Updating:** when there is a newer version, **UPDATE TO** in the same menu downloads it, checks it and starts the app again. Your old version is
  replaced only after the new one has started once on your computer, and comes back if it ends at once. Settings, saves and your own files stay.
  With NHL 27 running or unsaved edits it waits: press **RESTART TO UPDATE** later. **WHAT'S NEW** opens the download page.

Backups, settings and drafts are kept in `%LOCALAPPDATA%\nhl27-franchise-manager` (Windows) or
`~/.local/share/nhl27-franchise-manager` (Linux). The folder still has the app's first name, so that nothing is lost.

## Something wrong?

Open an [issue](https://github.com/mayorgergich/nhl27-franchise-manager/issues) and say what you did, on which system, and
what `app.log` says (it is in the folder above; it can contain folder names of your PC). Please don't upload files of the game.

## What is not in here

No files, logos or player pictures of the game, and none of its rosters or long texts. The app reads what it needs from your
own copy and keeps it on your PC. Logos and faces are read when a page first shows them; players the game has no picture of
get a silhouette.

What is in here was worked out by studying the game and its saves: how a save is laid out, the formulas behind the ratings,
what the tactics sliders do, how the conversations branch (`nhl27core/data` and the code).

It is a fan project, not connected to EA SPORTS, the NHL or the NHLPA.

## Tests

`python -m unittest` runs without a game or a save. With `NHL27FM_TEST_GAME` set to the game folder it also reads the
game's tables and checks the presets on the real program.

`python tools/build_windows.py` builds the Windows zip on any system with LLVM, `python tools/build_linux.py` the AppImage on
Linux. Both put the app next to its own copy of Python and Qt; their licences are in the `licenses` folder.

## Thanks

- **SonkuModz**, the creator of [HMS (HockeyModdingSuite)](https://github.com/SonkuModz/HockeyModdingSuite), for the
  puck values in the two included presets, for showing that the gameplay of NHL 27 can be tuned, and for the groups of
  about 2,200 settings on the Tuning page.

## Licence

The app is under the MIT licence (`LICENSE`). These parts keep their own licences:

- Fonts: Archivo (five fixed widths made from the variable font), Barlow Condensed, Noto Sans and one symbol of Noto Sans Symbols, under
  the SIL Open Font License; 17 symbols of DejaVu Sans under its own licence. The texts are in `app/fonts`.
- The Windows zip also contains Python, Qt and PySide6 (LGPL 3) and lz4; their licences are in its `licenses` folder.
