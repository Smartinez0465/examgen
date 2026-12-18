import { useState } from "react";
import type { Exam as ExamT, GradeResult } from "./api";
import Upload from "./pages/Upload";
import Topics from "./pages/Topics";
import Exam from "./pages/Exam";
import Key from "./pages/Key";
import Review from "./pages/Review";

type Step = "upload" | "topics" | "exam" | "key" | "review";

export default function App() {
  const [step, setStep] = useState<Step>("upload");
  const [course, setCourse] = useState("cs350");
  const [exam, setExam] = useState<ExamT | null>(null);
  const [result, setResult] = useState<GradeResult | null>(null);

  return (
    <main>
      <h1>ExamGen</h1>
      {step === "upload" && <Upload onDone={(c) => { setCourse(c); setStep("topics"); }} />}
      {step === "topics" && <Topics course={course} onExam={(e) => { setExam(e); setStep("exam"); }} />}
      {step === "exam" && exam && (
        <Exam exam={exam} onDone={(k, r) => { setExam(k); setResult(r); setStep("key"); }} />
      )}
      {step === "key" && exam && result && <Key exam={exam} result={result} onNext={() => setStep("review")} />}
      {step === "review" && <Review sections={result?.review ?? []} onNewExam={() => { setExam(null); setResult(null); setStep("topics"); }} onRestart={() => { setExam(null); setResult(null); setStep("upload"); }} />}
    </main>
  );
}
