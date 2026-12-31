import { useState, type FormEvent } from "react";
import { signIn, signUp } from "../auth";
import Brand from "../Brand";

type Mode = "signup" | "login";

export default function AuthCard({ mode: initial, notice, onBack }: { mode: Mode; notice?: string; onBack: () => void }) {
  const [mode, setMode] = useState(initial);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const signup = mode === "signup";

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      // a successful login reaches App through onAuthChange
      await (signup ? signUp : signIn)(email, password);
      if (signup) setSent(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function switchMode() {
    setMode(signup ? "login" : "signup");
    setError("");
    setSent(false);
  }

  return (
    <>
      <header className="topbar">
        <Brand />
      </header>
      <main className="auth">
        <div className="card">
          <h1>{signup ? "Create your account" : "Log in"}</h1>
          {notice && !signup && <p role="status">{notice}</p>}
          {sent ? (
            <p role="status">Check your email to confirm your account, then log in.</p>
          ) : (
            <form onSubmit={submit}>
              <label>Email
                <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
              </label>
              <label>Password
                <input type="password" required minLength={6} autoComplete={signup ? "new-password" : "current-password"}
                  value={password} onChange={(e) => setPassword(e.target.value)} />
              </label>
              {error && <p className="error" role="alert">{error}</p>}
              <button className="btn" disabled={busy}>{signup ? "Sign up" : "Log in"}</button>
            </form>
          )}
          <div className="actions">
            <button className="link-btn" onClick={switchMode} disabled={busy}>
              {signup ? "Already have an account? Log in" : "New here? Sign up"}
            </button>
            <button className="btn btn-secondary" onClick={onBack}>Back</button>
          </div>
        </div>
      </main>
    </>
  );
}
