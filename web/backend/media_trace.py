"""Request correlation for photo uploads, deliveries and approved ZIPs."""

import json
import logging
import re
from dataclasses import dataclass, field
from time import monotonic
from uuid import uuid4

from starlette.datastructures import MutableHeaders

logger = logging.getLogger("uvicorn.error.ppadeon.media")
ZIP_PATH = re.compile(r"/api/jobs/[^/]+/approved-photos\.zip")


@dataclass
class MediaTrace:
    operation: str
    request_id: str = field(default_factory=lambda: uuid4().hex)
    stage: str = "request_validation"
    project_id: int | None = None
    photo_id: str | None = None
    cut_index: int | None = None
    cut_id: str | None = None
    cut_version: int | None = None
    revision: int | None = None
    photo_links: list[dict] = field(default_factory=list)
    recovery: str | None = None

    def log_checkpoint(self):
        logger.info("%s", json.dumps({
            "event": "media_checkpoint",
            "request_id": self.request_id,
            "operation": self.operation,
            "stage": self.stage,
            "project_id": self.project_id,
            "photo_id": self.photo_id,
        }))

    def select_cut(self, doc, index, photo_id=None, version=None):
        self.cut_index = index
        self.photo_id = photo_id
        self.cut_version = version
        details = doc.get("cutDetails") or []
        cut_id = details[index].get("id") if index < len(details) else None
        self.cut_id = cut_id if isinstance(cut_id, str) and re.fullmatch(r"[0-9a-f]{16}", cut_id) else None

    def clear_cut(self):
        self.cut_index = self.cut_id = self.photo_id = self.cut_version = None


def request_trace(request, operation):
    trace = getattr(request.state, "media_trace", None)
    if trace is None:
        trace = request.state.media_trace = MediaTrace(operation)
    trace.operation = operation
    return trace


class MediaTraceMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        method, path = scope["method"], scope["path"].rstrip("/")
        if method == "POST" and path == "/api/upload":
            operation = "photo_upload"
        elif method == "POST" and path == "/api/job":
            operation = "project_request"
        elif method == "GET" and ZIP_PATH.fullmatch(path):
            operation = "approved_zip"
        else:
            return await self.app(scope, receive, send)

        trace = MediaTrace(operation)
        scope.setdefault("state", {})["media_trace"] = trace
        started = monotonic()
        status = None
        finished = disconnected = False
        body_bytes = 0
        error_type = None

        async def traced_receive():
            nonlocal disconnected
            event = await receive()
            if event["type"] == "http.disconnect" and not finished:
                disconnected = True
            return event

        async def traced_send(message):
            nonlocal status, body_bytes, finished
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = trace.request_id
            await send(message)
            if message["type"] == "http.response.body":
                body_bytes += len(message.get("body", b""))
                finished = not message.get("more_body", False)

        try:
            await self.app(scope, traced_receive, traced_send)
        except BaseException as exc:
            error_type = type(exc).__name__
            raise
        finally:
            if trace.operation != "project_request":
                log_result(
                    trace, status, started, finished, disconnected, body_bytes, error_type,
                )


def log_result(trace, status, started, finished, disconnected, body_bytes, error_type):
    zip_transfer = trace.operation == "approved_zip" and status == 200
    if zip_transfer:
        outcome = "sent" if finished and not disconnected and not error_type else "interrupted"
    elif error_type or status is None or status >= 400:
        outcome = "failed"
    elif trace.recovery == "commit_confirmed":
        outcome = "recovered"
    elif trace.recovery == "idempotent_replay":
        outcome = "replayed"
    else:
        outcome = "ok"
    fields = {
        "event": "media_request",
        "request_id": trace.request_id,
        "operation": trace.operation,
        "stage": "zip_stream" if zip_transfer else trace.stage,
        "outcome": outcome,
        "status": status if status is not None else (500 if error_type else None),
        "duration_ms": round((monotonic() - started) * 1000),
        "project_id": trace.project_id,
        "photo_id": trace.photo_id,
        "cut_index": trace.cut_index,
        "cut_id": trace.cut_id,
        "cut_version": trace.cut_version,
        "revision": trace.revision,
        "photo_links": trace.photo_links or None,
        "recovery": trace.recovery,
        "error_type": error_type,
        "body_bytes_sent": body_bytes if zip_transfer else None,
    }
    level = logging.WARNING if outcome in {"failed", "interrupted"} else logging.INFO
    logger.log(level, "%s", json.dumps({k: v for k, v in fields.items() if v is not None}))
