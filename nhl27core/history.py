"""Overall changes since the last snapshot (movers) and per-player overall history, from the snapshots of ONE
franchise (Home.copies(..., franchise=id)): a reused slot name never compares two franchises."""
from __future__ import annotations

from pathlib import Path

from .franchise import FranchiseSave


def player_key(p) -> tuple:
    return (p.first, p.last, p.born.isoformat() if p.born else "", p.kind)


def movers(cur: FranchiseSave, snaps: list[dict], slot: str, cur_hash: str, my_team: str | None,
           max_rows: int = 24, max_history: int = 6, extra=None) -> dict:
    """snaps: this franchise's snapshots of the slot, newest first. Compares the current save with the newest
    snapshot whose content differs (league-wide, NHL + AHL); history = the overall of my_team's players in up to
    max_history of those snapshots, oldest first. Times are the manifests' ISO times. extra(prev) -> any: more
    comparisons with the same snapshot (the roster alerts' changes), stored as res['extra'] ({'error'} if it raises)."""
    res = {"state": "none", "rows": [], "history": {}, "snapshots": len(snaps)}
    older = [m for m in snaps if m.get("hash") != cur_hash]
    if not older:
        return res
    prev = FranchiseSave(Path(older[0]["path"]) / slot)
    if extra is not None:
        try:
            res["extra"] = extra(prev)
        except Exception as e:                                # noqa: BLE001 (never lose the movers over it)
            res["extra"] = {"error": f"{type(e).__name__}: {e}"}
    pmap = {player_key(p): prev.calc(p)["FLFh"] for p in prev.players}
    rows = []
    for p in cur.players:
        k = player_key(p)
        if k in pmap and p.league in ("NHL", "AHL"):
            now = cur.calc(p)["FLFh"]
            if now != pmap[k]:
                t = cur.teams[p.team_row] if p.team_row is not None else None
                rows.append({"name": f"{p.first[:1]}. {p.last}".upper(), "pos": p.pos, "abbr": t.abbr if t else "",
                             "from": pmap[k], "to": now, "d": now - pmap[k], "mine": bool(my_team and p.team == my_team)})
    rows.sort(key=lambda r: (not r["mine"], -abs(r["d"])))
    res.update({"state": "ok", "since": older[0]["time"], "rows": rows[:max_rows], "total": len(rows)})
    for m in reversed(older[:max_history]):                 # oldest first
        snap = prev if m is older[0] else FranchiseSave(Path(m["path"]) / slot)
        for p in snap.players:
            if my_team and p.team == my_team:
                res["history"].setdefault(player_key(p), []).append({"time": m["time"], "ovr": snap.calc(p)["FLFh"]})
    return res
