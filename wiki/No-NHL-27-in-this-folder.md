# Why does it say "No NHL 27 in this folder" or "Not found in"?

The folder you chose is not the game folder, or the copy of the game is not complete. Choose the folder that has **both** `Data` and `Patch` in it, or the `ampr_zstd` files of a packed game.

1. Open Faceoff and look at which NHL 27 folder it starts. You need the same one here.
2. Open that folder on your PC. One of these two must be true:
   - **Unpacked game:** you see the folders `Data` and `Patch`, and the file `eboot.bin`.
   - **Packed game:** you see `ampr_zstd.index` and several files such as `ampr_zstd-000.pak`.
3. In NHL 27 Manager, click **CHOOSE** or **CHANGE** in the line **GAME** and pick that folder. Not on that screen? [Here is how to get there](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Choose-the-game-folder-and-the-Faceoff-folder#choose-other-folders-later).
4. Click **START**.

## If it doesn't work

- **You see only a `.zip`, `.rar`, `.7z` or `.pkg` file:** the game is still in an archive. Unpack a zip, rar or 7z first. A `.pkg` file can't be read.
- **"This packed game is incomplete":** some `ampr_zstd` files are missing or damaged. Copy the whole game again.
- **You use the old, separate Music Manager:** early versions could not read a packed game. It is now part of NHL 27 Manager, so use that instead: [play your own music](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Play-your-own-music).
- **The folder looks right, but is not found:** part of the copy may be missing. Unpack or copy the game again.

**Next:** [Choose the folders](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Choose-the-game-folder-and-the-Faceoff-folder) · [Report a problem](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Report-a-problem) · Full guide: [Quick start](https://github.com/mayorgergich/nhl27-franchise-manager/blob/main/docs/QUICK-START.md)
