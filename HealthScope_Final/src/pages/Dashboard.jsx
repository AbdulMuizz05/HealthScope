import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/endpoints";
import { useFetch } from "../hooks/useFetch";
import { Async, BarCard, Notice, Tiles } from "../components/common";
import { fmtDate, num } from "../utils/format";
import ExtendedAnalytics from "./ExtendedAnalytics";

const LABELS = {
  companies: "Companies",
  products: "Medicines",
  packs: "Pack prices",
  price_observations: "Price observations",
  price_changes: "Price changes",
  crawl_runs: "Data collections",
  facilities: "Facilities",
  services: "Services",
  facility_service_claims: "Service claims",
  lab_test_prices: "Lab test prices",
  blood_centres: "Blood centres",
  specialty_centres: "Specialty centres",
  diagnostic_packages: "Diagnostic packages (demo)",
  diagnostic_package_items: "Package tests (demo)",
  facility_service_offerings: "Service offerings (demo)",
  dialysis_centres: "Dialysis centres (demo)",
  physiotherapy_centres: "Physiotherapy centres (demo)",
  rehabilitation_centres: "Rehabilitation centres (demo)",
  blood_centres_demo: "Blood centre examples",
};

const CHIPS = [
  { label: "What does Panadol cost?", to: "/medicines?q=panadol" },
  { label: "Cheaper alternative to paracetamol", to: "/medicines?q=paracetamol" },
  { label: "Insulin prices", to: "/medicines?q=insulin" },
  { label: "Compare a CBC test price", to: "/labs?q=CBC" },
  { label: "Hospitals near me", to: "/facilities" },
];

const TOPICS = [
  { ico: "💊", t: "Medicine prices", links: [["What is the price of Panadol?", "/medicines?q=panadol"], ["Find a cheaper alternative to Augmentin", "/medicines?q=augmentin"]] },
  { ico: "🏭", t: "Companies", links: [["Which company makes the most medicines?", "/companies"], ["Show a company's licence details", "/companies"]] },
  { ico: "🧪", t: "Lab tests", links: [["Compare the price of a CBC test", "/labs?q=CBC"], ["Which lab charges the least?", "/labs"]] },
  { ico: "📍", t: "Facilities & map", links: [["Hospitals and pharmacies near Islamabad", "/facilities"], ["Which labs offer a blood sugar test?", "/services"]] },
  { ico: "📈", t: "Price changes", links: [["Which medicine prices went up?", "/price-changes"], ["What changed since the last update?", "/price-changes"]] },
  { ico: "🔍", t: "Data & sources", links: [["Where does this data come from?", "/data-quality"], ["How verified is it?", "/data-quality"]] },
  { ico: "🩸", t: "Blood & specialty centres", links: [["Browse blood centres", "/directory/blood-centres"], ["Explore specialty centres", "/directory/specialty-centres"]] },
  { ico: "🩺", t: "Diagnostic packages", links: [["Explore demo packages and tests", "/directory/diagnostic-packages"], ["Browse demo service offerings", "/directory/offerings"]] },
  { ico: "🏥", t: "Rehabilitation & therapy", links: [["Dialysis centre examples", "/directory/dialysis-centres"], ["Physiotherapy and rehabilitation examples", "/directory/physiotherapy-centres"]] },
];

const PROBLEMS = [
  { n: "1,085", t: "Prices buried in pages", p: "Official DRAP medicine prices are published across roughly 1,085 web pages, so searching or comparing a single medicine is slow and frustrating." },
  { n: "2×", t: "Lab prices live elsewhere", p: "Laboratory test rates and healthcare services sit on different websites with different formats, so people cannot easily compare what they will pay." },
  { n: "?", t: "Nobody shows the source", p: "Prices rarely say where they came from, when they were collected, or whether anyone verified them. HealthScope shows all three for every record." },
];

const STEPS = [
  { t: "MongoDB Atlas", s: "Two databases, medicine_real and healthscope, with schema validation and indexes." },
  { t: "FastAPI backend", s: "Documented endpoints for search, filters, aggregation and CRUD." },
  { t: "React frontend", s: "This website: search, compare, map and charts on live data." },
  { t: "Source on every record", s: "Source link, collection date, verification status and demo-data flag." },
];

export default function Dashboard() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const stats = useFetch(() => api.stats(), []);
  const bands = useFetch(() => api.priceBands(), []);
  const cats = useFetch(() => api.categories(), []);
  const top = useFetch(() => api.companyProductCounts({ limit: 10 }), []);
  const c = (stats.data && stats.data.counts) || {};
  const lc = stats.data && stats.data.latest_crawl;

  function submit(e) {
    e.preventDefault();
    nav(q.trim() ? `/medicines?q=${encodeURIComponent(q.trim())}` : "/medicines");
  }

  return (
    <>
      {/* ---------- hero ---------- */}
      <section className="hero">
        <div className="hero-pill">
          <span className="dot" />
          {c.packs ? `Searching ${num(c.packs)} prices from ${lc && lc.pages_fetched ? num(lc.pages_fetched) + " DRAP pages" : "official sources"}` : "Medicine prices & healthcare services in Pakistan"}
        </div>
        <h1 className="hero-title">
          Know the price <em>before</em> you pay.
        </h1>
        <p className="hero-sub">
          Search medicine prices, compare laboratory test rates and find healthcare facilities across Pakistan. Every record shows its source and verification status.
        </p>
        <form className="hero-search" onSubmit={submit}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. What does Panadol cost?" aria-label="Search medicines" />
          <button type="submit" aria-label="Search">→</button>
        </form>
        <div className="chips">
          {CHIPS.map((x) => (
            <button key={x.label} className="chip" onClick={() => nav(x.to)}>{x.label}</button>
          ))}
        </div>
      </section>

      {/* ---------- browse by topic ---------- */}
      <section className="section">
        <div className="section-head"><h2>Browse by topic</h2></div>
        <div className="topics">
          {TOPICS.map((t) => (
            <div key={t.t} className="topic">
              <div className="topic-top">
                <div className="topic-ico">{t.ico}</div>
                <b>{t.t}</b>
              </div>
              <ul className="qlist">
                {t.links.map(([label, to]) => (
                  <li key={label}><Link to={to}><span>↳</span>{label}</Link></li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      {/* ---------- what it solves ---------- */}
      <section className="section">
        <div className="section-head"><h2>What HealthScope solves</h2></div>
        <p className="lead">
          Finding a fair price for a medicine or a lab test in Pakistan means digging through <em>scattered, unverified</em> sources.
        </p>
        <div className="cards3">
          {PROBLEMS.map((p) => (
            <div className="problem" key={p.t}>
              <div className="num">{p.n}</div>
              <h3>{p.t}</h3>
              <p>{p.p}</p>
            </div>
          ))}
        </div>
        {c.products && (
          <div className="hero-stats">
            <div><b>{num(c.products)}</b>medicines</div>
            <div><b>{num(c.packs)}</b>pack prices</div>
            <div><b>{num(c.companies)}</b>companies</div>
            <div><b>{num(c.lab_test_prices)}</b>lab test prices</div>
            <div><b>{num(c.facilities)}</b>primary facility records</div>
          </div>
        )}
      </section>

      {/* ---------- how it works ---------- */}
      <section className="section">
        <div className="section-head"><h2>How it works</h2></div>
        <div className="steps">
          {STEPS.map((s) => (
            <div className="step" key={s.t}><b>{s.t}</b><span>{s.s}</span></div>
          ))}
        </div>
        <p className="muted small" style={{ marginTop: 12 }}>Advanced Databases · Project · MongoDB Atlas + Python FastAPI + React.</p>
      </section>

      {/* ---------- live snapshot ---------- */}
      <section className="section">
        <div className="section-head"><h2>Live database snapshot</h2></div>
        <Async q={stats}>
          {(d) => {
            const counts = d.counts || {};
            const syn = d.synthetic_counts || {};
            const l = d.latest_crawl;
            return (
              <>
                <Tiles items={Object.entries(counts).map(([k, v]) => [LABELS[k] || k.replace(/_/g, " "), v])} />
                {(syn.price_changes > 0 || syn.facility_service_claims > 0) && (
                  <Notice text={`Some records are demo data and are labelled as such: ${syn.price_changes || 0} price changes and ${syn.facility_service_claims || 0} service claims.`} />
                )}
                {l && (
                  <div className="card">
                    <h3>Latest data collection (crawl of DRAP prices)</h3>
                    <dl className="kv">
                      <dt>Snapshot</dt><dd>{l.snapshot_id}</dd>
                      <dt>Started</dt><dd>{fmtDate(l.started_at)}</dd>
                      <dt>Finished</dt><dd>{fmtDate(l.finished_at)}</dd>
                      <dt>Pages fetched</dt><dd>{num(l.pages_fetched)}</dd>
                      <dt>Records parsed</dt><dd>{num(l.records_parsed)}</dd>
                      <dt>Unique packs</dt><dd>{num(l.unique_packs)}</dd>
                    </dl>
                  </div>
                )}
              </>
            );
          }}
        </Async>
        <div className="grid g2">
          <Async q={bands}>{(d) => <BarCard title="Packs per price band (PKR)" rows={(d.bands || []).map((b) => ({ label: b.label, value: b.pack_count }))} />}</Async>
          <Async q={cats}>{(d) => <BarCard title="Medicines per category" rows={(d.categories || []).map((x) => ({ label: x.category || "(none)", value: x.count }))} color="#f59e0b" />}</Async>
        </div>
        <Async q={top}>
          {(d) => <BarCard title="Companies with the most registered products" rows={(d.items || []).map((x) => ({ label: x.company_name || "(no company)", value: x.product_count }))} horizontal height={340} />}
        </Async>
      </section>

      <ExtendedAnalytics />

      <p className="disclaimer">
        HealthScope is an educational project. Prices are shown as published by their sources and may change; always confirm with a pharmacist or the lab. It is not medical advice and is not affiliated with DRAP or any government body. Demo records are clearly labelled.
      </p>
    </>
  );
}
