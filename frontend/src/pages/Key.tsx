import { levelLabel, type Badge as BadgeKind, type Exam, type GradeResult } from "../api";

// Colors are in index.css: the CSP (style-src 'self') keeps styles out of the markup.
const BADGES: Record<BadgeKind, string> = {
  verified: "Verified",
  unverified: "Unverified",
  rejected: "Rejected",
};

function Badge({ kind }: { kind: BadgeKind }) {
  return <span className="badge" data-badge={kind}>{BADGES[kind]}</span>;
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
