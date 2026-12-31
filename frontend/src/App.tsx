import { useEffect, useRef, useState } from "react";
import type { Exam as ExamT, GradeResult } from "./api";
import Upload from "./pages/Upload";
import Topics from "./pages/Topics";
import Exam from "./pages/Exam";
import Key from "./pages/Key";
import Review from "./pages/Review";
import Welcome from "./pages/Welcome";
import AuthCard from "./pages/AuthCard";
import { getSession, onAuthChange, signOut, type Session } from "./auth";

type Step = "upload" | "topics" | "exam" | "key" | "review";

export default function App() {
  const [session, setSession] = useState<Session | null | undefined>(undefined); // undefined = still loading
  const [card, setCard] = useState<"signup" | "login" | null>(null); // logged out: null = welcome
  const [notice, setNotice] = useState("");
  const [logoutError, setLogoutError] = useState("");
  const wasIn = useRef(false);
  const loggingOut = useRef(false);

  useEffect(() => {
    let live = true;
    const apply = (s: Session | null) => {
      if (s) {
        setCard(null);
        setNotice("");
      } else if (wasIn.current) {
        const ended = !loggingOut.current;
        setCard(ended ? "login" : null);
        setNotice(ended ? "Your session ended. Please log in again." : "");
        setLogoutError("");
        loggingOut.current = false;
      }
      wasIn.current = !!s;
      setSession(s);
    };
    const unsubscribe = onAuthChange(apply);
    // a rejected getSession (failed refresh, missing config) counts as logged out
    getSession().then((s) => live && apply(s), () => live && apply(null));
    return () => { live = false; unsubscribe(); };
  }, []);

  async function logOut() {
    loggingOut.current = true;
    setLogoutError("");
    try {
      await signOut();
    } catch (e) {
      loggingOut.current = false;
      // auth-js may sign out before failing; an error then would surface after the next login
      if (wasIn.current) setLogoutError((e as Error).message);
    }
  }

  if (session === undefined) return null;
  if (!session) {
    return card
      ? <AuthCard mode={card} notice={notice} onBack={() => { setCard(null); setNotice(""); }} />
      : <Welcome onSignUp={() => setCard("signup")} onLogIn={() => setCard("login")} />;
  }
  return (
    <>
      <header className="topbar">
        <span className="brand"><img src="/robot.svg" alt="ExamGen robot logo" width={36} height={36} /> ExamGen</span>
        <span className="user">
          {session.email}
          <button className="btn btn-secondary" onClick={logOut}>Log out</button>
        </span>
      </header>
      {logoutError && <p className="error" role="alert">{logoutError}</p>}
      {/* keyed by account so one student's screen never carries over to another's */}
      <Flow key={session.email} />
    </>
  );
}

function Flow() {
  const [step, setStep] = useState<Step>("upload");
  const [course, setCourse] = useState("cs350");
  const [exam, setExam] = useState<ExamT | null>(null);
  const [result, setResult] = useState<GradeResult | null>(null);

  return (
    <main>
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
