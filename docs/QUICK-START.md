# Quick start: NHL 27 Manager and NHL 27 Music Manager

For players who already run NHL 27 (version 01.003.001) with [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff).
The two tools are independent: use one, or both.

| | [NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager) | [NHL 27 Music Manager](https://github.com/mayorgergich/nhl27-music-manager) |
|---|---|---|
| For | franchise, Be a Pro, rosters, gameplay presets | your own music, goal horns and goal songs |
| Open while you play? | no | **yes**, or the game's own music comes back |

## 1. Install

**Windows:** download the zip, right-click it, **Extract All**, and open the `.exe`. The apps are not signed, so Windows may ask:
**More info**, then **Run anyway**.

**Linux:** download the AppImage, right-click it, **Properties**, allow it to run as a program, then double-click it.

## 2. First start

**NHL 27 Manager** asks for two folders: your Faceoff folder (for the saves) and the NHL 27 game folder.
Click the name next to **NHL27** at the top left to switch between Franchise, Be a Pro, Rosters and Mods.

**Music Manager**
1. **Choose the game folder**, the one that holds the folders `Data` and `Patch`. A packed game (with a file `ampr_zstd.index`) works
   too, from NHL 27 Manager 0.8.1 and Music Manager 0.3.4 on.
2. Click **My player everywhere** to hear your music player in the whole game, or choose for each line.
3. Your own files and goal horns need FFmpeg. When it is missing, Music Manager 0.3.5 and newer show a button: on Windows **Install FFmpeg**
   installs it, on Linux it copies the command for your system.

## 3. Start the game

| You want | Start the game like this |
|---|---|
| Edited franchise, pro or roster | In Faceoff, as always. Save your edits while the game is closed |
| Your own music | Start a song in your player, then click the start button in the **Music Manager** |
| A gameplay preset | Switch it on under **Mods** and click **START NHL 27** in the **NHL 27 Manager** |
| Music **and** a preset | Open the Music Manager first, then **START NHL 27** in the **NHL 27 Manager** |
| **Online play** | Switch **Own music** off, and start in **Faceoff** itself. No presets |

On Windows the start buttons open Faceoff: press **Play NHL 27** there. On Linux they start the game at once.

A new roster is not used by itself: load it in the game. A new franchise can start with it (choose **Custom**).

## 4. Is it working?

- **Music:** the dot at the top of the Music Manager turns green.
- **Presets:** the Mods page shows what Faceoff loaded.
- **Online:** your name shows in the game. If it doesn't, **Own music** or a preset was still on.

## Your saves

NHL 27 Manager writes nothing until you press **APPLY** or **SAVE**. Before every change to a franchise or a pro it makes a full
backup, and rosters are always saved as new ones. The Music Manager never touches your saves.

Something wrong? Tell us: [NHL 27 Manager](https://github.com/mayorgergich/nhl27-franchise-manager/issues) ·
[Music Manager](https://github.com/mayorgergich/nhl27-music-manager/issues)
