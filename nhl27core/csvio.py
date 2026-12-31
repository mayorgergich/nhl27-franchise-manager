"""CSV export/import for spreadsheet work (one row per player, ratings named and ordered like
the in-game card, '(calc)' columns recalculated and ignored on import, players matched by the 'Rec' column).
In the manager an import does not write the save: every changed cell becomes a pending change."""
from __future__ import annotations

import csv
from pathlib import Path

from . import ratings as R

KEY = "Rec"


def calc_label(code):
    return "Overall (calc)" if code == "FLFh" else f"{R.LABELS['composites'][code]} (calc)"


def columns(kind):
    ident = [KEY, "First", "Last", "Team", "League", "Pos", "Type", "Born"]
    calc = ["Overall (calc)"] + [calc_label(c) for c, _ in R.CARD[kind]]
    rating_cols = [R.label(kind, code) for _, codes in R.CARD[kind] for code in codes]
    return ident, calc, rating_cols


def export(save, prefix: Path, values=None) -> list[tuple[Path, int]]:
    """Write <prefix>-skaters.csv and <prefix>-goalies.csv. values(player) -> ratings dict (default: the save's,
    the manager passes the save's values with the pending changes applied)."""
    prefix = Path(prefix)
    out = []
    for kind in ("skater", "goalie"):
        ident, calc, rating_cols = columns(kind)
        path = prefix.parent / f"{prefix.name}-{kind}s.csv"
        n = 0
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(ident + calc + rating_cols)
            for p in save.players:
                if p.kind != kind:
                    continue
                r = values(p) if values else save.get_ratings(p)
                res = R.compute(p.kind, p.ptype, r)
                row = [p.rec, p.first, p.last, p.team, p.league, p.pos, p.type_name(),
                       p.born.isoformat() if p.born else ""]
                row += [res["FLFh"]] + [res[c] for c, _ in R.CARD[kind]]
                row += [r[code] for _, codes in R.CARD[kind] for code in codes]
                w.writerow(row)
                n += 1
        out.append((path, n))
    return out


def _num(s):
    try:
        f = float(str(s).strip())
    except ValueError:
        return None
    return int(f) if f == int(f) else None


def read_changes(save, paths, values=None):
    """Edited CSVs -> ([(player, code, value)], notes). Only cells that differ from values(player) count."""
    by_key = {(p.kind, p.rec): p for p in save.players}
    changes, notes = [], []
    for path in paths:
        path = Path(path)
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rd = csv.DictReader(fh)
            head = rd.fieldnames or []
            if KEY not in head:
                hint = " (it has 'ID': it was exported from a custom roster)" if "ID" in head else ""
                notes.append(f"{path.name}: no '{KEY}' column{hint}; skipped")
                continue
            kind = "goalie" if R.label("goalie", "DTrq") in head else "skater"
            _, calc, _ = columns(kind)
            code_of = {R.label(kind, code): code for _, codes in R.CARD[kind] for code in codes}
            for line, row in enumerate(rd, start=2):
                try:
                    key = int(row[KEY])
                except (TypeError, ValueError):
                    notes.append(f"{path.name}:{line}: no valid {KEY}, skipped")
                    continue
                p = by_key.get((kind, key))
                if p is None:
                    notes.append(f"{path.name}:{line}: {KEY} {key} is not a {kind} in this save, skipped")
                    continue
                if (row.get("First", p.first), row.get("Last", p.last)) != (p.first, p.last):
                    notes.append(f"{path.name}:{line}: {KEY} {key} is {p.name} in the save but "
                                 f"{row.get('First')} {row.get('Last')} in the CSV, skipped")
                    continue
                cur = values(p) if values else save.get_ratings(p)
                res = R.compute(p.kind, p.ptype, cur)
                for col in calc:
                    code = "FLFh" if col.startswith("Overall") else next(
                        c for c, _ in R.CARD[kind] if calc_label(c) == col)
                    if col in row and (row[col] or "").strip() and _num(row[col]) not in (None, res[code]):
                        notes.append(f"{path.name}:{line}: {p.name}: '{col}' is calculated; your value ignored")
                for col, code in code_of.items():
                    raw = (row.get(col) or "").strip()
                    if not raw:
                        continue
                    v = _num(raw)
                    if v is None or not 0 <= v <= 99:
                        notes.append(f"{path.name}:{line}: {p.name}: {col} = {raw!r} is not a whole number 0-99, "
                                     f"skipped")
                        continue
                    if v != cur[code]:
                        changes.append((p, code, v))
    return changes, notes
