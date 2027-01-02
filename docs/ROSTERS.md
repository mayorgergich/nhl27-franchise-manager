# Rosters

Edit the rosters you play with and start new franchises with.

![Players: the default roster with a changed player, ratings, potential and next season](roster-players.jpg)

## In five steps

1. Open **Rosters** and click the default roster, or a custom roster you saved.
2. On **PLAYERS**, find someone and change them. Nothing is written yet.
3. Close NHL 27.
4. On **SAVE**, check the list of your edits, type a name and press **SAVE NEW ROSTER**.
5. In the game choose it under **Customize > Active Roster**. A new franchise can start with it: choose **Custom**.

**SAVE NEW ROSTER** leaves the roster you started from as it is. **SAVE OVER** replaces it: the app asks first and makes a full backup, and **PUT BACK THE ROSTER FROM BEFORE** on the same page brings the old one back. The default roster can't be replaced.

The game has room for 11 custom rosters and shows them only as "Custom Roster 2" and so on. The app tells you which one is yours.

## What you can change

- **Find anyone:** search by name or team, or filter by league, club and position. **ORGANISATION** shows a club with its farm team, the players whose rights it holds and its number of contracts.
- **Ratings and potential:** change single ratings, or set the overall, and the app changes the ratings that move it most.
- **Next season:** how likely a player is to grow in the first year of a new franchise, and which change makes it likely.
- **Team:** move a player to any club in the NHL, AHL, ECHL, PWHL, junior or Europe, or swap two players. A spare takes the free place in the old club's lines.
- **National teams:** choose a national team under **TEAM** to see its whole squad. On a player's **TEAM** tab, add them to a national team in someone's place or as a spare, or remove them. Their club stays the same.
- **Copy to a new player:** start from a similar player, then choose the name, the club and whether to keep the X-Factors.
- **Headshot:** click the picture on the player's card to use your own photo. Or import a whole folder of photos at once. [How it works](HEADSHOTS.md)
- **Teams:** change a club's names, colours, helmets, gloves, goal horn and arena. [How it works](TEAMS.md)
- **All fields:** every value the roster holds for a player, with a search. Most can be changed.

| | |
|---|---|
| ![Organisation: a club, its farm team and the players it holds the rights to](roster-organisation.jpg) | ![Save: the list of edits, the two ways to save and the spreadsheet buttons](roster-save.jpg) |
| ![Headshot: a photo with its background cut out, placed on a player](roster-headshot.jpg) | ![Rosters: your rosters, the one the game uses and the players of every league](roster-library.jpg) |

## Use a spreadsheet (CSV)

Good for changing many players at once, in Excel, LibreOffice or Google Sheets.

1. Press **EXPORT CSV**. Choose all players or one league, sorted by team or by name. You get a file for skaters, one for goalies, and one that explains every column.
2. Change what you like and save the file as CSV.
3. Press **IMPORT CSV**. The app lists every difference. Check it on **SAVE**, then save the roster.

| You want | Do this |
|---|---|
| Change a value | Change the cell. Empty cells change nothing |
| Trade, release or sign a player | Change **Team** |
| Add a new player | Add a row without an **ID**. **First**, **Last** and **Pos** are enough: the rest comes from a similar player. Or copy a whole row and empty its ID |

- Keep the **ID** column: it says who is who.
- **Age**, **League** and the columns marked "(calc)" are only for reading.
- A value that isn't possible is named and left out.
- A player who joins an NHL or AHL club without a contract gets one year at $850,000, unless you fill in another.

## Good to know

- Rosters the game downloads are encrypted and can't be opened. Start from the default roster instead.
- Free agents can be signed through the spreadsheet only.
- A national team has room for 28 players. The spreadsheet lists its players, but squads are changed on the **TEAM** tab only.
- Tried in the game, on Linux: a roster with changed ratings, moves and new players was loaded, played with, and used to start a new franchise.
