#!/usr/bin/env python3
"""Cebirci PDF giriş noktası."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

if __name__ == "__main__" and "--smoke-launcher" in sys.argv[1:]:
    import PyQt6.sip  # noqa: F401
    import docx  # noqa: F401
    import openpyxl  # noqa: F401
    import PIL  # noqa: F401
    import pymupdf  # noqa: F401

    assert os.environ.get("PYTHONDONTWRITEBYTECODE") == "1", "PYTHONDONTWRITEBYTECODE != 1"
    print("LAUNCHER_SMOKE_OK", sys.executable, sys.argv[1:])
    raise SystemExit(0)


def _report_startup_error(exc: BaseException) -> None:
    """Başlangıç hatasını günlüğe yazar ve Windows'ta kullanıcıya uyarı penceresi gösterir."""
    import tempfile
    import traceback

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
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QFont, QIcon
    from PyQt6.QtWidgets import QApplication

    from cebirci_pdf import APP_ID, APP_NAME
except Exception as exc:
    if __name__ == "__main__":
        _report_startup_error(exc)
        raise SystemExit(1)
    raise


def _safe_user_tag() -> str:
    raw = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", raw)
    return cleaned or "user"


def _resolve_input_path(arg: str) -> str | None:
    s = (arg or "").strip()
    if not s:
        return None
    if s.startswith("file://"):
        from urllib.parse import unquote, urlparse
        from PyQt6.QtCore import QUrl

        local = QUrl(s).toLocalFile()
        if not local:
            local = unquote(urlparse(s).path)
        s = local
    if os.path.isfile(s):
        return os.path.abspath(s)
    return None


def _try_forward_to_existing(files: list[str], server_name: str) -> bool:
    """Çalışan bir Cebirci PDF örneği varsa dosya yollarını iletip True döner."""
    try:
        from PyQt6.QtNetwork import QLocalSocket
    except ImportError:
        return False

    sock = QLocalSocket()
    sock.connectToServer(server_name)
    if sock.waitForConnected(200):
        payload = "\n".join(files or ["__ACTIVATE__"]).encode("utf-8")
        sock.write(payload)
        sock.flush()
        sock.waitForBytesWritten(800)
        sock.disconnectFromServer()
        return True
    return False


def _start_ipc_server(app: QApplication, win: object, server_name: str) -> object | None:
    """Yeni açılan PDF dosyalarını mevcut pencereye almak için yerel IPC sunucusu başlatır."""
    try:
        from PyQt6.QtNetwork import QLocalServer
    except ImportError:
        return None

    server = QLocalServer(app)
    if not server.listen(server_name):
        QLocalServer.removeServer(server_name)
        if not server.listen(server_name):
            return None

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
                        win.open_pdf(resolved)  # type: ignore[attr-defined]
                win.setWindowState(  # type: ignore[attr-defined]
                    (win.windowState() & ~Qt.WindowState.WindowMinimized)  # type: ignore[attr-defined]
                    | Qt.WindowState.WindowActive
                )
                win.raise_()  # type: ignore[attr-defined]
                win.activateWindow()  # type: ignore[attr-defined]
                c.deleteLater()

            conn.readyRead.connect(_read_chunk)
            conn.disconnected.connect(_on_disc)

    server.newConnection.connect(_on_new_connection)
    return server


def main() -> int:
    if sys.platform == "win32":
        # Microsoft Store (MSIX) uygulamasının kendi paket AppUserModelID'sini bozma
        if "\\windowsapps\\" not in os.path.abspath(sys.executable).lower():
            try:
                import ctypes

                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Cebirci.PDF.1")
            except Exception:
                pass

    raw_args = sys.argv[1:]
    self_test_ui = "--self-test-ui" in raw_args
    args = [a for a in raw_args if a != "--self-test-ui"]
    files = [p for p in (_resolve_input_path(a) for a in args) if p is not None]

    single_enabled = (
        not self_test_ui and os.environ.get("CEBIRCI_PDF_NO_SINGLE") != "1"
    )
    server_name = f"cebirci-pdf-{_safe_user_tag()}"
    ipc_already_checked = os.environ.get("CEBIRCI_PDF_IPC_CHECKED") == "1"

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)

    # Mevcut örnek kontrolünü MainWindow içe aktarılmadan ÖNCE yap (C başlatıcı zaten baktıysa atla)
    if single_enabled and not ipc_already_checked:
        if _try_forward_to_existing(files, server_name):
            return 0

    font = QFont()
    if sys.platform == "win32":
        font.setFamilies(["Segoe UI", "Noto Sans", "DejaVu Sans"])
    else:
        font.setFamilies(["Noto Sans", "Segoe UI", "DejaVu Sans"])
    font.setPointSizeF(10.0)
    app.setFont(font)

    assets_dir = Path(__file__).resolve().parent / "assets"
    if sys.platform == "win32" and (assets_dir / "cebirci-pdf.ico").is_file():
        icon_path = assets_dir / "cebirci-pdf.ico"
    else:
        icon_path = assets_dir / "cebirci-pdf.svg"
    icon = QIcon(str(icon_path)) if icon_path.is_file() else QIcon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    from cebirci_pdf.main_window import MainWindow

    win = MainWindow(initial_files=files, icon=icon)
    win.show()

    # IPC sunucusunu ilk pencere çiziminden sonra başlat (QtNetwork.dll başlangıç yolundan çıkar)
    if single_enabled:
        ipc_holder: list[object] = []

        def _deferred_ipc() -> None:
            srv = _start_ipc_server(app, win, server_name)
            if srv is not None:
                ipc_holder.append(srv)

        QTimer.singleShot(50 if ipc_already_checked else 0, _deferred_ipc)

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
