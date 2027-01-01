#!/usr/bin/env python3
"""The player is silent between two of its songs while a menu song of the game runs, so that nothing is in stock when the game goes
on to its next menu song. That one must be the player's too. A player that was paused by hand: the game's own.
usage: python3 music_menu_check.py --songs songs.json     Stand-in game and player: nothing can be heard. Takes about 40 seconds."""
import argparse, json, os, sys, tempfile, threading, time
here = os.path.dirname(os.path.abspath(__file__))
MANAGER = sys.argv[sys.argv.index("--manager") + 1] if "--manager" in sys.argv else os.path.join(here, "..", "music"); sys.path.insert(0, MANAGER)
import music_manager, player, standin
from events import keys_of
from standin import B, Game, look, ok

a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--manager", help="another folder of the program"); a.add_argument("--port", type=int, default=27177); a = a.parse_args()
S = json.load(open(a.songs))["songs"]; menu = [s["id"] for s in S if keys_of(s["places"]) == ["menu"]]
player.backend = lambda: B
work = tempfile.mkdtemp(); own = {"source": "player"}
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), events={k: own for k in ("menu", "bap-menu", "stoppage")}, volumes=2), open(work + "/config.json", "w"))
m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()
g = Game(a.port); time.sleep(3.5)


def change(gap):
    """The player goes on to its next song by itself, with so many seconds of silence."""
    B.song, B.at = B.song + 1, -gap


def following(name, v, n, want=True, most=1.5):
    stock = len(m.player.stock) / 4 / 48000
    g.end(v, whole=True); time.sleep(.25); v = g.start(menu[n]); time.sleep(4)
    quiet = sum(x[1] is None for x in look(v)) * .08
    ok(v["own"] == want and (not want or quiet <= most), f"{name}: {'the player' if v['own'] else 'the game'}'s music, {stock:.1f} s were in stock, {quiet:.1f} s of silence")
    return v


v = g.start(menu[0]); time.sleep(4)
v = following("nothing happened", v, 1, most=.1)
change(8); time.sleep(11); v = following("the stock ran out during the song", v, 2)
change(8); time.sleep(7.9); v = following("the game's song ends while the player is silent", v, 3, most=2)
B.playing = False; time.sleep(3.5); v = following("paused by hand", v, 4, want=False)
g.s.close(); time.sleep(.3)
print(len(standin.failed), "failed", flush=True); os._exit(bool(standin.failed))
