"""生词本与划词历史/统计存储。"""

from __future__ import annotations

from datetime import date, datetime
from html import escape
import json
from pathlib import Path
import threading
import time
from typing import Any
import uuid

from PySide6.QtCore import QObject, Signal

from .config import _atomic_write_json, data_dir
from .i18n import current_language, t
from .languages import canonical_lang, language_label

# 历史动作以语言无关的代码保存，界面显示时再翻译
_LEGACY_ACTIONS: dict[str, str] = {
    "翻译": "translate",
    "查阅": "lookup",
    "朗读": "read",
    "复制": "copy",
    "收藏": "save",
    "搜索": "search",
    "复制译文": "copy_translation",
    "划词": "selection",
    "默认": "selection",
}
_VALID_ACTIONS = {"selection", "translate", "lookup", "read", "copy", "save", "search", "copy_translation"}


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


class VocabStore(QObject):
    """生词本：按文本去重保存，自动持久化。"""

    changed = Signal()

    def __init__(self, path: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.path = Path(path) if path else data_dir() / "vocab.json"
        self._lock = threading.RLock()
        self._items: list[dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        items: list[dict[str, Any]] = []
        try:
            if self.path.exists():
                with open(self.path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, list):
                    for entry in raw:
                        if not isinstance(entry, dict):
                            continue
                        text = str(entry.get("text") or "").strip()
                        if not text:
                            continue
                        items.append(
                            {
                                "id": str(entry.get("id") or uuid.uuid4().hex),
                                "text": text,
                                "translation": str(entry.get("translation") or "").strip(),
                                "lang": str(entry.get("lang") or ""),
                                "created_at": float(entry.get("created_at") or time.time()),
                            }
                        )
        except Exception:
            items = []
        with self._lock:
            self._items = items

    def save(self) -> None:
        with self._lock:
            snapshot = [dict(item) for item in self._items]
        _atomic_write_json(self.path, snapshot)

    def all(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in sorted(self._items, key=lambda x: x["created_at"], reverse=True)]

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def find_by_text(self, text: str) -> dict[str, Any] | None:
        key = (text or "").strip().casefold()
        if not key:
            return None
        with self._lock:
            for item in self._items:
                if item["text"].strip().casefold() == key:
                    return dict(item)
        return None

    def add(
        self,
        text: str,
        translation: str = "",
        lang: str = "",
        source: str = "划词",
    ) -> tuple[dict[str, Any], bool]:
        """加入生词本；返回 (条目, 是否新增)。重复词条会补充缺失的译文。"""
        clean_text = (text or "").strip()
        if not clean_text:
            raise ValueError(t("生词文本不能为空"))
        clean_translation = (translation or "").strip()
        clean_lang = canonical_lang(lang) or (lang or "").strip()
        key = clean_text.casefold()
        now = time.time()
        modified = False
        with self._lock:
            for item in self._items:
                if item["text"].strip().casefold() == key:
                    if clean_translation and not item.get("translation"):
                        item["translation"] = clean_translation
                        modified = True
                    if clean_lang and not item.get("lang"):
                        item["lang"] = clean_lang
                        modified = True
                    result = dict(item)
                    added = False
                    break
            else:
                item = {
                    "id": uuid.uuid4().hex,
                    "text": clean_text,
                    "translation": clean_translation,
                    "lang": clean_lang,
                    "created_at": now,
                    "source": source,
                }
                self._items.append(item)
                result = dict(item)
                added = True
                modified = True
        if modified:
            self.save()
            self.changed.emit()
        return result, added

    def remove(self, item_id: str) -> bool:
        with self._lock:
            before = len(self._items)
            self._items = [item for item in self._items if item["id"] != item_id]
            removed = len(self._items) != before
        if removed:
            self.save()
            self.changed.emit()
        return removed

    def clear(self) -> None:
        with self._lock:
            had_items = bool(self._items)
            self._items = []
        if had_items:
            self.save()
            self.changed.emit()

    def export_csv(self, path: Path) -> int:
        """导出 UTF-8 BOM CSV，便于用 Excel 直接打开。"""
        import csv

        items = self.all()
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow([t("单词 / 短语"), t("收藏译文"), t("语言"), t("收藏时间")])
            for item in items:
                created = datetime.fromtimestamp(item["created_at"]).strftime("%Y-%m-%d %H:%M")
                raw_lang = canonical_lang(item.get("lang")) or str(item.get("lang") or "").strip()
                lang_text = language_label(raw_lang) if raw_lang else ""
                writer.writerow([item["text"], item.get("translation", ""), lang_text, created])
        return len(items)

    def export_html(self, path: Path) -> int:
        """导出独立 HTML 生词本：排版清晰，可直接用浏览器打开、打印或分享给他人。"""
        items = self.all()
        exported_at = datetime.now().strftime("%Y-%m-%d %H:%M")
        title = escape(t("Nov 生词本"))
        summary = escape(t("共 {n} 条 · 导出于 {date}").format(n=len(items), date=exported_at))
        footer = escape(t("由 Nov 生成"))
        ui_lang = escape(current_language())
        cards: list[str] = []
        for idx, item in enumerate(items, 1):
            word = escape(str(item.get("text") or "").strip())
            translation = escape(str(item.get("translation") or "").strip())
            raw_lang = canonical_lang(item.get("lang")) or str(item.get("lang") or "").strip()
            lang_text = language_label(raw_lang) if raw_lang else ""
            try:
                created = datetime.fromtimestamp(float(item.get("created_at") or 0)).strftime("%Y-%m-%d %H:%M")
            except (TypeError, ValueError, OSError):
                created = ""
            tags: list[str] = []
            if lang_text:
                tags.append(f'<span class="tag tag-lang">{escape(lang_text)}</span>')
            if created:
                tags.append(f'<span class="tag">{escape(created)}</span>')
            tags_html = f'<div class="meta">{"".join(tags)}</div>' if tags else ""
            trans_html = (
                f'<p class="trans">{translation}</p>' if translation else '<p class="trans trans-empty">—</p>'
            )
            cards.append(
                "      <article class=\"item\">\n"
                f'        <div class="num">{idx:02d}</div>\n'
                "        <div class=\"content\">\n"
                f'          <h2 class="word">{word}</h2>\n'
                f"          {trans_html}\n"
                f"          {tags_html}\n"
                "        </div>\n"
                "      </article>"
            )
        if not cards:
            cards.append('      <p class="empty">—</p>')
        items_html = "\n".join(cards)
        html_doc = f"""<!DOCTYPE html>
<html lang="{ui_lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    :root {{
      --bg: #f4f5f9;
      --card: #ffffff;
      --ink: #1e2430;
      --text: #343c4c;
      --muted: #748096;
      --line: #e4e8f0;
      --primary: #4f5bd5;
      --primary-soft: #eef0fc;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{ margin: 0; padding: 0; }}
    body {{
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei",
        "PingFang SC", "Noto Sans SC", "Hiragino Sans GB", sans-serif;
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }}
    .wrap {{ max-width: 860px; margin: 0 auto; padding: 40px 20px 52px; }}
    .eyebrow {{
      color: var(--primary);
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.14em;
      text-transform: uppercase;
    }}
    h1 {{ margin: 8px 0 6px; font-size: 30px; line-height: 1.25; letter-spacing: -0.01em; }}
    .summary {{ margin: 0 0 24px; color: var(--muted); font-size: 13.5px; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 18px;
      box-shadow: 0 10px 30px rgba(24, 35, 70, 0.06);
      overflow: hidden;
    }}
    .item {{
      display: flex;
      gap: 16px;
      padding: 20px 24px;
      border-top: 1px solid var(--line);
      break-inside: avoid;
      page-break-inside: avoid;
    }}
    .item:first-child {{ border-top: none; }}
    .num {{
      flex: 0 0 34px;
      width: 34px;
      height: 34px;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-top: 2px;
      border-radius: 10px;
      background: var(--primary-soft);
      color: var(--primary);
      font-size: 12px;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }}
    .content {{ min-width: 0; flex: 1 1 auto; }}
    .word {{
      margin: 0 0 6px;
      color: var(--ink);
      font-size: 20px;
      font-weight: 700;
      line-height: 1.35;
      overflow-wrap: anywhere;
      white-space: pre-wrap;
    }}
    .trans {{
      margin: 0;
      color: var(--text);
      font-size: 14.5px;
      line-height: 1.7;
      overflow-wrap: anywhere;
      white-space: pre-wrap;
    }}
    .trans-empty {{ color: var(--muted); }}
    .meta {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }}
    .tag {{
      display: inline-flex;
      align-items: center;
      padding: 2px 9px;
      border-radius: 999px;
      background: #f3f5f9;
      color: var(--muted);
      font-size: 11.5px;
      line-height: 1.7;
    }}
    .tag-lang {{ background: var(--primary-soft); color: var(--primary); font-weight: 600; }}
    .empty {{ padding: 28px 24px; margin: 0; color: var(--muted); text-align: center; }}
    footer {{ margin-top: 20px; color: var(--muted); font-size: 12px; text-align: center; }}
    @media (max-width: 560px) {{
      .wrap {{ padding: 24px 12px 36px; }}
      h1 {{ font-size: 24px; }}
      .item {{ padding: 16px; gap: 12px; }}
      .word {{ font-size: 18px; }}
    }}
    @media print {{
      body {{ background: #ffffff; }}
      .wrap {{ max-width: none; padding: 0; }}
      .card {{ box-shadow: none; border-color: #cfd4dd; }}
      .tag {{ border: 1px solid #dfe3ea; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div class="eyebrow">NOV · VOCABULARY</div>
      <h1>{title}</h1>
      <p class="summary">{summary}</p>
    </header>
    <main class="card">
{items_html}
    </main>
    <footer>{footer}</footer>
  </div>
</body>
</html>
"""
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(html_doc)
        return len(items)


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



