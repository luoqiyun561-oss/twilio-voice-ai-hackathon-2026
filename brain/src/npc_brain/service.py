from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from .backends import BrainBackend, chunk_text, create_backend
from .config import Settings
from .models import (
    ApiError,
    CallEndRequest,
    CallInterruptRequest,
    CallReplyRequest,
    CallStartRequest,
    CallerResetRequest,
    Delivery,
)
from .store import BrainStore


logger = logging.getLogger(__name__)
CONTRACT_VERSION = "1.1"


@dataclass
class ActiveTurn:
    turn_id: int
    user_text: str
    request_id: str
    delivery: Delivery
    end_call: bool = False
    generated_text: str = ""


@dataclass
class CompletedReply:
    turn_id: int
    text: str
    delivery: Delivery
    end_call: bool


@dataclass
class CallSession:
    call_id: str
    caller_key: str | None
    profile: dict[str, Any]
    next_turn_id: int = 1
    active: ActiveTurn | None = None
    closed: bool = False
    completed: dict[str, CompletedReply] = field(default_factory=dict)


def _fresh_profile(caller_key: str | None) -> dict[str, Any]:
    return {
        "version": 1,
        "caller_key": caller_key,
        "history": [],
        "calls_started": 0,
    }


class BrainService:
    """Implements the v1.1 Brain protocol over an in-process store and backend."""

    def __init__(self, settings: Settings, backend: BrainBackend | None = None) -> None:
        self.settings = settings
        self.backend = backend or create_backend(settings)
        self.store = BrainStore(settings.db_path)
        self.sessions: dict[str, CallSession] = {}
        self._lock = asyncio.Lock()

    def _load_profile(self, caller_key: str | None) -> dict[str, Any]:
        if caller_key is None:
            return _fresh_profile(None)
        data = self.store.load(caller_key)
        if data is None:
            return _fresh_profile(caller_key)
        data.setdefault("version", 1)
        data.setdefault("caller_key", caller_key)
        data.setdefault("history", [])
        data.setdefault("calls_started", 0)
        return data

    def _save(self, session: CallSession) -> None:
        if session.caller_key is not None:
            self.store.save(session.caller_key, session.profile)

    @staticmethod
    def _get_session(sessions: dict[str, CallSession], call_id: str) -> CallSession:
        session = sessions.get(call_id)
        if session is None:
            raise ApiError(404, "NOT_FOUND", f"Unknown call_id: {call_id}")
        return session

    @staticmethod
    def _check_caller(session: CallSession, caller_key: str | None) -> None:
        if session.caller_key != caller_key:
            raise ApiError(422, "UNPROCESSABLE", "caller_key does not match this call")

    @staticmethod
    def _append_history(
        session: CallSession,
        *,
        turn_id: int,
        role: str,
        text: str,
        request_id: str,
    ) -> None:
        session.profile["history"].append(
            {
                "call_id": session.call_id,
                "turn_id": turn_id,
                "role": role,
                "text": text,
                "request_id": request_id,
            }
        )

    @staticmethod
    def _history_has_turn(profile: dict[str, Any], call_id: str, turn_id: int) -> bool:
        return any(
            item.get("call_id") == call_id and item.get("turn_id") == turn_id
            for item in profile.get("history", [])
        )

    @staticmethod
    def _trim_last_assistant(
        profile: dict[str, Any],
        *,
        call_id: str,
        turn_id: int,
        spoken_text: str,
    ) -> bool:
        history = profile.get("history", [])
        for index in range(len(history) - 1, -1, -1):
            item = history[index]
            if (
                item.get("call_id") == call_id
                and item.get("turn_id") == turn_id
                and item.get("role") == "assistant"
            ):
                if spoken_text:
                    item["text"] = spoken_text
                else:
                    del history[index]
                return True
        return False

    @staticmethod
    def _reply_start(session: CallSession, active: ActiveTurn) -> dict[str, Any]:
        return {
            "type": "reply_start",
            "contract_version": CONTRACT_VERSION,
            "request_id": active.request_id,
            "call_id": session.call_id,
            "turn_id": active.turn_id,
            "delivery": active.delivery.model_dump(),
        }

    @staticmethod
    def _reply_end(session: CallSession, active: ActiveTurn) -> dict[str, Any]:
        return {
            "type": "reply_end",
            "contract_version": CONTRACT_VERSION,
            "request_id": active.request_id,
            "call_id": session.call_id,
            "turn_id": active.turn_id,
            "end_call": active.end_call,
        }

    async def _replay(self, session: CallSession, reply: CompletedReply, request_id: str) -> AsyncIterator[dict]:
        active = ActiveTurn(
            turn_id=reply.turn_id,
            user_text="",
            request_id=request_id,
            delivery=reply.delivery,
            end_call=reply.end_call,
        )
        yield self._reply_start(session, active)
        chunks = chunk_text(reply.text) or [reply.text]
        for index, chunk in enumerate(chunks):
            yield {
                "type": "text_delta",
                "text": chunk,
                "is_last": index == len(chunks) - 1,
            }
        yield self._reply_end(session, active)

    async def _stream_active(
        self,
        session: CallSession,
        active: ActiveTurn,
        *,
        opening: bool,
    ) -> AsyncIterator[dict]:
        yield self._reply_start(session, active)

        source: AsyncIterator[str]
        if opening:
            source = self.backend.stream_opening(session.profile)
        else:
            source = self.backend.stream_reply(session.profile, active.user_text)

        previous: str | None = None
        try:
            async for chunk in source:
                if session.active is not active:
                    return
                if not chunk:
                    continue
                active.generated_text += chunk
                if previous is not None:
                    yield {"type": "text_delta", "text": previous, "is_last": False}
                    if session.active is not active:
                        return
                previous = chunk

            if previous is None:
                previous = (
                    "You reached the night desk. Tell me what you remember."
                    if opening
                    else "I am still here. Go on."
                )
                active.generated_text += previous

            yield {"type": "text_delta", "text": previous, "is_last": True}
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Language backend failed for call %s", session.call_id)
            if session.active is active:
                session.active = None
            yield {
                "type": "error",
                "request_id": active.request_id,
                "error": {
                    "code": "UPSTREAM_UNAVAILABLE",
                    "message": "Language backend failed",
                    "retryable": True,
                },
            }
            return

        if session.active is not active:
            # An interrupt handler already committed the spoken portion.
            return

        if not opening:
            self._append_history(
                session,
                turn_id=active.turn_id,
                role="user",
                text=active.user_text,
                request_id=active.request_id,
            )
        self._append_history(
            session,
            turn_id=active.turn_id,
            role="assistant",
            text=active.generated_text,
            request_id=active.request_id,
        )
        session.active = None
        if not opening:
            session.next_turn_id = active.turn_id + 1
        session.completed[active.request_id] = CompletedReply(
            turn_id=active.turn_id,
            text=active.generated_text,
            delivery=active.delivery,
            end_call=active.end_call,
        )
        self._save(session)
        yield self._reply_end(session, active)

    async def start(self, request: CallStartRequest) -> AsyncIterator[dict]:
        async with self._lock:
            existing = self.sessions.get(request.call_id)
            if existing is not None:
                completed = existing.completed.get(request.request_id)
                if completed is not None and completed.turn_id == 0:
                    return self._replay(existing, completed, request.request_id)
                raise ApiError(422, "UNPROCESSABLE", "call_id is already in use")

            profile = self._load_profile(request.caller_key)
            delivery = self.backend.delivery_for(profile, "", opening=True)
            session = CallSession(
                call_id=request.call_id,
                caller_key=request.caller_key,
                profile=profile,
            )
            active = ActiveTurn(
                turn_id=0,
                user_text="",
                request_id=request.request_id,
                delivery=delivery,
            )
            session.active = active
            profile["calls_started"] = int(profile.get("calls_started", 0)) + 1
            self.sessions[session.call_id] = session

        async def events() -> AsyncIterator[dict]:
            async for event in self._stream_active(session, active, opening=True):
                yield event

        return events()

    async def reply(self, request: CallReplyRequest) -> AsyncIterator[dict]:
        async with self._lock:
            session = self._get_session(self.sessions, request.call_id)
            self._check_caller(session, request.caller_key)
            if session.closed:
                raise ApiError(422, "UNPROCESSABLE", "call is already closed")
            if request.request_id in session.completed:
                completed = session.completed[request.request_id]
                if completed.turn_id != request.turn_id:
                    raise ApiError(422, "UNPROCESSABLE", "request_id was used for a different turn")
                return self._replay(session, completed, request.request_id)
            if session.active is not None:
                raise ApiError(422, "UNPROCESSABLE", "another reply is already in progress")
            if request.turn_id != session.next_turn_id:
                raise ApiError(
                    422,
                    "UNPROCESSABLE",
                    f"expected turn_id {session.next_turn_id}",
                )

            delivery = self.backend.delivery_for(
                session.profile,
                request.user_text,
                opening=False,
            )
            active = ActiveTurn(
                turn_id=request.turn_id,
                user_text=request.user_text,
                request_id=request.request_id,
                delivery=delivery,
                end_call=self.backend.should_end_call(request.user_text),
            )
            session.active = active

        async def events() -> AsyncIterator[dict]:
            async for event in self._stream_active(session, active, opening=False):
                yield event

        return events()

    async def interrupt(self, request: CallInterruptRequest) -> None:
        async with self._lock:
            session = self._get_session(self.sessions, request.call_id)
            self._check_caller(session, request.caller_key)

            active = session.active
            if active is not None:
                if active.turn_id != request.turn_id:
                    raise ApiError(422, "UNPROCESSABLE", "a different turn is in progress")
                session.active = None
                if request.turn_id > 0:
                    self._append_history(
                        session,
                        turn_id=request.turn_id,
                        role="user",
                        text=active.user_text,
                        request_id=active.request_id,
                    )
                if request.spoken_text:
                    self._append_history(
                        session,
                        turn_id=request.turn_id,
                        role="assistant",
                        text=request.spoken_text,
                        request_id=active.request_id,
                    )
                if request.turn_id > 0:
                    session.next_turn_id = max(session.next_turn_id, request.turn_id + 1)
                self._save(session)
                return

            trimmed = self._trim_last_assistant(
                session.profile,
                call_id=request.call_id,
                turn_id=request.turn_id,
                spoken_text=request.spoken_text,
            )
            if trimmed:
                self._save(session)
                return
            if self._history_has_turn(session.profile, request.call_id, request.turn_id):
                # Duplicate interrupt after an earlier empty-spoken-text interrupt.
                return
            raise ApiError(422, "UNPROCESSABLE", "turn_id was not found for this call")

    async def end(self, request: CallEndRequest) -> None:
        async with self._lock:
            session = self._get_session(self.sessions, request.call_id)
            self._check_caller(session, request.caller_key)
            if session.closed:
                return
            # Any text still being generated was not confirmed as spoken; drop it.
            session.active = None
            session.closed = True
            self._save(session)

    async def reset(self, request: CallerResetRequest) -> None:
        async with self._lock:
            self.store.delete(request.caller_key)
            for session in self.sessions.values():
                if session.caller_key == request.caller_key:
                    session.profile = _fresh_profile(request.caller_key)
                    session.active = None
                    session.completed.clear()

    @staticmethod
    def ack(request: Any) -> dict[str, Any]:
        return {
            "contract_version": CONTRACT_VERSION,
            "ok": True,
            "request_id": request.request_id,
            "call_id": request.call_id,
        }
