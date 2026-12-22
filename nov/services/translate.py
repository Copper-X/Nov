"""翻译服务：AI（可选）→ 必应翻译 → MyMemory → Google 翻译，多级自动回退。"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
import html
import http.cookiejar
import json
import logging
import re
import threading
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from ..i18n import t
from ..config import translation_profile
from ..languages import (
    canonical_lang,
    detect_language,
    get_language,
    language_english,
    target_join_separator,
)
from .knowledge import KnowledgePoint, analyze_english_sentence, pick_english_text
from .usage import TokenUsage, parse_usage

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class TranslationError(Exception):
    """所有翻译通道均失败时抛出。"""


@dataclass
class TranslationResult:
    text: str
    provider: str
    source_lang: str
    target_lang: str
    detected: bool = True
    usage: TokenUsage | None = None
    from_cache: bool = False
    model: str = ""
    knowledge: list[KnowledgePoint] = field(default_factory=list)
    knowledge_from_translation: bool = False


def _split_units(paragraph: str, limit: int) -> list[str]:
    """把一段话按句子边界切分为不超过 limit 的翻译单元。"""
    paragraph = paragraph.strip()
    if len(paragraph) <= limit:
        return [paragraph] if paragraph else []
    sentences = re.split(r"(?<=[.!?。！？；;])\s*", paragraph)
    units: list[str] = []
    for sentence in sentences:
        s = sentence.strip()
        while len(s) > limit:
            cut = s.rfind(" ", 0, limit)
            if cut < limit // 2:
                cut = limit
            units.append(s[:cut].strip())
            s = s[cut:].strip()
        if s:
            units.append(s)
    return units or [paragraph[:limit]]


def _translate_long_text(
    text: str,
    target: str,
    translate_unit: Callable[[str], str],
    limit: int,
) -> str:
    """保留段落结构的长文本翻译：按段落/句子切片后合并。"""
    text = (text or "").strip()
    if len(text) <= limit:
        return translate_unit(text)
    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()] or [text]
    separator = target_join_separator(target)
    translated_paragraphs: list[str] = []
    for paragraph in paragraphs:
        units = _split_units(paragraph, limit)
        pieces = [translate_unit(unit).strip() for unit in units]
        translated_paragraphs.append(separator.join(p for p in pieces if p))
    return "\n".join(p for p in translated_paragraphs if p)


def _http_json(url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None, timeout: float = 15.0) -> object:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw.decode("utf-8", "replace"))


# ---------------------------------------------------------------------------
# 必应翻译（网页版免费接口，国内可直连，翻译质量好）
# ---------------------------------------------------------------------------


class BingProvider:
    name = "必应翻译"
    limit = 1200
    endpoint = "https://cn.bing.com/translator"
    api = "https://cn.bing.com/ttranslatev3"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session: dict | None = None

    def _new_session(self) -> dict:
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        opener.addheaders = [
            ("User-Agent", USER_AGENT),
            ("Accept-Language", "zh-CN,zh;q=0.9,en;q=0.7"),
            ("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
        ]
        with opener.open(self.endpoint, timeout=12) as resp:
            page = resp.read().decode("utf-8", "ignore")
        ig_match = re.search(r'IG:"([^"]+)"', page)
        ab_match = re.search(r'params_AbusePreventionHelper\s*=\s*\[(\d+),"([^"]+)",(\d+)\]', page)
        if not ig_match or not ab_match:
            raise TranslationError("必应翻译初始化失败")
        ttl_ms = int(ab_match.group(3) or 3600000)
        return {
            "opener": opener,
            "ig": ig_match.group(1),
            "key": ab_match.group(1),
            "token": ab_match.group(2),
            "expires": time.time() + max(300.0, ttl_ms / 1000.0 * 0.85),
        }

    def _get_session(self, force: bool = False) -> dict:
        with self._lock:
            if not force and self._session and time.time() < self._session["expires"]:
                return self._session
            self._session = self._new_session()
            return self._session

    def _invalidate(self, ig: str) -> None:
        with self._lock:
            if self._session and self._session["ig"] == ig:
                self._session = None

    def _do_post(self, session: dict, text: str, target_bing: str) -> tuple[str, str]:
        query = urllib.parse.urlencode(
            {"isVertical": "1", "IG": session["ig"], "IID": "translator.5023.1"}
        )
        payload = urllib.parse.urlencode(
            {
                "fromLang": "auto-detect",
                "text": text,
                "to": target_bing,
                "token": session["token"],
                "key": session["key"],
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.api}?{query}",
            data=payload,
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Referer": self.endpoint,
                "Origin": "https://cn.bing.com",
                "Accept": "*/*",
            },
            method="POST",
        )
        with session["opener"].open(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", "replace")
        if not body.strip():
            raise TranslationError("必应翻译返回空响应")
        try:
            data = json.loads(body)
        except json.JSONDecodeError as exc:
            raise TranslationError("必应翻译返回格式异常") from exc
        if isinstance(data, dict):
            message = data.get("statusCode") or data.get("error") or data.get("message") or "请求被拒绝"
            raise TranslationError(f"必应翻译失败：{message}")
        if not isinstance(data, list) or not data:
            raise TranslationError("必应翻译返回数据为空")
        item = data[0]
        translations = item.get("translations") or []
        if not translations or not translations[0].get("text"):
            raise TranslationError("必应翻译未返回译文")
        detected = str((item.get("detectedLanguage") or {}).get("language") or "")
        return str(translations[0]["text"]).strip(), detected

    def _post(self, text: str, target_bing: str) -> tuple[str, str]:
        last_error: Exception | None = None
        for attempt in range(2):
            session = self._get_session(force=attempt == 1)
            try:
                return self._do_post(session, text, target_bing)
            except Exception as exc:  # token 过期 / 网络抖动时刷新会话再试一次
                last_error = exc
                self._invalidate(session["ig"])
        raise TranslationError(f"必应翻译暂不可用：{last_error}")

    def translate(self, text: str, target: str) -> tuple[str, str]:
        lang = get_language(target)
        target_bing = lang.bing if lang else "zh-Hans"
        detected_box = {"lang": ""}

        def translate_unit(unit: str) -> str:
            translated, detected = self._post(unit, target_bing)
            if detected and not detected_box["lang"]:
                detected_box["lang"] = detected
            return translated

        result = _translate_long_text(text, target, translate_unit, self.limit)
        return result, detected_box["lang"]


# ---------------------------------------------------------------------------
# MyMemory 翻译（免费备份，支持自动识别源语言）
# ---------------------------------------------------------------------------


class MyMemoryProvider:
    name = "MyMemory"
    limit = 160  # 接口按字节限制约 500 bytes，中日韩文本按 160 字符切分更安全
    endpoint = "https://api.mymemory.translated.net/get"

    _BAD_MARKERS = (
        "PLEASE SELECT TWO DISTINCT LANGUAGES",
        "INVALID SOURCE LANGUAGE",
        "MYMEMORY WARNING",
        "QUERY LENGTH LIMIT",
        "TOO MANY REQUESTS",
    )

    def translate(self, text: str, target: str) -> tuple[str, str]:
        lang = get_language(target)
        target_code = lang.mymemory if lang else "zh-CN"
        detected_box = {"lang": ""}

        def translate_unit(unit: str) -> str:
            params = urllib.parse.urlencode({"q": unit, "langpair": f"autodetect|{target_code}"})
            try:
                data = _http_json(f"{self.endpoint}?{params}", timeout=14)
            except Exception as exc:
                raise TranslationError(f"MyMemory 请求失败：{exc}") from exc
            if not isinstance(data, dict):
                raise TranslationError("MyMemory 返回格式异常")
            response_data = data.get("responseData") or {}
            translated = html.unescape(str(response_data.get("translatedText") or "")).strip()
            status = int(data.get("responseStatus") or 0)
            upper = translated.upper()
            if status != 200 or data.get("quotaFinished") or not translated or any(m in upper for m in self._BAD_MARKERS):
                raise TranslationError(f"MyMemory 暂不可用（{translated[:60] or status}）")
            if not detected_box["lang"] and response_data.get("detectedLanguage"):
                detected_box["lang"] = str(response_data["detectedLanguage"])
            return translated

        result = _translate_long_text(text, target, translate_unit, self.limit)
        return result, detected_box["lang"]


# ---------------------------------------------------------------------------
# Google 翻译（非官方免费接口，作为最后兜底）
# ---------------------------------------------------------------------------


class GoogleProvider:
    name = "Google 翻译"
    limit = 1500
    endpoint = "https://translate.googleapis.com/translate_a/single"

    def translate(self, text: str, target: str) -> tuple[str, str]:
        lang = get_language(target)
        target_code = lang.google if lang else "zh-CN"
        detected_box = {"lang": ""}

        def translate_unit(unit: str) -> str:
            params = urllib.parse.urlencode(
                {"client": "gtx", "sl": "auto", "tl": target_code, "dt": "t", "q": unit}
            )
            try:
                data = _http_json(f"{self.endpoint}?{params}", timeout=12)
            except Exception as exc:
                raise TranslationError(f"Google 翻译不可用：{exc}") from exc
            if not isinstance(data, list) or not data or not isinstance(data[0], list):
                raise TranslationError("Google 翻译返回格式异常")
            translated = "".join(
                str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and isinstance(seg[0], str)
            ).strip()
            if not translated:
                raise TranslationError("Google 翻译未返回译文")
            if not detected_box["lang"] and len(data) > 2 and isinstance(data[2], str):
                detected_box["lang"] = data[2]
            return translated

        result = _translate_long_text(text, target, translate_unit, self.limit)
        return result, detected_box["lang"]


# ---------------------------------------------------------------------------
# OpenAI 兼容大模型翻译（用户自行配置，失败自动回退）
# ---------------------------------------------------------------------------


def _chat_completions_url(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return ""
    if base.endswith("/chat/completions"):
        return base
    parts = urllib.parse.urlsplit(base)
    path = parts.path.rstrip("/")
    if not path:
        return base + "/v1/chat/completions"
    return base + "/chat/completions"


def _ai_translate(text: str, target: str, cfg: dict) -> tuple[str, TokenUsage | None]:
    url = _chat_completions_url(cfg.get("ai_base_url", ""))
    model = (cfg.get("ai_model") or "").strip()
    api_key = (cfg.get("ai_api_key") or "").strip()
    if not url or not model:
        raise TranslationError("AI 翻译配置不完整")
    target_name = language_english(target)
    system_prompt = (
        f"You are a professional translator. Translate the user's text into {target_name}. "
        "Detect the source language automatically. Preserve the original tone, formatting and line breaks. "
        "Output only the translation, with no explanations, no notes and no surrounding quotes."
    )
    payload = {
        "model": model,
        "temperature": 0.2,
        "stream": False,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ],
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        data = _http_json(url, data=json.dumps(payload).encode("utf-8"), headers=headers, timeout=30)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            body = exc.read().decode("utf-8", "replace")
            err = json.loads(body).get("error")
            if isinstance(err, dict):
                detail = err.get("message") or ""
            elif err:
                detail = str(err)
        except Exception:
            pass
        raise TranslationError(f"AI 接口错误 {exc.code}：{detail or exc.reason}") from exc
    except Exception as exc:
        raise TranslationError(f"AI 接口请求失败：{exc}") from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except Exception as exc:
        raise TranslationError("AI 接口返回格式异常") from exc
    if not isinstance(content, str) or not content.strip():
        raise TranslationError("AI 接口未返回译文")
    return content.strip(), parse_usage(data)


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------


class TranslationService:
    def __init__(self, settings, parent=None) -> None:
        self.settings = settings
        self._free_providers = [BingProvider(), MyMemoryProvider(), GoogleProvider()]
        self._cache: OrderedDict[tuple, TranslationResult] = OrderedDict()
        self._cache_lock = threading.Lock()
        self._cache_limit = 256

    def _cache_get(self, key: tuple) -> TranslationResult | None:
        with self._cache_lock:
            result = self._cache.get(key)
            if result is not None:
                self._cache.move_to_end(key)
                cached = TranslationResult(**result.__dict__)
                cached.from_cache = True
                return cached
        return None

    def _cache_put(self, key: tuple, result: TranslationResult) -> None:
        with self._cache_lock:
            self._cache[key] = result
            self._cache.move_to_end(key)
            while len(self._cache) > self._cache_limit:
                self._cache.popitem(last=False)

    def translate(self, text: str, target: str) -> TranslationResult:
        clean = (text or "").strip()
        if not clean:
            raise TranslationError(t("没有可翻译的文字"))
        target_code = canonical_lang(target) or "zh-CN"
        cfg = self.settings.snapshot()
        local_detected = detect_language(clean)
        profile = translation_profile(cfg)
        ai_base = str(profile.get("base_url") or "").strip()
        ai_key = str(profile.get("api_key") or "").strip()
        ai_model_name = str(profile.get("model") or "").strip()
        ai_sig = (
            bool(cfg.get("ai_enabled")),
            ai_base,
            ai_model_name,
            ai_key[-8:],
        )
        cache_key = (clean, target_code, ai_sig)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        errors: list[str] = []

        def build_result(
            translated: str,
            provider: str,
            raw_detected: str,
            usage: TokenUsage | None = None,
            model: str = "",
        ) -> TranslationResult:
            source = canonical_lang(raw_detected) or ""
            if not source and canonical_lang(local_detected):
                source = canonical_lang(local_detected) or ""
            translated_text = translated.strip()
            knowledge_text, from_translation = pick_english_text(clean, translated_text, source, target_code)
            knowledge = analyze_english_sentence(knowledge_text) if knowledge_text else []
            return TranslationResult(
                text=translated_text,
                provider=provider,
                source_lang=source,
                target_lang=target_code,
                detected=bool(source),
                usage=usage,
                model=model,
                knowledge=knowledge,
                knowledge_from_translation=from_translation,
            )

        # 1) 可选的 AI 增强翻译
        if ai_sig[0] and ai_base and ai_model_name:
            try:
                ai_cfg = dict(cfg)
                ai_cfg["ai_base_url"] = ai_base
                ai_cfg["ai_api_key"] = ai_key
                ai_cfg["ai_model"] = ai_model_name
                translated, usage = _ai_translate(clean, target_code, ai_cfg)
                result = build_result(
                    translated,
                    "AI 增强翻译",
                    local_detected,
                    usage=usage,
                    model=ai_model_name,
                )
                self._cache_put(cache_key, result)
                return result
            except Exception as exc:
                errors.append(f"AI：{exc}")
                log.warning("AI translation failed, falling back: %s", exc)

        # 2) 免费翻译通道（多级回退）
        for provider in self._free_providers:
            try:
                translated, raw_detected = provider.translate(clean, target_code)
                if not translated.strip():
                    raise TranslationError(t("未返回译文"))
                result = build_result(translated, provider.name, raw_detected)
                self._cache_put(cache_key, result)
                return result
            except Exception as exc:
                errors.append(f"{provider.name}：{exc}")
                log.info("Provider %s failed: %s", provider.name, exc)

        log.warning("All translation providers failed for target=%s: %s", target_code, " | ".join(errors))
        raise TranslationError(t("翻译服务暂时不可用，请检查网络连接后重试"))
