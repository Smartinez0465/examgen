"""Login check: ask Supabase who owns the access token."""
import http.client
import json
import os
import urllib.error
import urllib.request

from fastapi import Header, HTTPException


def current_user(authorization: str | None = Header(None)) -> str:
    """FastAPI dependency: the Supabase user id behind `Authorization: Bearer <token>`."""
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "not logged in")
    unavailable = HTTPException(503, "login service unavailable")
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
    if not url or not key:
        raise unavailable
    try:
        req = urllib.request.Request(f"{url.rstrip('/')}/auth/v1/user",
                                     headers={"Authorization": f"Bearer {token}", "apikey": key})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.load(resp)["id"]
    except urllib.error.HTTPError as e:   # before OSError: HTTPError is a subclass of it
        if e.code in (401, 403):
            raise HTTPException(401, "not logged in")
        raise unavailable
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):   # down, or a garbled reply
        raise unavailable
