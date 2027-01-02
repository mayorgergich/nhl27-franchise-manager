# Why does it say NO ONLINE ID?

NHL 27 Manager found no online ID in your Faceoff, or your Faceoff is older than 0.73. You only need one for online play. Offline, you can ignore this line.

## Windows

1. Update Faceoff to 0.73 or later.
2. Make an online ID on Faceoff's Play tab.
3. In NHL 27 Manager, open **MODS > PRESETS** and press **REFRESH**. The line now says **ONLINE ID FOUND**.

## Linux

1. Update Faceoff to 0.73 or later. **Do this first, even if you already have an ID:** with an older Faceoff, version 0.16.0 says **NO ONLINE ID** although the ID is there. We plan to make this clearer in the next version.
2. No ID yet? Open a terminal in your Faceoff folder and type this, with your own name in place of `NAME` (3 to 16 letters, digits, `-` or `_`):

   ```bash
   python3 online.py id NAME
   ```

3. In NHL 27 Manager, open **MODS > PRESETS** and press **REFRESH**. A switch appears beside **ONLINE PLAY**.

Keep a copy of your ID file and never share it. Without it nobody can use the name again, not even you.

## If it doesn't work

- **It still says NO ONLINE ID:** the app may use another Faceoff folder than you do. Click **CHANGE** in the line **FACEOFF** on **MODS > PRESETS** and choose the right one.
- **Linux, no `online.py` in the folder:** that Faceoff is older than 0.73.
- **"There is an online ID already":** good, you have one. Go on with step 3.

**Next:** [Play online](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Play-online) · ["Sign in required"](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Sign-in-required) · [Faceoff's own page about online play](https://github.com/MatusRiedl/nhl27-pc-faceoff/blob/nhl27-enhanced/docs/online.md)
