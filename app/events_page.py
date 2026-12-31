"""Event cards backend (advice only, never writes).

EventsBoard follows the main Backend like the other boards. On every slot load it checks whether the save's date is in
an event window (nhl27core.events: trade deadline, entry draft, free agency; the game's own task dates) and, once per
slot + event + date, opens a card over the page with the numbers that matter for it, read from the boards that already
hold them (free agents: cap room, re-sign list, pool; draft board: your picks). The card links to the event's page.
Dismissed cards are remembered in the manager's home settings (`events_seen`). Registered in QML as `Events`."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from app.contracts import money
from nhl27core import events as EV
from nhl27core import lottery as LT
from nhl27core import roster as RO
from nhl27core import schedule as SC

PAGE_NAMES = {"trades": "TRADE BUILDER", "draft": "DRAFT BOARD", "freeagents": "FREE AGENTS"}
SEEN_MAX = 60


def _when(days: int) -> str:
    return "TODAY" if days == 0 else (f"IN {days} DAY{'S' if days != 1 else ''}" if days > 0
                                      else f"{-days} DAY{'S' if days != -1 else ''} AGO")


class EventsBoard(QObject):
    changed = Signal()

    def __init__(self, backend, fa_board=None, draft_board=None):
        super().__init__()
        self.b = backend
        self.fa = fa_board
        self.draft = draft_board
        self._save = None
        self._event = None              # the active (or previewed) event
        self._active = None             # the save's own event (None outside every window)
        self._open = False
        self._preview = False
        self.auto = True                # the shot scripts turn the pop-up on load off and open cards themselves
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load
        if draft_board is not None:
            draft_board.changed.connect(self._on_draft)

    # ------------------------------------------------------------------ state
    def _club(self) -> int:
        ct = self._save.controlled_team() if self._save is not None else None
        return ct.row if ct is not None else 0

    def _seen_key(self, e) -> str:
        return f"{self.b.slot}|{e['key']}|{e['date'].isoformat()}"

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        try:
            self._active = EV.active(s, self._club())
        except Exception:                                    # noqa: BLE001 (never block a load over this)
            self._active = None
        self._event, self._preview = self._active, False
        seen = set(self.b.home.settings().get("events_seen", []))
        self._open = bool(self.auto and self._event is not None and self._seen_key(self._event) not in seen)
        self.changed.emit()

    def _on_draft(self):
        if self._open and self._event is not None and self._event["key"] == "draft":
            self.changed.emit()

    def _remember(self):
        if self._event is None:
            return
        seen = [k for k in self.b.home.settings().get("events_seen", []) if k != self._seen_key(self._event)]
        self.b.home.save_settings(events_seen=(seen + [self._seen_key(self._event)])[-SEEN_MAX:])

    # ------------------------------------------------------------------ card data
    def _expiring(self, signed_only: bool) -> list[dict]:
        rows = list(getattr(self.fa, "_resign", None) or [])
        if signed_only:
            rows = [r for r in rows if r.get("signed")]
        rows.sort(key=lambda r: (-(r.get("ovr") or 0), r.get("name") or ""))
        return [{"name": (r.get("name") or "").upper(), "pos": r.get("pos") or "", "age": r.get("age") or 0,
                 "ovr": r.get("ovr") if (r.get("ovr") or -1) >= 0 else "?", "tag": "UFA" if r.get("ufa") else "RFA",
                 "right": f"ASKS {money(r['ask'])} × {r['years']}" if r.get("ask") else ""} for r in rows]

    def _standing(self, club) -> tuple[str, str]:
        s = self._save
        rec = SC.build(s, club)["record"]
        st = LT.standings(s)
        if club not in st:
            return "–", "–"
        order = sorted(st, key=lambda c: (-st[c]["pts"], st[c]["gp"], -st[c]["rw"]))
        me = st[club]
        return (f"{rec.get('W', 0)}-{rec.get('L', 0)}-{rec.get('OTL', 0)}",
                f"{me['pts']} PTS · #{order.index(club) + 1} OF {len(order)}")

    def _tiles_rows(self, e) -> tuple[list[dict], list[dict], str]:
        nd = getattr(self.fa, "_needs", None) or {}
        club = self._club()
        if e["key"] == "deadline":
            record, points = self._standing(club)
            exp = self._expiring(True)
            tiles = [{"label": "RECORD", "value": record}, {"label": "STANDINGS", "value": points},
                     {"label": "CAP SPACE NOW", "value": money(nd.get("spaceNow")), "neg": (nd.get("spaceNow") or 0) < 0},
                     {"label": "EXPIRING CONTRACTS", "value": f"{len(exp)} · {sum(1 for r in exp if r['tag'] == 'UFA')} UFA"}]
            return tiles, exp[:8], "YOUR EXPIRING CONTRACTS"
        if e["key"] == "freeagency":
            exp = self._expiring(False)
            pool = getattr(self.fa, "_pool", None) or []
            tiles = [{"label": "CAP SPACE NEXT SEASON", "value": money(nd.get("spaceNext")), "neg": (nd.get("spaceNext") or 0) < 0},
                     {"label": "TO RE-SIGN", "value": f"{len(exp)} · {sum(1 for r in exp if r['tag'] == 'UFA')} UFA"},
                     {"label": "FREE AGENTS", "value": str(len(pool))},
                     {"label": "NHL ROSTER", "value": str(nd.get("nhl", "–"))}]
            return tiles, exp[:8], "YOUR RE-SIGN LIST"
        info = self.draft.info if self.draft is not None else {}
        if info.get("state") != "ready":
            return [{"label": "YOUR PICKS", "value": "…"}], [], "YOUR PICKS"
        picks = info.get("picks") or []
        lot = info.get("lottery") or {}
        first = next((p["text"] for p in picks), "–")
        tiles = [{"label": "DRAFT", "value": str(info.get("year", ""))},
                 {"label": "YOUR PICKS", "value": str(len(picks))},
                 {"label": "FIRST PICK", "value": first.split(" (")[0]},
                 {"label": "ORDER", "value": "FINAL" if info.get("picksFinal") else "PROJECTED"}]
        rows = [{"name": p["text"], "pos": "", "age": "", "ovr": "", "tag": "FINAL" if p["final"] else "PROJECTED",
                 "right": ""} for p in picks]
        if (lot.get("mine") or "").startswith("YOUR FIRST-ROUND PICK"):        # the lottery's projected first-rounder
            tiles[2]["value"] = "R1 " + lot["mine"].split(": ")[-1].replace(" (PROJECTED)", "")
        return tiles, rows[:8], "YOUR PICKS"

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        e = self._event
        if self._save is None or e is None:
            return {"show": False, "has": False}
        tiles, rows, rowsTitle = self._tiles_rows(e) if self._open else ([], [], "")
        return {"show": self._open, "has": True, "key": e["key"], "title": e["title"],
                "date": RO.date_text(e["date"]), "when": _when(e["days"]), "status": e["status"],
                "chip": f"{e['title']} · {_when(e['days'])}", "page": e["page"],
                "pageName": PAGE_NAMES.get(e["page"], e["page"].upper()),
                "tiles": tiles, "rows": rows, "rowsTitle": rowsTitle}

    info = Property("QVariantMap", _get_info, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot()
    def close(self):
        if self._open:
            self._open = False
            if self._preview:
                self._event, self._preview = self._active, False
            else:
                self._remember()
            self.changed.emit()

    @Slot()
    def openPage(self):
        page = self._event["page"] if self._event else ""
        self.close()
        if page:
            self.b.navigate.emit(page)

    @Slot()
    def reopen(self):
        if self._event is not None and not self._open:
            self._open = True
            self.changed.emit()

    @Slot(str)
    def preview(self, key):
        """Open the card of one event of this season whatever the date (shot scripts)."""
        if self._save is None:
            return
        e = EV.find(self._save, self._club(), key)
        if e is not None:
            self._event, self._open, self._preview = e, True, True
            self.changed.emit()
