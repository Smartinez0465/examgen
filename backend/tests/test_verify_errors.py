"""Infrastructure failures in run_verify, with docker faked out (no daemon needed)."""
import subprocess

import pytest

from app import verify
from app.schemas import VerifySpec

SPEC = VerifySpec(language="c", source="int main(){}", expected_stdout="")


def fake_run(returncode=0, stdout=b"", stderr=b"", exc=None):
    def run(cmd, **kw):
        if exc:
            raise exc
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)
    return run


def test_missing_docker_binary(monkeypatch):
    monkeypatch.setattr(subprocess, "run", fake_run(exc=FileNotFoundError("docker")))
    with pytest.raises(RuntimeError, match="docker not available"):
        verify.run_verify(SPEC)


def test_unexpected_exit_with_stderr_is_infra_failure(monkeypatch):
    monkeypatch.setattr(subprocess, "run", fake_run(1, stderr=b"Error response from daemon: oops"))
    with pytest.raises(RuntimeError, match="daemon"):
        verify.run_verify(SPEC)


def test_killed_container_is_still_timeout(monkeypatch):
    monkeypatch.setattr(subprocess, "run", fake_run(137, stderr=b"Killed"))
    assert verify.run_verify(SPEC).reason == "timeout"
