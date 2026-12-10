import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/endpoints";
import { useDebounce, useFetch } from "../hooks/useFetch";
import { Async, BarCard, DemoBadge, Notice, PageHeader, Pagination, ResultTable, SearchBar, SourceBadge } from "../components/common";
import { asList, money, moneyOr, text } from "../utils/format";

const SCOPE = {
  lab_published_rate: ["Lab's own rate", "b-ok"],
  aggregator_listing: ["Booking-site listing", "b-warn"],
};
const ScopeBadge = ({ scope }) => {
  const [label, cls] = SCOPE[scope] || [scope || "—", "b-gray"];
  return <span className={"badge " + cls}>{label}</span>;
};

const priceCell = (r) => (
  <>
    {moneyOr(r.price_pkr)}
    {r.list_price_pkr ? <span className="muted small"> (list {money(r.list_price_pkr)})</span> : null}
  </>
);

const columns = [
  { label: "Test", render: (r) => <><b>{text(r.test_name)}</b>{r.test_code ? <span className="muted small"> · code {r.test_code}</span> : null}</> },
  { label: "Provider", render: (r) => text(r.provider) },
  { label: "Price", align: "r", render: priceCell },
  { label: "Type", render: (r) => <ScopeBadge scope={r.price_scope} /> },
  { label: "Source", render: (r) => <><SourceBadge status={r.verification_status} url={r.source_url} /> <DemoBadge show={r.is_synthetic} /></> },
];

export default function LabPrices() {
  const [name, setName] = useState(() => new URLSearchParams(window.location.search).get("q") || "");
  const [prov, setProv] = useState("");
  const [sort, setSort] = useState("price_asc");
  const [synthetic, setSynthetic] = useState("exclude");
  const [page, setPage] = useState(1);
  const dname = useDebounce(name);
  const dprov = useDebounce(prov);
  useEffect(() => setPage(1), [dname, dprov, sort, synthetic]);

  const res = useFetch(() => api.labTests({ name: dname, provider: dprov, sort, synthetic, page, page_size: 20 }), [dname, dprov, sort, synthetic, page]);
  const providers = useFetch(() => api.labProviders({ synthetic }), [synthetic]);
  const cmp = useFetch(() => (dname ? api.labCompare({ test: dname, synthetic }) : Promise.resolve(null)), [dname, synthetic]);

  return (
    <>
      <PageHeader title="Lab Test Prices" sub="Search a test and compare what providers charge. A blank price means the source did not publish one." />
      <p><Link to="/directory/diagnostic-packages">Explore diagnostic package examples →</Link></p>
      <div className="filters">
        <SearchBar value={name} onChange={setName} placeholder="Test name or code, e.g. CBC" />
        <label>Provider<input value={prov} onChange={(e) => setProv(e.target.value)} placeholder="any" /></label>
        <label>Sort
          <select value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="price_asc">Price: low → high</option>
            <option value="price_desc">Price: high → low</option>
            <option value="test_name">Test name</option>
          </select>
        </label>
        <label>Demo data
          <select value={synthetic} onChange={(e) => setSynthetic(e.target.value)}>
            <option value="include">Include</option>
            <option value="exclude">Hide</option>
            <option value="only">Only demo</option>
          </select>
        </label>
      </div>

      {dname && (
        <div className="card">
          <h2>Comparison for “{dname}”</h2>
          <Async q={cmp}>
            {(c) => {
              if (!c) return null;
              const results = asList(c.results, "results");
              if (!results.length) return <p className="muted">No test matches “{dname}” exactly. Try a different name or the test code.</p>;
              const priced = results.filter((r) => r.price_pkr !== null && r.price_pkr !== undefined).map((r) => ({ label: `${r.provider || "?"} (${r.price_scope === "aggregator_listing" ? "site" : "lab"})`, value: Number(r.price_pkr) }));
              return (
                <>
                  {c.note && <p className="muted small">{c.note}</p>}
                  {c.cheapest && <p>Cheapest: <b>{text(c.cheapest.provider)}</b> at {money(c.cheapest.price_pkr)}</p>}
                  <ResultTable columns={columns} rows={results} />
                  {priced.length >= 2 && <BarCard title="Price by provider (PKR)" rows={priced} horizontal height={Math.max(180, priced.length * 38)} />}
                </>
              );
            }}
          </Async>
        </div>
      )}

      <Async q={res}>
        {(d) => (
          <>
            <Notice text={d.notice} />
            <ResultTable columns={columns} rows={asList(d)} />
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>

      <h2 style={{ marginTop: 24 }}>Providers at a glance</h2>
      <Async q={providers}>
        {(p) => (
          <>
            {p.note && <p className="muted small">{p.note}</p>}
            <ResultTable
              columns={[
                { label: "Provider", render: (r) => <b>{text(r.provider)}</b> },
                { label: "Price records", align: "r", render: (r) => text(r.price_record_count) },
                { label: "Average", align: "r", render: (r) => money(r.average_price) },
                { label: "Lowest", align: "r", render: (r) => money(r.minimum_price) },
                { label: "Highest", align: "r", render: (r) => money(r.maximum_price) },
              ]}
              rows={asList(p.providers, "providers")}
            />
          </>
        )}
      </Async>
    </>
  );
}
