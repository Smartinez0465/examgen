"""Login check: ask Supabase who owns the access token."""
import http.client
import json
import logging
import os
import re
import urllib.error
import urllib.request

from fastapi import Header, HTTPException

log = logging.getLogger(__name__)


def current_user(authorization: str | None = Header(None)) -> str:
    """FastAPI dependency: the Supabase user id behind `Authorization: Bearer <token>`."""
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "not logged in")

    def unavailable(reason: str) -> HTTPException:
        log.warning("login service unavailable: %s", reason)   # never the token or the key
        return HTTPException(503, "login service unavailable")

    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
    if not url or not key:
        raise unavailable("SUPABASE_URL or SUPABASE_PUBLISHABLE_KEY is not set")
    try:
        req = urllib.request.Request(f"{url.rstrip('/')}/auth/v1/user",
                                     headers={"Authorization": f"Bearer {token}", "apikey": key})
        with urllib.request.urlopen(req, timeout=5) as resp:
            user_id = json.load(resp)["id"]
    except urllib.error.HTTPError as e:   # before OSError: HTTPError is a subclass of it
        if e.code in (401, 403):
            log.warning("Supabase rejected a token: HTTP %s", e.code)
            raise HTTPException(401, "not logged in")
        raise unavailable(f"Supabase returned HTTP {e.code}")
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:   # down, or a garbled reply
        # not str(e): it can quote the request headers (token, key)
        raise unavailable(f"{type(e).__name__} {getattr(e, 'reason', '')}".strip())
    # the id becomes part of file paths and store keys; an empty one would hit the shared folders
    if not isinstance(user_id, str) or not re.fullmatch(r"[0-9a-f-]{36}", user_id):
        raise unavailable("reply has no valid user id")
    return user_id
