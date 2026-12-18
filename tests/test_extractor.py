import json
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import pytest

from meeting_actions.extractor import (
    MODEL,
    OUTPUT_SCHEMA,
    ClaudeExtractor,
    ExtractionError,
    FixtureExtractor,
    parse_model_output,
    render_prompt,
)
from tests.conftest import DATA


class FakeClient:
    """Mimics client.beta.messages.create; records the call and returns or raises."""

    def __init__(self, response=None, error=None):
        self.calls = []
        self._response, self._error = response, error
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return self._response


def response(text=None, stop_reason="end_turn"):
    content = [SimpleNamespace(type="thinking", thinking="")]
    if text is not None:
        content.append(SimpleNamespace(type="text", text=text))
    return SimpleNamespace(stop_reason=stop_reason, content=content)


REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def test_parse_model_output_rejects_invalid_json():
    with pytest.raises(ExtractionError, match="invalid JSON"):
        parse_model_output("{not json")


@pytest.mark.parametrize("payload", ["[]", '{"items": []}', '{"action_items": "x"}'])
def test_parse_model_output_rejects_wrong_shape(payload):
    with pytest.raises(ExtractionError, match="action_items"):
        parse_model_output(payload)


def test_render_prompt_includes_date_weekday_and_attendees(transcript):
    prompt = render_prompt(transcript)
    assert "2026-09-14 (Monday)" in prompt
    assert "Priya Raman, Marcus Ode" in prompt
    assert transcript.body in prompt


def test_claude_extractor_sends_structured_request(transcript, raw_item):
    client = FakeClient(response(json.dumps({"action_items": [raw_item]})))
    items = ClaudeExtractor(client=client).extract(transcript)

    assert items == [raw_item]
    call = client.calls[0]
    assert call["model"] == MODEL == "claude-opus-5-5"
    assert call["output_config"]["format"] == {"type": "json_schema", "schema": OUTPUT_SCHEMA}
    assert call["fallbacks"] == "default"
    assert "thinking" not in call  # Opus 5.5 runs adaptive thinking by default


@pytest.mark.parametrize(
    "resp, message",
    [
        (response("{}", stop_reason="refusal"), "declined"),
        (response('{"action_items": [', stop_reason="max_tokens"), "truncated"),
        (response(None), "no text block"),
    ],
)
def test_claude_extractor_bad_responses(transcript, resp, message):
    with pytest.raises(ExtractionError, match=message):
        ClaudeExtractor(client=FakeClient(resp)).extract(transcript)


@pytest.mark.parametrize(
    "error, message",
    [
        (anthropic.APIConnectionError(request=REQUEST), "network error"),
        (
            anthropic.RateLimitError("slow down", response=httpx.Response(429, request=REQUEST), body=None),
            "rate limited",
        ),
        (
            anthropic.InternalServerError("boom", response=httpx.Response(500, request=REQUEST), body=None),
            "API error 500",
        ),
        (TypeError("Could not resolve authentication method"), "ant auth login"),
    ],
)
def test_claude_extractor_maps_api_errors(transcript, error, message):
    with pytest.raises(ExtractionError, match=message):
        ClaudeExtractor(client=FakeClient(error=error)).extract(transcript)


def test_fixture_extractor_reads_fixture():
    from meeting_actions.transcript import load_transcript

    t = load_transcript(DATA / "transcripts" / "01_lumenvale_launch.txt")
    items = FixtureExtractor(DATA / "fixtures").extract(t)
    assert [i["owner"] for i in items] == ["Marcus Ode", "Elena Voss", "Tomas Brandt"]


def test_fixture_extractor_missing_fixture(transcript, tmp_path):
    with pytest.raises(ExtractionError, match="no offline fixture"):
        FixtureExtractor(tmp_path).extract(transcript)
