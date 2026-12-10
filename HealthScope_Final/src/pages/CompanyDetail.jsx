import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/endpoints";
import { useDebounce, useFetch } from "../hooks/useFetch";
import { Async, PageHeader, Pagination, ResultTable, SearchBar, SourceBadge } from "../components/common";
import { asList, medCategory, medComposition, medName, medPrice, medReg, money, num, text } from "../utils/format";

export default function CompanyDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounce(q);
  useEffect(() => setPage(1), [dq]);
  const co = useFetch(() => api.company(id), [id]);
  const prods = useFetch(() => api.companyProducts(id, { q: dq, page, page_size: 20 }), [id, dq, page]);

  return (
    <>
      <Link to="/companies" className="back">← All companies</Link>
      <Async q={co}>
        {(c) => (
          <>
            <PageHeader title={text(c.name)} />
            <div className="card">
              <dl className="kv">
                <dt>Licence type</dt><dd>{text(c.licence_type)}</dd>
                <dt>Licence no.</dt><dd>{text(c.licence_no)}</dd>
                <dt>Registered products</dt><dd>{num(c.product_count)}</dd>
                <dt>By category</dt>
                <dd>{Object.entries(c.products_by_category || {}).map(([k, v]) => `${k}: ${v}`).join(", ") || "—"}</dd>
                <dt>Provenance</dt><dd><SourceBadge status={c.verification_status} url={c.source_url} /></dd>
              </dl>
            </div>
          </>
        )}
      </Async>
      <h2>Products</h2>
      <div className="filters"><SearchBar value={q} onChange={setQ} placeholder="Filter this company's products…" /></div>
      <Async q={prods}>
        {(d) => (
          <>
            <ResultTable
              columns={[
                { label: "Medicine", render: (m) => <b>{text(medName(m))}</b> },
                { label: "Composition", render: (m) => text(medComposition(m)) },
                { label: "Category", render: (m) => text(medCategory(m)) },
                { label: "Price", align: "r", render: (m) => money(medPrice(m)) },
              ]}
              rows={asList(d)}
              onRowClick={(m) => medReg(m) && nav(`/medicines/${encodeURIComponent(medReg(m))}`)}
            />
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>
    </>
  );
}
