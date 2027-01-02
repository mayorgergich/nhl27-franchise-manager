# Quick start: NHL 27 Manager

For players who already run NHL 27 (version 01.003.001) with [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff).

The first steps in each mode. Every mode also has [a guide of its own](../README.md#guides).

## 1. Install

**Windows:** download the zip from the [releases](https://github.com/mayorgergich/nhl27-franchise-manager/releases), right-click it, **Extract All**,
and open `NHL 27 Manager.exe`. The app is not signed, so Windows may ask: **More info**, then **Run anyway**.

**Linux:** download the AppImage, right-click it, **Properties**, allow it to run as a program, then double-click it.

## 2. First start

The app asks for two folders: your Faceoff folder (for the saves) and the NHL 27 game folder, the one that holds `Data` and `Patch`.
A packed game (with a file `ampr_zstd.index`) works too.

Click the name next to **NHL27** at the top left to switch between Franchise, Be a Pro, Rosters, Mods and Music.

## 3. What do you want to do?

### Look into your franchise, or change it

1. Save in the game, open **Franchise** and choose your franchise.
2. Look around: nothing is changed until you press **APPLY**.
3. Changed something? Close the game, press **APPLY**, and load that franchise in the game.

More: [Franchise guide](FRANCHISE.md)

### Help your Be a Pro

1. Save in the game and open **Be a Pro**. **HOME** says which trait point to buy next.
2. To change ratings or X-Factors, close the game, open **EDIT** and press **SAVE**.

More: [Be a Pro guide](BE-A-PRO.md)

### Edit a roster

1. Close the game. Open **Rosters** and the default roster, and change players.
2. On **SAVE** press **SAVE NEW ROSTER**. Later you can also **SAVE OVER** it.
3. In the game choose it under **Customize > Active Roster**.

More: [Rosters guide](ROSTERS.md), [photos for players](HEADSHOTS.md)

### Hear your own music

1. Open **Music**, then **SOUNDTRACK**, and click **MY PLAYER EVERYWHERE**.
2. For goals and horns click the line, then **FILE**. That needs FFmpeg; when it is missing, a button at the top right helps after you have chosen your first file.
3. Start a song in your player, then click **START NHL 27**.

More: [Music guide](MUSIC.md)

### Change how the game plays

1. Open **Mods** and switch on **Bouncy puck**, or make your own preset under **TUNING**.
2. Click **START NHL 27**.

More: [Mods guide](MODS.md)

### Unlock hidden jerseys

1. Close the game. Open **Mods**, then **JERSEYS**, and click **HIDDEN**.
2. Pick one, choose the team that gets it, and click **UNLOCK**.
3. Click **SAVE NEW ROSTER**, and choose that roster in the game under **Customize > Active Roster**.

More: [Jerseys](MODS.md#jerseys)

### Make your own scorebug

1. Close the game. Open **Mods**, then **SCOREBUG**, and click **NEW**.
2. Choose a logo, colours and texts, then click **USE**.
3. Click **START NHL 27**. On Windows do [this](SCOREBUG.md#windows-choose-the-second-folder-in-faceoff) once first.

More: [Scorebug guide](SCOREBUG.md)

## 4. Start the game with your changes

| You want | Start the game like this |
|---|---|
| Edited franchise, pro or roster, unlocked jerseys | In Faceoff, as always |
| Your own music | **START NHL 27** in **Music** |
| A gameplay preset | Switch it on under **Mods**, then **START NHL 27** |
| Your own scorebug or headshots | **START NHL 27** in **Mods**. On Windows first choose the second game folder in Faceoff ([how](SCOREBUG.md#windows-choose-the-second-folder-in-faceoff)) |
| Music **and** a preset | The same button, in **Music** or **Mods**: it starts with both |
| **Online play** | The same button, with an online ID in Faceoff. Own music works with Faceoff 0.73 or later. No presets, scorebugs, headshots, new team names or jerseys of your own |

On Windows the button opens Faceoff: press **PLAY** there, and keep the app open until the game runs. On Linux the game starts at once.

A new roster is not used by itself: choose it in the game under **Customize > Active Roster**. A new franchise can start with it (choose **Custom**).

## 5. Is it working?

- **Music:** the dot at the top right turns green when the game is connected.
- **Presets:** the Mods page shows what Faceoff loaded.
- **Online:** your name shows in the game. If it doesn't, the game was started offline: with a preset, or with own music in a Faceoff older than 0.73.

## Your saves

Nothing is written until you press **APPLY** or **SAVE**. Before every change to a franchise or a pro, and before a
roster is saved over, the app makes a full backup. Music and presets never touch your saves.

Something wrong? [Tell us](https://github.com/mayorgergich/nhl27-franchise-manager/issues).
