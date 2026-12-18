export default function Review({ sections, onRestart, onNewExam }: { sections: string[]; onRestart: () => void; onNewExam: () => void }) {
  return (
    <section>
      <h2>Review</h2>
      {sections.length === 0 ? (
        <p>Nothing to review. Every scored question was correct.</p>
      ) : (
        <>
          <p>Revisit these sections:</p>
          <ul>{sections.map((s) => <li key={s}>{s}</li>)}</ul>
        </>
      )}
      <button onClick={onNewExam}>New exam</button>
      <button onClick={onRestart}>Start over</button>
    </section>
  );
}
