"""Optional LLM-backed natural-language parser."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime

from .parser import ParsedEvent

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"


class LLMError(ValueError):
    """Raised when the optional LLM parser cannot parse a description."""


class LLMParser:
    """Parse event descriptions through an OpenAI-compatible chat API."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.api_key = (
            api_key if api_key is not None else os.environ.get("APCAL_LLM_API_KEY")
        )
        self.base_url = (
            base_url or os.environ.get("APCAL_LLM_BASE_URL") or DEFAULT_BASE_URL
        ).rstrip("/")
        self.model = model or os.environ.get("APCAL_LLM_MODEL") or DEFAULT_MODEL
        self.timeout = timeout

    def parse_event_text(self, text: str, now: datetime | None = None) -> ParsedEvent:
        """Parse an event description with the configured LLM."""
        if not text.strip():
            raise LLMError("事件描述不能为空")
        if not self.api_key:
            raise LLMError("未设置 APCAL_LLM_API_KEY，无法使用大模型解析")

        now = now or datetime.now()
        content = self._chat(self._build_messages(text, now))
        data = self._extract_json(content)
        return self._to_parsed_event(data)

    @staticmethod
    def _build_messages(text: str, now: datetime) -> list[dict[str, str]]:
        system = (
            "你是一个日历助手。请把用户的事件描述解析成 JSON 对象，只输出 JSON，"
            "不要输出解释或 Markdown。\n"
            "JSON 字段：\n"
            "- title：事件标题（字符串）\n"
            "- start：开始时间，格式 YYYY-MM-DDTHH:MM，24 小时制本地时间\n"
            "- duration_minutes：持续时间，整数分钟\n"
            f"当前时间：{now:%Y-%m-%d %H:%M}\n"
            '如果信息不足或无法解析，返回 {"error": "原因"}。'
        )
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": text},
        ]

    def _chat(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMError(f"大模型请求失败：{exc}") from exc

        try:
            data = json.loads(raw)
            content = data["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("大模型返回格式不符合预期") from exc
        if not isinstance(content, str):
            raise LLMError("大模型返回格式不符合预期")
        return content

    @staticmethod
    def _extract_json(content: str) -> dict[str, object]:
        text = content.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else ""
            if text.rstrip().endswith("```"):
                text = text.rstrip()[:-3].rstrip()

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end <= start:
                raise LLMError("大模型返回的内容不是 JSON") from None
            try:
                data = json.loads(text[start : end + 1])
            except json.JSONDecodeError as exc:
                raise LLMError("大模型返回的内容不是 JSON") from exc

        if not isinstance(data, dict):
            raise LLMError("大模型返回格式不符合预期")
        return data

    @staticmethod
    def _to_parsed_event(data: dict[str, object]) -> ParsedEvent:
        if "error" in data:
            raise LLMError(str(data["error"]))

        title = str(data.get("title", "")).strip()
        if not title:
            raise LLMError("大模型没有返回事件标题")

        start_text = data.get("start")
        if not isinstance(start_text, str):
            raise LLMError("大模型没有返回开始时间")
        try:
            start = datetime.fromisoformat(start_text)
        except ValueError as exc:
            raise LLMError("大模型返回的开始时间格式不正确") from exc

        try:
            duration_minutes = int(data.get("duration_minutes", 60))
        except (TypeError, ValueError) as exc:
            raise LLMError("大模型返回的持续时间格式不正确") from exc
        if duration_minutes <= 0:
            raise LLMError("事件时长必须大于 0 分钟")

        return ParsedEvent(
            title=title,
            start=start,
            duration_minutes=duration_minutes,
        )
