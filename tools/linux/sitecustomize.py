"""Inside the AppImage only: some systems lack small X11 libraries that Qt needs. The system's own copy is taken when there
is one, else the one in x11/. A library that is loaded once is found by Qt later, so no search path has to be changed."""
import ctypes
from pathlib import Path

HERE = Path(__file__).resolve().parents[4] / "x11"
for name in (HERE / "order.txt").read_text().split():
    for source in (name, str(HERE / name)):
        try:
            ctypes.CDLL(source, mode=ctypes.RTLD_GLOBAL)
            break
        except OSError:
            continue
