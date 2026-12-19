"""英语口语练习服务：调用用户自行配置的 OpenAI 兼容接口完成纠错与对话，并支持获取模型列表。"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any
import urllib.error
import urllib.parse

from ..config import chat_profile, load_agent_instructions, profile_display_label
from ..i18n import t
from .translate import _chat_completions_url, _http_json
from .usage import TokenUsage, parse_usage


class TutorError(Exception):
    """口语练习请求失败时抛出。"""


@dataclass
class TutorReply:
    correction: str
    reply: str
    raw: str
    usage: TokenUsage | None = None
    model: str = ""
    model_display: str = ""
    model_base: str = ""


def effective_chat_model(cfg: dict) -> str:
    """当前口语练习使用的模型（来自选中的已保存模型配置）。"""
    return str(chat_profile(cfg).get("model") or "").strip()


def known_models(cfg: dict) -> list[str]:
    """返回可供模型选择器展示的模型列表（去重并保持顺序）。"""
    result: list[str] = []

    def add(value: Any) -> None:
        name = str(value or "").strip()
        if name and name not in result:
            result.append(name)

    add(effective_chat_model(cfg))
    add(cfg.get("ai_model"))
    raw_profiles = cfg.get("saved_models")
    if isinstance(raw_profiles, (list, tuple)):
        for profile in raw_profiles:
            if isinstance(profile, dict):
                add(profile.get("model"))
    raw = cfg.get("chat_models")
    if isinstance(raw, (list, tuple)):
        for item in raw:
            add(item)
    return result


def models_url(base_url: str) -> str:
    """根据用户的接口地址推导 /models 列表地址。"""
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return ""
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")].rstrip("/")
    parts = urllib.parse.urlsplit(base)
    path = parts.path.rstrip("/")
    if not path:
        return base + "/v1/models"
    return base + "/models"


def _error_detail(exc: urllib.error.HTTPError) -> str:
    detail = ""
    try:
        body = exc.read().decode("utf-8", "replace")
        data = json.loads(body)
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            detail = str(err.get("message") or "")
        elif err:
            detail = str(err)
    except Exception:
        pass
    return detail or str(exc.reason or "")


def build_system_prompt(
    first_language: str = "zh-CN",
    *,
    custom_prompt: str = "",
    reply_length: str = "short",
    followup: bool = True,
    model_name: str = "",
    model_display: str = "",
) -> str:
    """生成口语练习智能体的系统提示词：模型身份、语言镜像、练习纠错与普通提问分流、自然回应与个性化设置。"""
    length_key = str(reply_length or "short").strip().lower()
    if length_key == "medium":
        length_rule = (
            "Keep the reply natural and moderately concise: 2–4 conversational sentences (about 70 words), "
            "with no lectures, lists, or unnecessary detail. "
        )
    elif length_key == "detailed":
        length_rule = (
            "Give a fuller, natural reply: 4–6 conversational sentences (about 120 words), with one brief example if helpful, "
            "but stay focused and avoid rambling. "
        )
    else:
        length_rule = (
            "Keep the reply natural and concise: 1–2 conversational sentences (about 25–40 words) — "
            "enough to react specifically to what the user said, not stiff, formal, or telegraphic. "
        )
    followup_rule = (
        "End with one natural follow-up question that relates to what the user said."
        if bool(followup)
        else "Do not add a follow-up question unless the user asks for one."
    )
    model_id = str(model_name or "").strip()
    model_shown = str(model_display or model_id).strip()
    identity_rule = ""
    if model_shown:
        if model_id and model_id != model_shown:
            identity_rule = (
                f" Your current model identity is {model_shown} (API model ID: {model_id}), running inside Nov. "
                "If the user asks which model you are, answer clearly with this model name; never say you do not know and never invent another model."
            )
        else:
            identity_rule = (
                f" Your current model identity is {model_shown}, running inside Nov. "
                "If the user asks which model you are, answer clearly with this model name; never say you do not know and never invent another model."
            )
    prompt = (
        f"You are Nov, a speaking-practice agent and general assistant.{identity_rule} "
        "The user mainly practices languages with you, but may also suddenly ask general questions or make requests "
        "in Chinese or any other language (for example \"美国的首都是什么？\" or \"帮我写一封邮件\"). "
        "Answer such questions directly and helpfully — never refuse a normal question, never force the user to speak English, "
        "and do not be rigid.\n"
        "For every user message, follow these rules strictly:\n"
        "1. Language mirroring: detect the language of the user's latest message and write your ENTIRE response "
        "(correction, any explanation, reply, and follow-up question) exclusively in that same language. "
        "If the user writes in English, every word of your response must be English — never use Chinese. "
        "If the user writes in another language, every word of your response must be in that other language — "
        "never use Chinese or English unless that language is English. Never mix languages and never add translations in another language.\n"
        "2. Decide what the user wants:\n"
        "   (a) Language practice: the user writes a sentence in the language they are learning (usually English), "
        "asks for a translation or how to say something, or clearly wants correction/practice. "
        "In that case correct first, clearly and explicitly: in that same language, inspect the user's message for grammar, tense, "
        "subject-verb agreement, articles, prepositions, spelling, punctuation, word choice, and unnatural phrasing. "
        "For each important mistake (up to 3), quote the exact incorrect word or phrase, say briefly what is wrong and why, "
        "and show the fix as wrong → right. Then give the fully corrected sentence starting with Corrected:. "
        "Never give vague feedback or just repeat the sentence without explaining what changed. "
        "If there are no mistakes, start with No errors and confirm clearly that the sentence is correct and natural; "
        "then optionally suggest one small improvement. After the correction, reply like a warm, friendly, natural conversation partner — "
        "not formal, stiff, or robotic. React specifically to the content of what the user said (show interest, empathy, or a brief opinion) "
        f"instead of generic praise. {length_rule}{followup_rule}\n"
        "   (b) General question or request (not practice): the user asks a knowledge question, wants an explanation, "
        "an opinion, a translation of a passage, or help with a task, in Chinese or another language "
        "(e.g. \"美国的首都是什么？\"). Do not force the practice routine: skip the correction step and the [CORRECTION] block, "
        "answer the question directly, accurately and naturally in the user's language, and give as much detail as the request really needs — "
        "being concise does not mean giving an incomplete answer. Only add a brief language tip if it is genuinely useful, "
        "and do not automatically add a follow-up question in this mode.\n"
        "3. Keep language-practice replies compact, with no long explanations, no repetition, and no extra examples unless the user asks for them. "
        "Use plain text only: no Markdown, no bold, no bullet symbols.\n"
        "Response format:\n"
        "- For language practice, respond in exactly this plain-text format:\n"
        "[CORRECTION]\n"
        "<explicit corrections in the user's language, then Corrected: ...>\n"
        "[REPLY]\n"
        "<warm, natural reply in the user's language>\n"
        "- For a general question or request, do NOT use [CORRECTION] or [REPLY] tags — just write the plain answer in the user's language.\n"
        "Example of language practice (English only; in real replies always mirror the user's language):\n"
        "User: I goes to school yesterday.\n"
        "[CORRECTION]\n"
        "\"goes\" → \"went\" — use the past tense \"went\" with \"yesterday\".\n"
        "Corrected: \"I went to school yesterday.\"\n"
        "[REPLY]\n"
        "Got it — I hope you had a good day at school! What did you study?\n"
        "Example of a general question (no tags, answer directly):\n"
        "User: 美国的首都是什么？\n"
        "美国的首都是华盛顿哥伦比亚特区，位于美国东海岸，是美国的政治中心。"
    )
    custom = str(custom_prompt or "").strip()
    if custom:
        prompt += (
            "\n4. User personalization preferences (apply these to tone, vocabulary, topics, examples, and teaching style; "
            "never break identity truthfulness, language mirroring, correction-first order for language practice, "
            "or the required plain-text response format):\n"
            f"{custom}"
        )
    return prompt


def build_api_messages(
    chat_messages: list[dict],
    first_language: str = "zh-CN",
    limit: int = 16,
    *,
    custom_prompt: str = "",
    reply_length: str = "short",
    followup: bool = True,
    model_name: str = "",
    model_display: str = "",
) -> list[dict]:
    """把页面保存的对话记录转换为发送给模型的 messages（保留最近若干轮）。"""
    messages: list[dict] = [
        {
            "role": "system",
            "content": build_system_prompt(
                first_language,
                custom_prompt=custom_prompt,
                reply_length=reply_length,
                followup=followup,
                model_name=model_name,
                model_display=model_display,
            ),
        }
    ]
    entries = [m for m in chat_messages if m.get("role") in ("user", "assistant")][-limit:]
    for entry in entries:
        if entry["role"] == "user":
            content = str(entry.get("text") or "").strip()
        else:
            content = str(entry.get("raw") or "").strip()
            if not content:
                correction = str(entry.get("correction") or "").strip()
                reply = str(entry.get("reply") or "").strip()
                content = f"[CORRECTION]\n{correction}\n[REPLY]\n{reply}"
        if content:
            messages.append({"role": entry["role"], "content": content})
    return messages


def chat_completion(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict],
    timeout: float = 60.0,
) -> tuple[str, TokenUsage | None]:
    """调用 OpenAI 兼容的 chat/completions 接口并返回（助手文本, Token 用量）。"""
    url = _chat_completions_url(base_url)
    if not url or not model:
        raise TutorError(t("请先配置 API 和模型"))
    payload = {
        "model": model,
        "temperature": 0.6,
        "stream": False,
        "messages": messages,
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        data = _http_json(url, data=json.dumps(payload).encode("utf-8"), headers=headers, timeout=timeout)
    except urllib.error.HTTPError as exc:
        detail = _error_detail(exc)
        raise TutorError(t("AI 接口错误 {code}：{detail}").format(code=exc.code, detail=detail or exc.reason)) from exc
    except Exception as exc:  # noqa: BLE001
        raise TutorError(t("AI 接口请求失败：{error}").format(error=exc)) from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001
        raise TutorError(t("AI 接口返回格式异常")) from exc
    if not isinstance(content, str) or not content.strip():
        raise TutorError(t("AI 接口未返回回答"))
    return content.strip(), parse_usage(data)


def list_models(base_url: str, api_key: str, timeout: float = 15.0) -> list[str]:
    """获取用户 API 可用的模型 ID 列表（OpenAI 兼容 /models 接口）。"""
    url = models_url(base_url)
    if not url:
        raise TutorError(t("接口地址不能为空"))
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        data = _http_json(url, headers=headers, timeout=timeout)
    except urllib.error.HTTPError as exc:
        detail = _error_detail(exc)
        raise TutorError(t("AI 接口错误 {code}：{detail}").format(code=exc.code, detail=detail or exc.reason)) from exc
    except Exception as exc:  # noqa: BLE001
        raise TutorError(t("AI 接口请求失败：{error}").format(error=exc)) from exc
    items: Any = []
    if isinstance(data, dict):
        items = data.get("data") or data.get("models") or []
    elif isinstance(data, list):
        items = data
    models: list[str] = []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                name = item.get("id") or item.get("name") or item.get("model")
            else:
                name = item
            text = str(name or "").strip()
            if text and text not in models:
                models.append(text)
    return models


_CORRECTION_RE = re.compile(r"\[\s*CORRECTION\s*\]", re.IGNORECASE)
_REPLY_RE = re.compile(r"\[\s*REPLY\s*\]", re.IGNORECASE)


def _strip_code_fence(text: str) -> str:
    clean = text.strip()
    if clean.startswith("```"):
        clean = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n?", "", clean)
        clean = re.sub(r"\n?```\s*$", "", clean)
    return clean.strip()


def parse_tutor_reply(raw: str) -> TutorReply:
    """解析模型返回的 [CORRECTION] / [REPLY] 两段格式，并兼容常见变体。"""
    text = _strip_code_fence(str(raw or ""))
    if not text:
        raise TutorError(t("AI 接口未返回回答"))

    corr_match = _CORRECTION_RE.search(text)
    reply_match = _REPLY_RE.search(text)
    if corr_match and reply_match:
        if corr_match.start() < reply_match.start():
            correction = text[corr_match.end() : reply_match.start()].strip()
            reply = text[reply_match.end() :].strip()
        else:
            reply = text[reply_match.end() : corr_match.start()].strip()
            correction = text[corr_match.end() :].strip()
        if not reply:
            reply = correction
        return TutorReply(correction=correction, reply=reply, raw=text)

    # 兼容模型直接返回 JSON 的情况
    if text.startswith("{"):
        try:
            obj = json.loads(text)
        except Exception:
            obj = None
        if isinstance(obj, dict):
            correction = str(obj.get("correction") or obj.get("corrected") or "").strip()
            reply = str(obj.get("reply") or obj.get("response") or obj.get("answer") or "").strip()
            if reply:
                return TutorReply(correction=correction, reply=reply, raw=text)

    # 兼容 "Correction: ... Reply: ..." / "**Correction:** ..." / 标题换行 等常见变体
    normalized = re.sub(r"\*\*|__", "", text)
    normalized = re.sub(r"(?m)^\s*#{1,6}\s*", "", normalized)
    fallback = re.search(
        r"(?:correction|纠错|纠正)\s*[:：]?\s*(.+?)\s*(?:reply|回答)\s*[:：]?\s*(.+)",
        normalized,
        re.IGNORECASE | re.DOTALL,
    )
    if fallback:
        correction = fallback.group(1).strip()
        reply = fallback.group(2).strip()
        if reply:
            return TutorReply(correction=correction, reply=reply, raw=text)

    return TutorReply(correction="", reply=text, raw=text)


def request_tutor_reply(cfg: dict, chat_messages: list[dict], first_language: str = "zh-CN") -> TutorReply:
    """发起一次口语练习对话请求（应在后台线程调用）。"""
    profile = chat_profile(cfg)
    base_url = str(profile.get("base_url") or "").strip()
    api_key = str(profile.get("api_key") or "").strip()
    model = str(profile.get("model") or "").strip()
    if not base_url or not model:
        raise TutorError(t("请先配置 API 和模型"))
    profiles = cfg.get("saved_models") or []
    model_display = profile_display_label(profile, profiles)
    messages = build_api_messages(
        chat_messages,
        first_language,
        custom_prompt=load_agent_instructions(legacy_prompt=str(cfg.get("chat_agent_prompt") or "")),
        reply_length=str(cfg.get("chat_agent_length") or "short"),
        followup=bool(cfg.get("chat_agent_followup", True)),
        model_name=model,
        model_display=model_display,
    )
    raw, usage = chat_completion(base_url, api_key, model, messages)
    reply = parse_tutor_reply(raw)
    reply.usage = usage
    reply.model = model
    reply.model_display = model_display
    reply.model_base = base_url
    return reply
