"""Turn a transcript into raw candidate action items.

Two interchangeable extractors share one output contract (a JSON object with an
``action_items`` list) and one parser:

* ``ClaudeExtractor`` calls the Claude API with a JSON-schema constrained output.
* ``FixtureExtractor`` reads a canned response from disk, so everything runs offline.

Neither extractor trusts its output. ``validation.validate_items`` does that.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

import anthropic

from .models import Transcript

MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_PROMPT = """\
You extract action items from meeting transcripts for a task tracker.

An action item is a firm commitment by a named attendee to do a specific piece of work.
Include it only if someone clearly took ownership ("I'll...", or accepted an assignment).
Exclude: work already finished, ideas with no owner, requests that were declined, and
tentative offers ("I might", "no promises"). If you are unsure, include it with a low
confidence score rather than dropping it; a human reviews every item.
If a task is reassigned during the meeting, the owner is the person who accepted it last.

For each item return:
- task: a short imperative description.
- owner: the attendee's full name, exactly as written in the ATTENDEES list.
- due_date: YYYY-MM-DD resolved against the meeting date (e.g. "Friday" means the next
  Friday on or after the meeting; "this week" means that week's Friday; "end of month"
  means the month's last day). Use null when no date was given or it is vague
  ("sometime next month", "soon").
- confidence: 0.0 to 1.0, how sure you are this is a real, firm commitment.
- quote: the single transcript sentence that supports the item, copied character for
  character without the timestamp or speaker name. Never paraphrase the quote.

Return an empty list if there are no action items."""

OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "task": {"type": "string"},
                    "owner": {"type": "string"},
                    "due_date": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "confidence": {"type": "number"},
                    "quote": {"type": "string"},
                },
                "required": ["task", "owner", "due_date", "confidence", "quote"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["action_items"],
    "additionalProperties": False,
}


class ExtractionError(RuntimeError):
    """The extractor could not produce a usable response."""


class Extractor(Protocol):
    def extract(self, transcript: Transcript) -> list[dict[str, Any]]: ...


def render_prompt(transcript: Transcript) -> str:
    return (
        f"MEETING: {transcript.title}\n"
        f"MEETING DATE: {transcript.meeting_date.isoformat()} "
        f"({transcript.meeting_date.strftime('%A')})\n"
        f"ATTENDEES: {', '.join(transcript.attendees)}\n\n"
        f"<transcript>\n{transcript.body}\n</transcript>"
    )


def parse_model_output(text: str) -> list[dict[str, Any]]:
    """Parse the extractor's JSON text into a list of raw item dicts.

    Only the envelope is checked here; per-item checks live in validation.py so that
    one bad item is rejected on its own instead of failing the whole transcript.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ExtractionError(f"extractor returned invalid JSON: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("action_items"), list):
        raise ExtractionError("extractor output must be an object with an 'action_items' list")
    return data["action_items"]


class ClaudeExtractor:
    """Calls Claude with structured outputs. The client is injectable for tests."""

    def __init__(self, client: Any | None = None, model: str = MODEL) -> None:
        self._client = client
        self.model = model

    def _get_client(self) -> Any:
        if self._client is None:
            # Zero-arg client: reads ANTHROPIC_API_KEY or an `ant auth login` profile.
            self._client = anthropic.Anthropic()
        return self._client

    def _call(self, transcript: Transcript) -> Any:
        return self._get_client().beta.messages.create(
            model=self.model,
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",  # if a safety classifier declines, the API retries on a fallback model
            system=SYSTEM_PROMPT,
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
            },
            messages=[{"role": "user", "content": render_prompt(transcript)}],
        )

    def extract(self, transcript: Transcript) -> list[dict[str, Any]]:
        try:
            response = self._call(transcript)
        except anthropic.AuthenticationError as exc:
            raise ExtractionError(f"Claude rejected the credentials: {exc.message}") from exc
        except anthropic.RateLimitError as exc:
            raise ExtractionError("rate limited by the Claude API after retries; try later") from exc
        except anthropic.APIStatusError as exc:
            raise ExtractionError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise ExtractionError("could not reach the Claude API (network error)") from exc
        except TypeError as exc:
            # The SDK raises TypeError when it finds no credentials at all.
            raise ExtractionError(
                f"{exc}. Run `ant auth login` or set ANTHROPIC_API_KEY, or use --offline."
            ) from exc

        if response.stop_reason == "refusal":
            raise ExtractionError(f"model declined to process {transcript.transcript_id}")
        if response.stop_reason == "max_tokens":
            raise ExtractionError(f"response for {transcript.transcript_id} was truncated")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise ExtractionError("response contained no text block")
        return parse_model_output(text)


class FixtureExtractor:
    """Offline extractor: returns data/fixtures/<transcript_id>.json verbatim."""

    def __init__(self, fixtures_dir: str | Path) -> None:
        self.fixtures_dir = Path(fixtures_dir)

    def extract(self, transcript: Transcript) -> list[dict[str, Any]]:
        path = self.fixtures_dir / f"{transcript.transcript_id}.json"
        if not path.exists():
            raise ExtractionError(
                f"no offline fixture for {transcript.transcript_id!r} (expected {path}); "
                "run without --offline to call Claude"
            )
        return parse_model_output(path.read_text(encoding="utf-8"))
