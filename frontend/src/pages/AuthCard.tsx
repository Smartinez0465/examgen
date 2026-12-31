import { useState, type FormEvent } from "react";
import { signIn, signUp } from "../auth";
import Brand from "../Brand";

type Mode = "signup" | "login";

// Mirrors the Supabase password setting, which is what actually enforces it.
export const PASSWORD_RULES: { label: string; test: (p: string) => boolean }[] = [
  { label: "At least 6 characters", test: (p) => p.length >= 6 },
  { label: "A lowercase letter", test: (p) => /[a-z]/.test(p) },
  { label: "A capital letter", test: (p) => /[A-Z]/.test(p) },
  { label: "A number", test: (p) => /[0-9]/.test(p) },
  { label: "A symbol (like ! @ # $)", test: (p) => /[!@#$%^&*()_+\-=[\]{};'\\:"|<>?,./`~]/.test(p) },
];

export default function AuthCard({ mode: initial, notice, onBack }: { mode: Mode; notice?: string; onBack: () => void }) {
  const [mode, setMode] = useState(initial);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const signup = mode === "signup";
  const weak = signup && !PASSWORD_RULES.every((r) => r.test(password));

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
                  aria-describedby={signup ? "password-rules" : undefined}
                  value={password} onChange={(e) => setPassword(e.target.value)} />
              </label>
              {signup && (
                <ul id="password-rules" className="rules" role="list" aria-label="Password rules" aria-live="polite">
                  {PASSWORD_RULES.map(({ label, test }) => {
                    const ok = test(password);
                    return (
                      <li key={label} className={ok ? "met" : undefined} aria-atomic="true">
                        <span aria-hidden="true">{ok ? "✓" : "○"} </span>
                        <span className="rule-label">{label}</span>
                        <span className="sr-only">{ok ? ", met" : ", not met"}</span>
                      </li>
                    );
                  })}
                </ul>
              )}
              {error && <p className="error" role="alert">{error}</p>}
              <button className="btn" disabled={busy || weak}>{signup ? "Sign up" : "Log in"}</button>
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
