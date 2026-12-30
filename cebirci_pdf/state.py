"""Kalıcı durum ve son görüntüleme ayarları yöneticisi (~/.config/cebirci-pdf/state.json)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "cebirci-pdf"
STATE_FILE = CONFIG_DIR / "state.json"
MAX_RECENT_FILES = 20
MAX_DOC_RECORDS = 150

DEFAULT_DOC_STATE: dict[str, Any] = {
    "page": 0,
    "scroll_y": 0.0,
    "zoom": 1.25,
    "fit_mode": "fit_width",
    "view_mode": "continuous",
    "reading_filter": "normal",
    "sidebar_visible": True,
    "sidebar_tab": 0,
    "bookmarks": [],
    "total_pages": 0,
    "last_opened": 0.0,
}


def canonical_path(path: str | os.PathLike[str]) -> str:
    """Dosya yolunu standart (realpath) biçime çevirir."""
    return os.path.realpath(os.fspath(path))


class StateManager:
    """Her PDF'in son sayfasını, yakınlaştırmasını, görünüm ayarlarını ve yer imlerini saklar."""

    def __init__(self, state_path: Path | None = None) -> None:
        self.state_path = state_path or STATE_FILE
        self.data: dict[str, Any] = {
            "ui_theme": "dark",
            "window_geometry": None,
            "print_settings": {},
            "recent_files": [],
            "documents": {},
        }
        self.load()

    def load(self) -> None:
        if not self.state_path.is_file():
            return
        try:
            with self.state_path.open("r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.data["ui_theme"] = loaded.get("ui_theme", "dark")
                self.data["window_geometry"] = loaded.get("window_geometry")
                ps = loaded.get("print_settings", {})
                self.data["print_settings"] = ps if isinstance(ps, dict) else {}
                recent = loaded.get("recent_files", [])
                self.data["recent_files"] = [r for r in recent if isinstance(r, str)]
                docs = loaded.get("documents", {})
                self.data["documents"] = docs if isinstance(docs, dict) else {}
        except Exception:
            pass

    def save(self) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.state_path.with_suffix(".json.tmp")
            with tmp_path.open("w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp_path, self.state_path)
        except Exception:
            pass

    @property
    def ui_theme(self) -> str:
        return self.data.get("ui_theme", "dark")

    @ui_theme.setter
    def ui_theme(self, value: str) -> None:
        self.data["ui_theme"] = value if value in ("dark", "light") else "dark"

    def get_window_geometry(self) -> dict[str, int] | None:
        geom = self.data.get("window_geometry")
        return geom if isinstance(geom, dict) else None

    def set_window_geometry(self, x: int, y: int, w: int, h: int, maximized: bool) -> None:
        self.data["window_geometry"] = {
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "maximized": maximized,
        }

    def get_print_settings(self) -> dict[str, Any]:
        ps = self.data.get("print_settings")
        return dict(ps) if isinstance(ps, dict) else {}

    def set_print_settings(self, settings: dict[str, Any]) -> None:
        self.data["print_settings"] = dict(settings)
        self.save()

    def get_doc_state(self, path: str) -> dict[str, Any]:
        key = canonical_path(path)
        raw = self.data["documents"].get(key, {})
        state = dict(DEFAULT_DOC_STATE)
        if isinstance(raw, dict):
            state.update(raw)
        if not isinstance(state.get("bookmarks"), list):
            state["bookmarks"] = []
        return state

    def update_doc_state(self, path: str, **kwargs: Any) -> None:
        key = canonical_path(path)
        current = self.get_doc_state(key)
        current.update(kwargs)
        current["last_opened"] = time.time()
        self.data["documents"][key] = current

        # Son açılanlar listesini güncelle
        recent = [r for r in self.data.get("recent_files", []) if r != key]
        recent.insert(0, key)
        self.data["recent_files"] = recent[:MAX_RECENT_FILES]

        # Eski kayıtları sınırla
        docs = self.data["documents"]
        if len(docs) > MAX_DOC_RECORDS:
            ordered = sorted(
                docs.items(),
                key=lambda item: float(item[1].get("last_opened", 0.0))
                if isinstance(item[1], dict)
                else 0.0,
                reverse=True,
            )
            self.data["documents"] = dict(ordered[:MAX_DOC_RECORDS])

    def get_recent_files(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for path_str in self.data.get("recent_files", []):
            if os.path.isfile(path_str):
                st = self.get_doc_state(path_str)
                result.append(
                    {
                        "path": path_str,
                        "name": os.path.basename(path_str),
                        "page": int(st.get("page", 0)),
                        "total_pages": int(st.get("total_pages", 0)),
                        "last_opened": float(st.get("last_opened", 0.0)),
                    }
                )
        return result

    def remove_recent_file(self, path: str) -> None:
        key = canonical_path(path)
        self.data["recent_files"] = [
            r for r in self.data.get("recent_files", []) if r != key
        ]
        self.save()

    def clear_recent_files(self) -> None:
        """Son açılan dosyalar listesini temizler."""
        self.data["recent_files"] = []
        self.save()
