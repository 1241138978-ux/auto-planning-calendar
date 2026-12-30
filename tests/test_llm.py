import json
import urllib.error
from datetime import datetime

import pytest

from auto_planning_calendar.llm import LLMError, LLMParser
from auto_planning_calendar.parser import ParsedEvent

NOW = datetime(2026, 12, 22, 10, 0)


def make_parser():
    return LLMParser(api_key="test-key")


def test_parse_event_text_from_llm_json(monkeypatch):
    parser = make_parser()
    monkeypatch.setattr(
        parser,
        "_chat",
        lambda messages: json.dumps(
            {
                "title": "项目组会",
                "start": "2026-12-23T15:00",
                "duration_minutes": 90,
            }
        ),
    )

    event = parser.parse_event_text("明天下午3点开项目组会一个半小时", NOW)

    assert event == ParsedEvent(
        title="项目组会",
        start=datetime(2026, 12, 23, 15, 0),
        duration_minutes=90,
    )


def test_parse_event_text_handles_code_fence_and_default_duration(monkeypatch):
    parser = make_parser()
    monkeypatch.setattr(
        parser,
        "_chat",
        lambda messages: '```json\n{"title": "会议", "start": "2026-12-25T10:00"}\n```',
    )

    event = parser.parse_event_text("周五上午十点开会", NOW)

    assert event.title == "会议"
    assert event.start == datetime(2026, 12, 25, 10, 0)
    assert event.duration_minutes == 60


def test_parse_event_text_requires_api_key():
    parser = LLMParser(api_key="")

    with pytest.raises(LLMError, match="APCAL_LLM_API_KEY"):
        parser.parse_event_text("明天下午3点开会", NOW)


def test_parse_event_text_rejects_empty_text():
    with pytest.raises(LLMError, match="不能为空"):
        make_parser().parse_event_text("   ", NOW)


def test_parse_event_text_finds_json_inside_explanation(monkeypatch):
    parser = make_parser()
    monkeypatch.setattr(
        parser,
        "_chat",
        lambda messages: (
            '解析结果如下：{"title": "会议", "start": "2026-12-25T10:00", '
            '"duration_minutes": 60} 希望有帮助。'
        ),
    )

    event = parser.parse_event_text("周五上午十点开会", NOW)

    assert event.title == "会议"


def test_parse_event_text_rejects_non_object_json(monkeypatch):
    parser = make_parser()
    monkeypatch.setattr(parser, "_chat", lambda messages: '["not", "an", "object"]')

    with pytest.raises(LLMError, match="格式"):
        parser.parse_event_text("周五上午十点开会", NOW)


def test_parse_event_text_rejects_invalid_json(monkeypatch):
    parser = make_parser()
    monkeypatch.setattr(parser, "_chat", lambda messages: "not json")

    with pytest.raises(LLMError, match="JSON"):
        parser.parse_event_text("明天下午3点开会", NOW)


def test_parse_event_text_reports_llm_error(monkeypatch):
    parser = make_parser()
    monkeypatch.setattr(
        parser,
        "_chat",
        lambda messages: json.dumps({"error": "无法确定时间"}),
    )

    with pytest.raises(LLMError, match="无法确定时间"):
        parser.parse_event_text("某天开会", NOW)


@pytest.mark.parametrize(
    "payload",
    [
        {"start": "2026-12-23T15:00"},
        {"title": "会议"},
        {"title": "会议", "start": "not-a-date"},
        {"title": "会议", "start": "2026-12-23T15:00", "duration_minutes": 0},
        {"title": "会议", "start": "2026-12-23T15:00", "duration_minutes": "abc"},
    ],
)
def test_parse_event_text_rejects_bad_fields(monkeypatch, payload):
    parser = make_parser()
    monkeypatch.setattr(parser, "_chat", lambda messages: json.dumps(payload))

    with pytest.raises(LLMError):
        parser.parse_event_text("明天下午3点开会", NOW)


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_chat_sends_openai_compatible_request(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        content = json.dumps(
            {
                "title": "会议",
                "start": "2026-12-25T10:00",
                "duration_minutes": 60,
            }
        )
        return FakeResponse(
            json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    parser = LLMParser(
        api_key="secret",
        base_url="https://llm.example.test/v1",
        model="test-model",
        timeout=5.0,
    )

    event = parser.parse_event_text("周五上午十点开会", NOW)

    request = captured["request"]
    assert event.title == "会议"
    assert request.full_url == "https://llm.example.test/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer secret"
    payload = json.loads(request.data.decode("utf-8"))
    assert payload["model"] == "test-model"
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1]["content"] == "周五上午十点开会"


def test_chat_reports_request_failure(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("network down")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    parser = make_parser()

    with pytest.raises(LLMError, match="请求失败"):
        parser.parse_event_text("明天下午3点开会", NOW)


def test_chat_rejects_unexpected_response(monkeypatch):
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda request, timeout: FakeResponse(b'{"error": "bad"}'),
    )
    parser = make_parser()

    with pytest.raises(LLMError, match="格式"):
        parser.parse_event_text("明天下午3点开会", NOW)


def test_chat_rejects_non_string_content(monkeypatch):
    body = json.dumps({"choices": [{"message": {"content": 123}}]}).encode("utf-8")
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda request, timeout: FakeResponse(body),
    )
    parser = make_parser()

    with pytest.raises(LLMError, match="格式"):
        parser.parse_event_text("明天下午3点开会", NOW)
