"""语言定义、本地语言识别与翻译目标语言决策。"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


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
    Language("zh-TW", "繁體中文", "Traditional Chinese", "zh-Hant", "zh-TW", "zh-TW", "zh-TW-HsiaoChenNeural", "zh-TW"),
    Language("en", "English", "English", "en", "en", "en", "en-US-AriaNeural", "en-US"),
    Language("ja", "日本語", "Japanese", "ja", "ja", "ja", "ja-JP-NanamiNeural", "ja-JP"),
    Language("ko", "한국어", "Korean", "ko", "ko", "ko", "ko-KR-SunHiNeural", "ko-KR"),
    Language("fr", "Français", "French", "fr", "fr", "fr", "fr-FR-DeniseNeural", "fr-FR"),
    Language("de", "Deutsch", "German", "de", "de", "de", "de-DE-KatjaNeural", "de-DE"),
    Language("es", "Español", "Spanish", "es", "es", "es", "es-ES-ElviraNeural", "es-ES"),
    Language("ru", "Русский", "Russian", "ru", "ru", "ru", "ru-RU-SvetlanaNeural", "ru-RU"),
    Language("pt", "Português", "Portuguese", "pt", "pt", "pt", "pt-BR-FranciscaNeural", "pt-BR"),
    Language("it", "Italiano", "Italian", "it", "it", "it", "it-IT-ElsaNeural", "it-IT"),
    Language("ar", "العربية", "Arabic", "ar", "ar", "ar", "ar-SA-ZariyahNeural", "ar-SA"),
    Language("th", "ไทย", "Thai", "th", "th", "th", "th-TH-PremwadeeNeural", "th-TH"),
    Language("vi", "Tiếng Việt", "Vietnamese", "vi", "vi", "vi", "vi-VN-HoaiMyNeural", "vi-VN"),
]

_BY_CODE: dict[str, Language] = {lang.code: lang for lang in LANGUAGES}

# 界面与语言偏好中可选的语言集合（三处下拉框共用）：简体、繁体、英语、俄语、日语、韩语、德语、法语
MAINSTREAM_LANGUAGE_CODES: tuple[str, ...] = ("zh-CN", "zh-TW", "en", "ru", "ja", "ko", "de", "fr")


def mainstream_languages() -> list[Language]:
    return [_BY_CODE[code] for code in MAINSTREAM_LANGUAGE_CODES]

_ALIASES: dict[str, str] = {
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "zh-hans": "zh-CN",
    "zh-sg": "zh-CN",
    "zh-tw": "zh-TW",
    "zh-hant": "zh-TW",
    "zh-hk": "zh-TW",
    "en-us": "en",
    "en-gb": "en",
    "en-au": "en",
    "ja-jp": "ja",
    "ko-kr": "ko",
    "fr-fr": "fr",
    "fr-ca": "fr",
    "de-de": "de",
    "es-es": "es",
    "es-mx": "es",
    "ru-ru": "ru",
    "pt-br": "pt",
    "pt-pt": "pt",
    "it-it": "it",
    "ar-sa": "ar",
    "th-th": "th",
    "vi-vn": "vi",
}

# 发音口音（英音 / 美音）对应的 Edge 语音
EN_ACCENT_VOICES = {
    "uk": "en-GB-SoniaNeural",
    "us": "en-US-AriaNeural",
}

# 可选朗读音色（Edge 在线自然语音）：(voice_id, 显示名, 语言代码, 性别 F/M)
# 只保留 4 个精选英文音色，并附带风格说明；朗读其他语言时按性别自动匹配相近声音
EDGE_VOICE_CHOICES: list[tuple[str, str, str, str]] = [
    ("en-US-AriaNeural", "Aria", "en", "F"),
    ("en-US-JennyNeural", "Jenny", "en", "F"),
    ("en-US-GuyNeural", "Guy", "en", "M"),
    ("en-US-RyanNeural", "Ryan", "en", "M"),
]
# 音色风格文案（值为 i18n 简体中文键）
EDGE_VOICE_STYLES: dict[str, str] = {
    "en-US-AriaNeural": "活泼开朗",
    "en-US-JennyNeural": "温柔亲切",
    "en-US-GuyNeural": "冷静沉稳",
    "en-US-RyanNeural": "成熟稳重",
}
EDGE_VOICE_IDS = frozenset(item[0] for item in EDGE_VOICE_CHOICES)
_EDGE_VOICE_INFO = {item[0]: item for item in EDGE_VOICE_CHOICES}

# 各语言男声（用于用户偏好男声时跨语言匹配相近风格）
MALE_EDGE_VOICES = {
    "zh-CN": "zh-CN-YunxiNeural",
    "zh-TW": "zh-TW-YunJheNeural",
    "en": "en-US-GuyNeural",
    "ja": "ja-JP-KeitaNeural",
    "ko": "ko-KR-InJoonNeural",
    "fr": "fr-FR-HenriNeural",
    "de": "de-DE-ConradNeural",
    "es": "es-ES-AlvaroNeural",
    "ru": "ru-RU-DmitryNeural",
    "pt": "pt-BR-AntonioNeural",
    "it": "it-IT-DiegoNeural",
    "ar": "ar-SA-HamedNeural",
    "th": "th-TH-NiwatNeural",
    "vi": "vi-VN-NamMinhNeural",
}


def canonical_lang(code: str | None) -> str | None:
    """把各翻译服务返回的语言代码统一为应用内部的 14 种语言之一。"""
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


def normalize_edge_voice(voice: object) -> str:
    """规范化用户选择的音色 ID；无效值回退为空（跟随语言）。"""
    value = str(voice or "").strip()
    return value if value in EDGE_VOICE_IDS else ""


def resolve_edge_voice(lang: str | None, accent: str | None = None, preferred: str = "") -> str:
    """按用户音色偏好解析本次朗读应使用的 Edge 语音。

    - 未设置偏好：保持各语言默认音色（英文按英美口音）。
    - 偏好音色与朗读语言匹配：直接使用该音色。
    - 朗读其他语言：沿用偏好音色的性别风格（男声匹配该语言男声，女声回退默认音色）。
    """
    canonical = canonical_lang(lang) or "en"
    choice = normalize_edge_voice(preferred)
    if not choice:
        return edge_voice(canonical, accent)
    _voice_id, _name, voice_lang, gender = _EDGE_VOICE_INFO[choice]
    voice_base = canonical_lang(voice_lang) or "en"
    if canonical == "en":
        if voice_base == "en":
            if accent == "uk" and not choice.startswith("en-GB-"):
                return "en-GB-RyanNeural" if gender == "M" else "en-GB-SoniaNeural"
            if accent == "us" and not choice.startswith("en-US-"):
                return "en-US-GuyNeural" if gender == "M" else "en-US-AriaNeural"
            return choice
        if accent == "uk":
            return "en-GB-RyanNeural" if gender == "M" else "en-GB-SoniaNeural"
        if accent == "us":
            return "en-US-GuyNeural" if gender == "M" else "en-US-AriaNeural"
        return "en-US-GuyNeural" if gender == "M" else "en-US-AriaNeural"
    if voice_base == canonical:
        return choice
    if gender == "M":
        return MALE_EDGE_VOICES.get(canonical, edge_voice(canonical))
    return edge_voice(canonical)


# ---------------------------------------------------------------------------
# 本地语言识别（轻量启发式，用于选择目标语言、朗读音色与界面标注）
# ---------------------------------------------------------------------------

_HAN_HINTS_TRAD = set("們這來時說會為與學國語體個對開關門問間見覺讓從無書車東長樂點嗎還經過發現實問題應該經濟愛聽寫讀買賣東漢語")
_HAN_HINTS_SIMP = set("们这来时说话会为与学国语体个对开关门问间见觉让从无书车东长乐点吗还经过发现实问题应该经济爱听写读买卖汉语")

_KANA_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]")
_HANGUL_RE = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")
_HAN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")
_ARABIC_RE = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]")
_THAI_RE = re.compile(r"[\u0e00-\u0e7f]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z\u00c0-\u024f\u1e00-\u1eff]+")

_LATIN_STOPWORDS: dict[str, set[str]] = {
    "en": set(
        "the and you are is was were this that with for have has not but they from what your about which when will can "
        "all would there their them then than into just like some more very know time people way could should hello hi "
        "world morning evening thank thanks please good how does did done make made work learn "
        "i to my it its am do go goes went going want wants wanted need needs needed love think thought say said tell "
        "told ask asked answer speak talk read write listen look watch see saw get got give gave take took come came "
        "study learn teach play live stay eat drink buy help school teacher student class lesson homework book friend "
        "family home house food water today yesterday tomorrow now english".split()
    ),
    "fr": set(
        "le la les de des du un une et est en que qui dans pour pas vous nous bonjour comment allez monde ce cette avec sur "
        "au aux je tu il elle sont être avoir merci oui non très bien salut bonsoir bonjour".split()
    ),
    "de": set(
        "der die das und ist nicht ich du er sie es wir ihr mit von zu den dem ein eine einen einem auf für sich auch als wie "
        "hallo guten morgen tag welt danke bitte ja nein gut sehr ich".split()
    ),
    "es": set(
        "el la los las de del y que en un una es por para con no se su al como hola mundo buenos días buenas tardes noches gracias "
        "muy bien yo tú él ella somos está están".split()
    ),
    "pt": set(
        "o a os as de do da dos das e que em um uma é não para com por se no na como olá mundo obrigado obrigada muito bom dia "
        "boa tarde noite sim".split()
    ),
    "it": set(
        "il lo la i gli le di del della che e è un una per con non si da in come ciao mondo buongiorno buonasera grazie molto "
        "bene sì no sono".split()
    ),
    "vi": set(
        "và là của có không được cho với những các người này trong một xin chào bạn thế nào cảm ơn rất tốt".split()
    ),
}

_VI_CHARS = set("ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ")
_FR_CHARS = set("çœàâæéèêëîïôùûüÿ")
_DE_CHARS = set("äöüß")
_ES_CHARS = set("ñ¿¡áéíóú")
_PT_CHARS = set("ãõçáâêóôà")


def _latin_language(text: str) -> str:
    words = [w.lower() for w in _LATIN_WORD_RE.findall(text)]
    if not words:
        return "auto"
    lowered = text.lower()
    scores: dict[str, float] = {code: 0.0 for code in _LATIN_STOPWORDS}
    for code, stops in _LATIN_STOPWORDS.items():
        scores[code] += sum(1.0 for w in words if w in stops)
        # 问候语 / 短词也给出权重
        if len(words) == 1 and words[0] in stops:
            scores[code] += 2.0
    # 英文第一人称代词 "I" 在意大利语中容易与复数冠词 "i" 冲突，单独加权
    if any(w == "I" for w in _LATIN_WORD_RE.findall(text)):
        scores["en"] += 1.5
    if any(ch in _VI_CHARS for ch in lowered):
        scores["vi"] += 1.6
    if any(ch in "ñ¿¡" for ch in lowered):
        scores["es"] += 2.0
    if any(ch in "ãõ" for ch in lowered):
        scores["pt"] += 2.0
    if "ß" in lowered or any(ch in "äöü" for ch in lowered):
        scores["de"] += 1.8
    if any(ch in "œ" for ch in lowered):
        scores["fr"] += 2.0
    if any(ch in "ç" for ch in lowered):
        scores["fr"] += 0.7
        scores["pt"] += 0.7
    if any(ch in "èêëîïûÿ" for ch in lowered):
        scores["fr"] += 1.0
    if any(ch in "àù" for ch in lowered):
        scores["fr"] += 0.5
        scores["it"] += 0.5

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_code, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    if best_score > 0 and best_score > second_score:
        return best_code
    # 纯 ASCII 拉丁文本且没有停用词线索时，默认按英语处理
    has_non_ascii = any(ord(ch) > 127 for ch in text)
    if not has_non_ascii:
        return "en"
    if best_score > 0:
        return best_code
    return "auto"


def detect_language(text: str) -> str:
    """返回规范语言代码；若无法可靠判断则返回 'auto'。"""
    sample = (text or "").strip()
    if not sample:
        return "auto"
    counts = {
        "kana": len(_KANA_RE.findall(sample)),
        "hangul": len(_HANGUL_RE.findall(sample)),
        "han": len(_HAN_RE.findall(sample)),
        "cyrillic": len(_CYRILLIC_RE.findall(sample)),
        "arabic": len(_ARABIC_RE.findall(sample)),
        "thai": len(_THAI_RE.findall(sample)),
    }
    cjk_total = counts["han"] + counts["kana"]
    if counts["kana"] >= 1 and counts["kana"] / max(1, cjk_total) >= 0.05:
        return "ja"
    if counts["hangul"] >= 1 and counts["hangul"] >= counts["han"]:
        return "ko"
    if counts["han"] >= 1 and counts["han"] >= max(counts["kana"], counts["cyrillic"], counts["arabic"], counts["thai"]):
        trad = sum(1 for ch in sample if ch in _HAN_HINTS_TRAD)
        simp = sum(1 for ch in sample if ch in _HAN_HINTS_SIMP)
        return "zh-TW" if trad > simp else "zh-CN"
    non_latin = max(counts["cyrillic"], counts["arabic"], counts["thai"])
    latin_letters = len(_LATIN_WORD_RE.findall(sample))
    if counts["cyrillic"] > 0 and counts["cyrillic"] >= latin_letters:
        return "ru"
    if counts["arabic"] > 0 and counts["arabic"] >= latin_letters:
        return "ar"
    if counts["thai"] > 0 and counts["thai"] >= latin_letters:
        return "th"
    if latin_letters > 0 and non_latin == 0:
        return _latin_language(sample)
    if counts["kana"] > 0:
        return "ja"
    if counts["hangul"] > 0:
        return "ko"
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
    return "" if canonical_lang(target) in {"zh-CN", "zh-TW", "ja", "ko", "th"} else " "


def char_script_profile(text: str) -> dict[str, int]:
    """调试/测试辅助：返回文本中各类文字的数量。"""
    return {
        "kana": len(_KANA_RE.findall(text)),
        "hangul": len(_HANGUL_RE.findall(text)),
        "han": len(_HAN_RE.findall(text)),
        "cyrillic": len(_CYRILLIC_RE.findall(text)),
        "arabic": len(_ARABIC_RE.findall(text)),
        "thai": len(_THAI_RE.findall(text)),
        "latin": len(_LATIN_WORD_RE.findall(text)),
    }
