"""NHL 27 Manager: windowed Qt Quick app (look A "Arena", coloured by the controlled team).

  nhl27-manager [--save-dir DIR] [--home DIR] [--slot BeAGMn]   starts with the franchise picker unless --slot
  nhl27-manager --shot OUTDIR [--shot-script NAME] ...     render each screen to PNG and quit (tests; no picker
                                                            except --shot-script picker)

The first start asks for the save folder and the game folder. A save is written only on Apply or Restore, with the game
closed or at its main menu; backups, drafts and settings live in the app's own folder.
"""
from __future__ import annotations

import argparse
import os
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if sys.argv[1:2] == ["--music-engine"]:                 # this program without a window: the music, see music/engine.py
    sys.argv[:] = [str(ROOT / "music/engine.py"), *sys.argv[2:]]
    runpy.run_path(sys.argv[0], run_name="__main__")

from PySide6.QtCore import Qt, QtMsgType, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QIcon  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402

from nhl27core import debuglog, gamedata, selfupdate    # noqa: E402
from nhl27core.settings import Settings                 # noqa: E402  (nothing here may load the game's data yet)

HERE = Path(__file__).resolve().parent
SYMBOLS = ["Manager Symbols", "Manager Search"]        # the fonts with the symbols the text fonts lack
FOLDERS = 64                                           # exit code: choose the folders again


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="nhl27-manager", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save-dir", default=None, help="the folder with the save slots (BeAGM0 ...)")
    ap.add_argument("--game-dir", default=None, help="the NHL 27 folder (with Data and Patch in it)")
    ap.add_argument("--home", default=None, help="the app's own folder: settings, backups, game data")
    ap.add_argument("--setup", action="store_true", help="choose the folders again")
    ap.add_argument("--setup-window", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--slot", default=None, help="open this slot directly (skips the franchise picker)")
    ap.add_argument("--shot", default=None, help="render the screens into this folder and quit")
    ap.add_argument("--shot-script", default="tour", help="tour | apply (runs an in-place apply: copies only) | locked | "
                    "progression (new slot: copies only) | layout (stress states for the layout check) | draft | "
                    "picker (the franchise picker, then opens the preselected franchise) | "
                    "projection (growth target + labels, new slot: copies only) | "
                    "settings (the settings strip at unproven values) | "
                    "beapro (the Be a Pro pages; no franchise is opened) | rosters (the Rosters pages) | "
                    "rosterclicks, squads (edit and save a roster: copies only) | presets | jerseys (the MODS pages) | unlock (saves a roster: copies only) | music (the MUSIC page)")
    ap.add_argument("--mode", default=None, choices=("franchise", "rosters", "beapro", "mods", "music"), help="start in this mode (default: "
                    "franchise; Be a Pro or Rosters when the save folder holds only those)")
    ap.add_argument("--shot-delay", type=int, default=1500)
    ap.add_argument("--shot-part", default="", help="K/N: render only the K-th of N equal parts of a long script (the steps before it "
                    "still run, without pictures or checks), so that N copies of the run can share the work")
    ap.add_argument("--check-layout", action="store_true",
                    help="with --shot: check every state for text outside its card or overlapping (layout.txt)")
    ap.add_argument("--window", default=None, help="with --shot: window size WxH in logical px")
    ap.add_argument("--maximized", action="store_true", help="open maximised (the hidden-display check uses it)")
    return ap.parse_args(argv)


def _qt_message(mode, ctx, msg):
    """Qt/QML warnings -> stderr and <home>/app.log (QML errors are otherwise easy to miss)."""
    if mode == QtMsgType.QtDebugMsg:
        return
    level = {QtMsgType.QtInfoMsg: "info", QtMsgType.QtWarningMsg: "warning", QtMsgType.QtCriticalMsg: "critical",
             QtMsgType.QtFatalMsg: "fatal"}.get(mode, "?")
    line = f"[qt {level}] {msg}"
    if sys.__stderr__:                                 # not sys.stderr: that one writes into the debug log too
        print(line, file=sys.__stderr__, flush=True)
    if debuglog.LOG.root:
        debuglog.LOG.error(line)                       # masked: see nhl27core.privacy


def _qt_app():
    qInstallMessageHandler(_qt_message)
    QQuickStyle.setStyle("Basic")
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QGuiApplication(sys.argv[:1])
    # the app's first name stays in here and in gamedata.APP: settings, backups and drafts are kept under it
    app.setApplicationName("nhl27-franchise-manager")
    app.setApplicationDisplayName("NHL 27 Manager")
    app.setDesktopFileName("nhl27-franchise-manager")
    app.setWindowIcon(QIcon(str(HERE / "icon.svg")))
    families = {n for f in sorted((HERE / "fonts").glob("*.ttf"))
                for n in QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(f)))}
    for n in families - set(SYMBOLS):                  # arrows, check marks ...: the same on every computer
        QFont.insertSubstitutions(n, SYMBOLS)
    return app


def _folder(given, known) -> Path | None:
    p = Path(given or known).expanduser() if given or known else None
    return p if p and p.is_dir() else None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--check-start"]:                      # asked by an older version before it makes room for this one
        _qt_app()
        import app.window                              # noqa: F401  every part of the program
        from nhl27core.store import APP_VERSION
        print(f"NHL 27 Manager {APP_VERSION}", flush=True)
        return 0
    args = parse_args(argv)
    failed_update = "" if args.setup_window else selfupdate.settle()
    if args.home:
        os.environ["NHL27FM_HOME"] = str(Path(args.home).expanduser().resolve())
    home = Settings()
    debuglog.LOG.open(home.root, False)                # the switch is read with the window
    debuglog.catch_errors()

    def folders():
        known = home.settings()
        return _folder(args.save_dir, known.get("save_dir")), _folder(args.game_dir, known.get("game_dir"))
    save_dir, game_dir = folders()
    if args.setup_window or (args.shot and args.shot_script == "setup"):
        from app.setup import run_setup
        shot = Path(args.shot) if args.shot and args.shot_script == "setup" else None
        auto = bool(save_dir and game_dir) and not args.setup and not shot
        return 0 if run_setup(_qt_app(), home, save_dir, game_dir, auto=auto, shot=shot) else 1
    if args.shot:
        if save_dir is None or args.home is None:
            sys.exit("--shot needs --save-dir (a COPY of the save folder) and its own --home")
        if any(p.name == "_SaveData" for p in Path(save_dir).resolve().parents):
            sys.exit("--shot runs only on a COPY of the save folder, never inside _SaveData")
    if args.setup or save_dir is None or not gamedata.ready(game_dir):
        # the first-start window is a program of its own: this one loads the game's data only once it is there
        if subprocess.run([sys.executable, *_flags(), str(HERE / "main.py"), *argv, "--setup-window"]).returncode:
            return 0
        save_dir, game_dir = folders()
        if save_dir is None:
            return 1
    from app.window import open_window
    code = open_window(_qt_app(), args, home, save_dir, game_dir, failed_update)
    if code == FOLDERS:                                # FOLDERS on the picker: start again at the first-start window
        subprocess.Popen([*_again(), *(a for a in argv if a != "--setup"), "--setup"])
        code = 0
    return code


def _again() -> list[str]:
    """What starts this program anew. An AppImage closes its own files when it ends, so the whole file has to start again."""
    image, inside = os.environ.get("APPIMAGE"), os.environ.get("APPDIR")
    if image and inside and HERE.is_relative_to(Path(inside).resolve()):
        return [image]
    return [sys.executable, *_flags(), str(HERE / "main.py")]


def _flags() -> list[str]:
    return ["-I"] if sys.flags.isolated else []


def _failed(text: str) -> None:
    """The program could not start: say so. Without a console (Windows) nobody would see it."""
    if sys.__stderr__:
        print(text, file=sys.__stderr__)
    log = gamedata.user_dir() / "app.log"
    if not debuglog.LOG.root:
        debuglog.LOG.open(log.parent, False)
    debuglog.LOG.error(text)                           # masked: see nhl27core.privacy
    if sys.platform == "win32" and not sys.__stderr__:      # sys.stderr is the debug log's by now
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f"{text.strip().splitlines()[-1]}\n\nDetails: {log}", "NHL 27 Manager", 0x10)


if __name__ == "__main__":
    try:
        code = main()
    except Exception:                                  # noqa: BLE001
        import traceback
        _failed(traceback.format_exc())
        code = 1
    sys.exit(code)
