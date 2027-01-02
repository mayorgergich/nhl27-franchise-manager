"""The match log: what happened in the game and what was heard, as text that a player can read and send. Written only while the switch is on
("match_log" in config.json), one file for each start of the game, in FOLDER/match-logs. No folder names are in it: files by their name only."""
import os, platform, queue, re, sys, threading, time
from events import HORNS, LABELS, LINE_OF, label, team_name

KEEP, LIMIT = 20, 2_000_000                     # files; letters in one of them
NO_MATCH = 17                                   # music_manager.NO_MATCH: the menus
HAPPENS = {0x390845E7: "the players line up", 0x1D6B475F: "PUCK DROPPED", 0x1134A4AC: "WHISTLE", 0x44B51FF9: "the match or a period begins", 0x3612DCAE: "the match or the period is over",
           0x10AEFF6A: "the match or the period is over"}
NAME = re.compile(r"match-\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.txt")


def version():
    """Of the app that this engine is a part of."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nhl27core", "store.py"), encoding="utf-8") as f:
            return re.search(r'^APP_VERSION = "([^"]+)"', f.read(), re.M)[1]
    except (OSError, TypeError):
        return "?"


def short(path):
    return re.split(r"[\\/]", str(path).rstrip("\\/"))[-1]


class MatchLog:
    """add() is called where the music is made: it only makes the text. A thread of its own writes it, so that a slow disk holds up no sound."""

    def __init__(self, folder, manager):
        self.folder, self.m, self.on = folder, manager, False
        self.version = version()                # now: an update puts other files here while this engine still runs
        self.lines, self.thread = queue.Queue(), None
        self.fresh()

    def fresh(self):
        self.open, self.size, self.settings, self.teams, self.score, self.scorer, self.now = False, 0, None, None, None, "", []
        self.songs = {}                         # voice -> name of the game's song

    def switch(self, on):
        if self.on and not on:
            self.stop("the match log was switched off")
        self.on = bool(on)

    def stop(self, why):
        if self.open:
            self.say(why)
            self.lines.put(None)
        self.fresh()

    def close(self):
        """The engine ends: what is still to be written."""
        self.stop("the music engine ends")
        if self.thread:
            self.lines.join()

    # --- the file

    def write(self):
        f = None
        while True:
            x = self.lines.get()
            try:
                if x is None:
                    if f:
                        f.close()
                    f = None
                elif isinstance(x, tuple):
                    os.makedirs(self.folder, exist_ok=True)
                    for old in sorted(n for n in os.listdir(self.folder) if NAME.fullmatch(n))[:-(KEEP - 1)]:
                        os.remove(os.path.join(self.folder, old))
                    f = open(os.path.join(self.folder, x[0]), "w", encoding="utf-8", errors="replace")
                elif f:
                    f.write(x + "\n"); f.flush()
            except OSError:
                f = None                        # a full disk: no log, the music goes on
            finally:
                self.lines.task_done()

    def put(self, text):
        if self.size <= LIMIT:
            self.size += len(text)
            self.lines.put(text if self.size <= LIMIT else "The log is full.")

    def say(self, text):
        n = self.m.now
        clock = n.get("Game_Clock") if self.teams else None
        game = "" if clock is None else f"P{(n.get('Game_PeriodNumber') or 0) + 1} {int(clock) // 60}:{int(clock) % 60:02d}"
        self.put(f"{time.strftime('%H:%M:%S')}  {game:9}  {text}")

    def begin(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self.write, daemon=True); self.thread.start()
        self.open = True
        self.lines.put((time.strftime("match-%Y-%m-%d_%H-%M-%S.txt"),))
        self.put(f"NHL 27 Manager {self.version}, match log of {time.strftime('%Y-%m-%d')}\n{platform.system()} {platform.release()}, {platform.version() if sys.platform == 'win32' else platform.machine()}\n"
                 "Left: the time, then the period and the game's clock. \"Yours\" is music you have set.\n")

    # --- what is set

    def setting(self, key, c):
        m, kind = self.m, c.get("source", "game")
        out = {"player": "music player", "silent": "silence", "game": "the game's own", "same": "as for all teams"}.get(kind)
        if kind == "song":
            out = f"file {short(c.get('path', ''))}" + (f", from {c['start']:g} s" if c.get("start") else "")
        elif kind == "list":
            out = f"folder or playlist {short(c.get('path', ''))}, {len(m.found.get(c.get('path'), []))} songs" + (", shuffled" if c.get("shuffle") else "")
        more = [f"{n.replace('_', ' ')} {c[n]:g}" for n in ("share", "volume", "fade_in", "fade_out", "under_horn") if n in c]
        more += ["goes on as goal song"] * bool(c.get("goal_song")) + ([f"PROBLEM: {m.problems[key]}"] if key in m.problems else [])
        return f"  {label(key)}: " + ", ".join([str(out), *more])

    def tell_settings(self):
        m = self.m; events = m.conf["events"]
        now = [f"  Music player: {'automatic' if m.conf.get('player') == 'auto' else short(m.conf.get('player'))}", *(self.setting(k, events[k]) for k in events),
               *(f"  Horn in the team intro{': ' + team_name(t) if t else ''}: {'off' if x else 'on'}" for t, x in m.conf.get("intro_horn_off", {}).items()),
               *(f"  Intro horn volume{': ' + team_name(t) if t else ''}: {x:g}" for t, x in m.conf.get("intro_horn_volume", {}).items()),
               "  Everything else: the game's own", *([f"  Songs switched off: {len(m.conf['off'])}"] if m.conf.get("off") else []), *([f"  Missing: {', '.join(m.missing)}"] if m.missing else [])]
        if now != self.settings:
            self.put("\n".join(["SETTINGS" if self.settings is None else "SETTINGS CHANGED", *now, ""]))
            self.settings = now

    # --- what happens

    def add(self, d):
        """An event of the manager (Manager.event). Nothing that goes wrong here may reach the music."""
        if not self.on:
            return
        try:
            if d["event"] == "gone":
                return self.stop("the game is gone")
            if not self.open:
                self.begin()
            self.tell_settings()
            if text := getattr(self, "on_" + d["event"].replace("-", "_"), lambda d: None)(d):
                self.say(text)
        except Exception as e:                  # noqa: BLE001
            self.put(f"(not written: {d.get('event')}, {type(e).__name__})")

    def on_wrong(self, d):
        return f"PROBLEM in the music engine: {d['what']}"

    def on_connected(self, d):
        return "the game is connected"

    def on_facts(self, d):
        if d["type"] == NO_MATCH or not d["started"]:
            if self.teams and d["type"] == NO_MATCH:
                self.say("back in the menus"); self.teams = None
            return None
        m, out = self.m, []
        if d["teams"] != self.teams:
            self.teams, self.score, self.scorer, self.now = d["teams"], d["score"], d["scorer_name"], []
            home, away = (team_name(m.team_keys[t]) if t in m.team_keys else f"team {t}" for t in d["teams"])
            out.append(f"MATCH: {away} at {home}")
        elif d["score"] != self.score:
            home, away = (team_name(m.team_keys[t]) if t in m.team_keys else f"team {t}" for t in d["teams"])
            out.append(f"{'GOAL' if sum(d['score']) > sum(self.score) else 'SCORE'}: {home} {d['score'][0]}, {away} {d['score'][1]}" + "".join(f", {LABELS[x]}" for x in LINE_OF if x.startswith("goal-") and m.now_is(x)))
            self.score = d["score"]
        if d["scorer"] >= 0 and d["scorer_name"] != self.scorer and len(d["scorer_name"]) > 2 and "\ufffd" not in d["scorer_name"] and d["scorer_name"].isprintable():     # not known in every version of the game
            self.scorer = d["scorer_name"]; out.append(f"scorer: {self.scorer}")
        for text in out:
            self.say(text)
        return None

    def on_moments(self, d):
        now = [LABELS[x] for x in LINE_OF if not x.startswith("goal-") and x not in HORNS and self.m.now_is(x)] if self.teams else []
        if now != self.now:
            self.now = now
            return "NOW: " + (", ".join(now) or "none of the special moments")
        return None

    def on_called(self, d):
        return f"PENALTY: {'the home team' if d['line'] == 'penalty-home' else 'the visitors'}"

    def on_arena(self, d):
        return f"arena: {team_name(d['team'])}" if d["team"] else None

    def on_happens(self, d):
        return HAPPENS.get(int(d["what"], 16)) if self.teams else None

    def song(self, voice):
        return self.songs.get(voice, "a song")

    def on_start(self, d):
        m, key, ours = self.m, d["line"], d["ours"]
        s = next((s for s in m.songs if s["id"] == d["song"]), {})
        self.songs[d["voice"]] = name = f"[{d['voice']}] {s.get('title') or d['name']}"
        if d["action"] == 2:
            what = "SILENCE"
        elif d["own"] is not None:
            what = f"YOURS: {short(d['own'])}" + (f" (set for {label(ours)})" if ours and ours != key else "")
        else:
            why = "switched off, but nothing else to play" if d["off"] else m.problems.get(ours) or ("not its turn (PLAYS)" if ours in m.conf["events"] else "") if ours else self.nothing(key)
            what = "THE GAME'S OWN" + (f", {why}" if why else "")
        return f"song {name}, {label(key)}, {d['total'] * 256 / 48000:.0f} s  ->  {what}"

    def nothing(self, key):
        """Why this song of the game has none of the player's: a team or a moment that is true now can be set to the game's own music."""
        m, events = self.m, self.m.conf["events"]
        for x in [x for x in LINE_OF if key in LINE_OF[x] and m.now_is(x)] + [key]:
            for k in (f"{x}:{m.home}", x):
                if events.get(k, {}).get("source") == "game":
                    return f"as set for {label(k)}"
        return "nothing set for it"

    def on_end(self, d):
        late = f", {d['missing'] / 48:.0f} ms of silence: the sound came too late" if d["missing"] and not d.get("waited") else ""
        return f"end of {self.songs.pop(d['voice'], 'a song')}, {d['ms'] / 1000:.1f} s{late}"

    def on_late_horn(self, d):
        return f"{self.song(d['voice'])} had begun before the game knew which horn it is: put right"

    def on_take(self, d):
        return f"{self.song(d['voice'])} goes on with yours: {short(d['name'])}"

    def on_play_on(self, d):
        return f"your music of {label(d['line'])} goes on until the puck is dropped"

    def on_reseat(self, d):
        return f"{self.song(d['voice'])} now plays what is set for {label(d['line'])}" if d["line"] else f"{self.song(d['voice'])} now plays the game's own"

    def on_leave(self, d):
        return f"{self.song(d['voice'])} fades out in {d['seconds']:g} s"

    def on_pause(self, d):
        return f"{self.song(d['voice'])} is paused"

    def on_resume(self, d):
        return f"{self.song(d['voice'])} goes on"
