export default function Review({ sections, onRestart }: { sections: string[]; onRestart: () => void }) {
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
      <button onClick={onRestart}>Start over</button>
    </section>
  );
}
