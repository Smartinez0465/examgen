import { useState } from "react";
import { getKey, gradeExam, levelLabel, type Exam as ExamT, type GradeResult } from "../api";

export default function Exam({ exam, onDone }: { exam: ExamT; onDone: (key: ExamT, r: GradeResult) => void }) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    setBusy(true); setError("");
    try {
      const result = await gradeExam(exam.id, answers);
      onDone(await getKey(exam.id), result);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Exam <small>({levelLabel(exam.difficulty)})</small></h2>
      {exam.questions.map((q) => (
        <div key={q.id} className="q">
          <h3>{q.id} ({q.points} pts) <small>§{q.source_section}</small></h3>
          {q.prompt.includes("\n") ? <pre>{q.prompt}</pre> : <p>{q.prompt}</p>}
          <textarea rows={4} aria-label={`Answer ${q.id}`} value={answers[q.id] ?? ""}
            onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
        </div>
      ))}
      <button disabled={busy} onClick={submit}>Submit</button>
      {busy && <p>Grading...</p>}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
