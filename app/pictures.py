"""Gives the pages the game's logos and faces (image://game/<kind>/<number>); each is read from the game once and then kept."""
from __future__ import annotations

import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage
from PySide6.QtQml import QQmlImageProviderBase
from PySide6.QtQuick import QQuickImageProvider

from nhl27core import media


class GamePictures(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQmlImageProviderBase.ImageType.Image)

    def requestImage(self, name, size, wanted):
        kind, _, number = name.partition("/")
        image = self._image(kind, number)
        if not image.isNull():
            size.setWidth(image.width())
            size.setHeight(image.height())
            fit = QSize(wanted.width() if wanted.width() > 0 else image.width(), wanted.height() if wanted.height() > 0 else image.height())
            if fit.width() < image.width() or fit.height() < image.height():
                image = image.scaled(fit, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return image

    @staticmethod
    def _image(kind, number) -> QImage:
        file = media.cached(kind, number) if kind != "any" else None         # those of the FILES page are not kept
        image = QImage(str(file)) if file else QImage()
        if not image.isNull():
            return image
        got = media.load(kind, number)
        if got is None:
            return QImage()
        w, h, pixels = got
        image = QImage(pixels, w, h, (w + 3) // 4 * 16, QImage.Format.Format_RGBA8888).copy()
        if file is None:
            return image
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            tmp = file.with_name(f"{file.stem}.{os.getpid()}.tmp")
            if image.save(str(tmp), "PNG"):
                os.replace(tmp, file)
        except OSError:                                     # no room, a read-only folder: it works without the cache
            pass
        return image
