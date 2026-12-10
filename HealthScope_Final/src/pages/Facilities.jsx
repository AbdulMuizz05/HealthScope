import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { extended } from "../api/extended";
import { MapContainer, TileLayer, CircleMarker, Popup, useMap } from "react-leaflet";
import { api } from "../api/endpoints";
import { useDebounce, useFetch } from "../hooks/useFetch";
import { Async, DemoBadge, Empty, PageHeader, Pagination, ResultTable, SearchBar, SourceBadge } from "../components/common";
import { asList, getCoords, moneyOr, text } from "../utils/format";

const TYPE_COLORS = { hospital: "#b42318", pharmacy: "#34d399", clinic: "#6a4c93", doctors: "#c2410c", dentist: "#1d4ed8", laboratory: "#a16207" };
const colorOf = (t) => TYPE_COLORS[t] || "#5b7370";
const PAGE = 20;

// The 301 OpenStreetMap facilities are small enough to load once and filter in the browser.
let osmCache = null;
async function fetchAllOsm() {
  if (osmCache) return osmCache;
  let all = [];
  for (let page = 1; page <= 20; page++) {
    const d = await api.osmFacilities({ page, page_size: 100 });
    all = all.concat(asList(d));
    if (!d.has_next) break;
  }
  osmCache = all;
  return all;
}

function FitBounds({ points }) {
  const map = useMap();
  useEffect(() => {
    if (points.length) map.fitBounds(points.map((p) => p.pos), { padding: [30, 30], maxZoom: 15 });
  }, [points, map]);
  return null;
}

function FacilityMap({ rows }) {
  const points = useMemo(() => rows.map((r) => ({ r, pos: getCoords(r) })).filter((x) => x.pos), [rows]);
  const types = [...new Set(rows.map((r) => r.type).filter(Boolean))];
  return (
    <>
      <p className="muted small">
        Showing {points.length} of {rows.length} facilities on the map.{" "}
        {types.map((t) => (
          <span key={t} style={{ marginRight: 10 }}>
            <span style={{ color: colorOf(t) }}>●</span> {t}
          </span>
        ))}
      </p>
      <div className="map">
        <MapContainer center={[33.65, 73.05]} zoom={11} style={{ height: "100%", width: "100%" }}>
          <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' />
          <FitBounds points={points} />
          {points.map(({ r, pos }, i) => (
            <CircleMarker key={r.id || i} center={pos} radius={7} pathOptions={{ color: "#ffffff", weight: 1.5, fillColor: colorOf(r.type), fillOpacity: 0.9 }}>
              <Popup>
                <b>{text(r.name)}</b>
                <br />
                {text(r.type)}
                {r.address ? <><br />{r.address}</> : null}
                {r.phone ? <><br />☎ {r.phone}</> : null}
                {r.opening_hours_raw ? <><br />🕒 {r.opening_hours_raw}</> : null}
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
      </div>
      <p className="muted small">Map data © OpenStreetMap contributors (ODbL).</p>
    </>
  );
}

function OsmTab() {
  const all = useFetch(fetchAllOsm, []);
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [view, setView] = useState("map");
  const [page, setPage] = useState(1);
  const dq = useDebounce(q);
  useEffect(() => setPage(1), [dq, type, view]);

  return (
    <Async q={all}>
      {(items) => {
        const types = [...new Set(items.map((i) => i.type).filter(Boolean))].sort();
        const needle = dq.trim().toLowerCase();
        const rows = items.filter((i) => (!type || i.type === type) && (!needle || `${i.name || ""} ${i.address || ""}`.toLowerCase().includes(needle)));
        const pages = Math.max(1, Math.ceil(rows.length / PAGE));
        const pg = Math.min(page, pages);
        return (
          <>
            <div className="filters">
              <SearchBar value={q} onChange={setQ} placeholder="Facility name or address…" />
              <label>Type
                <select value={type} onChange={(e) => setType(e.target.value)}>
                  <option value="">All ({items.length})</option>
                  {types.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </label>
              <label>View
                <select value={view} onChange={(e) => setView(e.target.value)}>
                  <option value="map">Map</option>
                  <option value="list">List</option>
                </select>
              </label>
            </div>
            {rows.length === 0 ? (
              <Empty />
            ) : view === "map" ? (
              <FacilityMap rows={rows} />
            ) : (
              <>
                <ResultTable
                  columns={[
                    { label: "Name", render: (f) => <b>{text(f.name)}</b> },
                    { label: "Type", render: (f) => text(f.type) },
                    { label: "Address", render: (f) => text(f.address) },
                    { label: "Phone", render: (f) => text(f.phone) },
                    { label: "Hours", render: (f) => text(f.opening_hours_raw) },
                  ]}
                  rows={rows.slice((pg - 1) * PAGE, pg * PAGE)}
                />
                <Pagination data={{ total: rows.length, page: pg, pages, has_next: pg < pages }} page={pg} setPage={setPage} />
              </>
            )}
          </>
        );
      }}
    </Async>
  );
}

function CuratedTab() {
  const [q, setQ] = useState("");
  const [city, setCity] = useState("");
  const [synthetic, setSynthetic] = useState("exclude");
  const [showOfferings, setShowOfferings] = useState(false);
  const dc = useDebounce(city);
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState(null);
  const dq = useDebounce(q);
  useEffect(() => { setPage(1); setSel(null); }, [dq, type, dc, synthetic]);
  const res = useFetch(() => api.facilities({ q: dq, facility_type: type, city: dc, synthetic, page, page_size: 20 }), [dq, type, dc, synthetic, page]);
  const types = useFetch(() => api.facilityTypes(), []);
  const detail = useFetch(() => (sel ? api.facility(sel) : Promise.resolve(null)), [sel]);
  const typeList = asList(types.data && types.data.types, "types");
  const offerings = useFetch(() => sel && showOfferings ? extended.facilityOfferings(sel) : Promise.resolve(null), [sel, showOfferings]);

  return (
    <>
      <div className="filters">
        <SearchBar value={q} onChange={setQ} placeholder="Facility name…" />
        <label>City<input value={city} onChange={e=>setCity(e.target.value)} placeholder="Any city"/></label>
        <label>Demo data<select value={synthetic} onChange={e=>setSynthetic(e.target.value)}><option value="exclude">Hide</option><option value="include">Include</option><option value="only">Only demo</option></select></label>
        <label>Type
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">All</option>
            {typeList.map((t) => <option key={t.facility_type} value={t.facility_type}>{t.facility_type} ({t.count})</option>)}
          </select>
        </label>
      </div>
      <Async q={res}>
        {(d) => (
          <>
            <ResultTable
              columns={[
                { label: "Name", render: (f) => <b>{text(f.name)}</b> },
                { label: "Type", render: (f) => text(f.facility_type) },
                { label: "City", render: (f) => text(f.city) },
                { label: "Address", render: (f) => text(f.address) },
                { label: "Source", render: (f) => <><SourceBadge status={f.verification_status} url={f.source_url} /> <DemoBadge show={f.is_synthetic} /></> },
              ]}
              rows={asList(d)}
              onRowClick={(f) => { setSel(f.facility_id); setShowOfferings(false); }}
            />
            <p className="muted small">Select a facility to see the services it claims to offer.</p>
            <Pagination data={d} page={page} setPage={setPage} />
          </>
        )}
      </Async>
      {sel && (
        <div className="card" style={{ marginTop: 18 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h2>Services offered</h2>
            <button className="ghost sm" onClick={() => setSel(null)}>Close</button>
          </div>
          <Async q={detail}>
            {(f) =>
              f ? (
                <>
                  <p><b>{text(f.name)}</b> — {text(f.address)}</p>
                  <ResultTable
                    columns={[
                      { label: "Service", render: (c) => <b>{text(c.service_name)}</b> },
                      { label: "Claim", render: (c) => text(c.claim_type) },
                      { label: "Price", align: "r", render: (c) => moneyOr(c.price_pkr) },
                      { label: "Flags", render: (c) => <><SourceBadge status={c.verification_status} url={c.source_url} /> <DemoBadge show={c.is_synthetic} /></> },
                    ]}
                    rows={asList(f.service_claims, "service_claims")}
                    empty="No service claims recorded for this facility."
                  />
                  {f.matching_note && <p className="muted small">{f.matching_note}</p>}
                </>
              ) : null
            }
          </Async>
          <h3 style={{marginTop:18}}>Service offering examples</h3>
          <label className="row"><input type="checkbox" className="ext-check" checked={showOfferings} onChange={e=>setShowOfferings(e.target.checked)}/> Show demonstration offerings</label>
          {showOfferings&&<><p className="muted small">Illustrative records; availability and prices are not confirmed.</p><Async q={{...offerings,data:offerings.loading?null:offerings.data}}>{d=><ResultTable rows={asList(d,"offerings")} columns={[{label:"Service",key:"service_name"},{label:"Price",render:r=>moneyOr(r.price_pkr)},{label:"Availability (demo)",render:r=>text(r.availability)},{label:"Source",render:r=><><DemoBadge show={true}/><SourceBadge status={r.verification_status} url={r.source_url}/></>} ]}/>}</Async></>}
        </div>
      )}
    </>
  );
}

export default function Facilities() {
  const [tab, setTab] = useState("osm");
  return (
    <>
      <PageHeader title="Healthcare Facilities" sub="Browse the separate OpenStreetMap dataset and the expanded primary facility directory. Counts are loaded from the backend." />
      <div className="tabs">
        <button className={tab === "osm" ? "on" : ""} onClick={() => setTab("osm")}>OpenStreetMap (map)</button>
        <button className={tab === "curated" ? "on" : ""} onClick={() => setTab("curated")}>Primary facilities</button>
        <Link className="chip" to="/directory/blood-centres">Blood & specialty centres →</Link>
      </div>
      {tab === "osm" ? <OsmTab /> : <CuratedTab />}
    </>
  );
}
