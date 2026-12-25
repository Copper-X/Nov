"""划词历史与统计存储。"""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import threading
import time
from typing import Any
import uuid

from PySide6.QtCore import QObject, Signal

from .config import _atomic_write_json, data_dir
from .languages import canonical_lang

# 历史动作以语言无关的代码保存，界面显示时再翻译
_LEGACY_ACTIONS: dict[str, str] = {
    "翻译": "translate",
    "查阅": "lookup",
    "朗读": "read",
    "复制": "copy",
    "搜索": "search",
    "复制译文": "copy_translation",
    "划词": "selection",
    "默认": "selection",
}
_VALID_ACTIONS = {"selection", "translate", "lookup", "read", "copy", "search", "copy_translation"}


def normalize_action(action: str) -> str:
    clean = str(action or "").strip()
    if clean in _VALID_ACTIONS:
        return clean
    return _LEGACY_ACTIONS.get(clean, "selection")


def _clean_preview(text: str, limit: int = 140) -> str:
    compact = " ".join(str(text or "").split())
    if len(compact) > limit:
        return compact[:limit] + "…"
    return compact


class HistoryStore(QObject):
    """最近划词记录与使用统计。"""

    changed = Signal()

    MAX_ENTRIES = 60

    def __init__(self, path: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.path = Path(path) if path else data_dir() / "history.json"
        self._lock = threading.RLock()
        self._entries: list[dict[str, Any]] = []
        self._stats: dict[str, Any] = {"date": self._today(), "today": 0, "total": 0}
        self.load()

    @staticmethod
    def _today() -> str:
        return date.today().isoformat()

    def load(self) -> None:
        entries: list[dict[str, Any]] = []
        stats: dict[str, Any] = {"date": self._today(), "today": 0, "total": 0}
        try:
            if self.path.exists():
                with open(self.path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, dict):
                    for entry in raw.get("entries", []):
                        if not isinstance(entry, dict):
                            continue
                        text = str(entry.get("text") or "").strip()
                        if not text:
                            continue
                        entries.append(
                            {
                                "id": str(entry.get("id") or uuid.uuid4().hex),
                                "text": text,
                                "lang": str(entry.get("lang") or ""),
                                "action": normalize_action(entry.get("action") or "selection"),
                                "preview": str(entry.get("preview") or ""),
                                "ts": float(entry.get("ts") or time.time()),
                            }
                        )
                    raw_stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
                    stats = {
                        "date": str(raw_stats.get("date") or self._today()),
                        "today": int(raw_stats.get("today") or 0),
                        "total": int(raw_stats.get("total") or 0),
                    }
        except Exception:
            entries = []
        if stats["date"] != self._today():
            stats = {"date": self._today(), "today": 0, "total": stats.get("total", 0)}
        with self._lock:
            self._entries = entries[: self.MAX_ENTRIES]
            self._stats = stats

    def save(self) -> None:
        with self._lock:
            payload = {"stats": dict(self._stats), "entries": [dict(e) for e in self._entries]}
        _atomic_write_json(self.path, payload)

    def _roll_today_locked(self) -> None:
        today = self._today()
        if self._stats.get("date") != today:
            self._stats = {"date": today, "today": 0, "total": int(self._stats.get("total") or 0)}

    def record_selection(self, text: str, lang: str = "") -> str:
        clean = (text or "").strip()
        entry_id = uuid.uuid4().hex
        with self._lock:
            self._roll_today_locked()
            self._stats["today"] = int(self._stats.get("today") or 0) + 1
            self._stats["total"] = int(self._stats.get("total") or 0) + 1
            self._entries.insert(
                0,
                {
                    "id": entry_id,
                    "text": clean,
                    "lang": canonical_lang(lang) or (lang or ""),
                    "action": "selection",
                    "preview": "",
                    "ts": time.time(),
                },
            )
            del self._entries[self.MAX_ENTRIES :]
        self.save()
        self.changed.emit()
        return entry_id

    def mark_action(self, entry_id: str, action: str, preview: str = "") -> None:
        clean_preview = _clean_preview(preview)
        code = normalize_action(action)
        with self._lock:
            for entry in self._entries:
                if entry["id"] == entry_id:
                    entry["action"] = code
                    entry["ts"] = time.time()
                    if clean_preview:
                        entry["preview"] = clean_preview
                    break
            else:
                return
        self.save()
        self.changed.emit()

    def update_lang(self, entry_id: str, lang: str) -> None:
        canonical = canonical_lang(lang)
        if not canonical:
            return
        with self._lock:
            for entry in self._entries:
                if entry["id"] == entry_id:
                    if entry.get("lang") == canonical:
                        return
                    entry["lang"] = canonical
                    break
            else:
                return
        self.save()
        self.changed.emit()

    def recent(self, limit: int = 6) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(e) for e in self._entries[:limit]]

    def entries(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(e) for e in self._entries]

    def stats(self) -> dict[str, Any]:
        with self._lock:
            self._roll_today_locked()
            return dict(self._stats)

    def clear_entries(self) -> None:
        with self._lock:
            if not self._entries:
                return
            self._entries = []
        self.save()
        self.changed.emit()



