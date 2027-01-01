#!/usr/bin/env python3
"""How long after the game's request is the music of a goal heard? Each kind of goal, timed as in logged matches (the goal, the horn 1 s later).
usage: python3 music_goal_check.py --songs songs.json [--manager FOLDER]
Parts side by side with the stand-ins of standin.py: nothing can be heard. About 40 seconds. Needs FFmpeg."""
import argparse, json, os, struct, subprocess, sys, tempfile, threading, time, wave
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27405)
a.add_argument("--manager", default=os.path.join(here, "..", "music")); a.add_argument("--part", type=int, help=argparse.SUPPRESS); a = a.parse_args()
PARTS = 3
if not a.part:
    runs = [subprocess.Popen([sys.executable, __file__, "--songs", a.songs, "--manager", a.manager, "--port", str(a.port + n), "--part", str(n + 1)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in range(PARTS)]
    out = [r.communicate()[0] for r in runs]; lines = [x for o in out for x in o.splitlines() if x.startswith(("ok  ", "FAILED", "Traceback")) or "Error" in x]
    bad = sum(not x.startswith("ok  ") for x in lines) + sum(r.returncode != 0 for r in runs); print(*lines, f"{bad} failed", sep="\n"); sys.exit(bad > 0)
sys.path[:0] = [a.manager, here]; sys.dont_write_bytecode = True
import numpy as np
import game_patch, music_manager as M, player, standin
from events import keys_of
from standin import B, Game, music, ok

info = json.load(open(a.songs)); S = info["songs"]; pick = lambda key, n=0: [s["id"] for s in S if keys_of(s["places"]) == [key]][n]
number = {t["key"]: t["id"] for t in info.get("teams", [])}; wait = time.sleep; work = tempfile.mkdtemp()
player.backend = lambda: B; standin.INTRO.clear(); standin.LEVEL[:] = [-12] * 12
HOME, AWAY, HORN, W = pick("goal-home"), pick("goal-away"), pick("goal-horn"), pick("stoppage")
TEAM = next(s["id"] for s in S if keys_of(s["places"]) == ["goal-home:tampabay", "goal-home"])


def file(song, quiet=0.0):
    p = f"{work}/{song} {quiet}.wav"
    with wave.open(p, "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(48000); f.writeframes(bytes(int(quiet * 48000) * 4) + (np.clip(music(song, 0, 48000 * 20), -1, 1) * 32767).astype("<i2").tobytes())
    return {"source": "song", "path": p}


every = {"goal-home": file(1), "goal-away": file(2), "goal-horn": file(3), "stoppage": file(9)}
EVENTS = [{**every, "goal-home:tampabay": file(4), "player-goal:Test Scorer": file(5)},
          {**every, "goal-lead": file(4), "goal-tying": file(5), "goal-power-play": file(6), "goal-away-lead": file(7), "goal-away-tying": file(8)},
          {**every, "my-goal": file(4), "goal-lead": file(5, .8)}][a.part - 1]
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), events=EVENTS, volumes=2), open(work + "/config.json", "w"))
m = M.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()


class Match(Game):
    now = {}

    def tell(self, **now):
        self.now = {**self.now, **now}; one = lambda n, row: (lambda x: x[row] if isinstance(x, list) else x)(self.now.get(n.split("_", 1)[1], 0))
        self.send(M.MOMENTS, *[one(n, row) & 0xFFFFFFFF for n, row, _ in game_patch.MOMENTS])

    def event(self, what): self.send(M.HAPPENS, what, *[0] * 8)

    def score(self, us, them, scorer=-1, user=-1, name=("", "")):
        u = lambda x: x & 0xFFFFFFFF; text = [0] * 64
        text[56], text[40] = (M.name_code(x) if x else 0 for x in name)
        self.send(M.FACTS, *map(u, [1, 1, 0, scorer, number["tampabay"], number["boston"], us, them, -1, -1, 0, 0, user, user, *[0] * 5, 0, 0, 0, 4, 0]), *text)


g = Match(a.port); wait(1); g.tell(Clock=1200, PeriodNumber=0, Strength=[5, 5]); g.score(0, 0); wait(1.5)


def late(v):
    """Seconds from the game's request to the first sound."""
    first = next((t for t, d in v["heard"] if max(map(abs, struct.unpack(f"<{len(d) // 2}h", d))) > 300), None)
    return None if first is None else round(first - v["t"] - .02, 2)


def song(v):
    return next((x[1] for x in standin.look(v, .3, .8) if x[1] is not None), None)


def goal(what, want, us, them, start=HOME, pp=(0, 0), flag=0.0, horn=True, after=3.0, most=.05, cold=False, **who):
    """The goal during play; flag: the clock's own number changes so much later than the score."""
    g.tell(OnPowerPlay=list(pp)); g.event(M.PUCK_DROPPED); g.tell(IsClockRunning=1); wait(.5); g.score(us, them, **who); t = time.monotonic()
    if flag < 0:                                # no whistle and no change of the clock at all
        pass
    else:
        wait(flag); g.event(M.WHISTLE); g.tell(IsClockRunning=0)
    h = None
    if horn:
        wait(max(0, t + 1 - time.monotonic())); h = g.start(HORN); 
    wait(max(0, t + after - time.monotonic())); g.cues.clear() if cold else None; v = g.start(start); wait(1.4 + most); x, y = late(h) if h else 0, late(v)
    ok(y is not None and most - .2 <= y <= most and song(v) == want and x is not None and x <= .05, f"{what}: song {song(v)} after {y} s" + (f", horn after {x} s" if h else ""))
    if h: g.end(h)
    g.end(v); g.tell(IsClockRunning=0); g.event(M.WHISTLE); wait(.4)


if a.part == 1:
    goal("first goal, a team's own song", 4, 1, 0, TEAM); goal("a player's goal", 5, 2, 0, scorer=3, name=("Test", "Scorer"))
    goal("the next man, the team's song again", 4, 3, 0, scorer=4, name=("Other", "Man"))
    goal("the player's again, song 0.3 s after the goal", 5, 4, 0, scorer=3, name=("Test", "Scorer"), horn=False, after=.3); goal("the visitors", 2, 4, 1, AWAY, horn=False, after=2.2)
elif a.part == 2:
    goal("go-ahead", 4, 1, 0); goal("they tie", 8, 1, 1, AWAY, horn=False, after=2.2); goal("they lead", 7, 1, 2, AWAY, horn=False, after=2.2); goal("tying", 5, 2, 2); goal("go-ahead in a power play", 4, 3, 2, pp=(1, 0))
    goal("power play", 6, 4, 2, pp=(1, 0)); goal("the clock's number comes 1.5 s late", 1, 5, 2, flag=1.5); goal("no whistle at all", 1, 6, 2, flag=-1)
else:
    goal("a file with 0.8 s of silence at its beginning is heard so much later, as it is", 5, 1, 0, most=.85, user=7, scorer=2); goal("my goal", 4, 2, 0, user=7, scorer=7); goal("my goal, song 0.3 s after the goal", 4, 3, 0, user=7, scorer=7, horn=False, after=.3); goal("home goal right after that", 1, 4, 0, user=7, scorer=2); goal("nothing lies ready in the game", 1, 5, 0, most=.2, cold=True, horn=False, user=7, scorer=2)
g.s.close(); print(len(standin.failed), "failed", flush=True); os._exit(bool(standin.failed))
