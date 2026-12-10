import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/endpoints";
import { useFetch } from "../hooks/useFetch";
import { Async, DemoBadge, Notice, PageHeader, Pagination, ResultTable, Tiles } from "../components/common";
import { asList, medReg, money, text } from "../utils/format";

export default function PriceChanges() {
  const nav = useNavigate();
  const [direction, setDirection] = useState("");
  const [synthetic, setSynthetic] = useState("exclude");
  const [sort, setSort] = useState("pct_desc");
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [direction, synthetic, sort]);
  const sum = useFetch(() => api.priceChangeSummary(), []);
  const res = useFetch(() => api.priceChanges({ direction, synthetic, sort, page, page_size: 20 }), [direction, synthetic, sort, page]);

  return (
    <>
      <PageHeader title="Price Changes" sub="Differences found between data collections. Real trends require multiple snapshots. Demonstration records are labelled and hidden by default." />
      <Async q={sum}>
        {(d) => {
          const r = d.real || {};
          const s = d.synthetic || {};
          return (
            <>
              <Notice text={d.notice} />
              <Tiles
                items={[
                  ["Real changes", r.count ?? 0],
                  ["Demo changes", s.count ?? 0],
                  ["Demo increases", s.increases ?? 0],
                  ["Demo decreases", s.decreases ?? 0],
                  ["Demo avg change", s.avg_percentage_change === null || s.avg_percentage_change === undefined ? "—" : `${s.avg_percentage_change}%`],
                ]}
              />
            </>
          );
        }}
      </Async>
      <div className="filters">
        <label>Direction
          <select value={direction} onChange={(e) => setDirection(e.target.value)}>
            <option value="">All</option><option value="increase">Increase</option><option value="decrease">Decrease</option>
          </select>
        </label>
        <label>Demo data
          <select value={synthetic} onChange={(e) => setSynthetic(e.target.value)}>
            <option value="include">Include</option><option value="exclude">Hide</option><option value="only">Only demo</option>
          </select>
        </label>
        <label>Sort
          <select value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="pct_desc">% change: high → low</option><option value="pct_asc">% change: low → high</option><option value="registration_no">Registration no.</option>
          </select>
        </label>
      </div>
      <Async q={res}>
        {(d) => (
          <>
            <ResultTable
              empty="No price changes recorded yet."
              columns={[
                { label: "Medicine", render: (c) => <><b>{text(c.product_name)}</b><div className="muted small">Reg. {text(medReg(c))}</div></> },
                { label: "Pack", render: (c) => text(c.pack_size) },
                { label: "Old price", align: "r", render: (c) => money(c.old_mrp_pkr) },
                { label: "New price", align: "r", render: (c) => money(c.new_mrp_pkr) },
                { label: "Change", align: "r", render: (c) => { const p = Number(c.percentage_change); return c.percentage_change === null || c.percentage_change === undefined || !isFinite(p) ? "—" : <span className={p > 0 ? "up" : "down"}>{p > 0 ? "▲" : "▼"} {Math.abs(p).toFixed(2)}% ({money(c.difference_pkr)})</span>; } },
                { label: "Snapshot", render: (c) => <span className="small">{text(c.detected_in_snapshot)}</span> },
                { label: "Flags", render: (c) => <DemoBadge show={c.is_synthetic} /> },
              ]}
              rows={asList(d)}
              onRowClick={(c) => medReg(c) && nav(`/medicines/${encodeURIComponent(medReg(c))}`)}
            />
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>
    </>
  );
}
