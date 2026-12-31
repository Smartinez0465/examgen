from fastapi.testclient import TestClient

from app import store
from app.api import app as api
from app.auth import current_user


def test_root_serves_static_and_mounts_api(tmp_path, monkeypatch):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>hi</html>")
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setenv("STATIC_DIR", str(static))
    monkeypatch.setitem(api.dependency_overrides, current_user, lambda: "user-a")
    from app.serve import build_root

    c = TestClient(build_root())
    assert "hi" in c.get("/").text
    assert c.get("/api/courses/x/topics", headers={"Authorization": "Bearer test"}).json() == []
    assert c.get("/api/courses/x/topics").status_code == 401   # early 401 works when mounted too


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def csp(connect_src):
    return (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        f"connect-src {connect_src}; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )


def test_csp_and_headers_on_static_and_api(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html>hi</html>")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    from app.serve import build_root

    c = TestClient(build_root())
    page, data = c.get("/"), c.get("/api/difficulties")
    assert page.status_code == data.status_code == 200
    for r in (page, data):
        assert r.headers["Content-Security-Policy"] == csp("'self' https://x.supabase.co")
        for name, value in SECURITY_HEADERS.items():
            assert r.headers[name] == value
    assert data.headers["Cache-Control"] == "no-store"
    assert page.headers.get("Cache-Control") != "no-store"


def test_csp_without_supabase_url(tmp_path, monkeypatch):
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    from app.serve import build_root

    r = TestClient(build_root()).get("/api/difficulties")
    assert r.headers["Content-Security-Policy"] == csp("'self'")


def test_api_docs_are_off(tmp_path, monkeypatch):
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    monkeypatch.setitem(api.dependency_overrides, current_user, lambda: "user-a")
    from app.serve import build_root

    c = TestClient(build_root())
    for path in ("/docs", "/redoc", "/openapi.json"):
        for url in (path, f"/api{path}"):
            assert c.get(url, headers={"Authorization": "Bearer test"}).status_code == 404, url
