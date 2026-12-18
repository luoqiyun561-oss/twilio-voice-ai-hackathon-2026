from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from npc_brain.app import create_app
from npc_brain.backends import GeminiBackend, PlaceholderBackend, create_backend
from npc_brain.config import DEFAULT_PERSONA_PATH, Settings
from npc_brain.models import (
    ApiError,
    CallInterruptRequest,
    CallReplyRequest,
    CallStartRequest,
)
from npc_brain.service import BrainService

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT_ROOT = REPO_ROOT / "contracts" / "v1.1"
CALLER_KEY = "a" * 64
STREAM_VALIDATOR = Draft202012Validator(
    json.loads((CONTRACT_ROOT / "stream-events.schema.json").read_text(encoding="utf-8"))
)
ACK_VALIDATOR = Draft202012Validator(
    json.loads((CONTRACT_ROOT / "ack.schema.json").read_text(encoding="utf-8"))
)
ERROR_VALIDATOR = Draft202012Validator(
    json.loads((CONTRACT_ROOT / "error.schema.json").read_text(encoding="utf-8"))
)


def start_payload(
    *,
    request_id: str = "req-start-1",
    call_id: str = "CA-test-0001",
    caller_key: str | None = CALLER_KEY,
) -> dict:
    return {
        "action": "call_start",
        "contract_version": "1.1",
        "request_id": request_id,
        "call_id": call_id,
        "caller_key": caller_key,
        "locale": "en-US",
    }


def reply_payload(
    *,
    request_id: str = "req-reply-1",
    call_id: str = "CA-test-0001",
    caller_key: str | None = CALLER_KEY,
    turn_id: int = 1,
    user_text: str = "I need help.",
) -> dict:
    return {
        "action": "call_reply",
        "contract_version": "1.1",
        "request_id": request_id,
        "call_id": call_id,
        "caller_key": caller_key,
        "turn_id": turn_id,
        "user_text": user_text,
    }


def parse_stream(response) -> tuple[list[dict], str]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    for event in events:
        STREAM_VALIDATOR.validate(event)
    assert events[0]["type"] == "reply_start"
    assert events[-1]["type"] == "reply_end"
    assert sum(
        1 for event in events if event["type"] == "text_delta" and event["is_last"]
    ) == 1
    text = "".join(
        event["text"] for event in events if event["type"] == "text_delta"
    )
    return events, text


def post_ack(client: TestClient, path: str, payload: dict) -> dict:
    response = client.post(path, json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    ACK_VALIDATOR.validate(body)
    return body


def test_start_reply_end_streams_match_contract(client: TestClient) -> None:
    events, opening = parse_stream(
        client.post("/v1.1/calls/start", json=start_payload())
    )
    assert events[0]["turn_id"] == 0
    assert events[0]["delivery"]["emotion"] == "wary"
    assert "night desk" in opening
    assert events[-1]["end_call"] is False

    events, reply = parse_stream(
        client.post("/v1.1/calls/reply", json=reply_payload())
    )
    assert events[0]["turn_id"] == 1
    assert events[0]["delivery"]["emotion"] == "urgent"
    assert "I hear you" in reply
    assert events[-1]["end_call"] is False

    post_ack(
        client,
        "/v1.1/calls/end",
        {
            "action": "call_end",
            "contract_version": "1.1",
            "request_id": "req-end-1",
            "call_id": "CA-test-0001",
            "caller_key": CALLER_KEY,
            "reason": "caller_hangup",
            "duration_ms": 1000,
        },
    )


def test_duplicate_reply_request_replays_without_duplicate_history(
    client: TestClient, settings: Settings
) -> None:
    parse_stream(client.post("/v1.1/calls/start", json=start_payload()))
    first_events, first_text = parse_stream(
        client.post("/v1.1/calls/reply", json=reply_payload())
    )
    second_events, second_text = parse_stream(
        client.post("/v1.1/calls/reply", json=reply_payload())
    )
    assert first_text == second_text
    assert first_events[0]["delivery"] == second_events[0]["delivery"]

    with sqlite3.connect(settings.db_path) as conn:
        row = conn.execute(
            "SELECT state_json FROM callers WHERE caller_key = ?", (CALLER_KEY,)
        ).fetchone()
    history = json.loads(row[0])["history"]
    assert sum(
        1
        for item in history
        if item["call_id"] == "CA-test-0001"
        and item["turn_id"] == 1
        and item["role"] == "assistant"
    ) == 1


def test_interrupt_after_stream_trims_spoken_memory(
    client: TestClient, settings: Settings
) -> None:
    parse_stream(client.post("/v1.1/calls/start", json=start_payload()))
    _, full_reply = parse_stream(
        client.post("/v1.1/calls/reply", json=reply_payload())
    )
    spoken = "I hear you."
    assert full_reply.startswith(spoken)
    post_ack(
        client,
        "/v1.1/calls/interrupt",
        {
            "action": "call_interrupt",
            "contract_version": "1.1",
            "request_id": "req-interrupt-1",
            "call_id": "CA-test-0001",
            "caller_key": CALLER_KEY,
            "turn_id": 1,
            "spoken_text": spoken,
            "spoken_duration_ms": 800,
        },
    )

    with sqlite3.connect(settings.db_path) as conn:
        row = conn.execute(
            "SELECT state_json FROM callers WHERE caller_key = ?", (CALLER_KEY,)
        ).fetchone()
    history = json.loads(row[0])["history"]
    assistants = [
        item
        for item in history
        if item["call_id"] == "CA-test-0001"
        and item["turn_id"] == 1
        and item["role"] == "assistant"
    ]
    assert len(assistants) == 1
    assert assistants[0]["text"] == spoken


def test_resume_across_calls_and_reset(client: TestClient) -> None:
    parse_stream(client.post("/v1.1/calls/start", json=start_payload()))
    post_ack(
        client,
        "/v1.1/calls/end",
        {
            "action": "call_end",
            "contract_version": "1.1",
            "request_id": "req-end-1",
            "call_id": "CA-test-0001",
            "caller_key": CALLER_KEY,
            "reason": "caller_hangup",
        },
    )
    _, returning_opening = parse_stream(
        client.post(
            "/v1.1/calls/start",
            json=start_payload(request_id="req-start-2", call_id="CA-test-0002"),
        )
    )
    assert "called back" in returning_opening

    post_ack(
        client,
        "/v1.1/callers/reset",
        {
            "action": "caller_reset",
            "contract_version": "1.1",
            "request_id": "req-reset-1",
            "call_id": "CA-test-0002",
            "caller_key": CALLER_KEY,
        },
    )
    _, reset_opening = parse_stream(
        client.post(
            "/v1.1/calls/start",
            json=start_payload(request_id="req-start-3", call_id="CA-test-0003"),
        )
    )
    assert "night desk" in reset_opening


def test_active_opening_can_be_interrupted_and_next_turn_still_works(
    settings: Settings,
) -> None:
    async def scenario() -> None:
        service = BrainService(settings)
        stream = await service.start(
            CallStartRequest(**start_payload(request_id="req-start-async"))
        )
        first = await anext(stream)
        assert first["type"] == "reply_start"
        await stream.aclose()

        await service.interrupt(
            CallInterruptRequest(
                action="call_interrupt",
                contract_version="1.1",
                request_id="req-interrupt-opening",
                call_id="CA-test-0001",
                caller_key=CALLER_KEY,
                turn_id=0,
                spoken_text="",
            )
        )
        reply_stream = await service.reply(
            CallReplyRequest(**reply_payload(request_id="req-reply-after-opening"))
        )
        events = [event async for event in reply_stream]
        assert events[0]["type"] == "reply_start"
        assert events[0]["turn_id"] == 1
        assert events[-1]["type"] == "reply_end"

    asyncio.run(scenario())


def test_validation_errors_use_contract_error_shape(client: TestClient) -> None:
    response = client.post(
        "/v1.1/calls/start",
        json={"action": "call_start", "contract_version": "1.1"},
    )
    assert response.status_code == 400
    ERROR_VALIDATOR.validate(response.json())
    assert response.json()["error"]["code"] == "BAD_REQUEST"

    response = client.post(
        "/v1.1/callers/reset",
        json={
            "action": "caller_reset",
            "contract_version": "1.1",
            "request_id": "req-reset-null",
            "call_id": "CA-test-0001",
            "caller_key": None,
        },
    )
    assert response.status_code == 400
    ERROR_VALIDATOR.validate(response.json())


def test_wrong_turn_and_unknown_call_errors(client: TestClient) -> None:
    parse_stream(client.post("/v1.1/calls/start", json=start_payload()))
    response = client.post(
        "/v1.1/calls/reply",
        json=reply_payload(turn_id=7, request_id="req-wrong-turn"),
    )
    assert response.status_code == 422
    ERROR_VALIDATOR.validate(response.json())
    assert response.json()["error"]["code"] == "UNPROCESSABLE"

    response = client.post(
        "/v1.1/calls/reply",
        json=reply_payload(call_id="CA-does-not-exist"),
    )
    assert response.status_code == 404
    ERROR_VALIDATOR.validate(response.json())
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_bearer_auth_when_configured(settings: Settings) -> None:
    protected_settings = Settings(
        db_path=settings.db_path,
        llm_provider="placeholder",
        internal_token="test-internal-token",
        persona_path=DEFAULT_PERSONA_PATH,
    )
    with TestClient(create_app(protected_settings)) as client:
        response = client.post("/v1.1/calls/start", json=start_payload())
        assert response.status_code == 401
        ERROR_VALIDATOR.validate(response.json())
        assert response.json()["error"]["code"] == "UNAUTHORIZED"

        response = client.post(
            "/v1.1/calls/start",
            json=start_payload(),
            headers={"Authorization": "Bearer test-internal-token"},
        )
        assert response.status_code == 200
        parse_stream(response)


def test_call_end_is_idempotent(client: TestClient) -> None:
    parse_stream(client.post("/v1.1/calls/start", json=start_payload()))
    end_payload = {
        "action": "call_end",
        "contract_version": "1.1",
        "request_id": "req-end-idempotent",
        "call_id": "CA-test-0001",
        "caller_key": CALLER_KEY,
        "reason": "caller_hangup",
    }
    post_ack(client, "/v1.1/calls/end", end_payload)
    post_ack(client, "/v1.1/calls/end", end_payload)


def test_gemini_factory_requires_key(settings: Settings) -> None:
    gemini_settings = Settings(
        db_path=settings.db_path,
        llm_provider="gemini",
        gemini_api_key=None,
        persona_path=DEFAULT_PERSONA_PATH,
    )
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        create_backend(gemini_settings)


def test_gemini_backend_streams_text_with_injected_client() -> None:
    class FakeModels:
        async def generate_content_stream(self, **_kwargs):
            class Response:
                def __init__(self, text: str) -> None:
                    self.text = text

            yield Response("Hello from ")
            yield Response("Gemini.")

    class FakeAio:
        models = FakeModels()

    class FakeClient:
        aio = FakeAio()

    backend = GeminiBackend(
        model="fake-model",
        system_prompt="Stay in character.",
        client=FakeClient(),
    )
    assert isinstance(backend, GeminiBackend)
    assert isinstance(PlaceholderBackend(), PlaceholderBackend)

    async def collect() -> str:
        return "".join(
            [chunk async for chunk in backend.stream_reply({"history": []}, "Hello?")]
        )

    assert asyncio.run(collect()) == "Hello from Gemini."
