# NHL 27 Franchise Manager

A desktop app for Franchise Mode saves of NHL 27, for people who play the PS5 version on PC with
[Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff) or another build of the same emulator.

It opens your save and shows what the game keeps from you: trade values, growth and ceilings, contract demands, cap years,
line chemistry, morale, the draft board, the owner's goals, the whole league. You can also change things: ratings, potential,
names and looks, trades, signings, league rules, custom rosters.

**Status: test version.** Linux works. Windows is written but has not been tried on a Windows PC yet.

## Start

1. Install [Python](https://www.python.org/) 3.12 or newer.
2. In this folder: `python -m pip install -r requirements.txt`
3. Linux: `./nhl27-franchise-manager`. Windows: `py app\main.py`

The first start asks for two folders:

- **Saves**: your Faceoff folder (or its `_SaveData`)
- **Game**: the NHL 27 folder Faceoff starts, with `Data` and `Patch` in it

The app then reads the game's tables and texts once, which takes a few seconds, and again after a game update.

## Your saves

- Nothing is written until you press **APPLY**.
- Before every change the app makes a full backup, builds the new save next to it, checks it, and only then swaps the two.
  **SAVES & BACKUPS** puts any backup back.
- **APPLY** waits until NHL 27 is closed, or until you confirm that you are at the main menu.
- The app never goes online.

Backups, settings and drafts are kept in `%LOCALAPPDATA%\nhl27-franchise-manager` (Windows) or
`~/.local/share/nhl27-franchise-manager` (Linux).

## What is not in here

No files, texts, tables, logos or player pictures of the game. The app reads what it needs from your own copy and keeps it
on your PC. It is a fan project, not connected to EA SPORTS, the NHL or the NHLPA.

## Tests

`python -m unittest` runs without a game or a save. With `NHL27FM_TEST_GAME` set to the game folder it also reads the
game's tables.

Fonts: Archivo, Barlow Condensed and Noto Sans, under the SIL Open Font License (`app/fonts`).
