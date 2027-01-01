"""The picture of a helmet or a glove in the colours of a team, mixed from the layers of nhl27core.gamefiles.gear."""
from __future__ import annotations

import json
import os
import zlib
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQml import QQmlImageProviderBase
from PySide6.QtQuick import QQuickImageProvider

from nhl27core.gamefiles import gamefolder as GF, gear as G
from nhl27core.gamefiles.archive import GameFiles

MODE = QPainter.CompositionMode


def _grey(data, w, h, kind=QImage.Format.Format_Alpha8) -> QImage:
    return QImage(data, w, h, w, kind).copy()


def mix(layers: dict, colours: list[int]) -> QImage:
    """colours: 0xRRGGBB for each share. Like the game: colours times their shares, added up, over the piece's own picture where no share is; then the light."""
    w, h = layers["size"]
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setCompositionMode(MODE.CompositionMode_Plus)
    for share, colour in zip(layers["shares"], colours):
        if any(share):
            one = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
            one.fill(QColor(colour >> 16 & 255, colour >> 8 & 255, colour & 255))
            q = QPainter(one)
            q.setCompositionMode(MODE.CompositionMode_DestinationIn)
            q.drawImage(0, 0, _grey(share, w, h))
            q.end()
            p.drawImage(0, 0, one)
    p.setCompositionMode(MODE.CompositionMode_DestinationOver)
    p.drawImage(0, 0, QImage(layers["details"], w, h, 4 * w, QImage.Format.Format_RGBA8888).convertToFormat(QImage.Format.Format_RGBX8888))
    p.setCompositionMode(MODE.CompositionMode_Multiply)
    p.drawImage(QRect(0, 0, w, h), _grey(layers["light"], w, h, QImage.Format.Format_Grayscale8))
    p.setCompositionMode(MODE.CompositionMode_DestinationIn)
    p.drawImage(0, 0, _grey(layers["cover"], w, h))
    p.end()
    return out


LOOK = 1                                                    # raised when the layers are made in another way
SIZE = (400, 580)


def layers(game, keep: Path) -> dict[str, dict]:
    """{piece: its layers}, from `keep` when they were made of this game before; takes a few seconds the first time. Off the main thread."""
    mark, out = [LOOK, *SIZE, *GF.signature(game)], {}
    for piece in G.PIECES:
        try:
            head, _, data = (keep / f"{piece}.layers").read_bytes().partition(b"\n")
            head, data = json.loads(head), zlib.decompress(data)
            (w, h), n, a = head["size"], head["shares"], head["size"][0] * head["size"][1]
            if head["mark"] == mark and len(data) == a * (n + 6):
                out[piece] = {"size": (w, h), "shares": [data[a * i:a * (i + 1)] for i in range(n)], "light": data[a * n:a * (n + 1)], "cover": data[a * (n + 1):a * (n + 2)], "details": data[a * (n + 2):]}
        except (OSError, ValueError, KeyError, TypeError, zlib.error):
            pass
    if len(out) < len(G.PIECES):
        with GameFiles(game) as g:
            out = {piece: G.layers(g, piece, *SIZE) for piece in G.PIECES}
        for piece, x in out.items():
            head = json.dumps({"mark": mark, "size": x["size"], "shares": len(x["shares"])}).encode()
            try:
                keep.mkdir(parents=True, exist_ok=True)
                new = keep / f"{piece}.{os.getpid()}.tmp"
                new.write_bytes(head + b"\n" + zlib.compress(b"".join((*x["shares"], x["light"], x["cover"], x["details"]))))
                os.replace(new, keep / f"{piece}.layers")
            except OSError:                                  # no room: made again the next time
                pass
    return out


class GearPictures(QQuickImageProvider):
    """image://gear/<piece>/<count>"""

    def __init__(self):
        super().__init__(QQmlImageProviderBase.ImageType.Image)
        self.now = {}

    def requestImage(self, name, size, wanted):
        im = self.now.get(name.partition("/")[0], QImage())
        size.setWidth(im.width())
        size.setHeight(im.height())
        if 0 < wanted.width() < im.width():
            im = im.scaled(QSize(wanted.width(), max(1, wanted.height())), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return im
