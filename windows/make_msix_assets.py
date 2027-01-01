"""assets/cebirci-pdf-doc.svg dosyasından MSIX PDF belge ikonu (PdfDocLogo) PNG setini üretir."""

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


def _render_svg(renderer: QSvgRenderer, size: int) -> Image.Image:
    # Küçük boyutlarda (16–48 px) keskin kenarlar için 4x supersampling + LANCZOS
    render_sz = size * 4 if size < 64 else size
    qimg = QImage(render_sz, render_sz, QImage.Format.Format_RGBA8888)
    qimg.fill(Qt.GlobalColor.transparent)
    painter = QPainter(qimg)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, render_sz, render_sz))
    painter.end()

    raw = qimg.bits().asstring(qimg.sizeInBytes())
    img = Image.frombytes("RGBA", (render_sz, render_sz), raw, "raw", "RGBA")
    if render_sz != size:
        img = img.resize((size, size), Image.Resampling.LANCZOS)
    return img


def generate_pdf_doc_assets(project_dir: Path) -> list[Path]:
    doc_svg = project_dir / "assets" / "cebirci-pdf-doc.svg"
    out_dir = project_dir / "windows" / "msix" / "Assets"
    out_dir.mkdir(parents=True, exist_ok=True)

    renderer = QSvgRenderer(str(doc_svg))
    if not renderer.isValid():
        raise RuntimeError(f"Geçersiz SVG: {doc_svg}")

    generated: list[Path] = []

    scale_specs = [
        ("PdfDocLogo.png", 44),
        ("PdfDocLogo.scale-200.png", 88),
        ("PdfDocLogo.scale-400.png", 176),
    ]
    for name, sz in scale_specs:
        img = _render_svg(renderer, sz)
        target = out_dir / name
        img.save(str(target), format="PNG", optimize=True)
        generated.append(target)

    for sz in (16, 24, 32, 48, 64, 256):
        img = _render_svg(renderer, sz)
        for suffix in (
            f"targetsize-{sz}",
            f"targetsize-{sz}_altform-unplated",
            f"targetsize-{sz}_altform-lightunplated",
        ):
            target = out_dir / f"PdfDocLogo.{suffix}.png"
            img.save(str(target), format="PNG", optimize=True)
            generated.append(target)

    return generated


def main() -> int:
    app = QApplication(sys.argv)
    project_dir = Path(__file__).resolve().parents[1]
    files = generate_pdf_doc_assets(project_dir)
    print(f"✓ {len(files)} adet MSIX PDF belge ikonu üretildi: {project_dir / 'windows/msix/Assets'}")
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
