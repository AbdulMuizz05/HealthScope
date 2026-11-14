import { useEffect, useState } from "react";
import { api } from "../api/endpoints";
import { useDebounce, useFetch } from "../hooks/useFetch";
import { Async, DemoBadge, PageHeader, Pagination, ResultTable, SearchBar, SourceBadge } from "../components/common";
import { asList, money, moneyOr, text } from "../utils/format";

export default function Services() {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState(null);
  const dq = useDebounce(q);
  useEffect(() => setPage(1), [dq, cat]);
  const res = useFetch(() => api.services({ q: dq, category: cat, page, page_size: 20 }), [dq, cat, page]);
  const cats = useFetch(() => api.serviceCategories(), []);
  const detail = useFetch(() => (sel ? api.service(sel) : Promise.resolve(null)), [sel]);
  const catList = asList(cats.data && cats.data.categories, "categories");

  return (
    <>
      <PageHeader title="Services & Lab Tests Catalog" sub="Standard service names, aliases and categories. Select a row to see which facilities claim it and its lab prices." />
      <div className="filters">
        <SearchBar value={q} onChange={setQ} placeholder="Service name or alias…" />
        <label>Category
          <select value={cat} onChange={(e) => setCat(e.target.value)}>
            <option value="">All</option>
            {catList.map((c) => <option key={c.category} value={c.category}>{c.category} ({c.count})</option>)}
          </select>
        </label>
      </div>
      <Async q={res}>
        {(d) => (
          <>
            <ResultTable
              columns={[
                { label: "Service", render: (s) => <b>{text(s.name)}</b> },
                { label: "Category", render: (s) => text(s.category) },
                { label: "Also known as", render: (s) => (Array.isArray(s.aliases) && s.aliases.length ? s.aliases.join(", ") : "—") },
              ]}
              rows={asList(d)}
              onRowClick={(s) => setSel(s.name)}
            />
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>
      {sel && (
        <div className="card" style={{ marginTop: 18 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h2>{sel}</h2>
            <button className="ghost sm" onClick={() => setSel(null)}>Close</button>
          </div>
          <Async q={detail}>
            {(s) => {
              if (!s) return null;
              const lp = s.lab_prices || {};
              return (
                <>
                  <p className="muted">
                    Lab price records: {lp.count || 0}
                    {lp.min !== null && lp.min !== undefined ? ` · from ${money(lp.min)} to ${money(lp.max)}` : ""}
                  </p>
                  <h3>Facilities claiming this service</h3>
                  <ResultTable
                    columns={[
                      { label: "Facility", render: (c) => <b>{text(c.facility_name)}</b> },
                      { label: "Claim", render: (c) => text(c.claim_type) },
                      { label: "Price", align: "r", render: (c) => moneyOr(c.price_pkr) },
                      { label: "Flags", render: (c) => <><SourceBadge status={c.verification_status} url={c.source_url} /> <DemoBadge show={c.is_synthetic} /></> },
                    ]}
                    rows={asList(s.facility_claims, "facility_claims")}
                    empty="No facility has claimed this service yet."
                  />
                </>
              );
            }}
          </Async>
        </div>
      )}
    </>
  );
}
