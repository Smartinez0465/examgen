import io
import urllib.error

import pytest
from fastapi import HTTPException

from app.auth import current_user

UID = "00000000-0000-4000-8000-000000000001"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "pk")


def fake_urlopen(monkeypatch, raises=None, body=b'{"id": "%s", "email": "a@b.c"}' % UID.encode()):
    requests = []

    def urlopen(req, timeout):
        requests.append(req)
        if raises:
            raise raises
        return io.BytesIO(body)

    monkeypatch.setattr("app.auth.urllib.request.urlopen", urlopen)
    return requests


def check_fails(header, status, detail):
    with pytest.raises(HTTPException) as e:
        current_user(header)
    assert (e.value.status_code, e.value.detail) == (status, detail)


def test_valid_token_returns_user_id(monkeypatch):
    requests = fake_urlopen(monkeypatch)
    assert current_user("Bearer tok") == UID
    (req,) = requests
    assert req.full_url == "https://x.supabase.co/auth/v1/user"
    assert req.get_header("Authorization") == "Bearer tok"
    assert req.get_header("Apikey") == "pk"   # urllib capitalizes header names


def test_missing_or_malformed_header_is_401(monkeypatch):
    requests = fake_urlopen(monkeypatch)
    for header in (None, "", "tok", "Basic tok"):
        check_fails(header, 401, "not logged in")
    assert requests == []


def test_rejected_token_is_401(monkeypatch):
    for code in (401, 403):
        fake_urlopen(monkeypatch, urllib.error.HTTPError("u", code, "no", {}, None))
        check_fails("Bearer tok", 401, "not logged in")


def test_supabase_unreachable_is_503(monkeypatch):
    fake_urlopen(monkeypatch, urllib.error.URLError("down"))
    check_fails("Bearer tok", 503, "login service unavailable")
    fake_urlopen(monkeypatch, urllib.error.HTTPError("u", 500, "boom", {}, None))
    check_fails("Bearer tok", 503, "login service unavailable")


def test_unconfigured_is_503(monkeypatch):
    requests = fake_urlopen(monkeypatch)
    monkeypatch.delenv("SUPABASE_URL")
    check_fails("Bearer tok", 503, "login service unavailable")
    assert requests == []


def test_reply_without_a_uuid_id_is_503(monkeypatch):
    # an empty id would resolve to the shared pre-account folders
    for body in (b'{"id": ""}', b'{"id": null}', b"{}", b"<html>"):
        fake_urlopen(monkeypatch, body=body)
        check_fails("Bearer tok", 503, "login service unavailable")
