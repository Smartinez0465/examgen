import subprocess
import time

import pytest

from app.schemas import VerifySpec
from app.verify import NAME_PREFIX, run_verify

pytestmark = pytest.mark.docker

ASM_TIMES3_PLUS1 = """\
    .text
    .globl f
f:
    leaq 1(%rdi,%rdi,2), %rax
    ret
// HARNESS:
#include <stdio.h>
long f(long);
int main(){printf("%ld", f(5));}
"""


def test_correct_c_program_passes():
    r = run_verify(VerifySpec(language="c", source='#include <stdio.h>\nint main(){printf("42");}', expected_stdout="42"))
    assert r.ok and r.reason == "" and r.stdout == "42"


def test_wrong_answer_rejected():
    r = run_verify(VerifySpec(language="c", source='int main(){return 0;}', expected_stdout="42"))
    assert not r.ok and r.reason == "mismatch"


def _leftover_containers() -> str:
    return subprocess.run(["docker", "ps", "-aq", "--filter", f"name={NAME_PREFIX}"], capture_output=True, text=True).stdout.strip()


def test_infinite_loop_times_out():
    r = run_verify(VerifySpec(language="c", source="int main(){for(;;);}", expected_stdout=""))
    assert not r.ok and r.reason == "timeout"
    assert _leftover_containers() == ""


def test_asm_function_with_c_harness():
    r = run_verify(VerifySpec(language="asm", source=ASM_TIMES3_PLUS1, expected_stdout="16"))
    assert r.ok, r


def test_asm_without_harness_is_compile_error():
    src = ASM_TIMES3_PLUS1.split("// HARNESS:")[0]
    r = run_verify(VerifySpec(language="asm", source=src, expected_stdout="16"))
    assert not r.ok and r.reason == "compile_error"


def test_fork_bomb_is_contained():
    start = time.monotonic()
    r = run_verify(VerifySpec(language="c", source="#include <unistd.h>\nint main(){for(;;)fork();}", expected_stdout=""))
    assert not r.ok
    assert time.monotonic() - start < 40
    assert _leftover_containers() == ""


def test_compile_error():
    r = run_verify(VerifySpec(language="c", source="int main(){ this is not C }", expected_stdout=""))
    assert not r.ok and r.reason == "compile_error"


def test_stdin_is_delivered():
    src = '#include <stdio.h>\nint main(){long x; scanf("%ld", &x); printf("%ld\\n", x * 2);}'
    r = run_verify(VerifySpec(language="c", source=src, stdin="21\n", expected_stdout="42"))
    assert r.ok, r


def test_crash_after_correct_output_rejected():
    src = '#include <stdio.h>\n#include <stdlib.h>\nint main(){printf("42"); fflush(stdout); abort();}'
    r = run_verify(VerifySpec(language="c", source=src, expected_stdout="42"))
    assert not r.ok and r.reason == "mismatch"
