// Each step: title, one sentence, and a 24x24 line-icon path (drawn inline, no icon library).
const STEPS = [
  {
    title: "Upload your material",
    text: "Add textbook chapters, slides or screenshots, plus a past exam so new questions match its style.",
    icon: "M12 15V4M7 9l5-5 5 5M4 15v5h16v-5",
  },
  {
    title: "Pick topics and a level",
    text: "Choose the sections to study and a difficulty: Standard, Hard or Challenge.",
    icon: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
  },
  {
    title: "Take the exam",
    text: "Answer fresh questions written for you, never copied from your material.",
    icon: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4",
  },
  {
    title: "Get a checked answer key",
    text: "Every ✅ answer was compiled and run in a locked-down sandbox, and each question names the textbook section to review.",
    icon: "M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0zM8 12l3 3 5-6",
  },
];

export default function Welcome({ onSignUp, onLogIn }: { onSignUp: () => void; onLogIn: () => void }) {
  return (
    <>
      <header className="topbar">
        <span className="brand"><img src="/robot.svg" alt="ExamGen robot logo" width={36} height={36} /> ExamGen</span>
        <button className="btn btn-secondary" onClick={onLogIn}>Log in</button>
      </header>
      <main className="welcome">
        <section className="hero">
          <h1>Practice exams that check their own answers</h1>
          <p className="lead">Upload your textbook or lecture slides and a past exam. ExamGen writes brand-new practice exams in the same style, then tests the answers by actually running the code, so you study from a key you can trust.</p>
          <div className="actions">
            <button className="btn" onClick={onSignUp}>Sign up</button>
            <button className="btn btn-secondary" onClick={onLogIn}>Log in</button>
          </div>
        </section>

        <section>
          <h2>How it works</h2>
          <ol className="steps" role="list">
            {STEPS.map((s) => (
              <li key={s.title} className="card">
                <svg className="step-icon" viewBox="0 0 24 24" aria-hidden="true"><path d={s.icon} /></svg>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="card">
          <h2>What “verified” means</h2>
          <p>A ✅ means ExamGen ran the code and the output matched the key. A ○ means the question is conceptual and can't be run, so it's honestly marked as unchecked. Answers that fail the check are rewritten once, then dropped.</p>
        </section>

        <section className="cta">
          <h2>Ready to start studying?</h2>
          <p>Create a free account and make your first practice exam in minutes.</p>
          <button className="btn" onClick={onSignUp}>Sign up</button>
        </section>
      </main>
    </>
  );
}
