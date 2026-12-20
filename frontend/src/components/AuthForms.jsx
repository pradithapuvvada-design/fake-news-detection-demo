import { useState } from "react";
import { forgotPassword, login, register, resetPassword } from "../api/client.js";

export default function AuthForms({ onLoggedIn, resetToken, onResetDone }) {
  const [mode, setMode] = useState(resetToken ? "reset" : "login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError("");
    setInfo("");
    setBusy(true);
    try {
      if (mode === "register") {
        await register(email, password);
        onLoggedIn(await login(email, password));
      } else if (mode === "login") {
        onLoggedIn(await login(email, password));
      } else if (mode === "forgot") {
        await forgotPassword(email);
        setInfo("If that email has an account, a reset link is on its way.");
      } else if (mode === "reset") {
        await resetPassword(resetToken, password);
        setInfo("Password updated. You can log in now.");
        setMode("login");
        onResetDone?.();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const titles = { login: "Log in", register: "Create an account", forgot: "Reset your password", reset: "Choose a new password" };
  return (
    <form className="card narrow" onSubmit={submit}>
      <h1>{titles[mode]}</h1>
      {mode !== "reset" && (
        <>
          <label htmlFor="email" className="hint">Email</label>
          <input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </>
      )}
      {mode !== "forgot" && (
        <>
          <label htmlFor="password" className="hint">{mode === "reset" ? "New password" : "Password"} (at least 8 characters)</label>
          <input id="password" type="password" minLength={8} required autoComplete={mode === "login" ? "current-password" : "new-password"}
                 value={password} onChange={(e) => setPassword(e.target.value)} />
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {info && <p className="muted" role="status">{info}</p>}
      <button className="primary" disabled={busy}>
        {{ login: "Log in", register: "Create account", forgot: "Send reset link", reset: "Save password" }[mode]}
      </button>
      <p className="muted small-top">
        {mode === "login" && (<>
          New here? <button type="button" className="link" onClick={() => setMode("register")}>Create an account</button>{" "}
          <button type="button" className="link" onClick={() => setMode("forgot")}>Forgot your password?</button>
        </>)}
        {mode !== "login" && <button type="button" className="link" onClick={() => setMode("login")}>Back to log in</button>}
      </p>
    </form>
  );
}
