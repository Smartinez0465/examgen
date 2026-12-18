import { useEffect, useState } from "react";
import { createExam, getDifficulties, getTopics, type Difficulty, type DifficultyInfo, type Exam, type Topic } from "../api";

const FALLBACK: DifficultyInfo[] = [{ id: "standard", label: "Standard", description: "" }];

export default function Topics({ course, onExam }: { course: string; onExam: (e: Exam) => void }) {
  const [topics, setTopics] = useState<Topic[]>([]);
  const [levels, setLevels] = useState<DifficultyInfo[]>(FALLBACK);
  const [level, setLevel] = useState<Difficulty>("standard");
  const [picked, setPicked] = useState<string[]>([]);
  const [n, setN] = useState(5);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    getDifficulties().then(setLevels).catch((e) => setError(e.message));
    getTopics(course).then(setTopics).catch((e) => setError(e.message)).finally(() => setBusy(false));
  }, [course]);

  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const validN = Number.isInteger(n) && n >= 1 && n <= 50;

  async function generate() {
    setBusy(true); setError("");
    try {
      onExam(await createExam(course, picked, n, level));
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
      <fieldset>
        <legend>Difficulty</legend>
        {levels.map((l) => (
          <label key={l.id} className="row">
            <input type="radio" name="difficulty" checked={level === l.id} onChange={() => setLevel(l.id)} /> {l.label}
            {l.description && <small> — {l.description}</small>}
          </label>
        ))}
      </fieldset>
      <label>Number of questions <input type="number" min={1} max={50} step={1} value={Number.isNaN(n) ? "" : n} onChange={(e) => setN(e.target.value === "" ? NaN : Number(e.target.value))} /></label>
      <button disabled={busy || picked.length === 0 || !validN} onClick={generate}>Generate</button>
      {busy && <p>Working... generating an exam can take a minute.</p>}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
