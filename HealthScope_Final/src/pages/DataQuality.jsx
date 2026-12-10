import { useState } from "react";
import { api } from "../api/endpoints";
import { useFetch } from "../hooks/useFetch";
import { Async, DemoBadge, PageHeader, Pagination, ResultTable, Tiles } from "../components/common";
import { asList, fmtDate, num, text } from "../utils/format";

const NAMES = {
  companies: "Companies", products: "Medicines", packs: "Packs", facilities: "Facilities",
  facility_service_claims: "Service claims", lab_test_prices: "Lab test prices", price_changes: "Price changes",
  price_observations: "Price observations", crawl_runs: "Data collections", services: "Services",
};
const nm = (k) => NAMES[k] || k.replace(/_/g, " ");

export default function DataQuality() {
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState(null);
  const dq = useFetch(() => api.dataQuality(), []);
  const stats = useFetch(() => api.stats(), []);
  const runs = useFetch(() => api.crawlRuns({ page, page_size: 10 }), [page]);
  const run = useFetch(() => (sel ? api.crawlRun(sel) : Promise.resolve(null)), [sel]);

  return (
    <>
      <PageHeader title="Data Quality & Sources" sub="Where the data came from, when it was collected, how verified it is, and which parts are demo data." />
      <Async q={stats}>{(d) => <Tiles items={Object.entries(d.counts || {}).map(([k, v]) => [nm(k), v])} />}</Async>

      <Async q={dq}>
        {(d) => {
          const ver = Object.entries(d.verification_status || {});
          const syn = Object.entries(d.synthetic_records || {});
          const gaps = Array.isArray(d.known_gaps) ? d.known_gaps : [];
          return (
            <div className="grid g2">
              <div className="card">
                <h2>Verification status</h2>
                <ResultTable
                  columns={[
                    { label: "Collection", render: (r) => <b>{nm(r[0])}</b> },
                    { label: "Status (records)", render: (r) => Object.entries(r[1]).map(([s, c]) => <div key={s}><span className="badge b-gray">{s.replace(/_/g, " ")}</span> {num(c)}</div>) },
                  ]}
                  rows={ver}
                />
              </div>
              <div className="card">
                <h2>Demo (synthetic) records</h2>
                <ResultTable
                  columns={[
                    { label: "Collection", render: (r) => <b>{nm(r[0])}</b> },
                    { label: "Demo", align: "r", render: (r) => num(r[1].synthetic) },
                    { label: "Total", align: "r", render: (r) => num(r[1].total) },
                    { label: "", render: (r) => <DemoBadge show={r[1].synthetic > 0} /> },
                  ]}
                  rows={syn}
                />
              </div>
              <div className="card" style={{ gridColumn: "1 / -1" }}>
                <h2>Known gaps</h2>
                {gaps.length ? <ul style={{ margin: 0, paddingLeft: 20 }}>{gaps.map((g, i) => <li key={i}>{g}</li>)}</ul> : <p className="muted">None reported.</p>}
              </div>
            </div>
          );
        }}
      </Async>

      <h2>Data collections (crawl runs)</h2>
      <Async q={runs}>
        {(d) => (
          <>
            <ResultTable
              columns={[
                { label: "Snapshot", render: (r) => <b>{text(r.snapshot_id)}</b> },
                { label: "Started", render: (r) => fmtDate(r.started_at) },
                { label: "Finished", render: (r) => fmtDate(r.finished_at) },
                { label: "Pages", align: "r", render: (r) => num(r.pages_fetched) },
                { label: "Records", align: "r", render: (r) => num(r.records_parsed) },
                { label: "Unique packs", align: "r", render: (r) => num(r.unique_packs) },
                { label: "Complete", render: (r) => (r.complete ? "✓ yes" : "no") },
              ]}
              rows={asList(d)}
              onRowClick={(r) => setSel(r.snapshot_id)}
            />
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>
      {sel && (
        <div className="card" style={{ marginTop: 18 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h2>Collection details</h2>
            <button className="ghost sm" onClick={() => setSel(null)}>Close</button>
          </div>
          <Async q={run}>
            {(r) =>
              r ? (
                <dl className="kv">
                  <dt>Snapshot</dt><dd>{text(r.snapshot_id)}</dd>
                  <dt>Source</dt><dd>{r.source_url ? <a href={r.source_url} target="_blank" rel="noreferrer">{r.source_url}</a> : "—"}</dd>
                  <dt>Pages fetched</dt><dd>{num(r.pages_fetched)} of {num(r.total_pages_reported)}</dd>
                  <dt>Records parsed</dt><dd>{num(r.records_parsed)}</dd>
                  <dt>Duplicate rows</dt><dd>{num(r.duplicate_rows)}</dd>
                  <dt>Unique packs reported</dt><dd>{num(r.unique_packs)}</dd>
                  <dt>Observations stored</dt><dd>{num(r.observation_count)}</dd>
                  <dt>Price changes found</dt><dd>{num(r.price_change_count)}</dd>
                  <dt>robots.txt checked</dt><dd>{r.robots ? `${fmtDate(r.robots.checked_at)} (HTTP ${r.robots.status})` : "—"}</dd>
                  {r.discrepancy_note && (<><dt>Discrepancy</dt><dd>{r.discrepancy_note}</dd></>)}
                </dl>
              ) : null
            }
          </Async>
        </div>
      )}
    </>
  );
}
