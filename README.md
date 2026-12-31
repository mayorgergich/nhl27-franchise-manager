# NHL 27 Franchise Manager

A desktop app for Franchise Mode and Be a Pro saves of NHL 27, for people who play the PS5 version on PC with
[Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff) or another build of the same emulator.

It opens your save and shows what the game keeps from you: trade values, growth and ceilings, contract demands, cap years,
line chemistry, morale, the draft board, the owner's goals, the whole league. You can also change things: ratings, potential,
names and looks, trades, signings, league rules, custom rosters.

**Be a Pro** (click the mode next to the NHL27 name at the top left) shows your career: which trait point helps most, the EXP
to the next rating, your line score and what moves it, the week's energy, and what every conversation answer does. It only
reads; it never changes a Be a Pro save. So far it has been tried with forwards. Goalies and defensemen are read by the same
rules, and the pages say so.

**Rosters** (in the same menu) edits custom rosters. Start from the default roster of your own copy of the game or from a
custom roster you saved: change ratings, potential and single fields, move players between the clubs of every league, add
new players. It always saves a new custom roster (the game has room for 11) and never changes one that is there. A roster
made this way on Linux, with changed ratings, moves and new players, has been loaded in the game, played with, and used to
start a new franchise. Rosters the game downloads are encrypted and can't be opened, and free agents can't be signed to a
club.

<!-- pictures -->
![Home: today's game, league leaders, what needs you, standings and award races](docs/home.jpg)

| | |
|---|---|
| ![Team page: lines with their chemistry, cap and top scorers](docs/team.jpg) | ![Player page: every rating, the growth target and the labels](docs/player.jpg) |
| ![Draft board: what a prospect can become, where they go and who is a steal](docs/draft.jpg) | ![Contracts: cap hits, clauses and the years ahead](docs/contracts.jpg) |

In these pictures club logos and faces are left out on purpose. The app shows them from your own copy of the game.
<!-- /pictures -->

**Status: test version.** Linux works. The Windows zip works under Wine and has not been tried on a Windows PC yet.

## Start

**Windows 10 or 11 (64-bit):** get the zip from the [releases](https://github.com/mayorgergich/nhl27-franchise-manager/releases),
unpack it and double-click `NHL 27 Franchise Manager.cmd`. Nothing to install. The app is not signed, so Windows may ask
before it starts.

**Linux:** Python 3.12 or newer, then in this folder:

```
python -m pip install -r requirements.txt
./nhl27-franchise-manager
```

The first start asks for two folders:

- **Saves**: your Faceoff folder (or its `_SaveData`)
- **Game**: the NHL 27 folder Faceoff starts, with `Data` and `Patch` in it

The app then reads the game's tables and texts once, which takes a few seconds, and again after a game update.

## Your saves

- Nothing is written until you press **APPLY** (or, for a roster, **SAVE NEW ROSTER**). Be a Pro saves are never written at
  all.
- Before every change the app makes a full backup, builds the new save next to it, checks it, and only then swaps the two.
  **SAVES & BACKUPS** puts any backup back.
- **APPLY** waits until NHL 27 is closed, or until you confirm that you are at the main menu. A roster is saved only while
  it is closed.
- The app never goes online.

Backups, settings and drafts are kept in `%LOCALAPPDATA%\nhl27-franchise-manager` (Windows) or
`~/.local/share/nhl27-franchise-manager` (Linux).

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
game's tables.

`python tools/build_windows.py` builds the Windows zip on any system. It puts the app next to its own copy of Python and Qt;
their licences are in the zip's `licenses` folder.

## Licence

The app is under the MIT licence (`LICENSE`). These parts keep their own licences:

- Fonts: Archivo (five fixed widths made from the variable font), Barlow Condensed, Noto Sans and one symbol of Noto Sans Symbols, under
  the SIL Open Font License; 17 symbols of DejaVu Sans under its own licence. The texts are in `app/fonts`.
- The Windows zip also contains Python, Qt and PySide6 (LGPL 3) and lz4; their licences are in its `licenses` folder.
