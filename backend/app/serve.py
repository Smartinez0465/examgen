"""Production entrypoint: API at /api, built frontend at /. Run: uvicorn app.serve:root"""
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from app.api import app as api


def build_root() -> FastAPI:
    root = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    supabase = os.environ.get("SUPABASE_URL", "")
    headers = {
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; "
        f"img-src 'self' data:; connect-src {f"'self' {supabase}".strip()}; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    }

    @root.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(headers)
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    root.mount("/api", api)
    static = Path(os.environ.get("STATIC_DIR", "/app/static"))
    if static.is_dir():  # mounted last so it doesn't shadow /api
        root.mount("/", StaticFiles(directory=static, html=True))
    return root


root = build_root()
