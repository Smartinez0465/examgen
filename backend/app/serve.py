"""Production entrypoint: API at /api, built frontend at /. Run: uvicorn app.serve:root"""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import app as api


def build_root() -> FastAPI:
    root = FastAPI()
    root.mount("/api", api)
    static = Path(os.environ.get("STATIC_DIR", "/app/static"))
    if static.is_dir():  # mounted last so it doesn't shadow /api
        root.mount("/", StaticFiles(directory=static, html=True))
    return root


root = build_root()
