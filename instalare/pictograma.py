"""Pictograma: `grinzi.svg` → `beam_calculator/desktop/grinzi.ico`, desenată separat la fiecare mărime."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

AICI = Path(__file__).resolve().parent
TINTA = AICI.parent / "beam_calculator" / "desktop" / "grinzi.ico"
MARIMI = (256, 64, 48, 32, 24, 20, 16)


def _imagine(desen: QSvgRenderer, px: int) -> Image.Image:
    img = QImage(px, px, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    desen.render(p)
    p.end()
    tampon = QBuffer()
    tampon.open(QBuffer.OpenModeFlag.WriteOnly)
    img.save(tampon, "PNG")
    return Image.open(io.BytesIO(bytes(tampon.data())))


def main() -> None:
    desen = QSvgRenderer(str(AICI / "grinzi.svg"))
    prima, *restul = [_imagine(desen, px) for px in MARIMI]
    prima.save(TINTA, sizes=[(px, px) for px in MARIMI], append_images=restul, bitmap_format="bmp")
    print(TINTA, TINTA.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
