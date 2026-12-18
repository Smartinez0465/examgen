"""Run a VerifySpec in the locked-down Docker gcc sandbox and compare its output."""
import io
import subprocess
import tarfile
import uuid

from app.schemas import VerifyResult, VerifySpec

IMAGE = "examgen-sandbox"
NAME_PREFIX = "examgen-verify-"
CLEANUP_TIMEOUT_S = 15
HARNESS_MARKER = "// HARNESS:"
OUTER_TIMEOUT_S = 30   # container start + compile + the 5 s program budget
COMPILE_ERROR_EXIT = 99
TIMEOUT_EXIT = 124
KILLED_EXIT = 137   # SIGKILL from outside the script: OOM or pids limit (fork bomb)
CRASH_EXIT = 98   # program exited nonzero (crash/abort): its output can't be trusted
DOCKER_ERRORS = {125, 126, 127}   # docker run's own failure codes

# Runs inside the container. gcc gets 10 s (KILL -> nonzero -> exit 99 = compile_error). The program gets 5 s (KILL; 124/137 = timed out or
# OOM-killed). Output goes to a file on the size-capped tmpfs, then at most 64 KiB is printed.
SCRIPT = """\
cd /tmp && tar -x && timeout -s KILL 10 gcc -O0 -o prog {files} 2>/dev/null || exit {compile_exit}
timeout -s KILL 5 ./prog < in.txt > out.txt 2>/dev/null; s=$?
head -c 65536 out.txt
[ $s = 124 ] || [ $s = 137 ] && exit {timeout_exit}
[ $s = 0 ] || exit {crash_exit}
exit 0
"""


def _tar(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _files(spec: VerifySpec) -> dict[str, str] | None:
    if spec.language == "c":
        return {"main.c": spec.source}
    asm, sep, harness = spec.source.partition(HARNESS_MARKER)
    return {"f.s": asm, "main.c": harness} if sep else None


def _norm(s: str) -> str:
    return s.replace("\r\n", "\n").strip()


def run_verify(spec: VerifySpec) -> VerifyResult:
    files = _files(spec)
    if files is None:
        return VerifyResult(ok=False, stdout="", reason="compile_error")
    script = SCRIPT.format(files=" ".join(files), compile_exit=COMPILE_ERROR_EXIT, timeout_exit=TIMEOUT_EXIT, crash_exit=CRASH_EXIT)
    payload = _tar({**files, "in.txt": spec.stdin})
    name = f"{NAME_PREFIX}{uuid.uuid4().hex}"
    cmd = [
        "docker", "run", "--rm", "-i", "--name", name, "--pull", "never",
        "--network", "none", "--memory", "256m", "--memory-swap", "256m",
        "--read-only", "--tmpfs", "/tmp:exec,size=64m",
        "--pids-limit", "64", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        IMAGE, "sh", "-c", script,
    ]
    try:
        # bytes in/out: text mode on Windows would turn \n into \r\n in the source
        proc = subprocess.run(cmd, input=payload, capture_output=True, timeout=OUTER_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return VerifyResult(ok=False, stdout="", reason="timeout")
    except OSError as e:   # docker binary missing / not executable
        raise RuntimeError(f"docker not available: {e}") from e
    finally:   # --rm normally removes it; this catches outer timeouts and any other exception
        try:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=CLEANUP_TIMEOUT_S)
        except (OSError, subprocess.SubprocessError):
            pass   # container already gone / docker unreachable: never mask the original error

    stdout = proc.stdout.decode("utf-8", errors="replace")
    if proc.returncode == COMPILE_ERROR_EXIT:
        return VerifyResult(ok=False, stdout="", reason="compile_error")
    if proc.returncode == CRASH_EXIT:
        return VerifyResult(ok=False, stdout=stdout, reason="mismatch")
    stderr = proc.stderr.decode(errors="replace").strip()
    if proc.returncode in DOCKER_ERRORS:  # docker itself failed (e.g. image missing)
        raise RuntimeError(f"docker run failed ({proc.returncode}): {stderr}")
    if proc.returncode not in (0, TIMEOUT_EXIT, KILLED_EXIT) and not stdout and stderr:
        # an exit code the script can't produce, no program output, docker complaining: infra failure
        raise RuntimeError(f"docker run failed ({proc.returncode}): {stderr}")
    if proc.returncode != 0:  # 124 from the script, or the container was killed (OOM/fork bomb -> 137)
        return VerifyResult(ok=False, stdout=stdout, reason="timeout")
    ok = _norm(stdout) == _norm(spec.expected_stdout)
    return VerifyResult(ok=ok, stdout=stdout, reason="" if ok else "mismatch")
