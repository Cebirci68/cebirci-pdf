"""Cebirci PDF için GitHub versions.json tabanlı otomatik güncelleme denetleyicisi."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QThread, pyqtSignal

from . import __version__

VERSION_JSON_URL = "https://raw.githubusercontent.com/Cebirci68/cebirci-pdf/main/versions.json"
RELEASES_LATEST_URL = "https://github.com/Cebirci68/cebirci-pdf/releases/latest"
STORE_URL = "https://apps.microsoft.com/detail/9NSK8QBHCR0J"


def is_windows_store_app() -> bool:
    """Uygulama Microsoft Store (MSIX / WindowsApps) üzerinden çalışıyorsa True döner."""
    if sys.platform != "win32":
        return False
    exe = os.path.abspath(sys.executable).lower()
    here = str(Path(__file__).resolve()).lower()
    return "\\windowsapps\\" in exe or "\\windowsapps\\" in here


def parse_version(ver: str) -> tuple[int, ...]:
    """'1.2.0' veya 'v1.2.0-beta' gibi sürüm dizgesini karşılaştırılabilir demete çevirir."""
    cleaned = (ver or "").strip().lstrip("vV")
    nums = [int(x) for x in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(remote_ver: str, current_ver: str = __version__) -> bool:
    """Uzak sürüm mevcut sürümden daha yeniyse True döner."""
    r = list(parse_version(remote_ver))
    c = list(parse_version(current_ver))
    n = max(len(r), len(c))
    r.extend([0] * (n - len(r)))
    c.extend([0] * (n - len(c)))
    return tuple(r) > tuple(c)


def fetch_update_info(timeout: float = 8.0) -> dict[str, Any]:
    """GitHub üzerindeki versions.json dosyasını indirir ve sözlük olarak döner."""
    req = urllib.request.Request(
        VERSION_JSON_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": f"CebirciPDF/{__version__}",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Geçersiz versions.json biçimi")
    return data


class UpdateCheckWorker(QThread):
    """Arayüzü dondurmadan arka planda güncelleme kontrolü yapan iş parçacığı."""

    update_available = pyqtSignal(dict)
    up_to_date = pyqtSignal(str)
    check_failed = pyqtSignal(str)

    def run(self) -> None:
        try:
            info = fetch_update_info(timeout=8.0)
            remote_ver = str(info.get("version") or "").strip()
            if remote_ver and is_newer_version(remote_ver, __version__):
                self.update_available.emit(info)
            else:
                self.up_to_date.emit(__version__)
        except Exception as exc:
            self.check_failed.emit(str(exc))
