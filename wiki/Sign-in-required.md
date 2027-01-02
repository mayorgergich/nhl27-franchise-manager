# Why does the game say "Sign in required"?

**Offline:** press OK and play on, offline modes work. **Online, with "all the active profiles" in the message:** the game sees two controllers. The second one counts as a second player, who is not signed in.

This comes from the game and Faceoff, not from NHL 27 Manager.

1. Close NHL 27.
2. Unplug every controller except one. Turn wireless ones off.
3. Start the game again.

## Linux: one controller shows up twice

Some programs make a virtual copy of your controller, and the game sees both. Hide the real one:

1. Open a terminal, type `lsusb` and find your controller. Its line has a number such as `ID 3537:1022`.
2. In your Faceoff folder, open the file `my.env` in a text editor. Make it if it isn't there.
3. Add this line with your own two numbers, each with `0x` in front:

   ```
   SDL_GAMECONTROLLER_IGNORE_DEVICES=0x3537/0x1022
   ```

4. Save the file and start the game again. **START NHL 27** reads this file too.

## If it doesn't work

- **The controller does nothing now:** you hid the only one the game sees. Delete the line again.
- **The message stays with one controller:** check that you have an online ID: [NO ONLINE ID](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/No-online-ID).
- **Anything else about signing in:** ask at [Faceoff](https://github.com/MatusRiedl/nhl27-pc-faceoff), which runs the online part.

**Next:** [Play online](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/Play-online) · [It doesn't work](https://github.com/mayorgergich/nhl27-franchise-manager/wiki/It-does-not-work)
