import { useEffect, useState } from "react";
import { deleteAccount, isLoggedIn, logout, me } from "./api/client.js";
import AdminUsers from "./components/AdminUsers.jsx";
import Analyze from "./components/Analyze.jsx";
import AuthForms from "./components/AuthForms.jsx";
import Domains from "./components/Domains.jsx";
import History from "./components/History.jsx";
import Moderation from "./components/Moderation.jsx";

const resetToken = new URLSearchParams(window.location.search).get("reset_token");

export default function App() {
  const [user, setUser] = useState(null);
  const [view, setView] = useState(resetToken ? "auth" : "check");
  const [ready, setReady] = useState(!isLoggedIn());

  useEffect(() => {
    if (isLoggedIn()) me().then(setUser).catch(() => {}).finally(() => setReady(true));
    const onLogout = () => { setUser(null); setView("check"); };
    window.addEventListener("fnd-logout", onLogout);
    return () => window.removeEventListener("fnd-logout", onLogout);
  }, []);

  const staff = user && (user.role === "factchecker" || user.role === "admin");
  const nav = [
    { id: "check", label: "Check" },
    ...(user ? [{ id: "history", label: "History" }] : []),
    ...(staff ? [{ id: "review", label: "Review" }, { id: "domains", label: "Websites" }] : []),
    ...(user?.role === "admin" ? [{ id: "people", label: "People" }] : []),
  ];

  async function removeAccount() {
    if (!window.confirm("Delete your account and all your history? This cannot be undone.")) return;
    await deleteAccount();
    logout();
  }

  if (!ready) return <main className="page"><p className="muted">Loading…</p></main>;

  return (
    <>
      <nav className="topbar" aria-label="Main">
        <span className="brand">TruthLens <span className="brand-subtitle">News credibility checker</span></span>
        <div className="navlinks">
          {nav.map((n) => (
            <button key={n.id} className={view === n.id ? "navlink active" : "navlink"} aria-current={view === n.id ? "page" : undefined}
                    onClick={() => setView(n.id)}>{n.label}</button>
          ))}
        </div>
        <div className="account">
          {user ? (
            <>
              <span className="muted small">{user.email}</span>
              <button className="link" onClick={logout}>Log out</button>
              <button className="link danger" onClick={removeAccount}>Delete account</button>
            </>
          ) : (
            <button className="link" onClick={() => setView("auth")}>Log in</button>
          )}
        </div>
      </nav>

      <main className="page">
        {view === "auth" && !user && (
          <AuthForms
            resetToken={resetToken}
            onResetDone={() => window.history.replaceState({}, "", window.location.pathname)}
            onLoggedIn={(u) => { setUser(u); setView("check"); }}
          />
        )}
        {view === "check" && <Analyze user={user} onRequireLogin={() => setView("auth")} />}
        {view === "history" && user && <History user={user} />}
        {view === "review" && staff && <Moderation />}
        {view === "domains" && staff && <Domains />}
        {view === "people" && user?.role === "admin" && <AdminUsers currentUser={user} />}
      </main>
    </>
  );
}
