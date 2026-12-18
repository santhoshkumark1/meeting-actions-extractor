# meeting-actions-extractor

Claude reads a meeting transcript and proposes action items: **task, owner, due date,
confidence, and the exact sentence from the transcript that supports it**. Every item is
checked against the transcript in code, then shown to a person. Only items the person
approves are written to a (mock) task tracker.

All companies, people and meetings in this repo are fictional.

## The design decision that matters most

**The model proposes, deterministic code verifies, and a human decides.** Claude must back
every item with a supporting quote. `validation.py` then checks that the quote really is in
the transcript (ignoring case, whitespace and curly quotes), that the owner is a listed
attendee, and that the due date is a real date on or after the meeting. Items that fail are
blocked and shown with their reasons. They never reach the reviewer's approve prompt.

This matters because the expensive failure in this product is not a missed item. It is a
confident, invented task assigned to a real colleague. A quote that can be checked turns
"trust the model" into a string search, and it gives the reviewer the evidence on screen,
so approving an item takes seconds.

The approval gate is enforced in code as well as in the UI. The tracker only accepts an
`ApprovedItem`, and an `ApprovedItem` can only be created by `review_items()`. There is no
code path from model output to the tracker that skips a human decision. The interactive
prompt is default-deny: anything other than `y` rejects, and end-of-input stops the review.

## Architecture

```mermaid
flowchart LR
    T[Transcript .txt<br/>header + dialogue] --> L[transcript.py<br/>parse + check header]
    L --> X{Extractor}
    X -->|online| C[ClaudeExtractor<br/>claude-opus-5-5<br/>JSON-schema output]
    X -->|--offline| F[FixtureExtractor<br/>data/fixtures/*.json]
    C --> P[parse_model_output]
    F --> P
    P --> V[validation.py<br/>quote in transcript?<br/>owner is attendee?<br/>valid due date?]
    V -->|rejected + reasons| B[Shown as blocked<br/>never written]
    V -->|accepted| R[review.py<br/>human approves each item]
    R -->|ApprovedItem only| K[(MockTaskTracker<br/>JSON file, idempotent)]
    V -.-> E[eval/run_eval.py<br/>vs data/labels]
```

| Module | Responsibility |
| --- | --- |
| `meeting_actions/transcript.py` | Load and check transcripts (`TITLE`, `DATE`, `ATTENDEES`, `---`, body) |
| `meeting_actions/extractor.py` | Prompt, output schema, Claude call, offline fixtures, error mapping |
| `meeting_actions/validation.py` | Grounding and field checks; collects every reason an item fails |
| `meeting_actions/review.py` | Human approval gate (`ApprovedItem` cannot be forged) |
| `meeting_actions/tracker.py` | Mock tracker with idempotency keys and atomic writes |
| `meeting_actions/evaluation.py` | Matching and metrics against labelled gold items |
| `eval/run_eval.py` | Eval script over all labelled transcripts |

### Claude call

`ClaudeExtractor` uses the official `anthropic` SDK with a zero-argument client, so
credentials come from `ANTHROPIC_API_KEY` or an `ant auth login` profile. It calls
`claude-opus-5-5` with:

- `output_config.format` set to a JSON schema, so the response is always parseable JSON in
  the expected shape;
- `effort: "medium"` (extraction from a short transcript doesn't need deep reasoning);
- server-side refusal fallback (`fallbacks="default"`), so a false-positive safety decline
  is retried on a fallback model in the same request;
- explicit handling of `refusal` and `max_tokens` stop reasons, and SDK errors (auth, rate
  limit, server error, network) turned into one `ExtractionError` with a readable message.

The prompt tells the model how to resolve relative dates against the meeting date
("Friday", "this week", "end of month"), to use `null` for vague timeframes, to give
reassigned tasks to whoever accepted them last, and to keep uncertain items at low
confidence instead of dropping them.

## How to run

Requires Python 3.11+ (tested on 3.11 and 3.13).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**Demo (offline, no API key).** This uses the fixtures and pipes in reviewer answers:

```bash
printf 'y\ny\nn\n' | python -m meeting_actions extract data/transcripts/03_kestrel_bay_it.txt --offline
python -m meeting_actions tasks          # list what was written to .tracker/tasks.json
```

Leave out the `printf ... |` part to approve or reject each item yourself.

**With Claude:**

```bash
ant auth login        # or: export ANTHROPIC_API_KEY=...
python -m meeting_actions extract data/transcripts/01_lumenvale_launch.txt
```

**Eval:**

```bash
python -m eval.run_eval --offline        # fixtures
python -m eval.run_eval                  # live Claude
python -m eval.run_eval --offline --min-f1 0.9   # exits 1 below the threshold (CI gate)
```

**Tests** (no network, no key):

```bash
python -m pytest
```

## Sample output

Demo run (offline):

```text
IT operations standup | Kestrel Bay Clinic (fictional) | 2026-11-10
Extractor: offline fixture

Blocked 1 item(s) that failed validation (never sent to tracker):
  - 'Renew the antivirus licenses': supporting quote does not appear in the transcript

3 candidate action item(s) for review:

  Task:       Rotate the shared Wi-Fi password
  Owner:      Ana Lima
  Due:        2026-11-11
  Confidence: 0.96
  Evidence:   "I'll rotate the shared Wi-Fi password by tomorrow."
  Create this task? [y]es / [n]o / [q]uit:
  ...

Approved 2 of 3.
  TASK-0680897a9e12 created: Rotate the shared Wi-Fi password -> Ana Lima (2026-11-11)
  TASK-83e05f7e541a created: Order replacement laptops for the front desk -> Ben Carter (2026-11-13)
```

Offline eval:

```text
transcript                    TP  FP  FN blocked due ok
01_lumenvale_launch            3   0   0       0   3/3
02_orchard_row_suppliers       3   0   0       0   3/3
03_kestrel_bay_it              3   0   0       1   2/3
04_tidewell_board              2   1   0       0   2/2

All grounded items:     precision 0.92  recall 1.00  F1 0.96  due-date accuracy 0.91
Confidence >= 0.50:     precision 1.00  recall 1.00  F1 1.00
Blocked by grounding check: 1
  extra:  Felix Moreno: Look into state grant options
```

These numbers measure the **pipeline on hand-written fixtures**, not Claude. The fixtures
are deliberately imperfect (an invented item, a guessed date, a tentative offer) so that
the validator, the confidence threshold and the eval each have something to catch. Run
`python -m eval.run_eval` with credentials to score the live model.

### Dataset

`data/transcripts/` has four short fictional meetings, and `data/labels/` has the gold
action items for each. They include the hard cases: relative dates, a task reassigned
mid-meeting, a declined request, work already finished, ideas with no owner, a tentative
"no promises" offer, and a vague "sometime next month".

The eval matches a predicted item to a gold item when the owner matches exactly and the
task text overlaps enough (token Jaccard ≥ 0.3, stopwords removed), one-to-one and greedy.
It reports precision, recall, F1, due-date accuracy on matched items, the number of items
the grounding check blocked, and precision/recall for items at or above the confidence
threshold.

## Production notes

**Deployment.** Run the extractor as a small stateless service behind the meeting
platform's "transcript ready" webhook. Put extraction on a queue so slow or rate-limited
calls retry without blocking. Show the review step where people already work (a chat
message with Approve/Reject buttons, or a panel in the tracker), and swap `MockTaskTracker`
for the real tracker API. The idempotency key (transcript + owner + task) keeps repeated
webhooks from creating duplicate tasks. Keep credentials in a secret manager, and treat
transcripts as sensitive data: decide on retention, and redact them in logs.

**Monitoring.**
- Grounding block rate (blocked ÷ proposed). A rise usually means a prompt or model change
  broke quoting.
- Reviewer approval rate, overall and by confidence bucket. This is the best live signal
  for precision and shows whether confidence scores are calibrated.
- Items reviewers edit or create by hand afterwards, as a proxy for recall.
- Refusals, fallbacks used, truncations, API errors, latency and token cost per transcript.
- Run `eval/run_eval.py --min-f1` in CI on every prompt or model change.

**Next steps.**
1. Let reviewers edit the owner or due date before approving, and log the edits as new
   labelled data.
2. Grow the labelled set with real (consented, redacted) transcripts and track live-model
   scores over time.
3. Handle long meetings: process the transcript in chunks and de-duplicate items across
   chunks.
4. Match owners by nickname or first name ("Sam" → "Sam Okafor") with a check that the
   match is unambiguous.
5. Use the tracker's user directory to confirm the owner exists before creating the task.
