import { useEffect, useState } from "react";
import { listUsers, updateUser } from "../api/client.js";

export default function AdminUsers({ currentUser }) {
  const [users, setUsers] = useState(null);
  const [error, setError] = useState("");
  const load = () => listUsers().then(setUsers).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function change(id, patch) {
    setError("");
    try {
      await updateUser(id, patch);
      load();
    } catch (e) {
      setError(e.message);
    }
  }
  return (
    <>
      <h1>People</h1>
      <p className="muted">Give someone the fact-checker role so they can review results and manage website lists.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <ul className="list">
        {users?.map((u) => (
          <li key={u.id}>
            <span className="list-main static">
              <span className="list-title">{u.email}{u.id === currentUser.id ? " (you)" : ""}</span>
              {!u.is_active && <span className="pill l-flagged">Deactivated</span>}
            </span>
            <select aria-label={`Role for ${u.email}`} value={u.role} disabled={u.id === currentUser.id}
                    onChange={(e) => change(u.id, { role: e.target.value })}>
              <option value="registered">Reader</option>
              <option value="factchecker">Fact-checker</option>
              <option value="admin">Admin</option>
            </select>
            {u.id !== currentUser.id && (
              <button className="link danger" onClick={() => change(u.id, { is_active: !u.is_active })}>
                {u.is_active ? "Deactivate" : "Reactivate"}
              </button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
