"""Security response headers. SEC-009.

CSP is the frontend's responsibility (SEC-009 names it as `frontend: default-src 'self'`) —
this API serves JSON, not HTML, so it has no inline scripts to police; a CSP here would be
inert. CORS's own wildcard+credentials rejection lives in `app/config.py`'s startup validator
(ENV-030), not here — that's a startup-time check, not a per-response header.
"""

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response
