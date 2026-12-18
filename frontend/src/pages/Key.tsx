import { levelLabel, type Badge as BadgeKind, type Exam, type GradeResult } from "../api";

const BADGES: Record<BadgeKind, { label: string; color: string }> = {
  verified: { label: "Verified", color: "#2e7d32" },
  unverified: { label: "Unverified", color: "#757575" },
  rejected: { label: "Rejected", color: "#c62828" },
};

function Badge({ kind }: { kind: BadgeKind }) {
  const { label, color } = BADGES[kind];
  return (
    <span data-badge={kind} style={{ background: color, color: "#fff", padding: "2px 8px", borderRadius: 4, fontSize: 12 }}>
      {label}
    </span>
  );
}

export default function Key({ exam, result, onNext }: { exam: Exam; result: GradeResult; onNext: () => void }) {
  return (
    <section>
      <h2>Answer key</h2>
      <p>Difficulty: {levelLabel(exam.difficulty)}</p>
      <p>Score: <strong>{`${result.score}/${result.total}`}</strong></p>
      {exam.questions.map((q) => (
        <div key={q.id} className="q">
          <h3>{q.id} <Badge kind={q.badge} /></h3>
          <pre>{q.answer}</pre>
        </div>
      ))}
      <button onClick={onNext}>Review</button>
    </section>
  );
}
