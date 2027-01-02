#!/usr/bin/env python3
"""After a penalty the game plays a short penalty song and then a whistle song, sometimes only 5 s before the puck. Does the player's penalty song play on?
At some penalties it plays a big moment or a whistle song .17 s after the whistle and no penalty song at all (parts 7 to 13).
And sometimes a whistle song from before still runs when the penalty song is over, so that no new one begins (parts 14 to 19).
usage: python3 music_penalty_check.py --songs songs.json [--manager FOLDER]
Parts side by side with the stand-ins of standin.py: nothing can be heard. About 50 seconds. Needs FFmpeg."""
import argparse, json, os, shutil, subprocess, sys, tempfile, threading, time, wave
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27450)
a.add_argument("--manager", default=os.path.join(here, "..", "music")); a.add_argument("--part", type=int, help=argparse.SUPPRESS); a = a.parse_args()
PARTS = 19
if not a.part:
    runs = [subprocess.Popen([sys.executable, __file__, "--songs", a.songs, "--manager", a.manager, "--port", str(a.port + n), "--part", str(n + 1)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in range(PARTS)]
    out = [r.communicate()[0] for r in runs]; lines = [x for o in out for x in o.splitlines() if x.startswith(("ok  ", "FAILED", "Traceback")) or "Error" in x]
    bad = sum(not x.startswith("ok  ") for x in lines) + sum(r.returncode not in (0, 1) for r in runs) + sum("failed" not in o for o in out)
    print(*lines, f"{bad} failed", sep="\n", flush=True); sys.exit(bad > 0)
sys.path[:0] = [a.manager, here]; sys.dont_write_bytecode = True
import numpy as np
import game_patch, music_manager as M, player, standin
from events import keys_of
from standin import B, Game, music, ok

info = json.load(open(a.songs)); S = info["songs"]; pick = lambda key, n=0: [s["id"] for s in S if keys_of(s["places"]) == [key]][n]
number = {t["key"]: t["id"] for t in info.get("teams", [])}; wait = time.sleep; work = tempfile.mkdtemp()
player.backend = lambda: B; standin.INTRO.clear(); standin.LEVEL[:] = [-12] * 12; B.song = 1
W, W2, HYPE, AWAY, HOME = pick("stoppage"), pick("stoppage", 1), pick("hype"), pick("penalty-away"), pick("penalty-home")


def file(song):
    p = f"{work}/{song}.wav"
    with wave.open(p, "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(48000); f.writeframes((np.clip(music(song, 0, 48000 * 40), -1, 1) * 32767).astype("<i2").tobytes())
    return {"source": "song", "path": p}


EVENTS = [{"penalty-away": file(7), "stoppage": file(9), "hype": file(8)}, {"penalty-away": file(7)}, {"penalty-away": file(7), "power-play": file(4), "stoppage": file(9)},
          {"penalty-home": file(6), "stoppage": file(9)}, {"penalty-away": {"source": "player"}, "stoppage": file(9)}, {"penalty-away": file(7), "stoppage": file(9)},
          {"penalty-away": file(7)}, {"penalty-home": file(6), "stoppage": file(9), "hype": file(8)}, {"penalty-away": file(7), "power-play": file(4)}, {"penalty-away": file(7)},
          {"penalty-away": file(7), "penalty-home": file(6)}, {"penalty-away": file(7), "penalty-away:tampabay": {"source": "game"}}, {"penalty-away": {"source": "player"}},
          {"penalty-away": file(7)}, {"penalty-away": file(7), "stoppage": file(9)}, {"penalty-away": file(7), "power-play": file(4)}, {"penalty-away": file(7)}, {"penalty-away": file(7)}, {"penalty-away": {"source": "player"}}][a.part - 1]
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), events=EVENTS, volumes=2), open(work + "/config.json", "w"))
m = M.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()


class Match(Game):
    now = {}

    def tell(self, **now):
        self.now = {**self.now, **now}; one = lambda n, row: (lambda x: x[row] if isinstance(x, list) else x)(self.now.get(n.split("_", 1)[1], 0))
        self.send(M.MOMENTS, *[one(n, row) & 0xFFFFFFFF for n, row, _ in game_patch.MOMENTS])

    def event(self, what): self.send(M.HAPPENS, what, *[0] * 8)


g = Match(a.port); wait(1); g.tell(Clock=1000, PeriodNumber=0, Strength=[5, 5])
g.send(M.FACTS, *[x & 0xFFFFFFFF for x in [1, 1, 0, -1, number["tampabay"], number["boston"], 0, 0, -1, -1, 0, 0, -1, -1, *[0] * 5, 0, 0, 0, 4, 0]], *[0] * 64); wait(1)


def puck(v=None):
    g.event(M.PUCK_DROPPED); g.tell(IsClockRunning=1); wait(.6)
    if v:
        g.end(v)
    wait(.6)


def whistle(**now): g.event(M.WHISTLE); g.tell(IsClockRunning=0, **now)


def heard(v, frm=.5, sec=.6):
    """(song, place in it) at this time of the game's song, None: the game's own or silence."""
    return next(((n, round(at - frm, 1)) for _, n, at, _ in standin.look(v, frm, sec) if n is not None), (None, 0)) if v["own"] else (None, 0)


def penalty(long=6, song=AWAY, home=0):
    """Whistle, the game's penalty song, the line-up, and .45 s after its end a whistle song: as logged. -> both songs"""
    whistle(OnPowerPlay=[1 - home, home], Strength=[5 - home, 4 + home], DelayedPenaltyCount=1); wait(2.2)
    v = g.start(song, round(long * 48000 / 256)); wait(long - 2); g.event(M.LINE_UP); g.tell(DelayedPenaltyCount=0); wait(2); g.end(v, True); wait(.45)
    return v


def goes_on(name, old, new, song, at):
    x, y = heard(old), heard(new); ok(x[0] == song and y[0] == song and abs(y[1] - at) < .5, f"{name}: song {x[0]}, then song {y[0]} from {y[1]} s on, expected {at}")


def called(song=HYPE, home=0, strength=None, after=.17, **now):
    """Whistle, a penalty, and at once a big moment or a whistle song instead of a penalty song: as logged by a user."""
    whistle(OnPowerPlay=[1 - home, home], Strength=strength or [5 - home, 4 + home], DelayedPenaltyCount=1, **now); wait(after); return g.start(song)


def below(long=5):
    """A whistle song has begun before the play and runs on through it, then a penalty with a short song of the game: as logged by a user. -> both"""
    w = g.start(W); wait(1); puck(); wait(1); whistle(OnPowerPlay=[1, 0], Strength=[5, 4], DelayedPenaltyCount=1); wait(2.2)
    v = g.start(AWAY, round(long * 187.5)); wait(long); g.end(v, True); return v, w


def last(v, sec=.6):
    """What is heard of this song now: (song, place in it), None: the game's own or silence."""
    return next(((n, round(at, 1)) for _, n, at, _ in standin.look(v, len(v["heard"]) / 50 - sec - .1, sec) if n is not None), (None, 0)) if v["own"] else (None, 0)


if a.part not in (14, 15, 16, 18, 19):
    puck()
if a.part == 14:
    v, w = below(); wait(1.5); x = last(w); ok(heard(v)[0] == 7 and x[0] == 7 and 5 < x[1] < 7, f"the whistle song from before the play goes on with the penalty song: song {x[0]} at {x[1]} s")
    g.end(w, True); wait(.1); w = g.start(W2); wait(1.3); x = last(w); ok(x[0] == 7 and 6.5 < x[1] < 8.5, f"it is over, and the next one goes on too: song {x[0]} at {x[1]} s")
    puck(); wait(1); ok(last(w)[0] is None, "silent when the puck is dropped"); whistle(DelayedPenaltyCount=0); wait(1.5); ok(last(w)[0] is None, f"the next whistle, the same song of the game: song {last(w)[0]}")
elif a.part == 15:
    v, w = below(); wait(1.5); x = last(w); ok(x[0] == 7 and 5 < x[1] < 7, f"Whistles has a song of its own: song {x[0]} at {x[1]} s")
    puck(); wait(1); whistle(DelayedPenaltyCount=0); wait(1.5); ok(last(w)[0] == 9, f"the next whistle: song {last(w)[0]}, as Whistles says"); g.end(w); puck()
    whistle(OnPowerPlay=[0, 0], Strength=[5, 5]); wait(1); w = g.start(W2); wait(1.3); ok(last(w)[0] == 9, f"and a new whistle song: song {last(w)[0]}")
elif a.part == 16:
    v, w = below(); wait(1.5); ok(last(w)[0] != 7, f"Home power play is set: song {last(w)[0]}, not the penalty song")
elif a.part == 19:
    v, w = below(); wait(1.5); x, y = heard(v), last(w); ok(x[0] == y[0] and 5 < y[1] - x[1] < 8, f"the music player: song {x[0]} at {x[1]} s, then song {y[0]} at {y[1]} s"); puck(); wait(1)
    whistle(DelayedPenaltyCount=0); wait(1.5); ok(last(w)[0] is None, f"the next whistle: song {last(w)[0]}, the game's own")
elif a.part == 18:
    w = g.start(W); wait(1); puck(); wait(1); whistle(OnPowerPlay=[1, 0], Strength=[5, 4], DelayedPenaltyCount=1); wait(3); ok(not w["own"], "no penalty song yet: the game's own")
    wait(2.5); x = last(w); ok(x[0] == 7 and x[1] < 2.5, f"none came: the song that runs gets it, song {x[0]} at {x[1]} s"); puck(w)
    whistle(DelayedPenaltyCount=0); wait(1); w = g.start(W2); wait(.5); ok(not w["own"], "the next whistle: the game's own again")
elif a.part == 17:
    w = g.start(W); wait(1); g.pause(w); v = penalty(); n = g.start(W2); wait(1.3); goes_on("the one from before is paused, and a new one begins", v, n, 7, 6); puck(n)
    whistle(DelayedPenaltyCount=0); wait(.5); w["paused"] = False; wait(1); ok(last(w)[0] is None, f"the next whistle, the paused one goes on: song {last(w)[0]}, the game's own")
elif a.part == 1:
    v = penalty(); w = g.start(W); wait(1.3); goes_on("the whistle song after the penalty song", v, w, 7, 6)
    g.end(w); wait(.3); h = g.start(HYPE); wait(1.3); goes_on("the game changes its song once more", v, h, 7, 7.3); puck(h)
    whistle(); wait(1); w = g.start(W2); wait(1.3); ok(heard(w)[0] == 9, f"the next whistle: song {heard(w)[0]}, as Whistles says"); puck(w)
    v = penalty(5); w = g.start(W); wait(1.3); ok(heard(v)[1] < .3, f"the next penalty begins with a new song, at {heard(v)[1]} s"); goes_on("and goes on too", v, w, 7, 5)
elif a.part == 2:
    v = penalty(); w = g.start(W); wait(1.3); goes_on("nothing set for Whistles", v, w, 7, 6); puck(w)
    loud = lambda t: standin.look(v, t, .2)[0][3]; ok(abs(loud(4) - loud(5.5)) < 1, f"no long fade where the song goes on: {loud(4):.0f} dB, {loud(5.5):.0f} dB")
    whistle(); wait(1); w = g.start(W2); ok(not w["own"], "the next whistle: the game's own again")
elif a.part == 3:
    v = penalty(); w = g.start(W); wait(1.3); ok((heard(v)[0], heard(w)[0]) == (7, 4), f"Home power play is set: song {heard(v)[0]}, then song {heard(w)[0]}")
    ok(heard(w)[1] < .3, f"from its beginning: {heard(w)[1]} s"); loud = lambda v, t: standin.look(v, t, .2)[0][3]
    ok(loud(v, 4) > loud(v, 5.5) + 3, f"the penalty song then ends softly with the game's own: {loud(v, 4):.0f} dB, {loud(v, 5.5):.0f} dB"); puck(w)
elif a.part == 4:
    v = penalty(song=HOME, home=1); w = g.start(W); wait(1.3); goes_on("home penalty, one man less", v, w, 6, 6)
    n = len(w["heard"]); wait(2.9); g.event(M.PUCK_DROPPED); g.tell(IsClockRunning=1); wait(.5); g.pause(w); n = len(w["heard"]); wait(5)
    ok(standin.look(w, n / 50 - .3)[-1][1] is None, "silent when the puck is dropped")
    whistle(); wait(1); w["paused"] = False; wait(1.5); got = heard(w, n / 50 + .4, .8); ok(got[0] == 9, f"the game goes on with the same whistle song: song {got[0]}, as Whistles says")
elif a.part == 5:
    v = penalty(); w = g.start(W); wait(1.3); x, y = heard(v), heard(w); ok(x[0] == y[0] == 1 and abs(y[1] - x[1] - 6) < 1.5, f"the music player: song {x[0]} at {x[1]:.1f} s, then song {y[0]} at {y[1]:.1f} s"); puck(w)
    whistle(); wait(1); w = g.start(W2); wait(1.3); ok(heard(w)[0] == 9, f"the next whistle: song {heard(w)[0]}, as Whistles says")
elif a.part == 7:
    v = called(); wait(1.5); ok(heard(v)[0] == 7 and heard(v)[1] < .3, f"a big moment instead of the penalty song: song {heard(v)[0]} from {heard(v)[1]} s on")
    wait(2); g.end(v); wait(.3); w = g.start(W); wait(1.3); goes_on("and the whistle song after it", v, w, 7, 3.5); puck(w)
    whistle(DelayedPenaltyCount=0); wait(1); w = g.start(W2); wait(.5); ok(not w["own"], "the next whistle, still one man more: the game's own again"); puck(w)
    v = called(strength=[5, 3]); wait(1.3); ok(heard(v)[0] == 7 and heard(v)[1] < .3, f"the next penalty, two men more: song {heard(v)[0]} from {heard(v)[1]} s on")
elif a.part == 8:
    v = called(W, home=1); wait(1.5); ok(heard(v)[0] == 6 and heard(v)[1] < .3, f"home penalty, a whistle song: song {heard(v)[0]} from {heard(v)[1]} s on"); puck(v)
    whistle(DelayedPenaltyCount=0); wait(1); v = g.start(HYPE); wait(1.3); ok(heard(v)[0] == 8, f"the next whistle: song {heard(v)[0]}, as Big moments says")
elif a.part == 9:
    v = called(); wait(1.5); ok(heard(v)[0] == 4, f"Home power play is set: song {heard(v)[0]}")
elif a.part == 10:
    v = called(); wait(2); g.end(v); wait(.1); w = g.start(AWAY, round(6 * 187.5)); wait(1.5); ok(heard(w)[0] == 7, f"a big moment and then a penalty song after all: song {heard(v)[0]}, then song {heard(w)[0]}")
    g.end(w, True); wait(.3); w = g.start(W); wait(1.3); ok(heard(w)[0] == 7, f"and the whistle song: song {heard(w)[0]}")
elif a.part == 11:
    v = called(strength=[4, 4]); wait(1); ok(not v["own"], "both teams lose a man: the game's own"); puck(v)
    whistle(Strength=[5, 5], OnPowerPlay=[0, 0], DelayedPenaltyCount=0); wait(.3); puck(); g.tell(Strength=[5, 6]); wait(.1)
    v = called(strength=[5, 5]); wait(1); ok(not v["own"], "the goalie goes back in: that is no penalty"); puck(v)
    whistle(Strength=[5, 5], OnPowerPlay=[0, 0], DelayedPenaltyCount=0); wait(1); v = g.start(HYPE); wait(1); ok(not v["own"], "a whistle without a penalty: the game's own")
elif a.part == 12:
    v = called(); wait(1); ok(not v["own"], "this team keeps the game's own penalty songs: the game's own")
elif a.part == 13:
    v = called(); wait(1.5); ok(heard(v)[0] == 1, f"the music player: song {heard(v)[0]}"); puck(v)
    whistle(DelayedPenaltyCount=0); wait(1); w = g.start(W2); wait(.5); ok(not w["own"], "the next whistle: the game's own again")
else:
    whistle(OnPowerPlay=[1, 0], DelayedPenaltyCount=1); wait(1); g.event(M.LINE_UP); wait(.1); v = g.start(AWAY, round(5.9 * 48000 / 256)); wait(5.9); g.end(v, True); wait(.3)
    w = g.start(W); wait(1); got = {n for _, n, _, _ in standin.look(w, .2)}; ok(got == {None}, f"a whistle song that begins just before the puck, after the fade: {got or '-'}"); puck(w)
    whistle(OnPowerPlay=[0, 0]); wait(1); w = g.start(W); wait(1.3); ok(heard(w)[0] == 9, f"a whistle without a penalty: song {heard(w)[0]}")
g.s.close(); shutil.rmtree(work, ignore_errors=True); print(len(standin.failed), "failed", flush=True); os._exit(bool(standin.failed))
