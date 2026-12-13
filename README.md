# Kestrova Bank · Invoice Advance Desk

Local presentation build. All counterparties and documents are fictional. No payments, account updates or external sign-off.

[Presentation script](DEMO.md) · [Docker deployment](DEPLOY.md) · [Requirements](REQUIREMENTS.md) · [Policy decisions](ASSUMPTIONS.md)

## New cases

New Case opens a blank intake. Choose a sample or drag in up to 20 PDF and PNG files (20 MB total) from one fictional application. Include the application and at least one invoice. The built-in layouts use template parsing. Unfamiliar layouts use model-selected field quotes, verified against numbered PDF or OCR lines. The Live action sends text and scans to the selected model. The Copilot uses Bailian. Refresh returns to the blank page. Select a completed run in Session History to resume its latest approval state in this browser. Uploaded originals remain under the isolated .data/uploads directory. The recorded sample workspace remains separate from live history.

## Three-minute walkthrough

1. Open [the desk](http://127.0.0.1:8867/). Choose CASE-002 under Load sample case, then Run Agent Team. Alternatively choose Recorded cases for the saved Bailian results. Start as Aisha. Expand NT-24019, show both delivery notes and explain 27,000 / 30,000 kg. Ask Copilot “Why is the advance below the requested amount?” if the Bailian service is running.
2. Under Policy switch to Strict to show $99,000 and the blocker. Switch back to Example for $174,000. Under Findings enter “Both delivery notes checked. Accept financing on 90% shipped.” and acknowledge T06. Submit to L1.
3. Switch to Dana in the top right, approve, open Audit and export JSON. Switch back to Aisha. Reset case restores the original sample.
4. Select CASE-005. Show the missing invoice, missing transport and discrepancy between $32,050 printed and $30,250 recomputed. Open the original PNG in Evidence.
5. Optional live run on CASE-001. Choose Qwen or GPT Astra, then Run live. This sends the selected fictional case to that model. Budget for inference latency. The recorded experience and deterministic recalculations work without a model connection.

CASE-001/002 start on Standard. CASE-003/004/005 start on Full Policy. All use Example calculation by default. The initial five JSON exports are under results/. Recordings include source fields, actual model tool responses, timing and calculated results. Switching identity simulates roles only. This build should remain on localhost.

## Run locally

Use Python 3.11+, Node 22+, PostgreSQL, Poppler and Tesseract with English data. Install API dependencies with `uv sync --no-dev`. In web/ run `npm ci && npm run build -- --outDir dist-review`. Use a dedicated database and set DEV_DATABASE_URL for a new machine. The API creates four demo tables on startup. This workspace also supports the existing project-local PostgreSQL socket in .data on port 55438.

From invoice-advance-next/ start the API with `python -m uvicorn api.main:app --host 127.0.0.1 --port 8867` in the prepared Python environment. If the workspace-local instance is stopped, start it first with the following command.

```sh
pg_ctl -D .data/pg -l "$PWD/.data/db.log" -o "-k $PWD/.data -c listen_addresses='' -p 55438" start
```

Optional inference services, in separate terminals from agent/. Run `npm ci` for local Pi. Cloud requests use Node fetch directly and do not need a Pi login.

```sh
IA_RUNTIME=local IA_AGENT_PORT=4480 node server.mjs
```

```sh
: "${DASHSCOPE_API_KEY:?Set DASHSCOPE_API_KEY before starting the cloud agent}"
DASHSCOPE_API_KEY="$DASHSCOPE_API_KEY" IA_RUNTIME=cloud node server.mjs
```

The Copilot uses the Bailian service. Run live selects the document and recommendation provider. Each call can incur charges. No secrets are stored in the recordings.

## Verification

Use development dependencies and a dedicated local PostgreSQL database. Run `python -m pytest -q tests/test_desk.py tests/test_lower.py tests/test_review.py`. Run `python tests/review_browser.py` and `python tests/commands_browser.py` with the desk on localhost:8867 and Playwright Chromium installed. Live tests in new_case.py and run_progress.py send the fictional inputs to the model services.

The results directory holds the five baseline outputs. The recordings directory contains immutable demo fixtures. To refresh the recorded events after a deliberate model change, run `python -m api.record` with the Bailian service running. This consumes quota and checks the computed result against the baseline before replacing each recording.

## Scope

This is a local prototype. Document indexing, trade, risk and compliance specialist calls and the officer handoff use narrowly scoped model tools. Rule hits select the specialists. Investigation citations are checked against the supplied sources. The recommendations cannot execute an approval. Natural-language interpretation supplements exact commands. The actual calculations and role checks run on the API.

Scanned PDF pages without a text layer and standalone PNGs use English OCR. Only exact local matches are highlighted. Ambiguous evidence can remain page-level. Test coverage includes a rearranged two-page invoice and a rasterized copy, not every supplier format. Playback uses recorded agent events, with human actions listed separately in the audit. Roles are simulated. There is no production authentication, real payment execution or public cloud deployment.

## Evidence, recovery and conversation

Open an invoice and select its delivery note, or expand a field in Evidence. Source opens beside the case. Use the selector, page and zoom controls, and Escape. The highlighted text always refers to the original, even after a correction.

The desk stores inputs and completed classification, per-file extraction, calculation, investigation and recommendation checkpoints in the database or local volume. Refresh New Case in the same browser and use Resume run. An active run is locked. A disconnected run that finished can be reopened. Input or reference data changes require a fresh run. A failed incomplete stage can incur another inference charge. The browser uses local storage for run IDs. Clearing it removes these shortcuts. Chat turns stay in memory per case until page refresh.

Run the focused tests with `python -m pytest tests/test_next.py tests/test_stretch.py -q`. The interruption test exits a disposable worker after extraction. To exercise the live layout check use `PYTHONPATH=. python tests/variants.py`. It sends two fictional invoice variants to the configured model. The live recovery UI test is `PYTHONPATH=. python tests/recover_browser.py`. Never place real financial documents in this demo.
