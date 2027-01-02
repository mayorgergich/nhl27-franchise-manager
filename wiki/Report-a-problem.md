# How do I report a problem?

Open the **NHL27** menu at the top left and click **REPORT A PROBLEM**. The app makes the report, and you send it on GitHub, which needs a free account.

1. Switch on **DEBUG LOG** and click **CLOSE**.
2. Do again what went wrong.
3. Open **REPORT A PROBLEM** again.
4. **For music:** switch on **MUSIC LOG** too. It is there when **MATCH LOG** on the **MUSIC** page was on during the match.
5. Read the text on the right. It is all that goes into the file.
6. Click **SAVE AND OPEN GITHUB**. The folder with the file opens, then GitHub in your browser.
7. Say what happened, drag **nhl27-manager-report.txt** into the form, and click **Submit**.

A picture of the window helps too. Look for names and folders in it first.

## What is in the report

- **The app sends nothing by itself.** Nothing leaves your PC before you press Submit on GitHub.
- **Names are masked.** Only words that are the app's own stay. All others become `<1>`, `<2>` and so on: names of people, saves, rosters, songs and folders.
- A name that is also an ordinary word can stay, a song called "Home" for example. That is why you see the whole text first.
- The form on GitHub starts with the version of the app, of your system and of Faceoff. No log is in the address.
- Everybody can read an issue, and sees your GitHub name.

**DEBUG LOG** is off until you switch it on, and keeps the last five starts of the app on your PC. **DELETE THE LOGS** removes them.

## If it doesn't work

- **The app does not start:** open an [issue](https://github.com/mayorgergich/nhl27-franchise-manager/issues/new) and say which system you have. Add the last lines of the file `app.log`:
  - Windows: press Windows key + R, paste `%LOCALAPPDATA%\nhl27-franchise-manager` and press Enter.
  - Linux: it is in `~/.local/share/nhl27-franchise-manager`.
  - Lines from version 0.18.0 or older can contain folder names, and so your user name.
- **No GitHub account:** click **COPY** and paste the text where you are in touch with us.
- **Never upload** files of the game, or your Faceoff ID file.
- **The game itself crashes, also without NHL 27 Manager:** report that to [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff).

An idea for something new? Open an issue for that too. And tell us when something works, above all on Windows.

**Next:** [What to check first](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/It-does-not-work) · [All issues](https://github.com/mayorgergich/nhl27-franchise-manager/issues)
