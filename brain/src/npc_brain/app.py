from __future__ import annotations

import json
import secrets
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings
from .models import (
    ApiError,
    CallEndRequest,
    CallInterruptRequest,
    CallReplyRequest,
    CallStartRequest,
    CallerResetRequest,
)
from .service import BrainService, CONTRACT_VERSION


def _encode_ndjson(events: AsyncIterator[dict[str, Any]]) -> AsyncIterator[bytes]:
    async def encoded() -> AsyncIterator[bytes]:
        async for event in events:
            line = json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
            yield line.encode("utf-8")

    return encoded()


def _streaming(events: AsyncIterator[dict[str, Any]]) -> StreamingResponse:
    return StreamingResponse(
        _encode_ndjson(events),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache"},
    )


def _error(code: str, message: str, *, retryable: bool = False) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "retryable": retryable}}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    service = BrainService(settings)
    app = FastAPI(title="NPC Character Brain", version="0.1.0")
    app.state.settings = settings
    app.state.service = service

    @app.middleware("http")
    async def bearer_auth(request: Request, call_next):
        if settings.internal_token and request.url.path.startswith("/v1.1/"):
            scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not secrets.compare_digest(
                supplied, settings.internal_token
            ):
                return JSONResponse(
                    status_code=401,
                    content=_error("UNAUTHORIZED", "Missing or invalid internal bearer token"),
                )
        return await call_next(request)

    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.payload())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        if errors:
            first = errors[0]
            location = ".".join(str(part) for part in first.get("loc", ()))
            message = f"Invalid request at {location}: {first.get('msg', 'validation error')}"
        else:
            message = "Invalid request"
        return JSONResponse(status_code=400, content=_error("BAD_REQUEST", message))

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            code = "NOT_FOUND"
        elif exc.status_code == 401:
            code = "UNAUTHORIZED"
        else:
            code = "BAD_REQUEST"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error(code, str(exc.detail)),
        )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "ok": True,
            "service": "npc-brain",
            "contract_version": CONTRACT_VERSION,
            "provider": settings.llm_provider,
        }

    @app.post("/v1.1/calls/start")
    async def call_start(request: CallStartRequest) -> StreamingResponse:
        return _streaming(await service.start(request))

    @app.post("/v1.1/calls/reply")
    async def call_reply(request: CallReplyRequest) -> StreamingResponse:
        return _streaming(await service.reply(request))

    @app.post("/v1.1/calls/interrupt")
    async def call_interrupt(request: CallInterruptRequest) -> dict[str, Any]:
        await service.interrupt(request)
        return service.ack(request)

    @app.post("/v1.1/calls/end")
    async def call_end(request: CallEndRequest) -> dict[str, Any]:
        await service.end(request)
        return service.ack(request)

    @app.post("/v1.1/callers/reset")
    async def caller_reset(request: CallerResetRequest) -> dict[str, Any]:
        await service.reset(request)
        return service.ack(request)

    return app
