"""Scorebugs as one file to give to others (.nhlmbug): a zip with scorebugs.json and a PNG for each that has a picture.

Only settings and pictures: a score clock of another tool is program code and is never put in or taken out. Whatever comes from a file is
read through: every setting must be one the page could have made, and every picture must open and be of a sensible size."""
from __future__ import annotations

import io
import json
import zipfile
import zlib
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize
from PySide6.QtGui import QImage, QImageReader

from app import clockart as CA

ENDING, LIST, KIND, FORMAT = ".nhlmbug", "scorebugs.json", "nhl27-manager-scorebugs", 1
MOST, FILE, SIDE = 200, 64 << 20, 4096                      # scorebugs in a file, bytes of all of it, pixels of a picture's side


class BugFileError(ValueError):
    """Said to the player as it is."""


def _png(im: QImage) -> bytes:
    data = QByteArray()
    out = QBuffer(data)
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    if not im.save(out, "PNG"):
        raise BugFileError("the picture could not be written")
    return bytes(data)


def _picture(png: bytes) -> QImage:
    data = QByteArray(png)
    source = QBuffer(data)
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    read = QImageReader(source, b"png")
    size = read.size()
    im = read.read() if size.isValid() and size.boundedTo(QSize(SIDE, SIDE)) == size else QImage()
    if im.isNull():
        raise BugFileError("a picture in this file is damaged or too big")
    return im


def write(path, items) -> None:
    """items: [(design, its picture or an empty one)]"""
    about = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, (d, im) in enumerate(items, 1):
            about.append({"design": {k: d[k] for k in CA.NEW}, "picture": "" if im.isNull() else f"{n}.png"})
            if not im.isNull():
                z.writestr(f"{n}.png", _png(im))
        z.writestr(LIST, json.dumps({"kind": KIND, "format": FORMAT, "scorebugs": about}, indent=1))


def read(path) -> list[tuple[dict, bytes]]:
    """[(design, PNG or nothing)]; a BugFileError when anything in the file is not as it should be."""
    try:
        if Path(path).stat().st_size > FILE:
            raise BugFileError("this file is too big")
        with zipfile.ZipFile(io.BytesIO(Path(path).read_bytes())) as z:
            if sum(i.file_size for i in z.infolist()) > FILE:
                raise BugFileError("this file is too big")
            about = json.loads(z.read(LIST))
            if about["kind"] != KIND:
                raise BugFileError("this is not a scorebug file")
            if about["format"] > FORMAT:
                raise BugFileError("this file was made with a newer NHL 27 Manager")
            if not 0 < len(about["scorebugs"]) <= MOST:
                raise BugFileError("there are no scorebugs in this file, or too many")
            out = []
            for x in about["scorebugs"]:
                d, png = CA.tidy(x["design"]), z.read(x["picture"]) if x["picture"] else b""
                if png:
                    im = _picture(png)
                    if d["whole"]:
                        CA.finished(im, CA.full(d))
                elif d["whole"]:
                    raise BugFileError("a picture is missing in this file")
                out.append((d, png))
            return out
    except BugFileError:
        raise
    except (zipfile.BadZipFile, KeyError, TypeError, AttributeError, ValueError, NotImplementedError, RuntimeError, EOFError, zlib.error) as e:
        raise BugFileError("this scorebug file is damaged") from e
