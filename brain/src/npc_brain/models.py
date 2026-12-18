from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Emotion = Literal[
    "neutral",
    "calm",
    "warm",
    "playful",
    "curious",
    "hopeful",
    "wary",
    "tense",
    "afraid",
    "sad",
    "angry",
    "urgent",
]
Pace = Literal["slow", "normal", "fast"]
Nonverbal = Literal["sigh", "laugh", "gasp", "whisper", "pause"]
EndReason = Literal[
    "caller_hangup",
    "assistant_end",
    "runtime_end",
    "timeout",
    "error",
    "unknown",
]

CALLER_KEY_PATTERN = r"^[a-f0-9]{64}$"


class Delivery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    emotion: Emotion
    pace: Pace
    nonverbals: list[Nonverbal] = Field(default_factory=list)


class CallStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["call_start"]
    contract_version: Literal["1.1"]
    request_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)
    caller_key: str | None = Field(pattern=CALLER_KEY_PATTERN)
    locale: str | None = Field(default=None, min_length=2)


class CallReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["call_reply"]
    contract_version: Literal["1.1"]
    request_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)
    caller_key: str | None = Field(pattern=CALLER_KEY_PATTERN)
    turn_id: int = Field(ge=1)
    user_text: str = Field(min_length=1)


class CallInterruptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["call_interrupt"]
    contract_version: Literal["1.1"]
    request_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)
    caller_key: str | None = Field(pattern=CALLER_KEY_PATTERN)
    turn_id: int = Field(ge=0)
    spoken_text: str
    spoken_duration_ms: int | None = Field(default=None, ge=0)


class CallEndRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["call_end"]
    contract_version: Literal["1.1"]
    request_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)
    caller_key: str | None = Field(pattern=CALLER_KEY_PATTERN)
    reason: EndReason
    duration_ms: int | None = Field(default=None, ge=0)


class CallerResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["caller_reset"]
    contract_version: Literal["1.1"]
    request_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)
    caller_key: str = Field(pattern=CALLER_KEY_PATTERN)


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retryable = retryable

    def payload(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "retryable": self.retryable,
            }
        }
