"""词典查询服务：基于有道词典公开接口，解析音标、释义、例句与网络释义。"""

from __future__ import annotations

from dataclasses import dataclass, field
import html
import json
import re
import urllib.parse
import urllib.request

from ..i18n import t


class DictionaryError(Exception):
    """词典接口不可用或返回异常。"""


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_TAG_RE = re.compile(r"<[^>]+>")
_POS_RE = re.compile(r"^((?:[a-z]{1,8}\.)(?:[&/,]?\s*[a-z]{1,8}\.?)*)\s+(.+)$", re.IGNORECASE | re.DOTALL)
_CN_POS_RE = re.compile(r"^【([^】]{1,6})】\s*(.+)$", re.DOTALL)


@dataclass
class Sense:
    pos: str
    text: str


@dataclass
class Example:
    source: str
    translation: str


@dataclass
class DictionaryEntry:
    query: str
    word: str
    phonetic_uk: str = ""
    phonetic_us: str = ""
    phonetic: str = ""
    pinyin: str = ""
    senses: list[Sense] = field(default_factory=list)
    examples: list[Example] = field(default_factory=list)
    web_meanings: list[str] = field(default_factory=list)

    @property
    def has_entry(self) -> bool:
        return bool(self.senses)

    @property
    def has_content(self) -> bool:
        return bool(self.senses or self.examples or self.web_meanings)

    @property
    def primary_meaning(self) -> str:
        if self.senses:
            first = self.senses[0]
            return f"{first.pos} {first.text}".strip()
        if self.web_meanings:
            return self.web_meanings[0]
        return ""


def _clean_html(value: object) -> str:
    text = html.unescape(str(value or ""))
    text = _TAG_RE.sub("", text)
    return " ".join(text.split()).strip()


def _flatten_text(node: object) -> str:
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(_flatten_text(item) for item in node)
    if isinstance(node, dict):
        for key in ("#text", "text", "value"):
            if key in node:
                return str(node.get(key) or "")
    return ""


def _split_pos(raw: str) -> tuple[str, str]:
    text = " ".join(str(raw or "").split()).strip()
    if not text:
        return "", ""
    match = _CN_POS_RE.match(text)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    match = _POS_RE.match(text)
    if match:
        pos = match.group(1).strip()
        meaning = match.group(2).strip()
        if len(pos) <= 22:
            return pos, meaning
    return "", text


def _parse_ec(data: dict) -> tuple[str, str, str, str, list[Sense]]:
    words = (data.get("ec") or {}).get("word") or []
    if not isinstance(words, list) or not words:
        return "", "", "", "", []
    word_obj = words[0] if isinstance(words[0], dict) else {}
    display = _flatten_text(word_obj.get("return-phrase") or "").strip()
    uk = _flatten_text(word_obj.get("ukphone") or "").strip()
    us = _flatten_text(word_obj.get("usphone") or "").strip()
    generic = _flatten_text(word_obj.get("phone") or "").strip()
    senses: list[Sense] = []
    trs = word_obj.get("trs") or []
    if isinstance(trs, list):
        for group in trs:
            if not isinstance(group, dict):
                continue
            pieces: list[str] = []
            for tr in group.get("tr") or []:
                if not isinstance(tr, dict):
                    continue
                l_obj = tr.get("l") if isinstance(tr.get("l"), dict) else {}
                txt = _flatten_text(l_obj.get("i", "")).strip()
                if txt:
                    pieces.append(txt)
            combined = "；".join(pieces).strip()
            if combined:
                pos, meaning = _split_pos(combined)
                if meaning:
                    senses.append(Sense(pos, meaning))
    return display, uk, us, generic, senses


def _parse_chinese(data: dict) -> tuple[str, str, list[Sense]]:
    pinyin = ""
    senses: list[Sense] = []
    newhh = data.get("newhh") or {}
    data_list = newhh.get("dataList") if isinstance(newhh, dict) else []
    if isinstance(data_list, list) and data_list:
        item = data_list[0] if isinstance(data_list[0], dict) else {}
        pinyin = str(item.get("pinyin") or newhh.get("pinyin") or "").strip()
        for sense in item.get("sense") or []:
            if not isinstance(sense, dict):
                continue
            defs = sense.get("def") or []
            if isinstance(defs, list):
                text = " ".join(str(d).strip() for d in defs if str(d).strip())
            else:
                text = str(defs).strip()
            if text:
                senses.append(Sense("", text))
        if not pinyin and newhh.get("word"):
            pinyin = str(item.get("pinyin") or "")

    if not senses:
        ce_words = (data.get("ce") or {}).get("word") or []
        if isinstance(ce_words, list):
            for w in ce_words[:1]:
                if not isinstance(w, dict):
                    continue
                if not pinyin:
                    pinyin = str(w.get("phone") or "").strip()
                for group in w.get("trs") or []:
                    if not isinstance(group, dict):
                        continue
                    pieces = []
                    for tr in group.get("tr") or []:
                        if isinstance(tr, dict):
                            l_obj = tr.get("l") if isinstance(tr.get("l"), dict) else {}
                            txt = _flatten_text(l_obj.get("i", "")).strip()
                            if txt:
                                pieces.append(txt)
                    combined = "；".join(pieces).strip()
                    if combined:
                        pos, meaning = _split_pos(combined)
                        if meaning:
                            senses.append(Sense(pos, meaning))
    return pinyin, "", senses


def _parse_web_trans(data: dict) -> list[str]:
    meanings: list[str] = []
    seen: set[str] = set()
    web_trans = data.get("web_trans") or {}
    groups = web_trans.get("web-translation") if isinstance(web_trans, dict) else []
    if not isinstance(groups, list):
        return meanings
    for group in groups:
        if not isinstance(group, dict):
            continue
        for trans in group.get("trans") or []:
            if not isinstance(trans, dict):
                continue
            value = _clean_html(trans.get("value", ""))
            if not value or len(value) > 42:
                continue
            lowered = value.casefold()
            if lowered in seen or value.startswith("http"):
                continue
            seen.add(lowered)
            meanings.append(value)
            if len(meanings) >= 5:
                return meanings
    return meanings


def _parse_examples(data: dict) -> list[Example]:
    examples: list[Example] = []
    part = data.get("blng_sents_part") or {}
    pairs = part.get("sentence-pair") if isinstance(part, dict) else []
    if not isinstance(pairs, list):
        return examples
    seen: set[str] = set()
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        source = _clean_html(pair.get("sentence", ""))
        translation = _clean_html(pair.get("sentence-translation", ""))
        if not source or not translation or len(source) > 260 or len(translation) > 260:
            continue
        key = source.casefold()
        if key in seen:
            continue
        seen.add(key)
        examples.append(Example(source, translation))
        if len(examples) >= 2:
            break
    return examples


def parse_dictionary_payload(query: str, data: dict) -> DictionaryEntry:
    """把有道 jsonapi 响应解析为 DictionaryEntry（拆出便于单元测试）。"""
    query = (query or "").strip()
    if not isinstance(data, dict):
        return DictionaryEntry(query=query, word=query)

    display, uk, us, generic, senses = _parse_ec(data)
    pinyin, _unused, cn_senses = _parse_chinese(data)
    if cn_senses and not senses:
        senses = cn_senses
    elif cn_senses and senses:
        # 英文词条若同时有中文词典释义，追加在最后
        for sense in cn_senses:
            if sense.text not in {s.text for s in senses}:
                senses.append(sense)

    simple_words = (data.get("simple") or {}).get("word") or []
    simple = simple_words[0] if isinstance(simple_words, list) and simple_words and isinstance(simple_words[0], dict) else {}
    if not display:
        display = _flatten_text(
            simple.get("return-phrase") or (data.get("newhh") or {}).get("word") or ""
        ).strip() or query
    simple_phone = _flatten_text(simple.get("phone") or "").strip()
    if not uk:
        uk = _flatten_text(simple.get("ukphone") or "").strip()
    if not us:
        us = _flatten_text(simple.get("usphone") or "").strip()
    if not generic:
        generic = simple_phone
    if pinyin:
        # 中文词条：优先展示带空格的拼音，如 "rén gōng zhì néng"
        if simple_phone and " " in simple_phone:
            pinyin = simple_phone
        generic = ""
    if uk or us:
        generic = ""

    entry = DictionaryEntry(
        query=query,
        word=display or query,
        phonetic_uk=uk,
        phonetic_us=us,
        phonetic=generic if not (uk or us) and not pinyin else "",
        pinyin=pinyin,
        senses=senses,
        examples=_parse_examples(data),
        web_meanings=_parse_web_trans(data),
    )
    return entry


def lookup_word(text: str, timeout: float = 10.0) -> DictionaryEntry:
    query = (text or "").strip()
    if not query:
        raise DictionaryError(t("没有可查询的文字"))
    url = "https://dict.youdao.com/jsonapi?" + urllib.parse.urlencode({"q": query})
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except Exception as exc:
        raise DictionaryError(t("词典服务连接失败：{error}").format(error=exc)) from exc
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except Exception as exc:
        raise DictionaryError(t("词典服务返回了无法解析的数据")) from exc
    if not isinstance(data, dict):
        raise DictionaryError(t("词典服务返回了未知格式"))
    return parse_dictionary_payload(query, data)


def is_sentence_like(text: str) -> bool:
    """判断是否明显为长句，长句不适合查词典。"""
    clean = (text or "").strip()
    if not clean:
        return False
    if len(clean) > 64:
        return True
    cjk = sum(1 for ch in clean if "\u4e00" <= ch <= "\u9fff")
    if cjk >= 18:
        return True
    words = clean.split()
    if len(words) > 8 and not re.search(r"(?i)^(to|in|on|at|by|for|of|with)\s+\w+(\s+\w+){0,5}$", clean):
        return True
    sentence_end = clean.rstrip()[-1:] in ".!?。！？"
    if sentence_end and len(words) > 4:
        return True
    return False
