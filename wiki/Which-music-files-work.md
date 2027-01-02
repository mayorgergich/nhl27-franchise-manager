# Which music files work, and how do I get FFmpeg?

These work: `mp3`, `flac`, `ogg`, `oga`, `opus`, `m4a`, `aac`, `wav`, `wma`, `aiff`, `aif`, `alac` and `mka`, and playlists as `m3u`, `m3u8` or `pls`. To play files, the app needs **FFmpeg**, a free program by other people.

You don't need FFmpeg if you only use your music player or browser.

## Get FFmpeg

1. Open **MUSIC**, click a line and choose a **FILE** or a **FOLDER**.
2. If FFmpeg is missing, a button appears at the top right.
   - **Windows:** click **INSTALL FFMPEG** and wait. Windows' own installer (winget) downloads it. With the click you accept FFmpeg's licence and the terms of winget.
   - **Linux:** click **COPY THE INSTALL COMMAND**, paste it in a terminal and press Enter.
3. The button goes away when it is done.

No button? Then you already have it.

## If it doesn't work

- **The button says OPEN THE FFMPEG PAGE:** the app can't install it for you. On Windows, download FFmpeg from that page and put `ffmpeg.exe` next to `NHL 27 Manager.exe`. On Linux, install the package `ffmpeg` of your system.
- **TRY AGAIN:** the download failed. Check your internet connection.
- **A song says "no playable file":** the file was moved, renamed or damaged, or the folder has no songs in it. Choose it again.
- **Songs from a streaming service:** they are not files you can choose. Play them in your music player and use **MY PLAYER**.

**Next:** [Play your own music](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Play-your-own-music) · [Why is there no music?](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Why-is-there-no-music) · Full guide: [Music](https://github.com/mayorgergich/nhl27-franchise-manager/blob/main/docs/MUSIC.md#what-you-need)
