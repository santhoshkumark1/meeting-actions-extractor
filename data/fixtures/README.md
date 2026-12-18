# Offline fixtures

These are **hand-written stand-ins** for Claude's JSON output, one per transcript,
so the demo, tests and eval run without an API key. They are not recorded model
responses. Each file goes through exactly the same parsing and validation code as
a live response.

Some are deliberately imperfect so the safety checks have something to catch:

- `03_kestrel_bay_it.json` includes an invented item whose quote does not appear in
  the transcript (the grounding check rejects it) and a guessed due date for a
  vague "sometime next month".
- `04_tidewell_board.json` includes a tentative commitment at low confidence.
