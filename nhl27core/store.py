"""The manager's own folder (gamedata.user_dir()): snapshots, backups, staging + journal, drafts, settings.
And every write into the game's save folder: verified backup -> staged slot read back and verified -> journal ->
two renames -> verified again. Rules that never bend:
  - no write while the emulator that owns the save folder runs (emulator.lock_state);
  - never write BeAGM12-14 (the game's backup pool); only BeAGM0-11 are created or updated, and custom rosters (nhl27core.rosters);
  - never overwrite or delete a backup or snapshot; every write is read back and verified.
Slot names are reused by the game, so every copy's manifest names the franchise it holds ("franchise": id, team, GM,
in-game date) and franchises/<slot>.json keeps which franchise the slot holds now (identity.decide).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

from . import emulator
from .container import read_param
from .identity import FIELDS, decide, identity_of, label
from .places import ROSTER
from .settings import Settings, atomic_write_json, fsync_dir as _fsync_dir
from .franchise import (ACC_KEY, CEILING, PLAYER_CHUNK, TARGET_KEY, TIER_KEY, FranchiseSave, is_backup_pool, is_writable_slot,
                        rating_part)

APP_VERSION = "0.20.0"
STAGING_NAME = "_FranchiseManager"
FINAL_STATES = {"done", "aborted", "rolled-back"}
CUSTOM_ROSTER = r"RosterCustom(\d|10)"
_LINEAGE_LOCK = threading.RLock()


def slot_file(home_sub: Path, save_dir: Path, slot: str, ext: str = ".json") -> Path:
    """<sub>/<slot>@<folder hash>.json: each save folder has its own."""
    sd = Path(save_dir).resolve()
    return Path(home_sub) / f"{slot}@{hashlib.sha256(str(sd).encode()).hexdigest()[:10]}{ext}"


class SafetyError(Exception):
    """A write was refused; nothing in the save folder was changed."""


class SaveChanged(SafetyError):
    """The slot changed since the edits were made (the game saved meanwhile)."""


# ---------------------------------------------------------------- hashing and copying
def _files(slot: Path) -> list[str]:
    return sorted(p.relative_to(slot).as_posix() for p in Path(slot).rglob("*") if p.is_file())


def read_tree(slot: Path, attempts: int = 5) -> dict:
    """{relpath: bytes} of a slot folder, read so that no file changed while it was read (sizes and mtimes equal
    before and after); retried a few times if the game is writing."""
    slot = Path(slot)
    for _ in range(attempts):
        names = _files(slot)
        st1 = {n: (os.stat(slot / n).st_size, os.stat(slot / n).st_mtime_ns) for n in names}
        content = {n: (slot / n).read_bytes() for n in names}
        names2 = _files(slot)
        st2 = {n: (os.stat(slot / n).st_size, os.stat(slot / n).st_mtime_ns) for n in names2}
        if names == names2 and st1 == st2 and all(len(content[n]) == st1[n][0] for n in names):
            return content
        time.sleep(0.4)
    raise SafetyError(f"{slot.name} kept changing while it was read")


def tree_hash(content: dict) -> tuple[str, dict]:
    files = {n: {"sha256": hashlib.sha256(b).hexdigest(), "size": len(b)} for n, b in sorted(content.items())}
    h = hashlib.sha256()
    for n, f in files.items():
        h.update(n.encode() + b"\0" + f["sha256"].encode() + b"\n")
    return h.hexdigest(), files


def slot_hash(slot: Path) -> str:
    return tree_hash(read_tree(slot))[0]


def move(src: Path, dst: Path) -> None:
    """Rename a folder. On Windows a virus scanner or the search index can hold a file open for a moment: try again."""
    for wait in (0.1, 0.3, 0.6, 1, 2, None):
        try:
            return os.rename(src, dst)
        except PermissionError:
            if wait is None or sys.platform != "win32":
                raise
            time.sleep(wait)


def write_tree(content: dict, dst: Path, mtimes: dict | None = None) -> None:
    """Write {relpath: bytes} into a NEW folder dst, fsynced."""
    dst = Path(dst)
    dst.mkdir(parents=False)
    for n, b in content.items():
        p = dst / n
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(b)
            fh.flush()
            os.fsync(fh.fileno())
        if mtimes and n in mtimes:
            os.utime(p, ns=(mtimes[n], mtimes[n]))
    for d in sorted({(dst / n).parent for n in content}, key=lambda x: -len(x.parts)):
        _fsync_dir(d)
    _fsync_dir(dst)


def verify_tree(dst: Path, files: dict) -> None:
    content = read_tree(dst)
    _, got = tree_hash(content)
    if got != files:
        raise SafetyError(f"verification of {dst} failed: the copy differs from the source")


def stamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


# ---------------------------------------------------------------- the manager's folder
class Home(Settings):
    def __init__(self, root: Path | None = None):
        super().__init__(root)
        for sub in ("snapshots", "backups", "staging", "drafts", "cache", "franchises"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self._ident_cache: dict[str, dict] = {}

    def sub(self, name: str) -> Path:
        return self.root / name

    def log(self, event: dict) -> None:
        event = {"time": datetime.datetime.now().isoformat(timespec="seconds"), **event}
        with open(self.root / "history.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")

    def edited_at(self, slot: str, h: str) -> str | None:
        """When the manager last wrote this slot's CURRENT content (apply, new slot, trade / signing, restore): the
        game's load list shows the source's date and time after an edit."""
        try:
            lines = (self.root / "history.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError:
            return None
        for ln in reversed(lines):
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            op = str(e.get("op", ""))
            if e.get("slot") == slot and e.get("hash") == h and (op in ("update", "new-slot", "restore")
                                                                   or op.startswith("tx-")):
                return e.get("time")
        return None

    # snapshots and backups ----------------------------------------
    def _manifests(self, kind: str, slot: str) -> list[dict]:
        out = []
        base = self.root / kind / slot
        if not base.is_dir():
            return out
        for d in base.iterdir():
            m = d / "manifest.json"
            if not m.is_file():
                continue
            try:
                man = json.loads(m.read_text(encoding="utf-8"))
            except ValueError:
                continue
            man["path"] = str(d)
            man["kind"] = kind
            out.append(man)
        return out

    def _copy_identity(self, man: dict) -> dict:
        key = man["path"]
        if key not in self._ident_cache:
            try:
                self._ident_cache[key] = identity_of(Path(man["path"]) / man["slot"])
            except (OSError, ValueError, KeyError):
                self._ident_cache[key] = {"team": "", "gm": "", "date": "", "title": man.get("title", "")}
        return self._ident_cache[key]

    def all_copies(self, slot: str, save_dir: Path | None = None) -> list[dict]:
        """Snapshots and backups of a slot, newest first, each with "franchise" {id, team, gm, date}. Copies made
        before franchise ids existed (no "franchise" in the manifest) get one here, oldest first by the same rule
        as a slot being opened (identity.decide); their manifests are not rewritten."""
        mans = self._manifests("snapshots", slot) + self._manifests("backups", slot)
        if save_dir is not None:
            want = str(Path(save_dir).resolve())
            mans = [m for m in mans if m.get("save_dir") == want]
        mans.sort(key=lambda m: (m.get("time", ""), Path(m["path"]).name))
        by_dir: dict[str, list] = {}
        for m in mans:
            by_dir.setdefault(m.get("save_dir", ""), []).append(m)
        for group in by_dir.values():
            states, current = [], None
            for m in group:
                fr = m.get("franchise")
                if not (isinstance(fr, dict) and fr.get("id")):
                    ident = self._copy_identity(m)
                    d = decide(ident, m.get("hash", ""), current, states, f"{slot}@{Path(m['path']).name[:15]}")
                    fr = {"id": d["id"], **{k: ident.get(k, "") for k in FIELDS}, "derived": True}
                    m["franchise"] = fr
                st = {"id": fr["id"], **{k: fr.get(k, "") for k in FIELDS}, "hash": m.get("hash", ""),
                      "time": m.get("time", "")}
                states.insert(0, st)
                current = st
        mans.reverse()
        return mans

    def copies(self, kind: str, slot: str, save_dir: Path | None = None, franchise: str | None = None) -> list[dict]:
        """Snapshots ('snapshots') or backups ('backups') of a slot, newest first: manifest + 'path' + 'franchise';
        franchise = an id keeps only that franchise's copies."""
        return [m for m in self.all_copies(slot, save_dir)
                if m["kind"] == kind and (franchise is None or m["franchise"]["id"] == franchise)]

    # which franchise a slot holds ---------------------------------
    def lineage_path(self, slot: str, save_dir: Path) -> Path:
        return slot_file(self.sub("franchises"), save_dir, slot)

    def lineage(self, slot: str, save_dir: Path) -> dict:
        """franchises/<slot>.json: {slot, save_dir, current: {id, team, gm, date, hash, seen}, franchises: {id: {...}},
        gone}. Empty when the manager never recorded the slot."""
        try:
            st = json.loads(self.lineage_path(slot, save_dir).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return st if st.get("save_dir") == str(Path(save_dir).resolve()) else {}

    def franchise_now(self, slot_dir: Path, content: dict | None = None, h: str | None = None, record: bool = True,
                      force_new: str | None = None) -> dict:
        """Which franchise the slot holds now (identity.decide against its last known state and the copies).
        Returns {id, change (first/same/restored/new), reason, identity, hash, previous (last known state or None),
        since}. record: remember the answer in franchises/<slot>.json (and log a change in history.jsonl), so
        the next look gives the same id; without it a new franchise gets a provisional id."""
        slot_dir = Path(slot_dir)
        slot, save_dir = slot_dir.name, slot_dir.parent.resolve()
        if content is None:
            content = read_tree(slot_dir)
        if h is None:
            h = tree_hash(content)[0]
        ident = identity_of(content=content)
        with _LINEAGE_LOCK:
            st = self.lineage(slot, save_dir)
            mans = self.all_copies(slot, save_dir)
            states = [{"id": m["franchise"]["id"], **{k: m["franchise"].get(k, "") for k in FIELDS},
                       "hash": m.get("hash", ""), "time": m.get("time", "")} for m in mans]
            current = st.get("current") or (states[0] if states else None)
            known = set(st.get("franchises", {})) | {x["id"] for x in states}
            new_id, n = f"{slot}@{stamp()}", 1
            while new_id in known:
                n += 1
                new_id = f"{slot}@{stamp()}-{n}"
            d = decide(ident, h, current, states, new_id, gone=st.get("gone"), force_new=force_new)
            fid = d["id"]
            frs = st.get("franchises", {})
            info = dict(frs.get(fid) or {})
            if not info:
                times = [x["time"] for x in states if x["id"] == fid and x["time"]]
                info = {"since": min(times) if times else datetime.datetime.now().isoformat(timespec="seconds"),
                        "reason": d["reason"] if d["change"] == "new" else ""}
            info.update({"team": ident["team"], "gm": ident["gm"], "title": ident.get("title", "")})
            dates = [x for x in (info.get("first_date"), info.get("last_date"), ident["date"]) if x]
            info["first_date"], info["last_date"] = (min(dates), max(dates)) if dates else ("", "")
            res = {**d, "identity": ident, "hash": h, "previous": current, "since": info["since"], "slot": slot}
            if record:
                now = datetime.datetime.now().isoformat(timespec="seconds")
                frs[fid] = info
                atomic_write_json(self.lineage_path(slot, save_dir), {
                    "slot": slot, "save_dir": str(save_dir),
                    "current": {"id": fid, **{k: ident[k] for k in FIELDS}, "hash": h, "seen": now},
                    "franchises": frs})
                if d["change"] in ("new", "restored") and current is not None:
                    self.log({"op": "franchise", "slot": slot, "save_dir": str(save_dir), "change": d["change"],
                              "from": current.get("id"), "to": fid, "now": label(ident), "reason": d["reason"]})
            return res

    def note_missing(self, save_dir: Path, present: set, skip: set = frozenset()) -> list[str]:
        """Mark slots the manager knows but that are missing from the save folder now ("gone"): when the name
        comes back, it holds a new franchise unless its content equals one of the copies (a restore)."""
        marked = []
        sd = str(Path(save_dir).resolve())
        with _LINEAGE_LOCK:
            for f in sorted(self.sub("franchises").glob("*.json")):
                try:
                    st = json.loads(f.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if st.get("save_dir") != sd or st.get("slot") in present or st.get("slot") in skip or st.get("gone"):
                    continue
                st["gone"] = datetime.datetime.now().isoformat(timespec="seconds")
                atomic_write_json(f, st)
                marked.append(st["slot"])
        return marked

    def make_copy(self, kind: str, slot_dir: Path, reason: str, extra: dict | None = None,
                  content: dict | None = None, skip_if_same: bool = False, franchise: dict | None = None) -> dict | None:
        """Copy a slot folder to <kind>/<slot>/<time>-<reason>/<slot>/ + manifest.json, verified. The manifest names
        the franchise (franchise_now of the content, or the given franchise_now result).
        skip_if_same: return None when the newest copy of this save folder already has the same content."""
        slot_dir = Path(slot_dir)
        if content is None:
            content = read_tree(slot_dir)
        h, files = tree_hash(content)
        save_dir = slot_dir.parent.resolve()
        if franchise is None or franchise.get("hash") != h:
            franchise = self.franchise_now(slot_dir, content=content, h=h)
        if skip_if_same:
            last = self.copies(kind, slot_dir.name, save_dir)
            if last and last[0].get("hash") == h:
                return None
        base = self.root / kind / slot_dir.name
        base.mkdir(parents=True, exist_ok=True)
        name = f"{stamp()}-{reason}"
        n = 1
        while (base / name).exists():
            n += 1
            name = f"{stamp()}-{reason}-{n}"
        dest = base / name
        dest.mkdir()
        mtimes = {}
        for f in files:
            try:
                mtimes[f] = os.stat(slot_dir / f).st_mtime_ns
            except OSError:
                pass
        write_tree(content, dest / slot_dir.name, mtimes)
        verify_tree(dest / slot_dir.name, files)
        try:
            param = read_param(dest / slot_dir.name)
        except OSError:
            param = {}
        man = {"slot": slot_dir.name, "save_dir": str(save_dir), "reason": reason, "kind": kind,
               "time": datetime.datetime.now().isoformat(timespec="seconds"), "hash": h, "files": files,
               "title": param.get("title", ""), "detail": param.get("detail", ""), "app": APP_VERSION,
               "franchise": {"id": franchise["id"], **{k: franchise["identity"][k] for k in FIELDS}},
               **(extra or {})}
        atomic_write_json(dest / "manifest.json", man)
        man["path"] = str(dest)
        man["kind"] = kind
        return man

    def verify_copy(self, man: dict) -> None:
        verify_tree(Path(man["path"]) / man["slot"], man["files"])

    def snapshot_on_open(self, slot_dir: Path) -> dict | None:
        return self.make_copy("snapshots", slot_dir, "open", skip_if_same=True)


# ---------------------------------------------------------------- writes into the save folder
def diff_offsets(a: bytes, b: bytes, block: int = 4096) -> list[int]:
    """Offsets where two equal-length byte strings differ."""
    out = []
    for s in range(0, len(a), block):
        if a[s:s + block] != b[s:s + block]:
            out.extend(i for i in range(s, min(s + block, len(a))) if a[i] != b[i])
    return out


def edits_missing(save: FranchiseSave, changes: dict) -> str:
    """The first edit of `changes` the save doesn't hold, as text ("" = all there): rating values, the growth target
    (projected overall by the formula AND stored at +0x1cc), potential label and confidence bytes."""
    for rec, ch in changes.items():
        p = save.by_rec[rec]
        r = save.get_ratings(p)
        for k, v in rating_part(ch).items():
            if r[k] != v:
                return f"{p.name}: {k} = {v}"
        if TARGET_KEY in ch and (save.calc(p, save.copy_ratings(p, "proj"))["FLFh"] != ch[TARGET_KEY]
                                 or save.projected_overall(p) != ch[TARGET_KEY]):
            return f"{p.name}: growth target {ch[TARGET_KEY]}"
        for key in (TIER_KEY, ACC_KEY):
            if key in ch and save.extra_value(p, key) != ch[key]:
                return f"{p.name}: {key[1:]} {ch[key]}"
    return ""


def verify_written(new_slot: Path, src: FranchiseSave, changes: dict, keep_title: bool,
                   mode: str = "current") -> FranchiseSave:
    """Read a freshly written franchise slot back and check: every edit is there; every edited record is
    consistent (by the edit mode); in the player chunk only the allowed bytes changed (so every other record is
    untouched); as many records are consistent as before; every other chunk and virtual file is byte-identical;
    param.bin unchanged (or only its title) and blocks.bin unchanged."""
    out = FranchiseSave(new_slot)
    allowed = src.allowed_offsets(changes, mode)
    a, b = src.orig_body, out.orig_body
    if len(a) != len(b):
        raise SafetyError("the player chunk changed size")
    diff = diff_offsets(a, b)
    stray = [i for i in diff if i not in allowed]
    if stray:
        raise SafetyError(f"{len(stray)} player-chunk bytes changed outside the edited records' rating fields")
    for c0, c1 in zip(src.chunks, out.chunks):
        if c0["id"] != c1["id"]:
            raise SafetyError("chunk order changed")
        if c0["id"] != PLAYER_CHUNK and c0["body"] != c1["body"]:
            raise SafetyError(f"chunk {c0['id']:#x} changed")
    if len(src.chunks) != len(out.chunks):
        raise SafetyError("chunk count changed")
    for e in src.sd.idx:
        if e is src.sd.main:
            continue
        if src.sd.vfile(e["name"]) != out.sd.vfile(e["name"]):
            raise SafetyError(f"virtual file {e['name']} changed")
    missing = edits_missing(out, changes)
    if missing:
        raise SafetyError(f"{missing} not found after writing")
    for rec, ch in changes.items():                  # the stored potential ceiling (+0x1cf), by its two rules
        p, p0 = out.by_rec[rec], src.by_rec[rec]
        how = src.ceiling_case(p0, ch, mode)
        old, now = src.orig_body[p0.off + CEILING], out.orig_body[p.off + CEILING]
        want = (out.ceiling_now(p, original=True) if how == "rule" else
                max(old, out.projected_overall(p)) if how == "lift" else old)
        if now != want:
            raise SafetyError(f"{p.name}: potential ceiling {now}, expected {want}")
    for rec, ch in changes.items():
        p = out.by_rec[rec]
        rat = rating_part(ch)
        problem = out.check_mode(p, mode) if rat else out.check_progression(p)
        if problem and (rat or src.check_progression(src.by_rec[rec], original=True) is None):
            raise SafetyError(f"{p.name}: {problem} after writing")
    before = sum(1 for p in src.players if src.check_progression(p, original=True) is None)
    after = sum(1 for p in out.players if out.check_progression(p) is None)
    if after < before:
        raise SafetyError(f"{before - after} player record(s) became inconsistent after writing")
    if (src.slot / "sce_sys/blocks.bin").read_bytes() != (new_slot / "sce_sys/blocks.bin").read_bytes():
        raise SafetyError("blocks.bin changed")
    p0, p1 = (src.slot / "sce_sys/param.bin").read_bytes(), (new_slot / "sce_sys/param.bin").read_bytes()
    if keep_title and p0 != p1:
        raise SafetyError("param.bin changed")
    if not keep_title and p0[256:] != p1[256:]:
        raise SafetyError("param.bin changed beyond the title")
    return out


# Writing while NHL 27 runs but sits at its main menu (franchise closed): VERIFIED by a main-menu round trip on
# a normal build, no emulator restart: "Exit without
# saving" writes nothing, an overwritten slot is re-read on the next load, a new slot shows in the load list. The game
# gives no exit signal, so the player confirms "I'm at the main menu" and the save folder must have been quiet for
# QUIET_S seconds (SaveFolder.menu_ok, set by the app). Never BeAGM12-14 or Profile0 (the game's own, rewritten on loads).
MAIN_MENU_APPLY = True
QUIET_S = 5.0


def apply_watch(watch: dict, profile_sig, slot_hash: str | None) -> str | None:
    """After an apply while NHL 27 runs: the next event should be a LOAD, which writes Profile0 (and a
    backup slot). 'loaded' = Profile0 changed; 'overwritten' = the edited slot changed first (the franchise was still
    open and saved over the edit); None = nothing yet."""
    if profile_sig != watch["profile"]:
        return "loaded"
    if slot_hash is not None and slot_hash != watch["hash"]:
        return "overwritten"
    return None


class SaveFolder:
    """Every write into one game save folder (e.g. ~/Applications/nhl27-faceoff/_SaveData/PPSA34063)."""

    def __init__(self, home: Home, save_dir: Path, lock=None, menu_ok=None):
        self.home = home
        self.dir = Path(save_dir)
        self._lock = lock or (lambda: emulator.lock_state(self.dir))
        self.menu_ok = menu_ok          # () -> bool: a fresh look says the running game has no franchise loaded

    # guards --------------------------------------------------------
    def lock(self) -> emulator.LockState:
        return self._lock()

    def quiet_for(self) -> float:
        """Seconds since the newest file in the save folder changed (a save or a load writes files)."""
        newest = 0.0
        for p in self.dir.rglob("*"):
            try:
                if p.is_file():
                    newest = max(newest, p.stat().st_mtime)
            except OSError:
                continue
        return max(0.0, time.time() - newest) if newest else float("inf")

    def folder_quiet(self, seconds: float = QUIET_S) -> bool:
        return self.quiet_for() >= seconds

    def menu_open(self, st: emulator.LockState | None = None) -> bool:
        """The game owning this folder sits at its main menu (menu_ok: the player confirmed it and the folder is quiet)
        and main-menu writes are on (MAIN_MENU_APPLY)."""
        st = st or self.lock()
        if not (st.blocked and MAIN_MENU_APPLY and self.menu_ok) or st.owner is None or st.unknown:
            return False
        try:
            return self.menu_ok() is True
        except Exception:                                   # noqa: BLE001 (can't tell = not open)
            return False

    def guard(self, target: str | None = None):
        st = self.lock()
        roster = target is not None and re.fullmatch(CUSTOM_ROSTER, target) is not None
        if st.blocked and (roster or not self.menu_open(st)):          # a roster: only with the game closed, never at its main menu
            raise SafetyError(f"not writing: {st.text}. Quit the game first.")
        if target is not None and not roster:
            if is_backup_pool(target):
                raise SafetyError(f"{target} is the game's own backup pool; the manager never writes it")
            if not is_writable_slot(target):
                raise SafetyError(f"{target} is not a franchise slot the manager may write (BeAGM0-11)")
        return st

    def staging_dir(self) -> Path:
        """New saves are prepared here, always on the drive of the save folder: the app's own folder, or (when that is on
        another drive) a folder next to `_SaveData`."""
        own = self.home.sub("staging")
        if not self.dir.is_dir() or os.stat(own).st_dev == os.stat(self.dir).st_dev:
            return own
        base = next((p.parent for p in (self.dir, *self.dir.parents) if p.name == "_SaveData"), self.dir.parent)
        return base / STAGING_NAME

    def staging(self, what: str) -> Path:
        base = self.staging_dir()
        d = base / f"{stamp()}-{what}"
        n = 1
        while d.exists():
            n += 1
            d = base / f"{stamp()}-{what}-{n}"
        d.mkdir(parents=True)
        if os.stat(d).st_dev != os.stat(self.dir).st_dev:
            raise SafetyError(f"{d} is not on the same drive as the save folder, so the swap could not be safe")
        return d

    def next_free_slot(self) -> tuple[str, str] | None:
        for n in range(12):
            if not (self.dir / f"BeAGM{n}").exists():
                return f"BeAGM{n}", f"Franchise Mode {n + 1}"
        return None

    def free_slots(self) -> int:
        return sum(not (self.dir / f"BeAGM{n}").exists() for n in range(12))

    # journal -------------------------------------------------------
    @staticmethod
    def _journal(stage: Path, **state) -> dict:
        path = stage / "journal.json"
        j = {}
        if path.exists():
            j = json.loads(path.read_text(encoding="utf-8"))
        j.update(state)
        j["updated"] = datetime.datetime.now().isoformat(timespec="seconds")
        atomic_write_json(path, j)
        return j

    def _swap(self, stage: Path, slot: str, new_dir: Path, orig_hash: str | None, new_hash: str, journal: dict):
        """Journal, then live -> stage/old/<slot> and stage/new/<slot> -> live; verify."""
        live = self.dir / slot
        old = stage / "old" / slot
        self._journal(stage, **journal, state="prepared", live=str(live), new=str(new_dir), old=str(old),
                      orig_hash=orig_hash, new_hash=new_hash)
        self.guard(slot if orig_hash else None)                      # the game may have started meanwhile
        if orig_hash is None:
            if live.exists():
                self._journal(stage, state="aborted", note="target slot appeared meanwhile")
                raise SafetyError(f"{slot} appeared in the save folder meanwhile; nothing written")
        elif slot_hash(live) != orig_hash:
            self._journal(stage, state="aborted", note="live slot changed before the swap")
            raise SaveChanged(f"{slot} changed just before the swap; nothing written")
        self._journal(stage, state="swapping")
        if orig_hash is not None:
            old.parent.mkdir(parents=True, exist_ok=True)
            move(live, old)
        try:
            move(new_dir, live)
        except OSError as e:                                           # the save must never stay away: put it back
            if orig_hash is not None:
                move(old, live)
            self._journal(stage, state="rolled-back", note=f"the new save could not be moved in: {e}")
            raise SafetyError(f"{slot}: the new save could not be moved into the save folder; the previous save is in place") from e
        _fsync_dir(self.dir)
        _fsync_dir(stage)
        got = slot_hash(live)
        if got != new_hash:                                            # should never happen: roll back
            failed = stage / "failed"
            failed.mkdir(exist_ok=True)
            move(live, failed / slot)
            if orig_hash is not None:
                move(old, live)
            self._journal(stage, state="rolled-back", note="hash after swap differed")
            raise SafetyError(f"{slot}: verification after the swap failed; the previous save was put back")
        self._journal(stage, state="done")

    def swap_roster(self, stage: Path, slot: str, new_dir: Path, orig_hash: str, op: dict) -> None:
        """Put the prepared custom roster `new_dir` (in `stage`) in the place of `slot`, which still has to hold `orig_hash`."""
        if not re.fullmatch(CUSTOM_ROSTER, slot):
            raise SafetyError(f"{slot} is not a custom roster")
        self._swap(stage, slot, new_dir, orig_hash, slot_hash(new_dir), op)

    def drop_stage(self, stage: Path) -> None:
        """Remove a working folder, unless a swap in it stopped half-way: then it is what recover() needs."""
        j = stage / "journal.json"
        try:
            over = not j.exists() or json.loads(j.read_text(encoding="utf-8")).get("state") in FINAL_STATES | {"prepared"}      # prepared: not begun
        except (OSError, ValueError):
            over = False
        if over:
            shutil.rmtree(stage, ignore_errors=True)

    # operations ----------------------------------------------------
    def update_in_place(self, slot: str, changes: dict, change_list: list, base_hash: str,
                        mode: str = "current") -> dict:
        """Update this franchise: verified backup, staged rebuild read back + verified, journal, swap, verify."""
        self.guard(slot)
        live = self.dir / slot
        content = read_tree(live)
        h = tree_hash(content)[0]
        if h != base_hash:
            raise SaveChanged(f"{slot} changed since your edits (the game saved meanwhile); review the conflicts")
        backup = self.home.make_copy("backups", live, "before-apply", {"changes": change_list, "mode": mode},
                                     content=content)
        if backup["hash"] != h:
            raise SafetyError("backup hash differs from the save")
        stage = self.staging(f"apply-{slot}")
        src = FranchiseSave(Path(backup["path"]) / slot)           # build from the verified copy
        src.apply(changes, mode)
        (stage / "new").mkdir()
        new_dir = stage / "new" / slot
        src.build(new_dir, title=None)
        verify_written(new_dir, src, changes, keep_title=True, mode=mode)
        new_hash = slot_hash(new_dir)
        self._swap(stage, slot, new_dir, h, new_hash, {"op": "update", "slot": slot, "backup": backup["path"]})
        after = FranchiseSave(live)
        missing = edits_missing(after, changes)
        if missing:
            raise SafetyError(f"edits missing after the swap: {missing}")
        result = {"op": "update", "slot": slot, "title": after.title, "backup": backup["path"], "hash": new_hash,
                  "changes": change_list, "staging": str(stage), "mode": mode}
        self.home.log(result)
        return result

    def save_as_new_slot(self, slot: str, changes: dict, change_list: list, base_hash: str,
                         mode: str = "current") -> dict:
        """Save as a new slot: the next free BeAGM0-11, titled like the game ("Franchise Mode N")."""
        self.guard(None)
        nxt = self.next_free_slot()
        if not nxt:
            raise SafetyError("no free franchise slot (BeAGM0-11 are all used)")
        target, title = nxt
        self.guard(target)
        live_src = self.dir / slot
        content = read_tree(live_src)
        h = tree_hash(content)[0]
        if h != base_hash:
            raise SaveChanged(f"{slot} changed since your edits (the game saved meanwhile); review the conflicts")
        stage = self.staging(f"newslot-{target}")
        (stage / "src").mkdir()
        write_tree(content, stage / "src" / slot)
        verify_tree(stage / "src" / slot, tree_hash(content)[1])
        src = FranchiseSave(stage / "src" / slot)
        src.apply(changes, mode)
        (stage / "new").mkdir()
        new_dir = stage / "new" / target
        src.build(new_dir, title=title)
        verify_written(new_dir, src, changes, keep_title=False, mode=mode)
        new_hash = slot_hash(new_dir)
        self._swap(stage, target, new_dir, None, new_hash, {"op": "new-slot", "slot": target, "source": slot})
        after = FranchiseSave(self.dir / target)
        fr = self.home.franchise_now(self.dir / target, h=new_hash,
                                     force_new=f"the manager wrote it as a new slot from {slot} into a free name")
        result = {"op": "new-slot", "slot": target, "title": after.title, "source": slot, "hash": new_hash,
                  "changes": change_list, "staging": str(stage), "mode": mode, "franchise": fr["id"]}
        self.home.log(result)
        return result

    def save_tx_as_new_slot(self, slot: str, tx: dict, base_hash: str) -> dict:
        """One trade or free-agent signing (nhl27core.txwrite, recipes proven in-game) written into the
        next free BeAGM0-11, from a staging copy of `slot`; never in place, never the backup pool, refused while the
        game owns the folder. Raises txwrite.Refused (nothing written) or SafetyError / SaveChanged."""
        from . import txwrite as TX
        self.guard(None)
        nxt = self.next_free_slot()
        if not nxt:
            raise SafetyError("no free franchise slot (BeAGM0-11 are all used)")
        target, title = nxt
        self.guard(target)
        live_src = self.dir / slot
        content = read_tree(live_src)
        h = tree_hash(content)[0]
        if h != base_hash:
            raise SaveChanged(f"{slot} changed since it was opened (the game saved meanwhile); reload it first")
        stage = self.staging(f"tx-{target}")
        (stage / "src").mkdir()
        write_tree(content, stage / "src" / slot)
        verify_tree(stage / "src" / slot, tree_hash(content)[1])
        src = FranchiseSave(stage / "src" / slot)
        ed = TX.Editor(src)
        plan = TX.run(ed, tx)                                          # Refused: nothing written
        (stage / "new").mkdir()
        new_dir = stage / "new" / target
        ed.build(new_dir, title)
        try:
            TX.verify_tx_written(new_dir, ed, plan, stage / "src" / slot)
        except ValueError as e:
            raise SafetyError(f"read-back of the new slot failed, nothing written: {e}") from e
        new_hash = slot_hash(new_dir)
        self._swap(stage, target, new_dir, None, new_hash, {"op": f"tx-{plan.kind}", "slot": target, "source": slot})
        after = FranchiseSave(self.dir / target)
        fr = self.home.franchise_now(self.dir / target, h=new_hash,
                                     force_new=f"the manager wrote a {plan.kind} into a new slot from {slot}")
        result = {"op": f"tx-{plan.kind}", "slot": target, "title": after.title, "source": slot, "hash": new_hash,
                  "lines": plan.lines, "warnings": plan.warnings, "staging": str(stage), "franchise": fr["id"],
                  "listed": after.meta.get("FileDisplayName") or after.title}
        self.home.log(result)
        return result

    def save_identity_as_new_slot(self, slot: str, edits: list[dict], base_hash: str) -> dict:
        """Player identity edits (nhl27core.identity_edit: type / position, and bio: birth date, jersey, names,
        hometown; every type proven in-game) written into the next free
        BeAGM0-11 from a staging copy of `slot`; never in place. `edits` = one or two edit sets ({player id: {...}}),
        applied in order on the same copy. Read back: the player chunk equals the edited body, every chunk equals
        what was planned (the TDB only where the plan wrote it), virtual files and blocks.bin identical, param.bin only
        its title. Raises identity_edit.Refused (nothing written) or SafetyError / SaveChanged."""
        from . import identity_edit as IE
        self.guard(None)
        nxt = self.next_free_slot()
        if not nxt:
            raise SafetyError("no free franchise slot (BeAGM0-11 are all used)")
        target, title = nxt
        self.guard(target)
        content = read_tree(self.dir / slot)
        h = tree_hash(content)[0]
        if h != base_hash:
            raise SaveChanged(f"{slot} changed since it was opened (the game saved meanwhile); reload it first")
        stage = self.staging(f"identity-{target}")
        (stage / "src").mkdir()
        write_tree(content, stage / "src" / slot)
        verify_tree(stage / "src" / slot, tree_hash(content)[1])
        src = FranchiseSave(stage / "src" / slot)
        before = [dict(c) for c in src.chunks]
        for ed in edits:
            if ed:
                IE.apply(src, ed)                                      # Refused: nothing written
        (stage / "new").mkdir()
        new_dir = stage / "new" / target
        IE.build(src, new_dir, title)
        out = FranchiseSave(new_dir)
        if bytes(out.orig_body) != bytes(src.body):
            raise SafetyError("read-back of the new slot: the player chunk differs from the edited records")
        if [c["id"] for c in out.chunks] != [c["id"] for c in before]:
            raise SafetyError("read-back of the new slot: chunk order changed")
        for c0, c1, c in zip(src.chunks, out.chunks, before):
            if c0["id"] == PLAYER_CHUNK:
                continue
            if c1["body"] != c0["body"]:
                raise SafetyError(f"read-back of the new slot: chunk {c0['id']:#x} differs from the plan")
            if c0["body"] != c["body"] and c0["id"] != IE.TDB_CHUNK:
                raise SafetyError(f"chunk {c0['id']:#x} changed outside the plan")
        for e in src.sd.idx:
            if e is not src.sd.main and src.sd.vfile(e["name"]) != out.sd.vfile(e["name"]):
                raise SafetyError(f"virtual file {e['name']} changed")
        if (src.slot / "sce_sys/blocks.bin").read_bytes() != (new_dir / "sce_sys/blocks.bin").read_bytes():
            raise SafetyError("blocks.bin changed")
        if (src.slot / "sce_sys/param.bin").read_bytes()[256:] != (new_dir / "sce_sys/param.bin").read_bytes()[256:]:
            raise SafetyError("param.bin changed beyond the title")
        new_hash = slot_hash(new_dir)
        self._swap(stage, target, new_dir, None, new_hash, {"op": "identity", "slot": target, "source": slot})
        after = FranchiseSave(self.dir / target)
        fr = self.home.franchise_now(self.dir / target, h=new_hash,
                                     force_new=f"the manager wrote identity edits into a new slot from {slot}")
        result = {"op": "identity", "slot": target, "title": after.title, "source": slot, "hash": new_hash,
                  "edits": edits, "staging": str(stage), "franchise": fr["id"],
                  "listed": after.meta.get("FileDisplayName") or after.title}
        self.home.log(result)
        return result

    def backup_now(self, slot: str, label: str = "") -> dict:
        live = self.dir / slot
        man = self.home.make_copy("backups", live, "manual", {"label": label})
        self.home.log({"op": "backup", "slot": slot, "backup": man["path"]})
        return man

    def restore(self, slot: str, backup: dict) -> dict:
        """Put a backup (or snapshot) back: back up the current slot first, then swap the copy in."""
        self.guard(slot)
        if backup.get("slot") != slot:
            raise SafetyError("that backup belongs to another slot")
        self.home.verify_copy(backup)
        live = self.dir / slot
        before = None
        orig_hash = None
        if live.exists():
            content = read_tree(live)
            orig_hash = tree_hash(content)[0]
            if orig_hash == backup["hash"]:
                raise SafetyError("the save already equals that backup; nothing to restore")
            before = self.home.make_copy("backups", live, "before-restore",
                                         {"restoring": backup["path"]}, content=content)
        stage = self.staging(f"restore-{slot}")
        (stage / "new").mkdir()
        new_dir = stage / "new" / slot
        bcontent = read_tree(Path(backup["path"]) / slot)
        write_tree(bcontent, new_dir)
        verify_tree(new_dir, backup["files"])
        FranchiseSave(new_dir)                                     # decodes = not damaged
        self._swap(stage, slot, new_dir, orig_hash, backup["hash"],
                   {"op": "restore", "slot": slot, "from": backup["path"],
                    "backup": before["path"] if before else None})
        result = {"op": "restore", "slot": slot, "from": backup["path"],
                  "backup": before["path"] if before else None, "hash": backup["hash"]}
        self.home.log(result)
        return result

    def note_missing_slots(self) -> list[str]:
        """Home.note_missing for this folder, only while the game is closed (nothing can be mid-save) and never
        for a slot an unfinished operation may still put back."""
        if self.lock().blocked or not self.dir.is_dir():
            return []
        present = {d.name for d in self.dir.iterdir() if d.is_dir()}
        skip = {Path(j.get("live", "")).name for j in self.pending_journals()}
        return self.home.note_missing(self.dir, present, skip)

    # recovery ------------------------------------------------------
    def pending_journals(self) -> list[dict]:
        out = []
        found = [j for base in {self.home.sub("staging"), self.staging_dir()} for j in base.glob("*/journal.json")]
        for j in sorted(found):
            try:
                d = json.loads(j.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if d.get("state") not in FINAL_STATES and Path(d.get("live", "")).parent == self.dir:
                d["stage"] = str(j.parent)
                out.append(d)
        return out

    def recover(self) -> list[str]:
        """Finish or roll back an apply/restore that stopped half-way (crash, power cut). Only while the game is
        closed. Returns messages; journals it can't decide are left alone and reported."""
        msgs = []
        jobs = self.pending_journals()
        if not jobs:
            return msgs
        st = self.lock()
        if st.blocked:
            return [f"an unfinished save operation waits for the game to close ({len(jobs)})"]
        for j in jobs:
            stage = Path(j["stage"])
            live, new, old = Path(j["live"]), Path(j["new"]), Path(j["old"])
            orig, newh = j.get("orig_hash"), j.get("new_hash")

            def h(p):
                return slot_hash(p) if p.exists() else None
            hl = h(live)
            if hl is not None and hl == newh:
                self._journal(stage, state="done", note="recovered: the swap had completed")
                msgs.append(f"{live.name}: the last operation had completed; verified")
            elif j.get("state") == "prepared" or (hl is not None and hl == orig):
                self._journal(stage, state="aborted", note="recovered: stopped before the swap")
                msgs.append(f"{live.name}: the last operation stopped before changing the save; nothing changed")
            elif hl is None and new.exists() and h(new) == newh and (orig is None or h(old) == orig):
                move(new, live)
                _fsync_dir(live.parent)
                if slot_hash(live) == newh:
                    self._journal(stage, state="done", note="recovered: completed the swap")
                    msgs.append(f"{live.name}: completed the interrupted update; verified")
                else:
                    msgs.append(f"{live.name}: completing the interrupted update did not verify; check {stage}")
            elif hl is None and orig is not None and h(old) == orig:
                move(old, live)
                _fsync_dir(live.parent)
                self._journal(stage, state="rolled-back", note="recovered: put the previous save back")
                msgs.append(f"{live.name}: rolled the interrupted update back; the previous save is in place")
            else:
                msgs.append(f"{live.name}: an interrupted operation needs a look ({stage}); nothing was touched")
        return msgs


def list_slots(save_dir: Path) -> list[dict]:
    """Every slot folder: name, group (franchise / backup-pool / roster / online-roster / other), title, subtitle, detail, mtime."""
    out = []
    save_dir = Path(save_dir)
    if not save_dir.is_dir():
        return out
    for d in save_dir.iterdir():
        if not d.is_dir() or not (d / "sce_sys/param.bin").is_file():
            continue
        try:
            param = read_param(d)
        except OSError:
            continue
        name = d.name
        if is_backup_pool(name):
            group = "backup-pool"
        elif is_writable_slot(name):
            group = "franchise"
        elif name.startswith("RosterCustom"):
            group = "roster"
        elif ROSTER.match(name):
            group = "online-roster"
        else:
            group = "other"
        try:
            mtime = (d / "DATA").stat().st_mtime
            size = (d / "DATA").stat().st_size
        except OSError:
            mtime, size = 0, 0
        m = re.search(r"(\d+)$", name)
        out.append({"slot": name, "group": group, "num": int(m.group(1)) if m else 0, "mtime": mtime,
                    "size": size, **param})
    order = {"franchise": 0, "backup-pool": 1, "roster": 2, "online-roster": 3, "other": 4}
    out.sort(key=lambda s: (order[s["group"]], s["slot"].rstrip("0123456789"), s["num"]))
    return out
