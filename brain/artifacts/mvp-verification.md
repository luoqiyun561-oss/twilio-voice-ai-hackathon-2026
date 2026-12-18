# Brain placeholder MVP — verification

Date: 2026-12-18

## Automated tests

Command (from `brain/`):

```powershell
python -W ignore -m pytest -q
```

Result: **11 passed**

Covered:

- v1.1 contract event shapes and NDJSON ordering for start/reply streams
- duplicate reply request replay without duplicate history
- post-stream interrupt trimming the assistant memory to `spoken_text`
- opening interruption at `turn_id=0` followed by a valid next turn
- cross-call memory resume and `callers/reset`
- validation errors, unknown call, wrong `turn_id`, bearer auth
- idempotent `calls/end`
- Gemini backend missing-key error and injected-client text streaming

## Real HTTP smoke test

Started `python -m npc_brain` with the placeholder backend on `127.0.0.1:8791`:

- `GET /health` → `{"ok":true,"service":"npc-brain","contract_version":"1.1","provider":"placeholder"}`
- `POST /v1.1/calls/start` → 200, `application/x-ndjson`, 12 NDJSON lines
- `POST /v1.1/calls/reply` → 200, 17 NDJSON lines
- `POST /v1.1/calls/end` → 200, ack `{"contract_version":"1.1","ok":true,...}`

## Not verified yet

- Live Gemini API call (no API key configured in this environment); the Gemini adapter was exercised with an injected fake client.
- Real Twilio call / Voice Runtime integration (Twilio signup verification is blocked).
- Final character, story, LLM-driven `delivery`, and `end_call` policy.
