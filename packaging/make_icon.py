"""Render NovaTube's icon (assets/novatube.ico + PNGs) from the vector logo.

    python packaging/make_icon.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> None:
    from PIL import Image
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath

    QGuiApplication([])
    from novatube.ui.themes import icons

    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    frames = []
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        p = QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, size, size), size * 0.22, size * 0.22)
        p.fillPath(path, QColor("#101114"))
        logo = icons.logo_pixmap(int(size * 0.84), 1.0).toImage()
        p.drawImage(int(size * 0.08), int(size * 0.08), logo)
        p.end()
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        from io import BytesIO

        frames.append(Image.open(BytesIO(bytes(buffer.data()))).convert("RGBA"))
        if size == 256:
            image.save(str(assets / "novatube-256.png"))
    frames[-1].save(assets / "novatube.ico", sizes=[(f.width, f.height) for f in frames], append_images=frames[:-1])
    big = icons.logo_pixmap(512, 1.0).toImage()
    big.save(str(assets / "novatube-logo.png"))
    print("Wrote", assets / "novatube.ico")


if __name__ == "__main__":
    main()
