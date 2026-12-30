#!/usr/bin/env python3
"""Cebirci PDF giriş noktası."""

from __future__ import annotations

import getpass
import os
import re
import sys
import tempfile
import traceback
from pathlib import Path
from urllib.parse import unquote, urlparse


def _report_startup_error(exc: BaseException) -> None:
    """Başlangıç hatasını günlüğe yazar ve Windows'ta kullanıcıya uyarı penceresi gösterir."""
    tb_text = traceback.format_exc()
    print(tb_text, file=sys.stderr)
    log_path = Path(tempfile.gettempdir()) / "cebirci-pdf-error.log"
    try:
        log_path.write_text(tb_text, encoding="utf-8")
    except Exception:
        pass

    if sys.platform == "win32" and "--self-test-ui" not in sys.argv:
        try:
            import ctypes

            message = (
                f"Cebirci PDF başlatılırken bir hata oluştu:\n\n"
                f"{type(exc).__name__}: {exc}\n\n"
                f"Ayrıntılı günlük: {log_path}"
            )
            ctypes.windll.user32.MessageBoxW(0, message, "Cebirci PDF — Başlatma Hatası", 0x10)
        except Exception:
            pass


try:
    from PyQt6.QtCore import Qt, QTimer, QUrl
    from PyQt6.QtGui import QFont, QIcon
    from PyQt6.QtWidgets import QApplication

    try:
        from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    except ImportError:
        QLocalServer = None  # type: ignore[assignment]
        QLocalSocket = None  # type: ignore[assignment]

    from cebirci_pdf import APP_ID, APP_NAME
    from cebirci_pdf.main_window import MainWindow
except Exception as exc:
    if __name__ == "__main__":
        _report_startup_error(exc)
        raise SystemExit(1)
    raise


def _safe_user_tag() -> str:
    raw = getpass.getuser() or "user"
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", raw)
    return cleaned or "user"


def _resolve_input_path(arg: str) -> str | None:
    s = (arg or "").strip()
    if not s:
        return None
    if s.startswith("file://"):
        local = QUrl(s).toLocalFile()
        if not local:
            local = unquote(urlparse(s).path)
        s = local
    if os.path.isfile(s):
        return os.path.abspath(s)
    return None


def _setup_single_instance(
    app: QApplication,
    files: list[str],
    self_test_ui: bool,
) -> tuple[bool, object | None]:
    """Tek örnek çalışmasını yönetir; mevcut örneğe yönlendirildiyse True döner."""
    if (
        self_test_ui
        or os.environ.get("CEBIRCI_PDF_NO_SINGLE") == "1"
        or QLocalServer is None
        or QLocalSocket is None
    ):
        return False, None

    server_name = f"cebirci-pdf-{_safe_user_tag()}"
    sock = QLocalSocket()
    sock.connectToServer(server_name)
    if sock.waitForConnected(300):
        payload = "\n".join(files or ["__ACTIVATE__"]).encode("utf-8")
        sock.write(payload)
        sock.flush()
        sock.waitForBytesWritten(1000)
        sock.disconnectFromServer()
        return True, None

    server = QLocalServer(app)
    if not server.listen(server_name):
        QLocalServer.removeServer(server_name)
        server.listen(server_name)
    return False, server


def main() -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Cebirci.PDF.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)

    font = QFont()
    font.setFamilies(["Noto Sans", "Segoe UI", "DejaVu Sans"])
    font.setPointSizeF(10.0)
    app.setFont(font)

    args = [a for a in sys.argv[1:] if a != "--self-test-ui"]
    self_test_ui = "--self-test-ui" in sys.argv[1:]
    files = [p for p in (_resolve_input_path(a) for a in args) if p is not None]

    forwarded, server = _setup_single_instance(app, files, self_test_ui)
    if forwarded:
        return 0

    assets_dir = Path(__file__).resolve().parent / "assets"
    if sys.platform == "win32" and (assets_dir / "cebirci-pdf.ico").is_file():
        icon_path = assets_dir / "cebirci-pdf.ico"
    else:
        icon_path = assets_dir / "cebirci-pdf.svg"
    icon = QIcon(str(icon_path)) if icon_path.is_file() else QIcon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    win = MainWindow(initial_files=files, icon=icon)
    win.show()

    if server is not None:
        def _on_new_connection() -> None:
            while server.hasPendingConnections():
                conn = server.nextPendingConnection()
                if conn is None:
                    continue
                buf: list[bytes] = []

                def _read_chunk(c=conn, b=buf) -> None:
                    data = bytes(c.readAll())
                    if data:
                        b.append(data)

                def _on_disc(c=conn, b=buf) -> None:
                    rest = bytes(c.readAll())
                    if rest:
                        b.append(rest)
                    text = b"".join(b).decode("utf-8", errors="ignore")
                    for line in text.splitlines():
                        resolved = _resolve_input_path(line)
                        if resolved and line.strip() != "__ACTIVATE__":
                            win.open_pdf(resolved)
                    win.setWindowState(
                        (win.windowState() & ~Qt.WindowState.WindowMinimized)
                        | Qt.WindowState.WindowActive
                    )
                    win.raise_()
                    win.activateWindow()
                    c.deleteLater()

                conn.readyRead.connect(_read_chunk)
                conn.disconnected.connect(_on_disc)

        server.newConnection.connect(_on_new_connection)

    if self_test_ui:
        win.edit_toggle_btn.setChecked(True)
        win.edit_toggle_btn.setChecked(False)
        QTimer.singleShot(150, app.quit)

    return app.exec()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        _report_startup_error(exc)
        raise SystemExit(1)
