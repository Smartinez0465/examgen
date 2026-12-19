from pathlib import Path

import pytest

from app import store
from app.generate import (answer_states_output, generate_exam, prints_computed_value, runs_question_asm,
                          shares_long_run)
from app.ingest import extract_sections
from app.llm import FakeLLM
from app.schemas import Question, QuestionSlot, Section, StyleProfile, VerifyResult, VerifySpec

FIXTURE = Path(__file__).parent / "fixtures" / "ch3_sample.pdf"
ONE_SLOT = StyleProfile(slots=[QuestionSlot(kind="asm_to_c", points=10, description="translate a switch")])


@pytest.fixture(autouse=True)
def course(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    store.index_sections("cs350", extract_sections(FIXTURE))


def q(prompt="What does this switch print for x = 2?", answer="7", verify=True, expected="7",
      source='int main(){printf("%d\\n", 3 + 4);}') -> str:
    spec = VerifySpec(language="c", source=source, expected_stdout=expected) if verify else None
    return Question(id="x", kind="k", points=1, prompt=prompt, answer=answer,
                    source_section="3.6.8", verify=spec).model_dump_json()


class StubVerifier:
    def __init__(self, results: list[bool]):
        self.results = list(results)
        self.calls: list[VerifySpec] = []

    def __call__(self, spec: VerifySpec) -> VerifyResult:
        self.calls.append(spec)
        ok = self.results.pop(0)
        return VerifyResult(ok=ok, stdout="7" if ok else "8", reason="" if ok else "mismatch")


def test_passing_verify_is_verified():
    llm, verifier = FakeLLM([q()]), StubVerifier([True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert [x.badge for x in exam.questions] == ["verified"]
    assert exam.questions[0].id == "q1"
    assert exam.questions[0].kind == "asm_to_c" and exam.questions[0].points == 10
    assert exam.course_id == "cs350"


def test_failed_verify_regenerates_once():
    llm, verifier = FakeLLM([q(), q()]), StubVerifier([False, True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert [x.badge for x in exam.questions] == ["verified"]
    assert len(llm.calls) == 2
    assert "mismatch" in llm.calls[1][1]   # the retry says why


def test_two_failures_drop_the_question():
    profile = StyleProfile(slots=ONE_SLOT.slots * 2)
    llm, verifier = FakeLLM([q(), q(), q()]), StubVerifier([False, False, True])
    exam = generate_exam("cs350", profile, ["3.6.8"], llm, verifier)
    assert [x.id for x in exam.questions] == ["q1"]   # renumbered after the drop
    assert [x.badge for x in exam.questions] == ["verified"]


def test_no_verify_is_unverified():
    llm, verifier = FakeLLM([q(verify=False)]), StubVerifier([])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert [x.badge for x in exam.questions] == ["unverified"]
    assert verifier.calls == []


def test_copied_question_is_regenerated():
    long_text = ("When the number of cases is large and the values span a small range "
                 "the compiler emits an indirect jump through a table of code addresses")
    store.index_sections("cs350", [Section(id="3.6.8", title="Switch Statements", text=long_text, page=2)])
    copied = q(prompt="Explain: the number of cases is large and the values span a small range the compiler emits what?")
    llm, verifier = FakeLLM([copied, q()]), StubVerifier([True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert len(llm.calls) == 2
    assert len(verifier.calls) == 1   # the copied one never reached the sandbox
    assert exam.questions[0].prompt == "What does this switch print for x = 2?"


def test_topic_without_material_raises():
    with pytest.raises(ValueError, match="no material for topic 3.10.4"):
        generate_exam("cs350", ONE_SLOT, ["3.6.8", "3.10.4"], FakeLLM([]), StubVerifier([]))


def test_parent_topic_matches_subsections():
    exam = generate_exam("cs350", ONE_SLOT, ["3.6"], FakeLLM([q()]), StubVerifier([True]))
    assert exam.questions[0].source_section == "3.6.8"


def test_shares_long_run():
    words = "one two three four five six seven eight nine ten eleven twelve".split()
    assert shares_long_run("Intro " + " ".join(words) + " end", "x " + " ".join(words).upper() + " y")
    assert not shares_long_run(" ".join(words[:11]), " ".join(words[:11]))


def test_answer_phrased_around_expected_output_is_verified():
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], FakeLLM([q(answer="f(2) prints 7")]), StubVerifier([True]))
    assert [x.badge for x in exam.questions] == ["verified"]


def test_answer_expected_mismatch_regenerates():
    # key says 16, program is checked against 15: must never reach "verified"
    llm, verifier = FakeLLM([q(answer="16", expected="15"), q()]), StubVerifier([True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert len(llm.calls) == 2
    assert len(verifier.calls) == 1   # the mismatched attempt never reached the sandbox
    assert "expected_stdout" in llm.calls[1][1]
    assert [x.answer for x in exam.questions] == ["7"]


def test_answer_expected_mismatch_twice_drops():
    llm, verifier = FakeLLM([q(answer="16", expected="15"), q(answer="1", expected="15")]), StubVerifier([])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert exam.questions == []
    assert len(llm.calls) == 2 and verifier.calls == []


LONG = ("the quick brown fox jumps over the lazy dog while seven sleepy cats "
        "watch from a sunny windowsill in the old farmhouse kitchen")


def test_copy_from_unretrieved_section_is_rejected():
    # 3.2 is outside the requested topic, so it is never in the retrieved context
    store.index_sections("cs350", [Section(id="3.2", title="Program Encodings", text=LONG, page=9)])
    copied = q(prompt="Consider: the quick brown fox jumps over the lazy dog while seven sleepy cats watch. Why?")
    llm, verifier = FakeLLM([copied, q()]), StubVerifier([True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert len(llm.calls) == 2 and len(verifier.calls) == 1
    assert exam.questions[0].prompt == "What does this switch print for x = 2?"


def test_copy_from_reference_text_is_rejected():
    copied = q(answer="7, because the quick brown fox jumps over the lazy dog while seven sleepy cats")
    llm, verifier = FakeLLM([copied, q()]), StubVerifier([True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier, reference_texts=[LONG])
    assert len(llm.calls) == 2 and len(verifier.calls) == 1
    assert exam.questions[0].answer == "7"


def test_answer_states_output():
    assert answer_states_output("f(5) returns 16", "16\r\n")
    assert answer_states_output("Output:  A  b", "a\nB")
    assert not answer_states_output("16", "1")
    assert not answer_states_output("anything", "  ")


@pytest.mark.parametrize("answer, expected, ok", [
    ("-5", "5", False), ("3.5", "5", False), ("5.5", "5", False), ("f(5) returns -5", "-5", True),
    ("returns 5.", "5", True), ("0x10", "10", False), ("16", "1", False), ("f(5) returns 16", "16", True),
])
def test_answer_states_output_sign_and_decimal_safe(answer, expected, ok):
    assert answer_states_output(answer, expected) is ok


def test_difficulty_changes_guidance_not_system_prompt():
    from app.generate import LEVELS
    seen = {}
    for level in ["standard", "hard", "challenge"]:
        llm = FakeLLM([q()])
        exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, StubVerifier([True]), difficulty=level)
        assert exam.difficulty == level
        system, user = llm.calls[0]
        assert LEVELS[level]["guidance"] in user and level in user
        seen[level] = (system, user)
    assert len({s for s, _ in seen.values()}) == 1   # constant system prompt: cacheable prefix
    assert len({LEVELS[k]["guidance"] for k in seen}) == 3
    assert LEVELS["hard"]["guidance"] not in seen["standard"][1]


def test_default_difficulty_is_standard():
    from app.generate import LEVELS
    llm = FakeLLM([q()])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, StubVerifier([True]))
    assert exam.difficulty == "standard" and LEVELS["standard"]["guidance"] in llm.calls[0][1]


def test_user_prompt_order_and_retry_keeps_guidance():
    from app.generate import LEVELS
    llm, verifier = FakeLLM([q(), q()]), StubVerifier([False, True])
    generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier, difficulty="challenge")
    first, retry = llm.calls[0][1], llm.calls[1][1]
    parts = ["asm_to_c", LEVELS["challenge"]["guidance"], "3.6.8 Switch Statements", "Course material:"]
    assert [first.index(p) for p in parts] == sorted(first.index(p) for p in parts)
    assert retry.startswith(first) and "mismatch" in retry[len(first):]


def test_prompt_text_requires_determinism_and_has_no_past_exam_anchor():
    from app.generate import LEVELS, SYSTEM
    assert "deterministic" in SYSTEM and "never print addresses" in SYSTEM
    assert not any("past exam" in v["guidance"] for v in LEVELS.values())


def test_drop_makes_exact_call_counts():
    llm, verifier = FakeLLM([q(), q()]), StubVerifier([False, False])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert exam.questions == []
    assert len(llm.calls) == 2 and len(verifier.calls) == 2   # one attempt + one regeneration, then drop


def test_llm_error_on_first_attempt_then_success_is_kept():
    llm, verifier = FakeLLM(["bad", "bad", q()]), StubVerifier([True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert [x.badge for x in exam.questions] == ["verified"]
    assert len(llm.calls) == 3 and len(verifier.calls) == 1   # 2 raw calls for the invalid reply + 1 regeneration
    assert "not a valid question" in llm.calls[2][1]


@pytest.mark.parametrize("source, ok", [
    ('int main(){printf("30");}', False),                       # the answer as fixed text
    ('int main(){puts("7");}', False),
    ('int main(){printf("+0  Saved %%rbp\\n-16 sum\\n");}', False),   # %% is a literal percent sign
    ('int main(){printf("%ld\\n", f(3));}', True),
    ('int main(){long r=60; printf("final %lld\\n", r);}', True),
    ('f:\n movq %rdi, %rax\n ret\n// HARNESS:\nint main(){printf("%lx\\n", f(5));}', True),
    ('g:\n movb %dil, %cl\n// HARNESS:\nint main(){puts("5");}', False),  # registers outside "..." don't count
])
def test_prints_computed_value(source, ok):
    assert prints_computed_value(source) is ok


def test_program_printing_fixed_text_is_regenerated():
    # printf("7") always "passes" the sandbox, so it proves nothing about the answer
    llm, verifier = FakeLLM([q(source='int main(){printf("7");}'), q()]), StubVerifier([True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert len(llm.calls) == 2 and len(verifier.calls) == 1
    assert "fixed text" in llm.calls[1][1]
    assert [x.badge for x in exam.questions] == ["verified"]


ASM_PROMPT = """What is in %rax after this runs?

movq $60, %rax        ; start at 60
.L1:  sarq $3, %rax
testq %rax, %rax
jnz .L1
ret"""
INLINE = ("The compiler generates the sequence: cmpq %rsi, %rdi; setge %al; movzbl %al, %eax. "
          "What does it return for a = -5 and b = 10?")
HARNESS = '// HARNESS:\nlong f(void);\nint main(){printf("%ld\\n", f());}'


def _spec(language, source):
    return VerifySpec(language=language, source=source, expected_stdout="0")


@pytest.mark.parametrize("prompt, spec, ok", [
    # rewriting the question in C only shows the model agrees with itself
    (ASM_PROMPT, _spec("c", 'int main(){long r=60; do r>>=3; while(r); printf("%ld\\n", r);}'), False),
    # the real instructions, reformatted (spacing, case, comments, labels) still count
    (ASM_PROMPT, _spec("asm", ".globl f\nf:\n  MOVQ $60,%rax # start\n.L1:\n  sarq   $3, %rax\n"
                              "  testq %rax,%rax\n  jnz .L1\n  ret\n" + HARNESS), True),
    (ASM_PROMPT, _spec("asm", ".globl f\nf:\n movq $60, %rax\n.L1:\n sarq $2, %rax\n testq %rax, %rax\n"
                              " jnz .L1\n ret\n" + HARNESS), False),   # changed an instruction
    (ASM_PROMPT, _spec("asm", "f:\n movq $60, %rax\n" + HARNESS.replace("// HARNESS:", "") +
                              "\n// HARNESS:\n sarq $3, %rax\n testq %rax, %rax"), False),  # must be in the asm part
    ("What does f(2) return?\nlong f(long x){ return x * 3; }", _spec("c", 'int main(){printf("%d\\n", 6);}'), True),
    ("Explain why the movq instruction copies %rax into %rbx.", _spec("c", 'int main(){printf("%d\\n", 1);}'), True),
    ("Argument a is in either %rdi or %rsi, and b in %rdx.", _spec("c", 'int main(){printf("%d\\n", 1);}'), True),
    # instructions written inline in a sentence (seen from a real model) still count
    (INLINE, _spec("c", 'int main(){long a=-5,b=10; printf("%d\\n", a>=b);}'), False),
    (INLINE, _spec("asm", ".globl f\nf:\n cmpq %rsi,%rdi\n setge %al\n movzbl %al,%eax\n ret\n" + HARNESS), True),
    ("Trace movq ( %rdi , %rsi, 8 ), %rax with ...", _spec("asm", "f: movq (%rdi,%rsi,8),%rax\n" + HARNESS), True),
])
def test_runs_question_asm(prompt, spec, ok):
    assert runs_question_asm(prompt, spec) is ok


def test_asm_question_checked_by_c_rewrite_is_regenerated():
    c_rewrite = 'int main(){long r=60; do r>>=3; while(r); printf("%ld\\n", r);}'
    llm = FakeLLM([q(prompt=ASM_PROMPT, answer="0", expected="0", source=c_rewrite), q()])
    verifier = StubVerifier([True])
    exam = generate_exam("cs350", ONE_SLOT, ["3.6.8"], llm, verifier)
    assert len(llm.calls) == 2 and len(verifier.calls) == 1
    assert "does not run" in llm.calls[1][1]
    assert [x.badge for x in exam.questions] == ["verified"]


def test_asm_example_in_prompt_obeys_the_rules_it_teaches():
    from app.generate import ASM_EXAMPLE, SYSTEM
    assert ASM_EXAMPLE in SYSTEM
    spec = VerifySpec(language="asm", source=ASM_EXAMPLE, expected_stdout="60")
    assert prints_computed_value(spec.source)
    assert runs_question_asm("f: leaq (%rdi,%rdi,2), %rax then salq $2, %rax", spec)


@pytest.mark.docker
def test_asm_example_in_prompt_runs_in_the_sandbox():
    from app.generate import ASM_EXAMPLE
    from app.verify import run_verify
    assert run_verify(VerifySpec(language="asm", source=ASM_EXAMPLE, expected_stdout="60")).ok
