import { useNavigate } from "react-router-dom";
import { BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer, LineChart, Line, Legend } from "recharts";
import { fmtDate, text } from "../utils/format";

export function Loading() {
  return (
    <div className="state">
      <div className="spinner" />
      Loading…
    </div>
  );
}

export function ErrorBox({ message, onRetry }) {
  return (
    <div className="state err">
      <p style={{ margin: "0 0 8px" }}>⚠ {message}</p>
      {onRetry && (
        <button className="sm" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Empty({ children = "No results found." }) {
  return <div className="state">{children}</div>;
}

// Shows loading / error, otherwise renders children(data)
export function Async({ q, children }) {
  if (q.loading && !q.data) return <Loading />;
  if (q.error) return <ErrorBox message={q.error} onRetry={q.reload} />;
  return children(q.data);
}

export function PageHeader({ title, sub }) {
  return (
    <>
      <h1>{title}</h1>
      {sub && <p className="sub">{sub}</p>}
    </>
  );
}

export function SearchBar({ value, onChange, placeholder = "Search…" }) {
  return (
    <div className="search">
      <input type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder} />
    </div>
  );
}

export function DemoBadge({ show }) {
  return show ? (
    <span className="badge b-demo" title="Synthetic test data - not a real record">
      DEMO DATA
    </span>
  ) : null;
}

export function SourceBadge({ status, url }) {
  if (!status && !url) return null;
  const verified = status === "verified" || status === "parsed_from_official_source";
  return (
    <span>
      {status && <span className={"badge " + (verified ? "b-ok" : "b-warn")}>{verified ? "✓ " : "⚠ "}{String(status).replace(/_/g, " ")}</span>}
      {url && (
        <a href={url} target="_blank" rel="noreferrer" className="small">
          source ↗
        </a>
      )}
    </span>
  );
}

export function Notice({ text: t }) {
  return t ? <div className="notice">ℹ {t}</div> : null;
}

// columns: [{key, label, render?(row), align?}]
export function ResultTable({ columns, rows, onRowClick, empty }) {
  if (!rows || rows.length === 0) return <Empty>{empty || "No results found."}</Empty>;
  return (
    <div className="tablewrap">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.label} className={c.align === "r" ? "r" : ""}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r._id || r.id || i} className={onRowClick ? "click" : ""} onClick={onRowClick ? () => onRowClick(r) : undefined}>
              {columns.map((c) => (
                <td key={c.label} className={c.align === "r" ? "r" : ""}>
                  {c.render ? c.render(r) : text(r[c.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pagination({ data, page, setPage }) {
  if (!data || !data.total) return null;
  return (
    <div className="pager">
      <span>
        {data.total.toLocaleString()} results · page {data.page} of {data.pages || 1}
      </span>
      <span className="row">
        <button className="ghost sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>
          ← Prev
        </button>
        <button className="ghost sm" disabled={!data.has_next} onClick={() => setPage(page + 1)}>
          Next →
        </button>
      </span>
    </div>
  );
}

export function Tiles({ items }) {
  if (!items.length) return null;
  return (
    <div className="tiles">
      {items.map(([label, value]) => (
        <div className="tile" key={label}>
          <b>{typeof value === "number" ? value.toLocaleString() : value}</b>
          <span>{label}</span>
        </div>
      ))}
    </div>
  );
}

export function BarCard({ title, rows, color = "#34d399", height = 260, horizontal = false }) {
  return (
    <div className="card">
      <h3>{title}</h3>
      {!rows || rows.length === 0 ? (
        <Empty>No data.</Empty>
      ) : (
        <ResponsiveContainer width="100%" height={height}>
          {horizontal ? (
            <BarChart data={rows} layout="vertical" margin={{ left: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#8884" />
              <XAxis type="number" />
              <YAxis type="category" dataKey="label" width={140} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="value" fill={color} radius={[0, 4, 4, 0]} />
            </BarChart>
          ) : (
            <BarChart data={rows}>
              <CartesianGrid strokeDasharray="3 3" stroke="#8884" />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} />
              <YAxis />
              <Tooltip />
              <Bar dataKey="value" fill={color} radius={[4, 4, 0, 0]} />
            </BarChart>
          )}
        </ResponsiveContainer>
      )}
    </div>
  );
}

// data: [{date, price, ...}] ; shows an empty state when there is no history yet
export function PriceChart({ data, lines = [{ key: "price", name: "Price (PKR)" }] }) {
  if (!data || data.length === 0) return <Empty>No price history yet — it appears after a second data collection (crawl).</Empty>;
  const colors = ["#34d399", "#f59e0b", "#60a5fa"];
  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke="#8884" />
        <XAxis dataKey="date" tickFormatter={(v) => fmtDate(v)} tick={{ fontSize: 11 }} />
        <YAxis />
        <Tooltip labelFormatter={(v) => fmtDate(v)} />
        {lines.length > 1 && <Legend />}
        {lines.map((l, i) => (
          <Line key={l.key} type="monotone" dataKey={l.key} name={l.name} stroke={colors[i % 3]} strokeWidth={2} dot={{ r: 3 }} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

export function useGo() {
  const nav = useNavigate();
  return nav;
}
