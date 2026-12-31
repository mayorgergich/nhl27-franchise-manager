"""Writing an edited Be a Pro slot: the franchise side's way (verified backup, new folder built next to the save and read
back, one swap, journal) for BeAPro0-11. Only with NHL 27 closed: nothing here has been tried at its main menu."""
from __future__ import annotations

import re
from pathlib import Path

from ..store import SafetyError, SaveChanged, SaveFolder, read_tree, slot_hash, tree_hash
from . import edit


def is_backup_slot(name: str) -> bool:
    return name in ("BeAPro12", "BeAPro13", "BeAPro14")


def is_writable_slot(name: str) -> bool:
    m = re.fullmatch(r"BeAPro(\d+)", name)
    return bool(m) and int(m[1]) <= 11


class ProFolder(SaveFolder):
    def __init__(self, home, save_dir: Path, lock=None):
        super().__init__(home, save_dir, lock=lock)              # no menu_ok: a running game always blocks

    def guard(self, target: str | None = None):
        st = self.lock()
        if st.blocked:
            raise SafetyError(f"not writing: {st.text}. Quit the game first.")
        if target is not None and not is_writable_slot(target):
            why = "the game's own backup" if is_backup_slot(target) else "not a Be a Pro slot"
            raise SafetyError(f"{target} is {why}; it is never written")
        return st

    def update(self, slot: str, change: dict, base_hash: str) -> dict:
        """One edit (nhl27core.beapro.edit) written into the slot it was made on."""
        self.guard(slot)
        live = self.dir / slot
        content = read_tree(live)
        h = tree_hash(content)[0]
        if h != base_hash:
            raise SaveChanged(f"{slot} changed since your edits; load it again")
        backup = self.home.make_copy("backups", live, "before-edit", {"edit": change}, content=content)
        if backup["hash"] != h:
            raise SafetyError("backup hash differs from the save")
        stage = self.staging(f"pro-{slot}")
        (stage / "new").mkdir()
        new = stage / "new" / slot
        edit.build(Path(backup["path"]) / slot, new, change)
        got = slot_hash(new)
        self._swap(stage, slot, new, h, got, {"op": "pro-edit", "slot": slot, "backup": backup["path"]})
        result = {"op": "pro-edit", "slot": slot, "backup": backup["path"], "hash": got, "edit": change, "staging": str(stage)}
        self.home.log(result)
        return result
