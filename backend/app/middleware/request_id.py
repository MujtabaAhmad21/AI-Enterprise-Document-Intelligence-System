"""Request correlation middleware. OBS-002, OBS-011, API-G04.

Every response carries X-Request-ID, echoed from the request if a valid UUID was supplied,
otherwise generated. It is pushed into the logging context so every log line for this request
carries it without threading it through every function call.
"""

import re
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.logging import LogContext

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE
)
# W3C traceparent: version-traceid-spanid-flags
_TRACEPARENT_RE = re.compile(r"^[0-9a-f]{2}-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}$")

REQUEST_ID_HEADER = "X-Request-ID"


def _resolve_request_id(raw: str | None) -> str:
    if raw and _UUID_RE.match(raw):
        return raw.lower()
    return str(uuid.uuid4())


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = _resolve_request_id(request.headers.get(REQUEST_ID_HEADER))

        trace_id: str | None = None
        span_id: str | None = None
        traceparent = request.headers.get("traceparent")
        if traceparent and (match := _TRACEPARENT_RE.match(traceparent)):
            trace_id, span_id = match.group(1), match.group(2)

        request.state.request_id = request_id
        tokens = LogContext.set(request_id=request_id, trace_id=trace_id, span_id=span_id)
        try:
            response = await call_next(request)
        finally:
            LogContext.reset(tokens)

        response.headers[REQUEST_ID_HEADER] = request_id
        return response
