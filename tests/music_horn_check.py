#!/usr/bin/env python3
"""One file with the horn and the goal song (the switch of the line Goal horn): the game plays two sounds, and the file goes on from one to the other.
usage: python3 music_horn_check.py --songs songs.json [--manager FOLDER]
Parts side by side with the stand-ins of standin.py: nothing can be heard. About 40 seconds. Needs FFmpeg."""
import argparse, json, os, subprocess, sys, tempfile, threading, time, wave
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27550)
a.add_argument("--manager", default=os.path.join(here, "..", "music")); a.add_argument("--part", type=int, help=argparse.SUPPRESS); a = a.parse_args()
PARTS = 16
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
player.backend = lambda: B; standin.INTRO.clear(); standin.LEVEL[:] = [-12] * 12
W, GOAL, HORN = pick("stoppage"), pick("goal-home"), pick("goal-horn")


def file(song):
    p = f"{work}/{song}.wav"
    with wave.open(p, "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(48000); f.writeframes((np.clip(music(song, 0, 48000 * 40), -1, 1) * 32767).astype("<i2").tobytes())
    return {"source": "song", "path": p}


ONE = {**file(3), "goal_song": True}
HORNS = {"goal-horn": file(3), "horn-final": file(5), "horn-overtime": file(6), "horn-shootout": {**file(7), "goal_song": True}, "horn-away": {"source": "silent"}}
EVENTS = [{"goal-horn": ONE, "goal-home": file(5), "stoppage": file(9)}, {"goal-horn": ONE}, {"goal-horn": ONE, "goal-tying": file(6), "goal-home:tampabay": file(7)},
          {"goal-horn": file(3), "goal-home": file(5)}, {"goal-horn:tampabay": ONE, "goal-home:tampabay": file(7), "my-goal": file(8)}, {"goal-horn": ONE}, {"goal-horn": ONE}, {"goal-horn": ONE},
          {"goal-horn:tampabay": ONE, "goal-home:tampabay": {"source": "silent"}, "goal-lead:tampabay": {"source": "silent"}, "goal-tying": {"source": "silent"}},
          {"goal-horn": ONE, "goal-lead:tampabay": {"source": "silent"}, "goal-tying": {"source": "silent"}},
          *[HORNS] * 4, {"goal-horn": file(3), "horn-final": {"source": "silent"}, "horn-overtime": {"source": "silent"}, "horn-overtime:tampabay": {"source": "game"}}, {"goal-horn": ONE}][a.part - 1]
PLACE = next(s["places"][0] for s in S if s["id"] == HORN)
MORE = {6: dict(intro_horn_off={"": True}), 7: dict(intro_horn_off={"boston": True}, horns={PLACE: "boston"}), 8: dict(intro_horn_volume={"": 1.5, "tampabay": .5})}.get(a.part, {})       # 7: the same horn was heard in Boston before
if a.part == 16:                                # the game has the horn of this arena 6 dB louder than the goal song
    json.dump(dict(info, horn_levels={"0": 2, f"0:{number['tampabay']}": 6}), open(work + "/songs.json", "w")); a.songs = work + "/songs.json"
json.dump(dict(MORE, port=a.port, songs=os.path.abspath(a.songs), events=EVENTS, volumes=2), open(work + "/config.json", "w"))
m = M.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()


class Match(Game):
    now = {}

    def tell(self, **now):
        self.now = {**self.now, **now}; one = lambda n, row: (lambda x: x[row] if isinstance(x, list) else x)(self.now.get(n.split("_", 1)[1], 0))
        self.send(M.MOMENTS, *[one(n, row) & 0xFFFFFFFF for n, row, _ in game_patch.MOMENTS])

    def event(self, what, *more): self.send(M.HAPPENS, what, *more, *[0] * (8 - len(more)))

    def score(self, us, them, scorer=-1, user=-1):
        self.send(M.FACTS, *[x & 0xFFFFFFFF for x in [1, 1, 0, scorer, number["tampabay"], number["boston"], us, them, -1, -1, 0, 0, user, user, *[0] * 5, 0, 0, 0, 4, 0]], *[0] * 64)


g = Match(a.port); wait(1); g.tell(Clock=1200, PeriodNumber=0, Strength=[5, 5]); g.score(0, 0); wait(1)
length = lambda s: round(s * 48000 / 256)


def puck(v=None):
    g.event(M.PUCK_DROPPED); g.tell(IsClockRunning=1); wait(.6)
    if v:
        g.end(v)
    wait(.6)


def goal(us, them=0, horn=5.0, song=5.3, **who):
    """The goal, the horn 1 s later (horn: its length in the game), the game's goal song so long after the horn began. -> both"""
    g.score(us, them, **who); g.event(M.WHISTLE); g.tell(IsClockRunning=0); wait(1)
    h, t, v = g.start(HORN, length(horn)), time.monotonic(), None
    for at, what in sorted([(horn, "end"), (song, "song")]):
        wait(max(0, t + at - time.monotonic()))
        if what == "end":
            g.end(h, True)
        else:
            v = g.start(GOAL)
    return h, v


def heard(v, frm=.5, sec=.6):
    """(song, place in it) so long after the beginning of this song of the game"""
    return next(((n, round(float(at), 1)) for _, n, at, _ in standin.look(v, frm, sec) if n is not None), (None, 0)) if v["own"] else (None, 0)


def both(name, h, v, song, at, frm=.6):
    """at: the place in the file that is heard frm seconds after the game's goal song began"""
    x, y = heard(h), heard(v, frm); ok(x[0] == 3 and abs(x[1] - .5) < .3 and y[0] == song and abs(y[1] - at) < .5, f"{name}: horn {x}, then song {y}, expected {(song, at)}")


def horn(name, song, long=2.0):
    """A horn now. song: whose sound is heard from the first moment on, 0 = the game's own, None = silence"""
    h = g.start(HORN, length(long)); wait(1.3); x = heard(h); first = {n for _, n, _, _ in standin.look(h, .12, 1)} if h["own"] else {None}
    ok((0 if not h["own"] and not h["silent"] else x[0]) == song and (not song or x[1] < .8 and first == {song}), f"{name}: song {x[0]} at {x[1]} s, silent {h['silent']}, heard {first}"); g.end(h, True); return h


def scored(side, **now):
    """A goal as the game says it in the shootout: the score stays"""
    g.event(M.GOAL_EVENT, 0, 0, 0, 0, side); g.event(M.WHISTLE); g.tell(IsClockRunning=0, CurrentWhistleReason=2, **now); wait(1)


if a.part == 11:
    puck(); g.score(1, 0); g.event(M.WHISTLE); g.tell(IsClockRunning=0); wait(1); horn("a goal of the home team", 3); puck()
    g.score(1, 1); g.event(M.WHISTLE); g.tell(IsClockRunning=0); wait(1); horn("a goal of the visitors", None); puck()
    g.score(2, 1); g.event(M.WHISTLE); g.tell(IsClockRunning=0); wait(1); horn("the next one of the home team", 3); puck()
    g.tell(PeriodNumber=2, Clock=30); wait(3); g.tell(Clock=1); wait(1); g.tell(Clock=0, IsGameOver=1, IsClockRunning=0); wait(.07); horn("the end of the game", 5)
elif a.part == 12:          # nothing says before that it is the end: an empty clock is not known, or the computer is busy
    puck(); g.score(1, 0); wait(5); g.tell(IsGameOver=1, IsClockRunning=0); h = horn("the end, without any notice", 5)
    g.end(g.start(W)); g.tell(IsGameOver=0, PeriodNumber=2, Clock=1); g.score(1, 1); wait(5); horn("a tie when the clock runs out is no end", 3)
elif a.part == 13:
    g.tell(OTGame=1, PeriodNumber=3, Clock=200); puck(); g.score(1, 0); g.event(M.WHISTLE); g.tell(IsClockRunning=0, IsGameOver=1); wait(1); horn("the overtime winner", 6); wait(.5); horn("and then the final horn", 5)
elif a.part == 14:
    g.tell(OTGame=1, SOGame=1, PeriodNumber=255, Clock=0); wait(.5); scored(0); h, t = g.start(HORN, length(3)), time.monotonic(); wait(3); g.end(h, True); wait(.3); v = g.start(GOAL); wait(1.3)
    x, y = heard(h), heard(v); ok(x[0] == 7 and y[0] == 7 and abs(y[1] - 3.6) < .5, f"a goal in the shootout, its file goes on as goal song: horn {x}, then {y}"); puck(v)
    scored(1); horn("the visitors in the shootout", None); puck(); wait(4)
    g.score(1, 0); g.tell(IsGameOver=1, IsClockRunning=0); wait(.1); horn("the shootout is over", 5)
elif a.part == 15:
    g.tell(OTGame=1, PeriodNumber=3, Clock=200); puck(); g.score(1, 0); g.event(M.WHISTLE); g.tell(IsClockRunning=0); wait(1); horn("overtime, this team keeps the game's horn", 0); wait(4)
    g.tell(IsGameOver=1); horn("the final horn is off, without any notice", None)
elif a.part == 16:
    loud = lambda v, frm: np.median([d for _, n, _, d in standin.look(v, frm, 1) if n is not None])
    t = g.start(pick("broadcast")); wait(1.5); i = g.start(HORN, length(4)); wait(2); g.end(i, True); g.end(t); puck()
    h, v = goal(1, horn=3, song=3.3); wait(2); both("a file with horn and goal song where the game has the horn louder", h, v, 3, 3.6)
    x, y = loud(h, .1) - loud(v, .5), loud(i, .5) - loud(v, .5)
    ok(-6.6 < x < -5.4, f"its horn is as much softer, from the first moment on: {x:.1f} dB against the goal song"); ok(abs(y) < .6, f"the horn of the introduction is as it was: {y:.1f} dB")
elif a.part == 1:
    h = g.start(HORN, length(3)); wait(3); g.end(h, True); wait(.3); v = g.start(GOAL); wait(1.3); both("the horn of the introduction ends with the game's", h, v, 5, .6); puck(v)
    h, v = goal(1); wait(1.5); both("after the horn", h, v, 3, 5.6); g.end(v); wait(.4); w = g.start(W); wait(1); x = heard(w, .3); ok(x[0] == 9, f"the whistle song after it: {x[0]}"); puck(w)
    h, v = goal(2); wait(1.5); both("the next goal has the file from its beginning", h, v, 3, 5.6)
elif a.part == 2:
    puck(); h, v = goal(1, horn=6, song=3); wait(1.5); both("the game's goal song begins 3 s before the horn is over", h, v, 3, 6.6, 3.6)
    early = {n for _, n, _, _ in standin.look(v, .2, 2.4)}; ok(early == {3}, f"and has the file from its own beginning: {early}")
    late = {n for _, n, _, _ in standin.look(h, 4.2, 1.5)}; ok(late == {None}, f"the rest of the horn is silent then: {late}")
    gap = sum(n is None for _, n, _, _ in standin.look(v, 2.9, 1)) * .08; ok(gap < .4, f"the break between them: {gap:.2f} s"); puck(v)
    h, v = goal(2); wait(.8); n = len(v["heard"]) / 50; v["paused"] = True; wait(4); v["paused"] = False; wait(1.2); x = heard(v, n + .3)
    ok(x[0] == 3 and abs(x[1] - 5.3 - n) < .8, f"the whole game stood still for 4 s: song {x[0]} goes on at {x[1]} s, expected {5.3 + n:.1f}")
    g.event(M.LINE_UP); wait(6.8); x = standin.look(v)[-1]; ok(x[1] is None, f"silent when the puck is dropped: {x[1]}"); puck(v)
elif a.part == 3:
    puck(); h, v = goal(1, horn=3, song=3.3); wait(1.3); both("a goal song of this team alone stays", h, v, 7, .6); puck(v)
    g.score(1, 2); wait(.3); h, v = goal(2, 2, horn=3, song=3.3); wait(1.3); both("a tying goal has its own", h, v, 6, .6)
elif a.part == 4:
    puck(); h, v = goal(1, horn=3, song=3.3); wait(1.3); both("switch off: two files as always", h, v, 5, .6)
elif a.part >= 9:
    puck(); h, v = goal(1, horn=3, song=3.3); wait(1.3)
    if a.part == 9: both("a go-ahead goal on silence does not cut the file", h, v, 3, 3.6)
    else: x = heard(v); ok(v["silent"] and x[0] is None, f"a go-ahead goal on silence for this team alone goes before a horn for all: silent {v['silent']}, song {x[0]}")
    puck(v); g.score(1, 2); wait(.3); h, v = goal(2, 2, horn=3, song=3.3); wait(1.3); both("a tying goal on silence does not cut the file", h, v, 3, 3.6)
elif a.part >= 6:
    t = g.start(pick("broadcast")); wait(1.5); i = g.start(HORN, length(4)); wait(2); g.end(i, True); wait(.3); x = heard(i); loud = [d for _, n, _, d in standin.look(i, .5, 1) if n is not None]
    if a.part == 6: ok(i["silent"] and x[0] is None, f"no horn in the introduction: silent {i['silent']}, song {x[0]}")
    if a.part == 7: ok(x[0] == 3, f"the switch of another team does not count here: song {x[0]}")
    g.end(t); puck(); h, v = goal(1, horn=5, song=3); wait(1.5); both("the horn of a goal is heard, and the file goes on", h, v, 3, 3.6)
    if a.part == 8: less = np.median(loud) - np.median([d for _, n, _, d in standin.look(h, .5, 1) if n is not None]); ok(-9 < less < -3, f"the intro horn at half the volume: {less:.1f} dB against the horn of a goal")
else:
    puck(); h, v = goal(1, horn=3, song=3.3, scorer=2, user=7); wait(1.3); both("both set for this team: the file of the horn", h, v, 3, 3.6); puck(v)
    h, v = goal(2, horn=3, song=3.3, scorer=7, user=7); wait(1.3); both("the goal of one's own pro has its own", h, v, 8, .6)
g.s.close(); print(len(standin.failed), "failed", flush=True); os._exit(bool(standin.failed))
