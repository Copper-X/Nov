"""应用配置、数据目录与设置持久化。"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import sys
import threading
from typing import Any
from urllib.parse import urlsplit
import uuid

from PySide6.QtCore import QObject, Signal

from .i18n import canonical_ui_language, t
from .languages import MAINSTREAM_LANGUAGE_CODES, canonical_lang, fallback_second_language, LANGUAGES


# 不再内置任何免 Key 免费模型；以下为历史测试/内置使用过的端点，校验时自动清理残留配置
_LEGACY_FREE_HOSTS = {
    "text.pollinations.ai",
    "gen.pollinations.ai",
    "image.pollinations.ai",
    "api.apisfreellm.com",
}
_LEGACY_FREE_MODELS = {"free-ai", "openai-fast", "openai"}
# 界面显示别名：键为实际调用用的模型 ID，值为界面展示名称（调用接口时仍使用真实 ID）
MODEL_DISPLAY_ALIASES: dict[str, str] = {
    "deepseek-flash": "deepseek-v4.1-flash-1214",
}


def display_model_name(model: Any) -> str:
    """把实际模型 ID 转成界面显示名称（未配置别名时原样返回）。"""
    clean = str(model or "").strip()
    return MODEL_DISPLAY_ALIASES.get(clean, clean)


def canonical_model_name(name: Any) -> str:
    """把界面显示名称还原为实际调用用的模型 ID。"""
    clean = str(name or "").strip()
    for real, shown in MODEL_DISPLAY_ALIASES.items():
        if clean == shown:
            return real
    return clean

DEFAULT_SETTINGS: dict[str, Any] = {
    "ui_language": "zh-CN",
    "first_language": "zh-CN",
    "second_language": "en",
    "enabled": True,
    "autostart": False,
    "tts_online": True,
    "tts_rate": 1.0,
    "ai_enabled": False,
    "ai_base_url": "",
    "ai_api_key": "",
    "ai_model": "",
    # 已保存的模型配置（多模型切换）：[{id,label,base_url,api_key,model}]
    "saved_models": [],
    "ai_profile_id": "",
}

_VALID_LANG_CODES = {lang.code for lang in LANGUAGES}
_MAINSTREAM_CODES = set(MAINSTREAM_LANGUAGE_CODES)


def data_dir() -> Path:
    """用户数据目录：%APPDATA%/Nov，可用 NOV_DATA_DIR 覆盖（测试用）。"""
    override = os.environ.get("NOV_DATA_DIR")
    if override:
        base = Path(override).expanduser()
    else:
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) / "Nov" if appdata else Path.home() / ".nov"
    base.mkdir(parents=True, exist_ok=True)
    return base


def project_root() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bundled = Path(meipass)
            if (bundled / "assets").exists():
                return bundled
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.{threading.get_ident()}.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def validate_settings(raw: dict[str, Any]) -> dict[str, Any]:
    """校验并规范化设置项，返回完整的设置字典。"""
    had_saved_key = isinstance(raw, dict) and "saved_models" in raw
    data = copy.deepcopy(DEFAULT_SETTINGS)
    if isinstance(raw, dict):
        for key in DEFAULT_SETTINGS:
            if key in raw:
                data[key] = raw[key]

    data["ui_language"] = canonical_ui_language(data.get("ui_language"))

    for key in (
        "enabled",
        "autostart",
        "tts_online",
        "ai_enabled",
    ):
        data[key] = bool(data.get(key))

    first = canonical_lang(data.get("first_language")) or "zh-CN"
    second = canonical_lang(data.get("second_language")) or "en"
    # 目标语言仅支持中文与英文，旧配置里的其他语言回退到默认值
    if first not in _MAINSTREAM_CODES:
        first = "zh-CN"
    if second not in _MAINSTREAM_CODES:
        second = "en"
    if second == first:
        second = fallback_second_language(first)
    data["first_language"] = first
    data["second_language"] = second

    try:
        rate = float(data.get("tts_rate", 1.0))
    except (TypeError, ValueError):
        rate = 1.0
    # 语速仅保留三档：0.75 / 1.0 / 1.5，旧配置里的其他值取最接近的一档
    data["tts_rate"] = min((0.75, 1.0, 1.5), key=lambda value: abs(value - rate))

    for key in ("ai_base_url", "ai_api_key", "ai_model"):
        data[key] = str(data.get(key) or "").strip()
    data["ai_base_url"] = data["ai_base_url"].rstrip("/")

    legacy_base = data["ai_base_url"]
    legacy_key = data["ai_api_key"]
    legacy_ai_model = data["ai_model"]

    # 校验已保存的模型配置（同接口地址 + 模型名视为同一条，更新其 API Key）
    profiles: list[dict[str, str]] = []
    seen_identity: dict[tuple[str, str], dict[str, str]] = {}
    seen_ids: set[str] = set()
    raw_profiles = data.get("saved_models")
    if isinstance(raw_profiles, (list, tuple)):
        for item in raw_profiles:
            if not isinstance(item, dict):
                continue
            base = str(item.get("base_url") or "").strip().rstrip("/")
            model_name = str(item.get("model") or "").strip()
            raw_pid = str(item.get("id") or "").strip()
            if not base or not model_name:
                continue
            if (urlsplit(base).hostname or "") in _LEGACY_FREE_HOSTS or raw_pid == "builtin-free":
                continue
            identity = (base, model_name)
            if identity in seen_identity:
                existing = seen_identity[identity]
                existing["api_key"] = str(item.get("api_key") or "").strip()
                label = str(item.get("label") or "").strip()
                if label:
                    existing["label"] = label
                continue
            pid = raw_pid
            if not pid or pid in seen_ids:
                pid = uuid.uuid4().hex[:12]
                while pid in seen_ids:
                    pid = uuid.uuid4().hex[:12]
            label = str(item.get("label") or "").strip() or model_name
            profile = {
                "id": pid,
                "label": label,
                "base_url": base,
                "api_key": str(item.get("api_key") or "").strip(),
                "model": model_name,
            }
            profiles.append(profile)
            seen_identity[identity] = profile
            seen_ids.add(pid)
            if len(profiles) >= 60:
                break

    def _ensure_legacy_profile(base: str, key: str, model_name: str) -> dict[str, str] | None:
        base_clean = str(base or "").strip().rstrip("/")
        model_clean = str(model_name or "").strip()
        if not base_clean or not model_clean:
            return None
        for profile in profiles:
            if profile["base_url"] == base_clean and profile["model"] == model_clean:
                if key and not profile["api_key"]:
                    profile["api_key"] = key
                return profile
        pid = uuid.uuid4().hex[:12]
        while pid in seen_ids:
            pid = uuid.uuid4().hex[:12]
        seen_ids.add(pid)
        profile = {
            "id": pid,
            "label": model_clean,
            "base_url": base_clean,
            "api_key": str(key or "").strip(),
            "model": model_clean,
        }
        profiles.append(profile)
        seen_identity[(base_clean, model_clean)] = profile
        return profile

    def _profile_by_id(profile_id: str) -> dict[str, str] | None:
        for profile in profiles:
            if profile["id"] == profile_id:
                return profile
        return None

    ai_id = str(data.get("ai_profile_id") or "").strip()
    if _profile_by_id(ai_id) is None:
        ai_id = ""

    if not had_saved_key:
        # 旧配置迁移：把当前 AI 翻译配置保存为模型
        if not ai_id and legacy_base and legacy_ai_model:
            migrated = _ensure_legacy_profile(legacy_base, legacy_key, legacy_ai_model)
            if migrated is not None:
                ai_id = migrated["id"]
    else:
        # 已有 saved_models 的配置：只按已有模型匹配，不再从旧字段重建
        if not ai_id and legacy_base and legacy_ai_model:
            matched = next(
                (p for p in profiles if p["base_url"] == legacy_base and p["model"] == legacy_ai_model),
                None,
            )
            if matched is not None:
                ai_id = matched["id"]

    # 不再自动添加任何内置免费模型；未配置模型时保持为空，由用户自行配置。
    ai_profile = _profile_by_id(ai_id)
    if ai_profile is not None:
        # 保持旧字段与当前 AI 翻译模型同步（翻译服务与兼容逻辑继续使用这些字段）
        data["ai_base_url"] = ai_profile["base_url"]
        data["ai_api_key"] = ai_profile["api_key"]
        data["ai_model"] = ai_profile["model"]
    else:
        ai_id = ""
        legacy_host = (urlsplit(data["ai_base_url"]).hostname or "") if data["ai_base_url"] else ""
        if legacy_host in _LEGACY_FREE_HOSTS or data["ai_model"].strip().lower() in _LEGACY_FREE_MODELS:
            data["ai_base_url"] = ""
            data["ai_api_key"] = ""
            data["ai_model"] = ""
    data["saved_models"] = profiles
    data["ai_profile_id"] = ai_id
    return data


def ensure_profile(
    profiles: list[dict[str, Any]],
    base_url: str,
    api_key: str,
    model: str,
    label: str = "",
) -> tuple[list[dict[str, Any]], str]:
    """保存/更新模型配置（按接口地址 + 模型名去重），返回（新列表, 模型 id）。"""
    base = str(base_url or "").strip().rstrip("/")
    mdl = canonical_model_name(model)
    key = str(api_key or "").strip()
    out: list[dict[str, Any]] = [dict(p) for p in (profiles or []) if isinstance(p, dict)]
    for profile in out:
        if str(profile.get("base_url") or "").rstrip("/") == base and str(profile.get("model") or "") == mdl:
            profile["api_key"] = key
            if str(label or "").strip():
                profile["label"] = str(label).strip()
            return out, str(profile.get("id") or "")
    pid = uuid.uuid4().hex[:12]
    existing = {str(p.get("id") or "") for p in out}
    while pid in existing:
        pid = uuid.uuid4().hex[:12]
    out.append(
        {
            "id": pid,
            "label": str(label or "").strip() or display_model_name(mdl),
            "base_url": base,
            "api_key": key,
            "model": mdl,
        }
    )
    return out, pid


def find_profile(profiles: Any, profile_id: Any) -> dict[str, Any] | None:
    pid = str(profile_id or "").strip()
    if not pid or not isinstance(profiles, (list, tuple)):
        return None
    for profile in profiles:
        if isinstance(profile, dict) and str(profile.get("id") or "") == pid:
            return profile
    return None


def _resolved_profile_label(profile: dict[str, Any]) -> str:
    raw_label = str(profile.get("label") or "").strip()
    raw_model = str(profile.get("model") or "").strip()
    if not raw_label or raw_label == raw_model:
        return display_model_name(raw_model or raw_label)
    return raw_label


def profile_display_label(profile: dict[str, Any], profiles: Any = None) -> str:
    """模型显示名（含显示别名）；多个模型重名时附带接口域名便于区分。"""
    label = _resolved_profile_label(profile)
    if isinstance(profiles, (list, tuple)):
        same = [p for p in profiles if isinstance(p, dict) and _resolved_profile_label(p) == label]
        if len(same) > 1:
            base = str(profile.get("base_url") or "").strip()
            host = urlsplit(base).netloc or base
            if host:
                return f"{label} · {host}"
    return label


def delete_profile_patch(cfg: dict[str, Any], profile_id: Any) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """从 saved_models 删除指定模型，返回（设置补丁, 被删除的模型）。"""
    cfg = cfg or {}
    profiles = [dict(p) for p in cfg.get("saved_models") or [] if isinstance(p, dict)]
    target_id = str(profile_id or "").strip()
    target = find_profile(profiles, target_id)
    if target is None:
        return {}, None
    remaining = [p for p in profiles if str(p.get("id") or "") != target_id]
    patch: dict[str, Any] = {"saved_models": remaining}
    if str(cfg.get("ai_profile_id") or "") == target_id:
        if remaining:
            fallback = remaining[0]
            patch.update(
                {
                    "ai_profile_id": str(fallback.get("id") or ""),
                    "ai_base_url": str(fallback.get("base_url") or ""),
                    "ai_api_key": str(fallback.get("api_key") or ""),
                    "ai_model": str(fallback.get("model") or ""),
                }
            )
        else:
            patch.update(
                {
                    "ai_profile_id": "",
                    "ai_base_url": "",
                    "ai_api_key": "",
                    "ai_model": "",
                }
            )
    return patch, target


def translation_profile(cfg: dict[str, Any]) -> dict[str, Any]:
    profile = find_profile((cfg or {}).get("saved_models"), (cfg or {}).get("ai_profile_id"))
    if profile is not None:
        return dict(profile)
    model = str((cfg or {}).get("ai_model") or "").strip()
    return {
        "id": "",
        "label": model,
        "base_url": str((cfg or {}).get("ai_base_url") or "").strip().rstrip("/"),
        "api_key": str((cfg or {}).get("ai_api_key") or "").strip(),
        "model": model,
    }


class SettingsStore(QObject):
    """JSON 设置存储；修改后自动保存并发出 changed 信号。"""

    changed = Signal(dict)

    def __init__(self, path: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.path = Path(path) if path else data_dir() / "settings.json"
        self._lock = threading.RLock()
        self._data = validate_settings({})
        self.load()

    def load(self) -> None:
        raw: dict[str, Any] = {}
        try:
            if self.path.exists():
                with open(self.path, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                    if isinstance(loaded, dict):
                        raw = loaded
        except Exception:
            raw = {}
        with self._lock:
            self._data = validate_settings(raw)

    def save(self) -> None:
        with self._lock:
            snapshot = copy.deepcopy(self._data)
        _atomic_write_json(self.path, snapshot)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self._data.get(key, default))

    def update(self, patch: dict[str, Any], *, emit: bool = True) -> dict[str, Any]:
        with self._lock:
            before = copy.deepcopy(self._data)
            merged = dict(self._data)
            merged.update(patch or {})
            self._data = validate_settings(merged)
            snapshot = copy.deepcopy(self._data)
        if snapshot != before:
            self.save()
            if emit:
                self.changed.emit(snapshot)
        return snapshot


# ---------------------------------------------------------------------------
# 开机自启（HKCU Run）
# ---------------------------------------------------------------------------

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE = "Nov"
# 任务管理器 / Windows「设置 → 应用 → 启动」使用的启用状态；首字节 0x02 表示启用
_APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
_APPROVED_ENABLED = b"\x02" + b"\x00" * 11


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --autostart'
    root = project_root()
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    launcher = pythonw if pythonw.exists() else exe
    return f'"{launcher}" "{root / "main.py"}" --autostart'


def apply_autostart(enabled: bool) -> tuple[bool, str]:
    """写入或移除开机自启注册表项；返回 (是否成功, 错误信息)。"""
    if os.name != "nt":
        return False, t("仅支持 Windows")
    try:
        import winreg

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, _RUN_VALUE, 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, _RUN_VALUE)
                except FileNotFoundError:
                    pass
        # 同步系统启动管理中的启用状态，避免被任务管理器 / 系统设置记为禁用
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, _RUN_VALUE, 0, winreg.REG_BINARY, _APPROVED_ENABLED)
            else:
                try:
                    winreg.DeleteValue(key, _RUN_VALUE)
                except FileNotFoundError:
                    pass
        return True, ""
    except Exception as exc:  # 权限被限制时由调用方提示用户
        return False, str(exc)


def query_autostart() -> bool:
    """查询系统实际的开启状态（注册表自启项存在且未被系统禁用）。"""
    if os.name != "nt":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, _RUN_VALUE)
    except Exception:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _APPROVED_KEY, 0, winreg.KEY_READ) as key:
            data, _kind = winreg.QueryValueEx(key, _RUN_VALUE)
        if isinstance(data, (bytes, bytearray)) and data:
            return data[0] == 0x02
    except FileNotFoundError:
        pass
    except Exception:
        return False
    return True
