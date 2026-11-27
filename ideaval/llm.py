"""Thin wrapper around the Claude API used by every pipeline stage."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

MODEL = os.environ.get("IDEAVAL_MODEL", "claude-opus-5-5")
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_PAUSE_RESUMES = 6

# Rough list prices for claude-opus-5-5, USD per 1M tokens (input, output).
PRICE_PER_MTOK = (4.00, 20.00)


class LLMError(RuntimeError):
    pass


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    web_searches: int = 0

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.web_searches += other.web_searches

    @property
    def est_cost(self) -> float:
        i, o = PRICE_PER_MTOK
        return self.input_tokens / 1e6 * i + self.output_tokens / 1e6 * o

    def __str__(self) -> str:
        return (f"{self.input_tokens:,} in / {self.output_tokens:,} out tokens, "
                f"{self.web_searches} web search, ~${self.est_cost:.2f} token cost")


@dataclass
class Result:
    text: str
    sources: list[dict] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)

    def json(self) -> dict:
        return json.loads(self.text)


def is_mock() -> bool:
    return os.environ.get("IDEAVAL_MOCK") == "1"


_client = None


def _get_client():
    global _client
    if _client is None:
        import anthropic

        _client = anthropic.Anthropic()
    return _client


def call(
    system: str,
    prompt: str,
    *,
    web_search: int = 0,
    schema: dict | None = None,
    effort: str = "high",
    max_tokens: int = 64000,
    mock_key: str = "",
) -> Result:
    """Run one stage. `web_search` = max searches allowed (0 disables the tool).
    `schema` = JSON schema for structured output (response text is valid JSON)."""
    if is_mock():
        from . import mock

        return mock.respond(mock_key)

    import anthropic

    output_config: dict = {"effort": effort}
    if schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": schema}

    params: dict = dict(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        thinking={"type": "adaptive"},
        output_config=output_config,
        betas=[FALLBACK_BETA],
        fallbacks="default",
    )
    if web_search:
        params["tools"] = [{"type": "web_search_20260209", "name": "web_search", "max_uses": web_search}]

    messages: list = [{"role": "user", "content": prompt}]
    usage = Usage()
    texts: list[str] = []
    sources: dict[str, dict] = {}

    client = _get_client()
    for _ in range(MAX_PAUSE_RESUMES + 1):
        try:
            with client.beta.messages.stream(messages=messages, **params) as stream:
                msg = stream.get_final_message()
        except anthropic.AuthenticationError as e:
            raise LLMError("Thiếu hoặc sai API key. Đặt biến môi trường ANTHROPIC_API_KEY.") from e
        except anthropic.RateLimitError as e:
            raise LLMError(f"Bị giới hạn tốc độ (429), thử lại sau: {e}") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"Lỗi API {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise LLMError(f"Không kết nối được tới API: {e}") from e

        usage.input_tokens += msg.usage.input_tokens or 0
        usage.output_tokens += msg.usage.output_tokens or 0
        stu = getattr(msg.usage, "server_tool_use", None)
        usage.web_searches += getattr(stu, "web_search_requests", 0) or 0

        for block in msg.content:
            if block.type == "text":
                texts.append(block.text)
                for c in getattr(block, "citations", None) or []:
                    url = getattr(c, "url", None)
                    if url:
                        sources.setdefault(url, {"url": url, "title": getattr(c, "title", "") or url})
            elif block.type == "web_search_tool_result":
                # Success content is a list of results; an error is a single object.
                if isinstance(block.content, list):
                    for r in block.content:
                        url = getattr(r, "url", None)
                        if url:
                            sources.setdefault(url, {"url": url, "title": getattr(r, "title", "") or url})

        if msg.stop_reason == "pause_turn":
            # Long server-tool turn: send it back so Claude continues where it left off.
            messages = [messages[0], {"role": "assistant", "content": msg.content}]
            continue
        break
    else:
        raise LLMError("Lượt nghiên cứu bị tạm dừng quá nhiều lần, hãy thử lại.")

    if msg.stop_reason == "refusal":
        cat = getattr(msg.stop_details, "category", None) if msg.stop_details else None
        raise LLMError(f"Model từ chối yêu cầu (category={cat}). Hãy diễn đạt lại ý tưởng.")
    if msg.stop_reason == "max_tokens":
        raise LLMError("Kết quả bị cắt vì chạm max_tokens.")

    text = "".join(texts).strip()
    if schema is not None:
        try:
            json.loads(text)
        except json.JSONDecodeError as e:
            raise LLMError(f"Model trả về JSON không hợp lệ: {e}") from e
    return Result(text=text, sources=list(sources.values()), usage=usage)
