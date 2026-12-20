import { useEffect, useState } from "react";
import { deleteDomain, listDomains, putDomain } from "../api/client.js";

export default function Domains() {
  const [rows, setRows] = useState(null);
  const [domain, setDomain] = useState("");
  const [listType, setListType] = useState("flagged");
  const [error, setError] = useState("");

  const load = () => listDomains().then(setRows).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function add(e) {
    e.preventDefault();
    setError("");
    try {
      await putDomain(domain.trim(), listType);
      setDomain("");
      load();
    } catch (err) {
      setError(err.message);
    }
  }
  async function remove(d) {
    await deleteDomain(d);
    load();
  }

  return (
    <>
      <h1>Website lists</h1>
      <p className="muted">Trusted and flagged sites change the website trust score. Changes apply to the next check.</p>
      <form onSubmit={add} className="row filters">
        <div>
          <label htmlFor="d-name" className="hint">Domain</label>
          <input id="d-name" type="text" placeholder="example.com" value={domain} onChange={(e) => setDomain(e.target.value)} required />
        </div>
        <div>
          <label htmlFor="d-type" className="hint">List</label>
          <select id="d-type" value={listType} onChange={(e) => setListType(e.target.value)}>
            <option value="trusted">Trusted</option>
            <option value="flagged">Flagged</option>
            <option value="neutral">Neutral</option>
          </select>
        </div>
        <button className="primary inline">Add or update</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {rows && rows.length === 0 && <p className="muted">No sites listed yet. Add one above.</p>}
      <ul className="list">
        {rows?.map((r) => (
          <li key={r.domain}>
            <span className="list-main static">
              <span className={`pill l-${r.list_type}`}>{r.list_type}</span>
              <span className="list-title">{r.domain}</span>
            </span>
            <button className="link danger" onClick={() => remove(r.domain)} aria-label={`Remove ${r.domain}`}>Remove</button>
          </li>
        ))}
      </ul>
    </>
  );
}
