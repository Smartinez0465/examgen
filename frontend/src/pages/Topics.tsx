import { useEffect, useState } from "react";
import { createExam, getTopics, type Exam, type Topic } from "../api";

export default function Topics({ course, onExam }: { course: string; onExam: (e: Exam) => void }) {
  const [topics, setTopics] = useState<Topic[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [n, setN] = useState(5);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    getTopics(course).then(setTopics).catch((e) => setError(e.message)).finally(() => setBusy(false));
  }, [course]);

  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  async function generate() {
    setBusy(true); setError("");
    try {
      onExam(await createExam(course, picked, n));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Topics</h2>
      {!busy && !error && topics.length === 0 && <p>No topics yet. Upload course material with numbered section headings first.</p>}
      {topics.map((t) => (
        <label key={t.id} className="row">
          <input type="checkbox" checked={picked.includes(t.id)} onChange={() => toggle(t.id)} /> {t.id} — {t.title}
        </label>
      ))}
      <label>Number of questions <input type="number" min={1} max={50} value={n} onChange={(e) => setN(Number(e.target.value))} /></label>
      <button disabled={busy || picked.length === 0 || n < 1 || n > 50} onClick={generate}>Generate</button>
      {busy && <p>Working... generating an exam can take a minute.</p>}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
