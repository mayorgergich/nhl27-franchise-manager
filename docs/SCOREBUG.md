# Scorebugs: make your own

The scorebug is the score clock during a match. On **Mods > Scorebug** you build your own, bring in a finished picture, or use one made with another tool.

![The Scorebug page: your scorebugs on the left, the picked one with its preview and settings on the right](mods-scorebug.jpg)

## In five steps

1. Close the game. Open **Mods**, then **SCOREBUG**, and click **NEW**.
2. Click **CHOOSE A PICTURE** next to LOGO and pick your logo (PNG, JPG or SVG).
3. Choose the colours and type your texts. The preview shows every change at once.
4. Click **USE**. The app makes a second game folder with your scorebug in it. Your installed game is not changed.
5. Click **START NHL 27**. On **Windows**, do [this](#windows-choose-the-second-folder-in-faceoff) once first.

The scorebug shows when the game is started from NHL 27 Manager. It works in every offline match, with every roster and franchise.

## What you can set

| Setting | What it does |
|---|---|
| **NAME** | The name in the list, and of the folder it is kept in |
| **TOP LEFT / BOTTOM LEFT / FULL BAR** | Where it is on the screen. **FULL BAR** runs along the whole lower edge, with the shots in it |
| **TWO ROWS / ONE LINE** | The clubs one above the other, or everything side by side on a bar |
| **LOGO** | Your picture. **CUT OUT BACKGROUND** takes a plain backdrop away; switch it off when it takes too much. Without a logo the scorebug is narrower |
| **BOX** (one line, full bar) | A box behind the logo. Without it the logo is larger |
| **STRIP** (two rows) | The bar on top: on or off, a colour, or your own as a code such as `#14305C` |
| **STRIP TEXT** (two rows) | One text on the left, one on the right |
| **BAR** (one line, full bar) | The colour of the bar behind everything |
| **BAR TEXT** (full bar) | One text beside the logo, one at the right end |
| **BOXES** | The colour behind the score, shots and time. **SOLID**, **TINTED** and **GLASS** set how much of the ice shows through |
| **LIGHT TIME** (one line, full bar) | Light boxes with dark text for the shots, period and time |
| **LIGHT LOGO BOX** (two rows) | A light box for a dark logo |
| **TIME FIRST** (two rows) | The period and the time between the logo and the clubs |
| **LOGO FIRST** (one line) | The logo at the left end |
| **SHOTS** (one line) | The shots beside the clubs. Such a scorebug cannot be saved as a PNG |
| **SCORE IN CLUB COLOUR** (one line, full bar) | The score on the club's colour instead of in a box of its own |
| **CORNERS** | **SQUARE**, **SMALL** or **ROUND** |
| **CLUB ROWS** | The clubs' colours over the whole row (**FULL COLOUR**), as a **FADE**, or as a narrow **BAR** |
| **LOGOS** | The clubs' logos in their rows |
| **GOLD SCORE** | The score in gold instead of white |

The clubs, their colours, the score, the shots and the time come from the match. TOR and MTL in the preview are only an example.

| Two rows, round corners, tinted boxes, fading club colours | Everything on one line, gold score |
|---|---|
| ![A scorebug with a yellow strip and round corners](scorebug-look.jpg) | ![A scorebug on one silver bar, in use](scorebug-line.jpg) |

The **FULL BAR**, with its texts at both sides and the clock in the middle:

![A scorebug along the whole lower edge of the screen](scorebug-bar.jpg)

## A scorebug for each club

Give a scorebug to clubs, and the game shows it when one of them plays. It changes from match to match by itself: no restart, and nothing to do between two games of a franchise.

![A scorebug that belongs to two clubs, and another one for all other matches](scorebug-clubs.jpg)

1. Pick the scorebug for **all other matches** and click **USE**. To keep the game's own there, skip this step.
2. Pick the scorebug for a club, click **CLUBS** and choose one or more clubs. **DONE** brings its settings back.
3. Do the same with the others, then click **USE** (or **USE THE CHANGES**). All of them go into the game folder together.

- When both clubs have a scorebug, the home club's shows.
- The list says which clubs a scorebug belongs to, and **ALL OTHERS** for the one of the remaining matches.
- A club has one scorebug: choosing it for another one moves it there.
- Up to eight scorebugs beside the one for all others, fewer when many are on one line, show the shots on one line or are a **FULL BAR**. The page says so when they do not fit.
- When they are not all in the same place, none of them fades when players skate behind it.
- Scorebugs from another tool (`.swf`, `.nhl27mod`) can only be the one for all others.
- The clubs are not part of an exported file.

## Draw it in another program

1. Make a scorebug in the app and click **SAVE AS PNG**. You get a picture of 1200 x 272 pixels. **SHOW THE FILE** opens its folder.
2. Change it in GIMP, Photoshop or any program that keeps transparency. Leave the see-through parts see-through: the game writes the clubs, score, shots and time there.
3. Click **IMPORT** and choose the picture. It must be 600 x 136 or 1200 x 272, a PNG with transparent parts. For the full bar it is 1920 x 96 or 3840 x 192.

## Share it

- **EXPORT** saves the picked scorebug as one `.nhlmbug` file, with its logo and all settings. **SHOW THE FILE** opens its folder.
- **EXPORT ALL** puts every scorebug of your own into one file.
- **IMPORT** takes such a file. All scorebugs in it that you do not have yet are added to your list; click **USE** on the one you want.
- The file holds settings and pictures only. Scorebugs that came from another tool are left out.

## Bring in a scorebug from another tool

**IMPORT** also takes a `.swf` score clock or a `.nhl27mod` pack. The app checks it first and takes only the score clock out of a pack.

## Change it, or go back

- Changed one that is in use? Click **USE THE CHANGES**.
- **The game's own scorebug:** pick **NHL 27** at the top of the list and click **USE**.
- **After a game update** the page says **THE GAME WAS UPDATED: MAKE IT AGAIN**. Click **MAKE AGAIN**.
- **NEW** starts as a copy of the scorebug you have picked. **REMOVE** works for every scorebug except the one for all other matches.

## Windows: choose the second folder in Faceoff

Faceoff has to start the second folder instead of the installed game. After **USE**, the page shows **CHOOSE THIS GAME IN FACEOFF** with the folder. Choose that folder as your NHL 27 game in Faceoff: it lies **inside** `NHL 27 Manager game` and has the same name as your normal game folder. The line goes away when it is set. To go back to the normal game, choose the old folder there again.

On Linux the app does this by itself.

## Good to know

- For offline play only.
- The second folder lies in a folder called **NHL 27 Manager game** beside your game folder. Most of it is links to your game; only the files that change are real copies, which takes 1 to 3 GB. On Windows it must be on the same drive as the game, and that drive must be NTFS. **GAME FOLDER** opens it.
- It also holds the [headshots](HEADSHOTS.md), so both work together.
- Your scorebugs are kept in folders of their own, `custom/scorebugs/<name>`.
- Overtime with three against three uses the same pictures, so the scorebug there can look different.
- With the **FULL BAR**, goals, penalties and the panel of a faceoff come above it, and it does not fade when players skate behind it. The search bar of the online menus and a bar in a THREES menu show parts of it.
- Scorebugs for clubs borrow more pictures: some in the online, Ultimate Team and THREES menus look wrong while they are in use.
- **BOTTOM LEFT** stands to the right of the panel with the players of the line, which the game shows in that corner. It can still lie over other things the game shows at the bottom.
- Played with on Linux: two rows, one line and the full bar, with goals and the last minute of a period, and penalties on two rows. Scorebugs for clubs too, several matches in a row, also beside the game's own. **BOTTOM LEFT** has not been seen in a match where it stands now. A penalty on one line has not been seen in a match yet, and the page has not been tried on a Windows PC.
- Only use logos you have the right to use when you share pictures of your scorebug.

The logo in the pictures is made up.
