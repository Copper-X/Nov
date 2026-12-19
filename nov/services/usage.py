"""大模型接口返回的 Token 用量解析与展示文案。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..i18n import t


def _to_int(value: Any) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "TokenUsage | None":
        if not isinstance(raw, dict):
            return None
        prompt = _to_int(raw.get("prompt_tokens", raw.get("input_tokens")))
        completion = _to_int(raw.get("completion_tokens", raw.get("output_tokens")))
        total = _to_int(raw.get("total_tokens"))
        if total == 0 and (prompt or completion):
            total = prompt + completion
        if prompt == 0 and completion == 0 and total == 0:
            return None
        return cls(prompt_tokens=prompt, completion_tokens=completion, total_tokens=total)


def parse_usage(data: Any) -> TokenUsage | None:
    """从 OpenAI 兼容响应（或单独传入的 usage 字典）解析 Token 用量。"""
    if not isinstance(data, dict):
        return None
    usage = data.get("usage")
    if isinstance(usage, dict):
        parsed = TokenUsage.from_dict(usage)
        if parsed is not None:
            return parsed
    # 兼容 Anthropic 风格的 usage 字段（input_tokens/output_tokens）
    if any(key in data for key in ("prompt_tokens", "completion_tokens", "total_tokens", "input_tokens", "output_tokens")):
        return TokenUsage.from_dict(data)
    return None


def format_token_usage(usage: TokenUsage | dict | None) -> str:
    """把 Token 用量格式化为当前界面语言的展示文字；缺失时给出明确提示。"""
    if isinstance(usage, TokenUsage):
        data = usage.as_dict()
    elif isinstance(usage, dict):
        data = usage
    else:
        data = None
    parsed = TokenUsage.from_dict(data) if isinstance(data, dict) else None
    if parsed is None:
        return t("接口未返回 Token 用量")
    return t("Token：输入 {prompt} · 输出 {completion} · 合计 {total}").format(
        prompt=parsed.prompt_tokens,
        completion=parsed.completion_tokens,
        total=parsed.total_tokens,
    )
