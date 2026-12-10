import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/endpoints";
import { useDebounce, useFetch } from "../hooks/useFetch";
import { Async, Notice, PageHeader, Pagination, ResultTable, SearchBar } from "../components/common";
import { asList, medCategory, medCompany, medComposition, medName, medPrice, medReg, money } from "../utils/format";

export default function Medicines() {
  const nav = useNavigate();
  // the home page links here with ?q=panadol
  const [q, setQ] = useState(() => new URLSearchParams(window.location.search).get("q") || "");
  const [category, setCategory] = useState("");
  const [minP, setMinP] = useState("");
  const [maxP, setMaxP] = useState("");
  const [sort, setSort] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounce(q);
  const dmin = useDebounce(minP);
  const dmax = useDebounce(maxP);

  useEffect(() => setPage(1), [dq, category, dmin, dmax, sort]);

  const res = useFetch(
    () => api.searchMedicines({ q: dq, category, min_price: dmin, max_price: dmax, sort: sort || (dq ? "relevance" : "name"), page, page_size: 20 }),
    [dq, category, dmin, dmax, sort, page]
  );

  const cols = [
    { label: "Medicine", render: (m) => <b>{medName(m) || "—"}</b> },
    { label: "Composition", render: (m) => medComposition(m) || "—" },
    { label: "Company", render: (m) => medCompany(m) || "—" },
    { label: "Category", render: (m) => medCategory(m) || "—" },
    { label: "Price", align: "r", render: (m) => money(medPrice(m)) },
  ];

  return (
    <>
      <PageHeader title="Search Medicines" sub="Search by name or active ingredient, filter by price, open a medicine to see packs, price history and cheaper alternatives." />
      <div className="filters">
        <SearchBar value={q} onChange={setQ} placeholder="e.g. panadol, paracetamol…" />
        <label>
          Category
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All</option>
            <option>Essential</option>
            <option>Low Price</option>
          </select>
        </label>
        <label>
          Min price (PKR)
          <input type="number" min="0" value={minP} onChange={(e) => setMinP(e.target.value)} />
        </label>
        <label>
          Max price (PKR)
          <input type="number" min="0" value={maxP} onChange={(e) => setMaxP(e.target.value)} />
        </label>
        <label>
          Sort
          <select value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="">Default</option>
            <option value="name">Name</option>
            <option value="price_asc">Price: low → high</option>
            <option value="price_desc">Price: high → low</option>
          </select>
        </label>
      </div>
      <Async q={res}>
        {(d) => (
          <>
            <Notice text={d.notice} />
            <ResultTable columns={cols} rows={asList(d)} onRowClick={(m) => medReg(m) && nav(`/medicines/${encodeURIComponent(medReg(m))}`)} />
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>
    </>
  );
}
