import { useState } from "react";
import { uploadMaterials, uploadPastExam } from "../api";

export default function Upload({ onDone }: { onDone: (course: string) => void }) {
  const [course, setCourse] = useState("cs350");
  const [materials, setMaterials] = useState<File[]>([]);
  const [past, setPast] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    setBusy(true); setError("");
    try {
      await uploadMaterials(course, materials);
      if (past) await uploadPastExam(course, past);
      onDone(course);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Upload</h2>
      <label>Course id <input value={course} onChange={(e) => setCourse(e.target.value)} /></label>
      <label>Course materials
        <input type="file" multiple accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => setMaterials([...(e.target.files ?? [])])} />
      </label>
      <label>Past exam (optional)
        <input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => setPast(e.target.files?.[0] ?? null)} />
      </label>
      <button disabled={busy || !course || materials.length === 0} onClick={submit}>Upload</button>
      {busy && <p>Uploading and indexing...</p>}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
