import pytest

from app.schemas import Exam, Question, QuestionSlot, StyleProfile
from scripts.eval import _table, summarize

PROFILE = StyleProfile(slots=[QuestionSlot(kind="mc", points=1, description=""),
                              QuestionSlot(kind="code", points=1, description="")])


def q(prompt, kind, badge):
    return Question(id="q", kind=kind, points=1, prompt=prompt, answer="", source_section="3.6", badge=badge)


def exams():
    # exam A: full (mc verified, code unverified); exam B: one slot dropped (code), duplicate prompt "A"
    a = Exam(id="a", course_id="c", questions=[q("A", "mc", "verified"), q("B", "code", "unverified")])
    b = Exam(id="b", course_id="c", questions=[q(" a ", "mc", "verified")])
    return [a, b]


def test_summarize_metrics():
    s = summarize(exams(), PROFILE)
    assert s["verified_pct"] == pytest.approx(2 / 3 * 100)      # 2 verified / (2 verified + 1 dropped)
    assert s["dropped_pct"] == 25                # 1 of 4 slots
    assert s["unverified_pct"] == pytest.approx(1 / 3 * 100)    # 1 of 3 kept
    assert s["duplicate_pct"] == pytest.approx(100 / 3)         # 3 prompts, 2 unique
    # A: mix equals profile -> 0. B: {mc:1} vs {mc:.5, code:.5} -> 1.0. mean 0.5
    assert s["slot_mix_l1"] == 0.5


def test_summarize_empty_has_no_data():
    s = summarize([], PROFILE)
    assert all(v is None for v in s.values())
    assert _table(s, 3, 3, "standard").count("n/a") == 5


def test_out_creates_parent_dirs_and_failed_runs_show_na(tmp_path, monkeypatch):
    import sys

    from scripts import eval as ev
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(ev, "generate_exam", boom)
    monkeypatch.setattr(ev, "get_llm", lambda: None)
    monkeypatch.setattr(ev.store, "DATA_DIR", tmp_path)
    out = tmp_path / "a" / "b" / "r.md"
    monkeypatch.setattr(sys, "argv", ["eval.py", "--course", "c", "--runs", "1", "--topics", "3.6",
                                      "--out", str(out)])
    ev.main()
    assert "n/a" in out.read_text()


def test_main_passes_past_exam_as_reference_text(tmp_path, monkeypatch):
    import sys

    from scripts import eval as ev
    got = []
    def fake_generate(course, profile, topics, llm, verifier, reference_texts=None, *, difficulty):
        got.append(reference_texts)
        return Exam(id="a", course_id=course, questions=[])
    monkeypatch.setattr(ev, "generate_exam", fake_generate)
    monkeypatch.setattr(ev, "get_llm", lambda: None)
    monkeypatch.setattr(ev.store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["eval.py", "--course", "c", "--runs", "1", "--topics", "3.6"])
    ev.main()   # no past exam saved
    (tmp_path / "courses" / "c").mkdir(parents=True)
    (tmp_path / "courses" / "c" / "past_exam.txt").write_text("old exam text", encoding="utf-8")
    ev.main()
    assert got == [[], ["old exam text"]]


def test_main_passes_difficulty_and_records_it(tmp_path, monkeypatch, capsys):
    import sys

    from scripts import eval as ev
    got = []
    def fake_generate(course, profile, topics, llm, verifier, reference_texts=None, *, difficulty):
        got.append(difficulty)
        return Exam(id="a", course_id=course, questions=[], difficulty=difficulty)
    monkeypatch.setattr(ev, "generate_exam", fake_generate)
    monkeypatch.setattr(ev, "get_llm", lambda: None)
    monkeypatch.setattr(ev.store, "DATA_DIR", tmp_path)
    out = tmp_path / "r.md"
    monkeypatch.setattr(sys, "argv", ["eval.py", "--course", "c", "--runs", "2", "--topics", "3.6",
                                      "--difficulty", "challenge", "--out", str(out)])
    ev.main()
    assert got == ["challenge", "challenge"]
    assert "challenge" in capsys.readouterr().out and "challenge" in out.read_text()


def test_eval_rejects_unknown_difficulty(monkeypatch):
    import sys

    from scripts import eval as ev
    monkeypatch.setattr(sys, "argv", ["eval.py", "--course", "c", "--difficulty", "impossible"])
    with pytest.raises(SystemExit):
        ev.main()
