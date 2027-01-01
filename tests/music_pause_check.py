#!/usr/bin/env python3
"""The game's own pause menu during the team intro, and the song pop-up while the puck is in play.
usage: python3 music_pause_check.py --songs songs.json --proofs FOLDER [--manager FOLDER]
Four parts side by side with the stand-ins of the Music Manager's proofs folder: nothing can be heard. About 30 seconds. Needs FFmpeg."""
import argparse, json, os, struct, subprocess, sys, tempfile, threading, time, wave
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--proofs", required=True); a.add_argument("--port", type=int, default=27305)
a.add_argument("--manager", default=os.path.join(here, "..", "music")); a.add_argument("--part", type=int, help=argparse.SUPPRESS); a = a.parse_args()
if not a.part:
    runs = [subprocess.Popen([sys.executable, __file__, "--songs", a.songs, "--proofs", a.proofs, "--manager", a.manager, "--port", str(a.port + n), "--part", str(n + 1)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in range(4)]
    out = [r.communicate()[0] for r in runs]; lines = [x for o in out for x in o.splitlines() if x.startswith(("ok  ", "FAILED", "Traceback")) or "Error" in x]
    bad = sum(not x.startswith("ok  ") for x in lines) + sum(r.returncode != 0 for r in runs); print(*lines, f"{bad} failed", sep="\n"); sys.exit(bad > 0)
sys.path[:0] = [a.manager, a.proofs]; sys.dont_write_bytecode = True
import numpy as np
import game_patch, music_manager as M, player, sources, standin
from events import keys_of
from standin import B, Game, look, music, ok

S = json.load(open(a.songs))["songs"]; pick = lambda key, n=0: [s["id"] for s in S if keys_of(s["places"]) == [key]][n]
I, W = pick("team-intro"), pick("stoppage"); wait = time.sleep; work = tempfile.mkdtemp()
player.backend = lambda: B; standin.INTRO.clear(); standin.LEVEL[:] = [-12] * 12


def file(song, folder=""):
    os.makedirs(f"{work}/{folder}", exist_ok=True); p = f"{work}/{folder}/Song {song}.wav"
    with wave.open(p, "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(48000); f.writeframes((np.clip(music(song, 0, 48000 * 60), -1, 1) * 32767).astype("<i2").tobytes())
    return p


for n in (4, 5, 6, 7): file(n, "whistles")
M.LEAD, M.LEAD_PERIOD, M.LEAD_FIRST, M.SETTLE = 3.0, 5.0, 5.0, 1.0
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), volumes=2, events={"team-intro": {"source": "song", "path": file(2)}, "stoppage": {"source": "list", "path": f"{work}/whistles"}}), open(work + "/config.json", "w"))
m = M.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()


class Match(Game):
    now, kind = {}, 0

    def get(self, n):
        d = super().get(n)
        if n == 5 and self.kind != 6:
            self.kind = d[4]; return d
        if self.kind == 6:
            text = d[4:].split(b"\0")[0].decode() if len(d) > 4 else ""
            self.popups.append((time.monotonic(), struct.unpack("<I", d[:4])[0], text))
        self.kind = 0
        return d

    popups = []

    def tell(self, **now):
        self.now = {**self.now, **now}; one = lambda n, row: (lambda x: x[row] if isinstance(x, list) else x)(self.now.get(n.split("_", 1)[1], 0))
        self.send(M.MOMENTS, *[one(n, row) & 0xFFFFFFFF for n, row, _ in game_patch.MOMENTS])

    def event(self, what): self.send(M.HAPPENS, what, *[0] * 8)
    def drop(self): self.event(M.PUCK_DROPPED); self.tell(IsClockRunning=1)
    def whistle(self): self.tell(IsClockRunning=0); self.event(M.WHISTLE)


g = Match(a.port); wait(1); g.tell(Clock=1200, PeriodNumber=0, Strength=[5, 5]); wait(.5); g.event(M.BEGINS)
at = lambda v: len(v["heard"]) / 50
if a.part in (1, 2, 3):
    i = g.start(I); wait(2)
    if a.part < 3: g.event(M.LINE_UP); wait(1.5)
    t = at(i); long = {1: 30, 2: 8, 3: 8}[a.part]; g.pause(i); wait(long); i["paused"] = False
    if a.part == 3: wait(1); g.event(M.LINE_UP)
    wait(2.2); q = look(i, t, 2.0); songs = [x[1] for x in q]; holes = sum(x is None for x in songs); turns = sum(x != y for x, y in zip(songs, songs[1:]))
    steps = [round(float((y[2] - x[2]) - (y[0] - x[0])), 2) for x, y in zip(q, q[1:]) if x[1] == y[1] == 2]
    ok(holes <= 1 and turns <= 2 and max(map(abs, steps), default=9) < .25, f"paused for {long} s {'before' if a.part == 3 else 'after'} the line-up: the intro goes on without holes: {holes} of {len(q)} silent, {turns} changes, largest step {max(map(abs, steps), default=0)} s")
    leaves = [l for l in open(work + "/log.jsonl") if '"event": "leave"' in l]; ok(len(leaves) <= 1, f"it ends once, not again and again: {len(leaves)}")
    if a.part == 2:
        wait(1.5); e = look(i, at(i) - .4); ok(e[-1][1] is None, "and still ends softly just before the puck, which comes later by the length of the pause")
    g.drop(); wait(.6); e = look(i, at(i) - .3); ok(all(x[1] is None for x in e), "silent when the puck is dropped")
else:
    # As in two logged matches: the whistle song that began before the first puck runs on in the game for 20 seconds of play
    i = g.start(I); wait(1); w = g.start(W); wait(1.5); g.event(M.LINE_UP); wait(5.1); g.end(i); t, n = time.monotonic(), at(w); g.drop(); wait(6)
    shown = [x for x in g.popups if x[0] > t and x[2]]; q = look(w, n + .3)
    ok(not shown, f"the puck is in play and the game's song runs on: no pop-up {[(round(x[0] - t, 1), x[2]) for x in shown]}"); ok(all(x[1] is None for x in q), f"and no music {sorted({str(x[1]) for x in q})}")
    t = time.monotonic(); x = g.start(W); wait(1.5); shown = [p for p in g.popups if p[0] > t and p[2]]; ok(not shown, f"a song that the game begins in play: no pop-up {[p[2] for p in shown]}"); g.end(x)
    g.pause(w); wait(2.5); t = time.monotonic(); n = at(w); g.whistle(); wait(.1); w["paused"] = False; wait(1.5); q = look(w, n + .2); shown = [p for p in g.popups if p[0] > t and p[2]]
    ok(q and all(x[1] is not None for x in q), f"the whistle: music at once {sorted({str(x[1]) for x in q})}"); ok(len(shown) == 1 and shown[0][1] == 1, f"and its pop-up, once {[p[1:] for p in shown]}")
    for rate in (44100, 48000, 96000):          # any WAV becomes the same sound for the game
        for codec in ("pcm_s16le", "pcm_s24le", "pcm_f32le"):
            for ch in (1, 2):
                p = f"{work}/x.wav"; subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", f"{work}/Song 2.wav", "-t", "8", "-ar", str(rate), "-ac", str(ch), "-c:a", codec, p], check=True)
                d = sources.decode(p, "anull"); n = len(d.stdout.read()); d.wait()
                if abs(n / 4 / 48000 - 8) > .03: ok(False, f"{rate} {codec} {ch}: {n / 4 / 48000:.2f} s instead of 8")
    ok(True, "WAV at 44.1, 48 and 96 kHz, 16, 24 and 32 bit, mono and stereo: the right length")
    info = sources.Library._look(file(3)); ok(sources.title_and_artist(info) == ("Song 3", ""), "a WAV without tags: the file's name is the title")
g.s.close(); print(len(standin.failed), "failed"); sys.stdout.flush(); os._exit(bool(standin.failed))
