# Music

Choose what plays at each moment: your own songs, your music player, silence, or the game's own music. The game decides when music starts and stops; the app changes what you hear.

![Soundtrack: the tab for the home team's goals, with the special moments, the fades and the start of the game](music-soundtrack.jpg)

## What you need

- **For your music player or browser:** nothing more on Windows. On Linux: PipeWire and the programs `pw-record`, `pactl` and `busctl`; many desktops have them already.
- **For your own files:** FFmpeg, a free program by other people. When it is missing, a button at the top right helps. On Windows **INSTALL FFMPEG** has Windows' own installer (winget) fetch it. On Linux the
  button copies the command for your system.

## In four steps

1. Open **Music**, then **SOUNDTRACK**, and click **MY PLAYER EVERYWHERE**. Now your music player is heard wherever a player is possible.
2. Goals, horns and other short moments need a file: click the line, then **FILE**.
3. Start a song in your player.
4. Press **START NHL 27**. On Windows, press **PLAY** in Faceoff then, and keep the app open until the game runs.

On Windows your music also plays when you start the game in Faceoff yourself, as long as this app is open and **OWN MUSIC** is on. Presets still need **START NHL 27**. When you close the app, Faceoff's settings are as they were.

The dot at the top right turns green when the game is connected. Changes are heard at once, also while you play. You can close the app: the music goes on and ends with the game.

On Linux, a game started in another way has its own music.

## What you can choose

| Choice | What you hear |
|---|---|
| **MY PLAYER** | The music player or browser that is open, with a new song each time if you like |
| **FILE** | One file, with a start time if you like |
| **FOLDER** | The songs of a folder or a playlist, in order or shuffled |
| **SILENCE** | Nothing |
| **GAME** | The game's own music |

Each line also has its **volume**, **how often** it plays, **FADE IN** and **FADE OUT**. A song ends softly before the puck is dropped, and none of your music plays while the puck is in play.

## The four pages

- **TEAMS:** the music in one team's arena. MUSIC opens here. What you set is marked **ITS OWN**; the rest plays as in SOUNDTRACK.
- **SOUNDTRACK:** what plays in every arena that has nothing of its own, and the music of the menus. Seven tabs.
- **PLAYERS:** a goal song for a single player, or for your own pro. It is heard in every arena.
- **GAME SONGS:** listen to every song of the game and of your own folders, or switch it off.

| | |
|---|---|
| ![Teams: the music in one team's arena, with lines of its own](music-teams.jpg) | ![Players: goal songs for single players and for your own pro](music-players.jpg) |

## Special moments

Lines set a little to the right are special moments of the line above. Leave one alone, and it plays as that line.

- **Whistles:** power play, penalty kill, last two minutes, overtime, shootout, goalie pulled, after a fight
- **Goal horn:** in overtime, in the shootout, for the visitors, and the final horn. Each has a switch **HORN** and can have its own file
- **Goals for and against:** tying goal, go-ahead goal, power play, short-handed, overtime winner

**When several fit**, this one plays: your pro's goal song, then the player's, then the team's, then the one for everyone. A special moment goes before the line above it, also before a team's own line, unless that team has
the same moment set.

## Recipes

- **Horn and goal song in one file:** choose the file for **Goal horn** and switch on **GOES ON AS GOAL SONG**. It plays as long as the game's own goal song does, which for some teams ends before the puck is dropped. If the game's horn ends before its goal song begins, there is a short pause. A goal song set for a team, a player or a special moment goes first. Silence for a special goal does not cut the file, unless it is set for one team and the horn is set for every arena.
- **The horn in the team intro:** the line **Goal horn** has **NO HORN IN TEAM INTRO**, and **INTRO HORN VOLUME** for a file of yours, for every arena or for one team. The horn after a goal stays as it is.
- **One file with horn and goal song sounds equally loud all the way:** the game plays each arena's horn at its own loudness, and the app evens that out. The app reads the values from your game.
- **A horn on or off:** the lines below **Goal horn** are the horn in overtime, in the shootout, for the visitors and at the end of the game. Each has the switch **HORN**, or choose a **FILE** of its own, for every arena or for one team. Left alone, it sounds as **Goal horn** does. In most leagues the game has no horn for the visitors, only in international games.
- **A whole song during a penalty:** just choose it. It plays on until the puck is dropped, unless **Home power play**, **Home penalty kill** or another special moment has its own setting. At some penalties the game leaves its penalty song out and plays another one: yours is heard there too.
- **One song through the whole introduction:** choose it for **Team intro** and leave **Broadcast** on the game's own. **UNDER THE HORN** sets how loud it stays while the arena's horn sounds.

## Online play

Your own music works online with **Faceoff 0.73 or later** and an online ID. Only you hear it.

- **Windows:** **START NHL 27** opens Faceoff, which goes online when it has an online ID. Make one on Faceoff's **Play** tab.
- **Linux:** make the online ID with Faceoff's `online.py`, then switch on **ONLINE PLAY** here.
- Presets, scorebugs, headshots, new team names, pause menu logos and jerseys of your own stay out of online play. With one of them on, the app asks first. On Windows, choose your normal game folder in Faceoff again before you go online.

With an older Faceoff your music plays offline only. On Windows it then needs **START NHL 27** each time, once Faceoff has an online ID.

## If the music is not right

| What happens | What to do |
|---|---|
| Only the game's own music | Start the game with **START NHL 27** and check that **OWN MUSIC** is on |
| The dot at the top right stays grey, or the page says **NO MUSIC IN THIS GAME** | The game was started before the app, or in another way. Close it, keep the app open and press **START NHL 27**. On Windows, **PLAY** in Faceoff is enough while the app is open |
| **NO MUSIC WHEN STARTED IN FACEOFF** (Windows) | The app says why. Another mod's patch file in Faceoff, or a game version it does not know, are the usual reasons |
| No sound from your player | Start a song in it first, or choose it under **MUSIC PLAYER** |
| Your files are silent | See [FFmpeg](#what-you-need) |
| The app asks you to close the Music Manager | Only one of the two can be open |
| The wrong song, or it stops too early | Use the match log, below |

**MATCH LOG** writes a text file for every start of the game: goals, whistles and penalties, each song, what was heard in its place, and why.

1. Switch on **MATCH LOG** under the start button.
2. Play until it happens again.
3. Open the **NHL27** menu, click **REPORT A PROBLEM** and switch on **MUSIC LOG**. [How to send it](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Report-a-problem).

The log on your PC names your song files, your settings and the players who score, but no folders. In the report the names are masked. The last 20 files are kept, and only on your PC.

## Good to know

- **Coming from the separate Music Manager?** It has ended. Close it and open **Music** here: your settings are copied the first time.
- If you use a streaming service, its terms still apply to you.
- Played with, on Linux, with a music player: songs in the menus, before the game, at whistles and penalties, a goal horn of one team, a team's intro song, and music in the online menus. Music at the intermission was heard
  with the separate Music Manager.
- Checked in two full matches of the computer against itself, on Linux, with test sounds: goal songs, go-ahead and short-handed goals, goals against, power play, penalty kill, goalie pulled, the intro under the horn, and the fades.
- Not heard in a match yet: overtime, shootout, fights, tying goals, goal songs of single players, a music player on the special moments, and any online match.
- On Windows, taking the sound of a music player is experimental.
