"""语言定义、本地语言识别与翻译目标语言决策（仅支持中文与英文）。"""

from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Language:
    code: str
    label: str
    english: str
    bing: str
    google: str
    mymemory: str
    edge_voice: str
    sapi_culture: str


LANGUAGES: list[Language] = [
    Language("zh-CN", "简体中文", "Simplified Chinese", "zh-Hans", "zh-CN", "zh-CN", "zh-CN-XiaoxiaoNeural", "zh-CN"),
    Language("en", "English", "English", "en", "en", "en", "en-US-AriaNeural", "en-US"),
]

_BY_CODE: dict[str, Language] = {lang.code: lang for lang in LANGUAGES}

# 界面与语言偏好中可选的语言集合：仅简体中文与英文
MAINSTREAM_LANGUAGE_CODES: tuple[str, ...] = ("zh-CN", "en")


def mainstream_languages() -> list[Language]:
    return [_BY_CODE[code] for code in MAINSTREAM_LANGUAGE_CODES]


# 中文变体统一归并到简体中文；其余语言不再支持
_ALIASES: dict[str, str] = {
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "zh-hans": "zh-CN",
    "zh-sg": "zh-CN",
    "zh-tw": "zh-CN",
    "zh-hant": "zh-CN",
    "zh-hk": "zh-CN",
    "zh-mo": "zh-CN",
    "en-us": "en",
    "en-gb": "en",
    "en-au": "en",
    "en-ca": "en",
}

# 发音口音（英音 / 美音）对应的 Edge 语音
EN_ACCENT_VOICES = {
    "uk": "en-GB-SoniaNeural",
    "us": "en-US-AriaNeural",
}


def canonical_lang(code: str | None) -> str | None:
    """把各翻译服务返回的语言代码统一为应用内部的 zh-CN / en；不支持的语言返回 None。"""
    if not code:
        return None
    raw = str(code).strip().lower().replace("_", "-")
    if not raw:
        return None
    if raw in _BY_CODE:
        return raw
    if raw in _ALIASES:
        return _ALIASES[raw]
    base = raw.split("-")[0]
    if base in _ALIASES:
        return _ALIASES[base]
    return None


def get_language(code: str | None) -> Language | None:
    canonical = canonical_lang(code)
    return _BY_CODE.get(canonical) if canonical else None


def language_label(code: str | None) -> str:
    lang = get_language(code)
    if lang:
        return lang.label
    return "自动识别"


def language_english(code: str | None) -> str:
    lang = get_language(code)
    if lang:
        return lang.english
    return "the target language"


def edge_voice(lang: str | None, accent: str | None = None) -> str:
    canonical = canonical_lang(lang) or "en"
    if canonical == "en" and accent in EN_ACCENT_VOICES:
        return EN_ACCENT_VOICES[accent]
    lang_obj = _BY_CODE.get(canonical) or _BY_CODE["en"]
    return lang_obj.edge_voice


# ---------------------------------------------------------------------------
# 本地语言识别（轻量启发式，仅区分中文与英文）
# ---------------------------------------------------------------------------

_HAN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z\u00c0-\u024f\u1e00-\u1eff]+")
# 假名 / 谚文：出现时按“其他语言”处理，交由默认目标语言翻译
_OTHER_CJK_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")


def detect_language(text: str) -> str:
    """返回规范语言代码；若无法可靠判断则返回 'auto'。"""
    sample = (text or "").strip()
    if not sample:
        return "auto"
    if _OTHER_CJK_RE.search(sample):
        return "auto"
    han = len(_HAN_RE.findall(sample))
    latin = len(_LATIN_WORD_RE.findall(sample))
    if han >= 1 and han >= latin:
        return "zh-CN"
    if latin > 0:
        return "en"
    return "auto"


def fallback_second_language(first: str) -> str:
    return "zh-CN" if first == "en" else "en"


def resolve_target(text: str, first_language: str, second_language: str) -> tuple[str, str, str]:
    """返回 (目标语言, 本地检测到的源语言, 说明)。

    规则：默认译为设置的目标语言（first_language）；如果框选文字已是目标语言，
    则译为记住的备选语言（second_language，默认取英文/中文互备）。
    """
    first = canonical_lang(first_language) or "zh-CN"
    second = canonical_lang(second_language) or "en"
    if second == first:
        second = fallback_second_language(first)
    detected = detect_language(text)
    if detected != "auto":
        if canonical_lang(detected) == first:
            return second, detected, "source_is_first"
        return first, detected, "to_first"
    return first, "auto", "to_first"


def target_join_separator(target: str) -> str:
    """长文本分句翻译时，目标语言的拼接分隔符。"""
    return "" if canonical_lang(target) == "zh-CN" else " "


def char_script_profile(text: str) -> dict[str, int]:
    """调试/测试辅助：返回文本中中文与英文单词的数量。"""
    return {
        "han": len(_HAN_RE.findall(text)),
        "latin": len(_LATIN_WORD_RE.findall(text)),
    }
