import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/endpoints";
import { useFetch } from "../hooks/useFetch";
import { Async, DemoBadge, Empty, Notice, PriceChart, ResultTable, SourceBadge } from "../components/common";
import { asList, fmtDate, medCategory, medCompany, medComposition, medName, medPrice, medReg, money, packPrice, packSize, pick, text } from "../utils/format";

export default function MedicineDetail() {
  const { reg } = useParams();
  const nav = useNavigate();
  const [pack, setPack] = useState("");
  const med = useFetch(() => api.medicine(reg), [reg]);
  const hist = useFetch(() => api.medicineHistory(reg), [reg]);
  const alts = useFetch(() => api.medicineAlternatives(reg, { limit: 10 }), [reg]);

  return (
    <>
      <Link to="/medicines" className="back">← Back to search</Link>
      <Async q={med}>
        {(m) => {
          const packs = asList(m.packs, "packs");
          const company = m.company;
          return (
            <>
              <h1>{medName(m) || reg}</h1>
              <p className="sub">Registration no. {medReg(m) || reg}</p>
              <div className="card">
                <dl className="kv">
                  <dt>Composition</dt><dd>{text(medComposition(m))}</dd>
                  <dt>Company</dt>
                  <dd>
                    {company && company.company_id ? (
                      <Link to={`/companies/${encodeURIComponent(company.company_id)}`}>{text(company.name)}</Link>
                    ) : text(medCompany(m))}
                  </dd>
                  <dt>Category</dt><dd>{text(medCategory(m))}</dd>
                  <dt>Dosage form</dt><dd>{text(m.dosage_form)}</dd>
                  <dt>Lowest pack price</dt><dd>{money(medPrice(m))}</dd>
                  <dt>Provenance</dt>
                  <dd><SourceBadge status={m.verification_status} url={m.source_url} /> <DemoBadge show={m.is_synthetic} /></dd>
                  <dt>Collected</dt><dd>{fmtDate(m.collected_at)}</dd>
                </dl>
              </div>

              <div className="card">
                <h2>Pack sizes & current price</h2>
                <ResultTable
                  columns={[
                    { label: "Pack size", render: (p) => <b>{text(packSize(p))}</b> },
                    { label: "Price (MRP)", align: "r", render: (p) => money(packPrice(p)) },
                    { label: "Effective from", render: (p) => fmtDate(pick(p, "effective_from", "collected_at")) },
                    { label: "Source", render: (p) => <><SourceBadge status={p.verification_status} url={p.source_url} /> <DemoBadge show={p.is_synthetic} /></> },
                    { label: "Chart", render: (p) => <button className="ghost sm" onClick={() => setPack(packSize(p) || "")}>Show history</button> },
                  ]}
                  rows={packs}
                  empty="No pack information stored for this medicine."
                />
              </div>
            </>
          );
        }}
      </Async>

      <div className="card">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2>Price history {pack && <span className="muted small">· {pack}</span>}</h2>
          {pack && <button className="ghost sm" onClick={() => setPack("")}>All packs</button>}
        </div>
        <Async q={hist}>
          {(h) => {
            const series = Array.isArray(h.series) ? h.series : [];
            const shown = pack ? series.filter((s) => s.pack_size === pack) : series;
            const when = (o) => o.observed_at || o.effective_from;
            const obsRows = shown.flatMap((s) => (s.observations || []).map((o) => ({ ...o, pack_size: o.pack_size || s.pack_size })));
            const dates = [...new Set(obsRows.map(when).filter(Boolean))].sort();
            const chart = dates.map((dt) => {
              const row = { date: dt };
              shown.forEach((s, i) => {
                const o = (s.observations || []).find((x) => when(x) === dt);
                if (o && o.mrp_pkr !== null && o.mrp_pkr !== undefined) row["p" + i] = Number(o.mrp_pkr);
              });
              return row;
            });
            const lines = shown.map((s, i) => ({ key: "p" + i, name: s.pack_size || "pack" }));
            const hasTrend = (h.snapshot_count || 0) > 1 && chart.length > 1;
            const changes = Array.isArray(h.price_changes) ? h.price_changes : [];
            return (
              <>
                <Notice text={h.notice} />
                <PriceChart data={hasTrend ? chart : []} lines={lines} />
                <h3 style={{ marginTop: 16 }}>Recorded price observations</h3>
                <ResultTable
                  columns={[
                    { label: "Pack", render: (o) => text(o.pack_size) },
                    { label: "Price", align: "r", render: (o) => money(o.mrp_pkr) },
                    { label: "Snapshot", render: (o) => <span className="small">{text(o.snapshot_id)}</span> },
                    { label: "Observed", render: (o) => fmtDate(o.observed_at) },
                    { label: "Flags", render: (o) => <DemoBadge show={o.is_synthetic} /> },
                  ]}
                  rows={obsRows}
                  empty="No price observations stored."
                />
                {changes.length > 0 && (
                  <>
                    <h3 style={{ marginTop: 16 }}>Detected price changes</h3>
                    <ResultTable
                      columns={[
                        { label: "Pack", render: (c) => text(c.pack_size) },
                        { label: "Old price", align: "r", render: (c) => money(c.old_mrp_pkr) },
                        { label: "New price", align: "r", render: (c) => money(c.new_mrp_pkr) },
                        { label: "Change", align: "r", render: (c) => (c.percentage_change === null || c.percentage_change === undefined ? "—" : `${Number(c.percentage_change).toFixed(2)}%`) },
                        { label: "Flags", render: (c) => <DemoBadge show={c.is_synthetic} /> },
                      ]}
                      rows={changes}
                    />
                  </>
                )}
              </>
            );
          }}
        </Async>
      </div>

      <div className="card">
        <h2>Alternatives with the same composition</h2>
        <Async q={alts}>
          {(a) => {
            const rows = asList(a.alternatives, "alternatives");
            return (
              <>
                {a.note && <p className="muted small">{a.note}</p>}
                {rows.length === 0 ? (
                  <Empty>No other medicine has exactly the same composition text.</Empty>
                ) : (
                  <ResultTable
                    columns={[
                      { label: "Medicine", render: (x) => <b>{text(medName(x))}</b> },
                      { label: "Company", render: (x) => text(medCompany(x)) },
                      { label: "Price", align: "r", render: (x) => money(medPrice(x)) },
                    ]}
                    rows={rows}
                    onRowClick={(x) => medReg(x) && nav(`/medicines/${encodeURIComponent(medReg(x))}`)}
                  />
                )}
              </>
            );
          }}
        </Async>
      </div>
    </>
  );
}
