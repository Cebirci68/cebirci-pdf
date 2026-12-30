"""assets/cebirci-pdf.svg ve assets/cebirci-pdf-doc.svg dosyalarından çoklu çözünürlüklü Windows .ico üretir."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication


def render_ico(svg_path: Path, ico_path: Path) -> None:
    renderer = QSvgRenderer(str(svg_path))
    sizes = [16, 24, 32, 48, 64, 128, 256]
    pil_images: list[Image.Image] = []

    for sz in sizes:
        qimg = QImage(sz, sz, QImage.Format.Format_RGBA8888)
        qimg.fill(Qt.GlobalColor.transparent)
        painter = QPainter(qimg)
        renderer.render(painter, QRectF(0, 0, sz, sz))
        painter.end()

        raw = qimg.bits().asstring(qimg.sizeInBytes())
        pil_img = Image.frombytes("RGBA", (sz, sz), raw, "raw", "RGBA")
        pil_images.append(pil_img)

    pil_images[-1].save(
        str(ico_path),
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=pil_images[:-1],
    )
    print(f"✓ ICO oluşturuldu: {ico_path}")


def main() -> int:
    app = QApplication(sys.argv)
    assets_dir = Path(__file__).resolve().parents[1] / "assets"

    render_ico(assets_dir / "cebirci-pdf.svg", assets_dir / "cebirci-pdf.ico")
    doc_svg = assets_dir / "cebirci-pdf-doc.svg"
    if doc_svg.is_file():
        render_ico(doc_svg, assets_dir / "cebirci-pdf-doc.ico")

    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
