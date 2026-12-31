import { getSession, signOut } from "./auth";

export type Badge = "verified" | "unverified" | "rejected";
export interface VerifySpec { language: "c" | "asm"; source: string; stdin: string; expected_stdout: string }
export interface Question {
  id: string; kind: string; points: number; prompt: string; answer: string;
  source_section: string; verify: VerifySpec | null; badge: Badge;
}
export type Difficulty = "standard" | "hard" | "challenge";
export interface DifficultyInfo { id: Difficulty; label: string; description: string }
export interface Exam { id: string; course_id: string; questions: Question[]; difficulty: Difficulty }
// ids are just lowercase labels ("hard" -> "Hard"), so no fetch needed to display them
export const levelLabel = (d: string) => d.charAt(0).toUpperCase() + d.slice(1);
export interface QuestionSlot { kind: string; points: number; description: string }
export interface StyleProfile { slots: QuestionSlot[] }
export interface Topic { id: string; title: string }
export interface GradeResult { score: number; total: number; review: string[] }

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const session = await getSession();
  const headers = new Headers(init?.headers);
  if (session) headers.set("Authorization", `Bearer ${session.token}`);
  const res = await fetch(`/api${path}`, { ...init, headers });
  if (!res.ok) {
    // expired or revoked session; a failed sign-out must not hide the API's error
    if (res.status === 401) await signOut().catch(() => {});
    let detail = `${res.status} ${res.statusText}`;
    try {
      const b = await res.json();
      if (typeof b.detail === "string") detail = b.detail;
      // FastAPI 422 validation errors: a list of {loc, msg, type}
      else if (Array.isArray(b.detail)) detail = b.detail.map((d: { msg?: string }) => d.msg ?? String(d)).join("; ");
    } catch { /* non-JSON body */ }
    throw new Error(detail);
  }
  return res.json();
}

const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export function uploadMaterials(course: string, files: File[]) {
  const f = new FormData();
  files.forEach((x) => f.append("files", x));
  return call<{ sections: number }>(`/courses/${course}/materials`, { method: "POST", body: f });
}
export function uploadPastExam(course: string, file: File) {
  const f = new FormData();
  f.append("file", file);
  return call<StyleProfile>(`/courses/${course}/past-exam`, { method: "POST", body: f });
}
export const getTopics = (course: string) => call<Topic[]>(`/courses/${course}/topics`);
export const getDifficulties = () => call<DifficultyInfo[]>("/difficulties");
export const createExam = (course: string, topic_ids: string[], num_questions: number, difficulty: Difficulty) =>
  call<Exam>(`/courses/${course}/exams`, json({ topic_ids, num_questions, difficulty }));
export const getKey = (examId: string) => call<Exam>(`/exams/${examId}/key`);
export const gradeExam = (examId: string, answers: Record<string, string>) =>
  call<GradeResult>(`/exams/${examId}/grade`, json({ answers }));
