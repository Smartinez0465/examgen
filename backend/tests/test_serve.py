from fastapi.testclient import TestClient

from app import store


def test_root_serves_static_and_mounts_api(tmp_path, monkeypatch):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>hi</html>")
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setenv("STATIC_DIR", str(static))
    from app.serve import build_root

    c = TestClient(build_root())
    assert "hi" in c.get("/").text
    assert c.get("/api/courses/x/topics").json() == []
