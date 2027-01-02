"""The main window: every page's board, the QML stage, and (tests) the driver that takes pictures."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject, QTimer, QUrl
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonInstance

from nhl27core import gamedata, media, places, store
from app.backend import Backend
from app.beapro_page import BeAProBoard
from app.pro_edit import ProEdit
from app.contracts import ContractsBoard
from app.roster_page import RosterBoard
from app.scorebug_page import ScorebugBoard
from app.headshots import HeadshotBoard
from app.teams_page import TeamsEditor
from app.draft import DraftBoard
from app.freeagents_page import FreeAgentBoard
from app.morale_page import MoraleBoard
from app.staff_page import StaffBoard
from app.owner_page import OwnerBoard
from app.awards_page import AwardsBoard
from app.expansion_page import ExpansionBoard
from app.events_page import EventsBoard
from app.rules_page import RulesBoard
from app.league_page import LeagueBoard
from app.lines_page import LinesBoard
from app.calendar_page import CalendarBoard
from app.home_page import HomeBoard
from app.pictures import GamePictures
from app.player_page import PlayerBoard
from app.seasons_page import SeasonsBoard
from app.team_page import TeamBoard
from app.talks_page import TalksBoard
from app.rosters_page import RosterManagerBoard
from app.trades_page import TradeBoard
from app.files_page import FilesBoard
from app.jerseys_page import JerseysBoard
from app.jerseyunlock_page import JerseyUnlock
from app.jerseydesign_page import JerseyMaker
from app.report_page import ReportBoard
from app.updates_page import UpdateBoard
from app.music_page import MusicBoard
from app.presets_page import PresetsBoard
from app.tuning_page import TuningBoard
from app.viewmode import ViewMode


HERE = Path(__file__).resolve().parent
BAP_SCRIPTS = ("beapro", "bapclicks", "editclicks")          # picture scripts of the Be a Pro pages: no franchise is opened
ROSTER_SCRIPTS = ("rosters", "rosterclicks", "squads", "heads", "guideheads", "teamedit")   # the same for the Rosters pages
MOD_SCRIPTS = ("presets", "report", "jerseys", "unlock", "files", "scorebug", "ownbug", "placebug", "clubbug", "guidebug", "guidejersey", "design")   # and for the MODS pages
MUSIC_SCRIPTS = ("music",)                     # and for MUSIC


def free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_mode(args, save_dir) -> str:
    """Franchise, unless told otherwise or the folder holds only Be a Pro saves or only rosters."""
    if args.shot and args.shot_script in BAP_SCRIPTS:
        return "beapro"
    if args.shot and args.shot_script in ROSTER_SCRIPTS:
        return "rosters"
    if args.shot and args.shot_script in MOD_SCRIPTS:
        return "mods"
    if args.shot and args.shot_script in MUSIC_SCRIPTS:
        return "music"
    if args.mode or args.slot or args.shot:
        return args.mode or "franchise"
    return "beapro" if places.only_careers(save_dir) else "rosters" if places.only_rosters(save_dir) else "franchise"


def open_window(app, args, home, save_dir, game_dir=None, failed_update="") -> int:
    if gamedata.unresolved:                    # loaded before the game's texts were read: the pages would show placeholders
        raise RuntimeError(f"texts of the game are missing in {', '.join(sorted(gamedata.unresolved))}")
    home = store.Home(home.root)
    media.open_game(game_dir)
    # the franchise picker is the first screen; --slot and the shot scripts (except "picker") open a slot directly; the Be a Pro ones open no franchise
    use_picker = not args.slot and (not args.shot or args.shot_script in ("picker", *BAP_SCRIPTS, *ROSTER_SCRIPTS, *MOD_SCRIPTS, *MUSIC_SCRIPTS))
    backend = Backend(save_dir, home, args.slot, picker=use_picker)
    qmlRegisterSingletonInstance(Backend, "Nhl27", 1, 0, "App", backend)
    view = ViewMode(backend)                   # GAME VIEW / TRUE VALUES on every page (backend.view)
    qmlRegisterSingletonInstance(ViewMode, "Nhl27", 1, 0, "View", view)
    draft_board = DraftBoard(backend)          # draft board (advice only, reads the loaded save)
    qmlRegisterSingletonInstance(DraftBoard, "Nhl27", 1, 0, "Draft", draft_board)
    contracts = ContractsBoard(backend)        # contracts & cap (advice only)
    qmlRegisterSingletonInstance(ContractsBoard, "Nhl27", 1, 0, "Contracts", contracts)
    roster_board = RosterBoard(backend)        # roster alerts, injuries, send-downs
    qmlRegisterSingletonInstance(RosterBoard, "Nhl27", 1, 0, "Roster", roster_board)
    trade_board = TradeBoard(backend)          # trade builder (advice only)
    qmlRegisterSingletonInstance(TradeBoard, "Nhl27", 1, 0, "Trade", trade_board)
    fa_board = FreeAgentBoard(backend)         # free agents (advice only)
    qmlRegisterSingletonInstance(FreeAgentBoard, "Nhl27", 1, 0, "FreeAgents", fa_board)
    morale_board = MoraleBoard(backend)        # morale & chemistry (advice only)
    qmlRegisterSingletonInstance(MoraleBoard, "Nhl27", 1, 0, "Morale", morale_board)
    staff_board = StaffBoard(backend)          # staff & coaches (advice only)
    qmlRegisterSingletonInstance(StaffBoard, "Nhl27", 1, 0, "Staff", staff_board)
    owner_board = OwnerBoard(backend)          # owner mode & finances (advice only)
    qmlRegisterSingletonInstance(OwnerBoard, "Nhl27", 1, 0, "Owner", owner_board)
    awards_board = AwardsBoard(backend)        # awards & races (advice only)
    qmlRegisterSingletonInstance(AwardsBoard, "Nhl27", 1, 0, "Awards", awards_board)
    expansion_board = ExpansionBoard(backend)  # expansion draft planner (advice only)
    qmlRegisterSingletonInstance(ExpansionBoard, "Nhl27", 1, 0, "Expansion", expansion_board)
    events_board = EventsBoard(backend, fa_board, draft_board)   # event cards (advice only)
    events_board.auto = not args.shot          # the shot scripts open the cards themselves
    qmlRegisterSingletonInstance(EventsBoard, "Nhl27", 1, 0, "Events", events_board)
    rules_board = RulesBoard(backend)          # league rules (writes through pending changes)
    qmlRegisterSingletonInstance(RulesBoard, "Nhl27", 1, 0, "Rules", rules_board)
    league_board = LeagueBoard(backend)        # watch the league (advice only)
    qmlRegisterSingletonInstance(LeagueBoard, "Nhl27", 1, 0, "League", league_board)
    home_board = HomeBoard(backend, league_board, awards_board, roster_board)     # the franchise at a glance
    qmlRegisterSingletonInstance(HomeBoard, "Nhl27", 1, 0, "Home", home_board)
    player_board = PlayerBoard(backend, league_board)                             # one player on his own page
    qmlRegisterSingletonInstance(PlayerBoard, "Nhl27", 1, 0, "Player", player_board)
    team_board = TeamBoard(backend, league_board, home_board)                     # one club on its own page
    qmlRegisterSingletonInstance(TeamBoard, "Nhl27", 1, 0, "Team", team_board)
    seasons_board = SeasonsBoard(backend, league_board, home_board, awards_board)  # the franchise's past seasons
    qmlRegisterSingletonInstance(SeasonsBoard, "Nhl27", 1, 0, "Seasons", seasons_board)
    lines_board = LinesBoard(backend)          # lines & chemistry (advice only)
    qmlRegisterSingletonInstance(LinesBoard, "Nhl27", 1, 0, "Lines", lines_board)
    calendar_board = CalendarBoard(backend)    # the season's schedule and milestones (advice only)
    qmlRegisterSingletonInstance(CalendarBoard, "Nhl27", 1, 0, "Calendar", calendar_board)
    talks_board = TalksBoard(backend)          # tactics-talk odds for the user's club
    qmlRegisterSingletonInstance(TalksBoard, "Nhl27", 1, 0, "Talks", talks_board)
    roster_mgr = RosterManagerBoard(backend)          # Roster Manager: custom rosters, the ROSTERS mode
    qmlRegisterSingletonInstance(RosterManagerBoard, "Nhl27", 1, 0, "Rosters", roster_mgr)
    beapro = BeAProBoard(backend)              # the Be a Pro pages
    qmlRegisterSingletonInstance(BeAProBoard, "Nhl27", 1, 0, "BeAPro", beapro)
    pro_edit = ProEdit(beapro, backend)        # their EDIT page, the one that writes BeAPro saves
    qmlRegisterSingletonInstance(ProEdit, "Nhl27", 1, 0, "ProEdit", pro_edit)
    presets = PresetsBoard(backend, save_dir, game_dir, allow_start=not args.shot)      # MODS: presets, and NHL 27 started with them
    qmlRegisterSingletonInstance(PresetsBoard, "Nhl27", 1, 0, "Presets", presets)
    music = MusicBoard(backend, presets, free_port() if args.shot else None)            # MUSIC; the picture scripts never take the game's own port
    qmlRegisterSingletonInstance(MusicBoard, "Nhl27", 1, 0, "Music", music)
    tuning = TuningBoard(backend, presets)     # their editor
    qmlRegisterSingletonInstance(TuningBoard, "Nhl27", 1, 0, "Tuning", tuning)
    jerseys = JerseysBoard()                   # every jersey of the game
    qmlRegisterSingletonInstance(JerseysBoard, "Nhl27", 1, 0, "Jerseys", jerseys)
    unlock = JerseyUnlock(backend, roster_mgr, jerseys)          # the hidden ones into a new roster
    qmlRegisterSingletonInstance(JerseyUnlock, "Nhl27", 1, 0, "Unlock", unlock)
    files = FilesBoard(backend, game_dir)      # what is in the game: pictures, sounds, videos, tables
    qmlRegisterSingletonInstance(FilesBoard, "Nhl27", 1, 0, "Files", files)
    scorebug = ScorebugBoard(backend, presets)  # finished score clocks, in a second game folder that START uses
    qmlRegisterSingletonInstance(ScorebugBoard, "Nhl27", 1, 0, "Scorebug", scorebug)
    heads = HeadshotBoard(backend, roster_mgr, scorebug)         # own photos as portraits, in that folder too
    qmlRegisterSingletonInstance(HeadshotBoard, "Nhl27", 1, 0, "Heads", heads)
    team_edit = TeamsEditor(backend, roster_mgr, scorebug)       # colours and gear in the roster, names in that folder
    qmlRegisterSingletonInstance(TeamsEditor, "Nhl27", 1, 0, "TeamEdit", team_edit)

    maker = JerseyMaker(backend, unlock, scorebug)               # own jerseys: lines in the roster, pictures in that folder
    qmlRegisterSingletonInstance(JerseyMaker, "Nhl27", 1, 0, "Maker", maker)

    def unsaved() -> str:
        """What closing the window would lose or break off (a franchise's changes are kept as a draft)."""
        if backend._busy or roster_mgr._saving or unlock._saving or scorebug._busy or heads._busy or files._busy or pro_edit._save["state"] == "working":
            return "wait until the app has finished its work"
        if roster_mgr.pending() or unlock.info["pending"]:
            return "save or discard your roster edits first"
        if pro_edit._page.get("changes"):
            return "save or discard your Be a Pro edits first"
        return "save or discard your preset first" if tuning._d and tuning._d["dirty"] else ""
    updates = UpdateBoard(backend, unsaved, lambda: win.property("mode"))                # CHECK FOR UPDATES in the NHL27 menu
    qmlRegisterSingletonInstance(UpdateBoard, "Nhl27", 1, 0, "Updates", updates)
    report = ReportBoard(backend, presets, music, scorebug)      # REPORT A PROBLEM there, and the debug log
    qmlRegisterSingletonInstance(ReportBoard, "Nhl27", 1, 0, "Report", report)
    engine = QQmlApplicationEngine()
    pictures = GamePictures()
    engine.addImageProvider("game", pictures)
    engine.addImageProvider("clock", scorebug.picture)
    engine.addImageProvider("heads", heads.picture)
    engine.addImageProvider("gear", team_edit.picture)
    engine.addImageProvider("maker", maker.picture)
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
    if not engine.rootObjects():
        sys.exit("QML failed to load")
    win = engine.rootObjects()[0]
    report.watch(win)
    if args.maximized:
        win.showMaximized()
    mode = _start_mode(args, save_dir)
    QTimer.singleShot(0, backend.start)
    if mode != "franchise":                         # after backend.start: the picker can't take the page
        QTimer.singleShot(0, lambda: QMetaObject.invokeMethod(win, "setMode", Q_ARG("QVariant", mode)))
    if failed_update:
        QTimer.singleShot(1500, lambda: backend.toast.emit(f"not updated: {failed_update}", "error"))
    if args.shot:
        if args.window:
            w, h = (int(v) for v in args.window.lower().split("x"))
            win.setWidth(w)
            win.setHeight(h)
        from app.shots import ShotRunner
        runner = ShotRunner(app, win, backend, Path(args.shot), args.shot_script, args.shot_delay, args.check_layout,
                            args.shot_part)
        runner.draft = draft_board
        runner.contracts = contracts
        runner.roster = roster_board
        runner.trades = trade_board
        runner.freeagents = fa_board
        runner.morale = morale_board
        runner.staff = staff_board
        runner.owner = owner_board
        runner.awards = awards_board
        runner.expansion = expansion_board
        runner.events = events_board
        runner.rules = rules_board
        runner.league = league_board
        runner.lines = lines_board
        runner.calendar = calendar_board
        runner.talks = talks_board
        runner.rosters = roster_mgr
        runner.homeboard = home_board
        runner.player = player_board
        runner.team = team_board
        runner.seasons = seasons_board
        runner.view = view
        runner.beapro, runner.pro_edit = beapro, pro_edit
        runner.updates = updates
        runner.report = report
        runner.presets, runner.tuning, runner.jerseys, runner.unlock, runner.music = presets, tuning, jerseys, unlock, music
        runner.files, runner.scorebug, runner.heads, runner.maker = files, scorebug, heads, maker
        backend.loadingChanged.connect(runner.maybe_start)
        backend.pickerChanged.connect(runner.maybe_start)
        beapro.loadedChanged.connect(runner.maybe_start)
        win.modeChanged.connect(runner.maybe_start)
    code = app.exec()
    presets.close()
    music.close()
    maker.flush()
    del engine
    return code
