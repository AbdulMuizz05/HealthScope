import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/endpoints";
import { useDebounce, useFetch } from "../hooks/useFetch";
import { Async, PageHeader, Pagination, ResultTable, SearchBar } from "../components/common";
import { asList, pick, text } from "../utils/format";

export const companyId = (c) => pick(c, "company_id", "_id", "id");
export const companyName = (c) => pick(c, "company_name", "name");

export default function Companies() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [lic, setLic] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounce(q);
  useEffect(() => setPage(1), [dq, lic]);
  const res = useFetch(() => api.companies({ q: dq, licence_type: lic, page, page_size: 20 }), [dq, lic, page]);

  return (
    <>
      <PageHeader title="Pharmaceutical Companies" sub="Registered manufacturers and their licence details." />
      <div className="filters">
        <SearchBar value={q} onChange={setQ} placeholder="Company name…" />
        <label>
          Licence type
          <select value={lic} onChange={(e) => setLic(e.target.value)}>
            <option value="">All</option>
            <option>DML</option>
            <option>DSL</option>
          </select>
        </label>
      </div>
      <Async q={res}>
        {(d) => (
          <>
            <ResultTable
              columns={[
                { label: "Company", render: (c) => <b>{text(companyName(c))}</b> },
                { label: "Licence type", render: (c) => text(pick(c, "licence_type", "license_type")) },
                { label: "Licence no.", render: (c) => text(pick(c, "licence_no", "license_no", "licence_number")) },
                { label: "Products", align: "r", render: (c) => text(pick(c, "product_count", "products")) },
              ]}
              rows={asList(d)}
              onRowClick={(c) => companyId(c) && nav(`/companies/${encodeURIComponent(companyId(c))}`)}
            />
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>
    </>
  );
}
