"""Generate N exams for a course and report quality metrics. Run from backend/:
python scripts/eval.py --course cs350 --runs 10 [--topics 3.6.7,3.6.8] [--difficulty hard]
    [--out ../docs/eval-results.md] [--save exams.jsonl]
"""
import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import get_args

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `app` imports when run as a script

from app import store  # noqa: E402
from app.generate import generate_exam  # noqa: E402
from app.llm import get_llm  # noqa: E402
from app.profile import DEFAULT_PROFILE  # noqa: E402
from app.schemas import Difficulty, Exam, StyleProfile  # noqa: E402
from app.verify import run_verify  # noqa: E402


def _pct(num: float, den: float) -> float | None:
    return num / den * 100 if den else None   # None = no data, shown as n/a


def _dist(kinds: list[str]) -> Counter:
    return Counter({k: n / len(kinds) for k, n in Counter(kinds).items()}) if kinds else Counter()


def summarize(exams: list[Exam], profile: StyleProfile) -> dict:
    slots = len(profile.slots) * len(exams)
    kept = [q for e in exams for q in e.questions]
    verified = sum(q.badge == "verified" for q in kept)
    dropped = slots - len(kept)
    prompts = [q.prompt.strip().lower() for q in kept]
    want = _dist([s.kind for s in profile.slots])
    l1 = [sum(abs(want[k] - got[k]) for k in want.keys() | got.keys())
          for got in (_dist([q.kind for q in e.questions]) for e in exams)]
    return {
        "verified_pct": _pct(verified, verified + dropped),
        "dropped_pct": _pct(dropped, slots),
        "unverified_pct": _pct(sum(q.badge == "unverified" for q in kept), len(kept)),
        "duplicate_pct": _pct(len(prompts) - len(set(prompts)), len(prompts)),
        "slot_mix_l1": sum(l1) / len(l1) if l1 else None,
    }


def _fmt(v: float | None, spec: str, suffix: str = "") -> str:
    return "n/a" if v is None else f"{v:{spec}}{suffix}"


def _table(s: dict, runs: int, failed: int, difficulty: str) -> str:
    rows = [
        ("Difficulty", difficulty),
        ("Verified among runnable attempts (drops counted as failures)", _fmt(s['verified_pct'], '.1f', '%')),
        ("Dropped slots", _fmt(s['dropped_pct'], '.1f', '%')),
        ("Unverified (conceptual) among kept questions", _fmt(s['unverified_pct'], '.1f', '%')),
        ("Duplicate prompts across exams", _fmt(s['duplicate_pct'], '.1f', '%')),
        ("Slot-mix distance from profile (L1, 0 = identical)", _fmt(s['slot_mix_l1'], '.3f')),
        ("Failed runs (LLM/sandbox error)", f"{failed} of {runs}"),
    ]
    return "| Metric | Value |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in rows) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--course", required=True)
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--topics", help="comma-separated topic ids (default: all)")
    ap.add_argument("--difficulty", choices=get_args(Difficulty), default="standard")
    ap.add_argument("--out", help="also write the summary table as Markdown to this path")
    ap.add_argument("--save", help="also write every exam, answer key included, as JSON lines to this path")
    a = ap.parse_args()

    saved = store.DATA_DIR / "courses" / a.course / "profile.json"
    profile = StyleProfile.model_validate_json(saved.read_text()) if saved.exists() else DEFAULT_PROFILE
    topics = a.topics.split(",") if a.topics else [s.id for s in store.list_topics(a.course)]
    past = store.DATA_DIR / "courses" / a.course / "past_exam.txt"   # same no-copy rule as the API
    refs = [past.read_text(encoding="utf-8")] if past.exists() else []
    llm, exams, failed = get_llm(), [], 0
    for i in range(1, a.runs + 1):
        try:
            exam = generate_exam(a.course, profile, topics, llm, run_verify,
                                 reference_texts=refs, difficulty=a.difficulty)
        except Exception as e:  # LLMError, Docker RuntimeError, ValueError: report, count, carry on
            failed += 1
            print(f"run {i}: FAILED {type(e).__name__}: {e}")
            continue
        exams.append(exam)
        print(f"run {i}: kept {len(exam.questions)}/{len(profile.slots)} questions")
    table = _table(summarize(exams, profile), a.runs, failed, a.difficulty)
    print("\n" + table)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(f"# Eval results: {a.course}, {a.runs} runs\n\n{table}")
    if a.save:
        Path(a.save).parent.mkdir(parents=True, exist_ok=True)
        Path(a.save).write_text("".join(e.model_dump_json() + "\n" for e in exams), encoding="utf-8")


if __name__ == "__main__":
    main()
