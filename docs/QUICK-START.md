# Quick start: NHL 27 Manager

For players who already run NHL 27 (version 01.003.001) with [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff).

One app for franchise, Be a Pro, rosters, gameplay presets and, since version 0.9.0, your own music, goal horns and goal songs.
If you want nothing but the music, the separate [NHL 27 Music Manager](https://github.com/mayorgergich/nhl27-music-manager) is still there.

## 1. Install

**Windows:** download the zip from the [releases](https://github.com/mayorgergich/nhl27-franchise-manager/releases), right-click it, **Extract All**,
and open `NHL 27 Manager.exe`. The app is not signed, so Windows may ask: **More info**, then **Run anyway**.

**Linux:** download the AppImage, right-click it, **Properties**, allow it to run as a program, then double-click it.

## 2. First start

The app asks for two folders: your Faceoff folder (for the saves) and the NHL 27 game folder, the one that holds `Data` and `Patch`.
A packed game (with a file `ampr_zstd.index`) works too.

Click the name next to **NHL27** at the top left to switch between Franchise, Be a Pro, Rosters, Mods and Music.

## 3. Your own music

1. Open **Music** and click **MY PLAYER EVERYWHERE** to hear your music player in the whole game, or choose for each line.
2. Goals, horns and other short moments take a file: click the line, then **FILE**. That needs FFmpeg. When it is missing, a button at the top
   right installs it on Windows; on Linux it copies the command for your system.
3. The lines stand on tabs, one for each part of the game. Those set a little to the right are moments within the line above, for example a power-play
   goal. Leave them, and they play as that line.
4. Start a song in your player, then click **START NHL 27**.

**You used the Music Manager before?** Its settings are copied the first time you open **Music**. Close the Music Manager first, and use one of the two
from then on.

## 4. Start the game

| You want | Start the game like this |
|---|---|
| Edited franchise, pro or roster | In Faceoff, as always. Save your edits while the game is closed |
| Your own music | **START NHL 27** in **Music** |
| A gameplay preset | Switch it on under **Mods**, then **START NHL 27** |
| Your own scorebug or headshots | **START NHL 27** in **Mods**. On Windows first choose the second game folder in Faceoff ([how](SCOREBUG.md#windows-choose-the-second-folder-in-faceoff)) |
| Music **and** a preset | The same button, in **Music** or **Mods**: it starts with both |
| **Online play** | The same button, with an online ID in Faceoff. Own music works with Faceoff 0.73 or later. No presets, scorebugs or headshots |

On Windows the button opens Faceoff: press **Play NHL 27** there, and keep the app open until the game runs. On Linux the game starts at once.

A new roster is not used by itself: choose it in the game under **Customize > Active Roster**. A new franchise can start with it (choose **Custom**).

## 5. Unlock hidden jerseys

1. Close the game. Open **Mods**, then **Jerseys**, and click **HIDDEN** to see the jerseys the game leaves out of its menus.
2. Pick one, choose the team that gets it, and click **UNLOCK**. Add as many as you like.
3. Click **SAVE NEW ROSTER**. In the game choose that roster under **Customize > Active Roster**.

The jerseys are at the end of the team's list and are called **ALTERNATE**. For offline play only.

## 6. Your own scorebug

1. Close the game. Open **Mods**, then **Scorebug**, and click **NEW**.
2. Choose a logo, colours and texts, then click **USE**.
3. Click **START NHL 27**.

Every setting is explained in the [scorebug guide](SCOREBUG.md). Photos for your players: [headshots](HEADSHOTS.md).

## 7. Is it working?

- **Music:** the dot at the top right turns green when the game is connected.
- **Presets:** the Mods page shows what Faceoff loaded.
- **Online:** your name shows in the game. If it doesn't, the game was started offline: with a preset, or with own music in a Faceoff older than 0.73.

## Your saves

Nothing is written until you press **APPLY** or **SAVE**. Before every change to a franchise or a pro the app makes a full backup, and rosters are
always saved as new ones. The music never touches your saves.

Something wrong? [Tell us](https://github.com/mayorgergich/nhl27-franchise-manager/issues).
