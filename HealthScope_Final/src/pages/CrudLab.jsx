import { useEffect, useState } from "react";
import { api } from "../api/endpoints";
import { useFetch } from "../hooks/useFetch";
import { Async, DemoBadge, Pagination, ResultTable, SourceBadge } from "../components/common";
import { asList, money, pick, text } from "../utils/format";

const blank = { facility_name: "", service_name: "", claim_type: "offers", price_pkr: "", text_value: "", verification_status: "unverified", source_url: "" };

export default function CrudLab() {
  const [key, setKey] = useState(() => {
    try { return localStorage.getItem("hs_api_key") || ""; } catch { return ""; }
  });
  const [page, setPage] = useState(1);
  const [form, setForm] = useState(blank);
  const [editing, setEditing] = useState(null); // claim_id
  const [msg, setMsg] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const [onlyDemo, setOnlyDemo] = useState("include");

  useEffect(() => {
    try { localStorage.setItem("hs_api_key", key); } catch { /* ignore */ }
  }, [key]);

  const list = useFetch(() => api.claims({ synthetic: onlyDemo, page, page_size: 10 }), [page, onlyDemo]);
  const facs = useFetch(() => api.facilities({ page_size: 100 }), []);
  const svcs = useFetch(() => api.services({ page_size: 100 }), []);
  const facNames = asList(facs.data).map((f) => f.name).filter(Boolean);
  const svcNames = asList(svcs.data).map((s) => s.name).filter(Boolean);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  function body() {
    const b = {
      facility_name: form.facility_name.trim(),
      service_name: form.service_name.trim(),
      claim_type: form.claim_type.trim() || "offers",
      verification_status: form.verification_status,
    };
    // Backend rule: a price is only allowed when value_status is "as_published",
    // and a claim with value_status "not_published" must have price_pkr = null.
    if (form.price_pkr !== "") {
      b.price_pkr = Number(form.price_pkr);
      b.value_status = "as_published";
    } else if (editing) {
      b.price_pkr = null;
      b.value_status = "not_published";
    }
    if (form.text_value.trim()) b.text_value = form.text_value.trim();
    if (form.source_url.trim()) b.source_url = form.source_url.trim();
    return b;
  }

  async function submit(e) {
    e.preventDefault();
    setMsg(null); setErr(null); setBusy(true);
    try {
      const b = body();
      if (editing) {
        const { facility_name, ...upd } = b; // identity is not editable
        await api.updateClaim(editing, upd);
        setMsg("Claim updated.");
      } else {
        await api.createClaim({ ...b, is_synthetic: true }); // always demo data from this form
        setMsg("Demo claim created.");
      }
      setForm(blank); setEditing(null); list.reload();
    } catch (ex) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(c) {
    const id = pick(c, "claim_id", "_id");
    if (!window.confirm(`Delete claim ${id}?`)) return;
    setMsg(null); setErr(null);
    try { await api.deleteClaim(id); setMsg("Claim deleted."); list.reload(); } catch (ex) { setErr(ex.message); }
  }

  function edit(c) {
    setEditing(pick(c, "claim_id", "_id"));
    setForm({
      facility_name: c.facility_name || "", service_name: c.service_name || "", claim_type: c.claim_type || "offers",
      price_pkr: c.price_pkr ?? "", text_value: c.text_value || "", verification_status: c.verification_status || "unverified", source_url: c.source_url || "",
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  return (
    <>
      <h1>CRUD Lab</h1>
      <p className="sub">Create, edit and delete facility-service claims. Records made here are always labelled as demo data (<code>is_synthetic: true</code>).</p>

      <div className="card">
        <h3>API key</h3>
        <p className="muted small">Writes are disabled on the backend until <code>API_KEY</code> is set in its <code>.env</code>. Enter the same value here.</p>
        <input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="X-API-Key" style={{ width: 320, maxWidth: "100%" }} />
      </div>

      <form className="card" onSubmit={submit}>
        <h2>{editing ? `Edit claim ${editing}` : "New demo claim"}</h2>
        <div className="form">
          <label>Facility name * (pick from the list or type)<input required list="fac-list" disabled={!!editing} value={form.facility_name} onChange={set("facility_name")} /></label>
          <label>Service name * (pick from the list or type)<input required list="svc-list" value={form.service_name} onChange={set("service_name")} /></label>
          <datalist id="fac-list">{facNames.map((n) => <option key={n} value={n} />)}</datalist>
          <datalist id="svc-list">{svcNames.map((n) => <option key={n} value={n} />)}</datalist>
          <label>Claim type<input value={form.claim_type} onChange={set("claim_type")} pattern="[a-z_ ]{2,40}" title="lowercase letters, spaces or underscores" /></label>
          <label>Price (PKR)<input type="number" min="0.01" step="0.01" value={form.price_pkr} onChange={set("price_pkr")} /></label>
          <label>Verification
            <select value={form.verification_status} onChange={set("verification_status")}>
              <option value="unverified">unverified</option><option value="verified">verified</option><option value="parsed_from_official_source">parsed_from_official_source</option>
            </select>
          </label>
          <label>Source URL<input type="url" value={form.source_url} onChange={set("source_url")} placeholder="https://…" /></label>
          <label className="full">Description<input value={form.text_value} onChange={set("text_value")} /></label>
        </div>
        <div className="row" style={{ marginTop: 14 }}>
          <button disabled={busy}>{busy ? "Saving…" : editing ? "Save changes" : "Create claim"}</button>
          {editing && <button type="button" className="ghost" onClick={() => { setEditing(null); setForm(blank); }}>Cancel</button>}
        </div>
        {msg && <div className="msg-ok">✓ {msg}</div>}
        {err && <div className="state err" style={{ marginTop: 10 }}>⚠ {err}</div>}
      </form>

      <div className="filters">
        <label>Show
          <select value={onlyDemo} onChange={(e) => { setOnlyDemo(e.target.value); setPage(1); }}>
            <option value="include">All claims</option><option value="only">Demo only</option><option value="exclude">Real only</option>
          </select>
        </label>
      </div>
      <Async q={list}>
        {(d) => (
          <>
            <ResultTable
              empty="No claims yet. Create one above."
              columns={[
                { label: "ID", render: (c) => <span className="small">{text(pick(c, "claim_id", "_id"))}</span> },
                { label: "Facility", render: (c) => text(c.facility_name) },
                { label: "Service", render: (c) => text(c.service_name) },
                { label: "Price", align: "r", render: (c) => money(c.price_pkr) },
                { label: "Flags", render: (c) => <><SourceBadge status={c.verification_status} url={c.source_url} /> <DemoBadge show={c.is_synthetic} /></> },
                { label: "Actions", render: (c) => (
                  <span className="row">
                    <button className="ghost sm" onClick={() => edit(c)}>Edit</button>
                    {c.is_synthetic && <button className="danger sm" onClick={() => remove(c)}>Delete</button>}
                  </span>
                ) },
              ]}
              rows={asList(d)}
            />
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>
    </>
  );
}
