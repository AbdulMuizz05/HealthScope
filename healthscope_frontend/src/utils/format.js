// Small helpers. The backend returns free-form documents, so every field
// lookup tries several likely names and never crashes on a missing one.

export function pick(obj, ...keys) {
  if (!obj) return undefined;
  for (const k of keys) {
    const v = k.split(".").reduce((a, p) => (a == null ? undefined : a[p]), obj);
    if (v !== undefined && v !== null && v !== "") return v;
  }
  return undefined;
}

export const money = (v) => {
  if (v === null || v === undefined || v === "" || isNaN(Number(v))) return "—";
  return "Rs " + Number(v).toLocaleString("en-PK", { maximumFractionDigits: 2 });
};

export const num = (v) =>
  v === null || v === undefined || v === "" || isNaN(Number(v)) ? "—" : Number(v).toLocaleString("en-PK");

export const fmtDate = (v) => {
  if (!v) return "—";
  const d = new Date(v);
  return isNaN(d.getTime())
    ? String(v)
    : d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
};

export const pct = (v) => (v === null || v === undefined || isNaN(Number(v)) ? "—" : `${Number(v).toFixed(2)}%`);

export const text = (v) => (v === null || v === undefined || v === "" ? "—" : String(v));

// Find the list inside a response (works for arrays and for {items:[...]} style objects).
export function asList(data, ...preferred) {
  if (Array.isArray(data)) return data;
  if (data && typeof data === "object") {
    for (const k of [...preferred, "items", "results", "data", "rows"]) {
      if (Array.isArray(data[k])) return data[k];
    }
    const first = Object.values(data).find(Array.isArray);
    if (first) return first;
  }
  return [];
}

// ---- medicine field helpers ----
export const medName = (m) =>
  pick(m, "product_name", "name", "brand_name", "medicine_name", "product.name", "title");
export const medReg = (m) => pick(m, "registration_no", "reg_no", "registration_number", "product_registration_no");
export const medComposition = (m) => pick(m, "composition", "generic_name", "active_ingredient", "formula", "ingredients");
export const medCompany = (m) => pick(m, "company_name", "company.company_name", "company.name", "manufacturer", "company");
export const medCategory = (m) => pick(m, "category", "product_category");

// Look through an object (and nested objects / arrays) for any numeric field whose
// name contains "price" or "mrp", e.g. mrp, price_pkr, min_price, current_mrp, pack.mrp
function findPrice(obj, depth = 0) {
  if (obj === null || obj === undefined || depth > 3) return undefined;
  if (Array.isArray(obj)) {
    const found = obj.map((x) => findPrice(x, depth + 1)).filter((x) => x !== undefined);
    return found.length ? Math.min(...found) : undefined;
  }
  if (typeof obj !== "object") return undefined;
  const entries = Object.entries(obj);
  // prefer "min..." / "lowest..." keys when several exist
  const priceKeys = entries.filter(([k, v]) => /price|mrp/i.test(k) && v !== "" && v !== null && isFinite(Number(v)) && typeof v !== "boolean" && typeof v !== "object");
  if (priceKeys.length) {
    const preferred = priceKeys.find(([k]) => /^(min|lowest|current)/i.test(k)) || priceKeys[0];
    return Number(preferred[1]);
  }
  for (const [, v] of entries) {
    if (v && typeof v === "object") {
      const r = findPrice(v, depth + 1);
      if (r !== undefined) return r;
    }
  }
  return undefined;
}

export function medPrice(m) {
  const direct = pick(m, "price_range.min", "current_mrp_pkr", "mrp", "price", "price_pkr", "current_price", "min_price", "min_mrp", "pack_price");
  if (direct !== undefined && isFinite(Number(direct))) return direct;
  return findPrice(m);
}

export const packSize = (p) => pick(p, "pack_size", "pack", "size", "pack_label");
export const packPrice = (p) => {
  const direct = pick(p, "current_mrp_pkr", "mrp", "price", "price_pkr", "current_price", "current_mrp");
  if (direct !== undefined && isFinite(Number(direct))) return direct;
  return findPrice(p);
};

// ---- map helpers ----
export function getCoords(f) {
  if (!f) return null;
  const pairs = [
    [f.lat, f.lng],
    [f.lat, f.lon],
    [f.latitude, f.longitude],
    [f.location?.lat, f.location?.lng],
    [f.location?.lat, f.location?.lon],
    [f.location?.latitude, f.location?.longitude],
    [f.coordinates?.lat, f.coordinates?.lng],
    [f.coordinates?.lat, f.coordinates?.lon],
  ];
  for (const [a, b] of pairs) {
    if (a != null && b != null && a !== "" && b !== "") {
      const la = Number(a);
      const lo = Number(b);
      if (isFinite(la) && isFinite(lo)) return [la, lo];
    }
  }
  const arr = f.location?.coordinates || f.geometry?.coordinates || f.coordinates;
  if (Array.isArray(arr) && arr.length >= 2) {
    const lo = Number(arr[0]);
    const la = Number(arr[1]);
    if (isFinite(la) && isFinite(lo)) return [la, lo];
  }
  return null;
}

// ---- chart helpers ----
// Turn an unknown analytics response into [{label, value}] for a bar chart.
export function toChartRows(data, preferredValueKeys = []) {
  let rows = asList(data);
  if (!rows.length && data && typeof data === "object") {
    const entries = Object.entries(data).filter(([, v]) => typeof v === "number");
    return entries.map(([label, value]) => ({ label, value }));
  }
  const labelPrefs = ["label", "name", "band", "range", "category", "company_name", "company", "provider", "_id"];
  const valuePrefs = [...preferredValueKeys, "count", "total", "n", "products", "product_count", "packs", "value"];
  return rows
    .map((r) => {
      if (typeof r !== "object" || r === null) return null;
      let label;
      if (r.min !== undefined && r.max !== undefined && (r.band === undefined && r.label === undefined)) {
        label = `${r.min}–${r.max}`;
      } else {
        const lk = labelPrefs.find((k) => r[k] !== undefined && typeof r[k] !== "object") || Object.keys(r).find((k) => typeof r[k] === "string");
        label = lk ? r[lk] : "";
        if (label === null || label === undefined || label === "") label = "(none)";
      }
      const vk = valuePrefs.find((k) => typeof r[k] === "number") || Object.keys(r).find((k) => typeof r[k] === "number");
      return vk ? { label: String(label), value: r[vk] } : null;
    })
    .filter(Boolean);
}

// Flatten numeric values of an object (up to 2 levels) into [label, value] tiles.
export function flattenNumbers(obj, prefix = "", depth = 0) {
  const out = [];
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) return out;
  Object.entries(obj).forEach(([k, v]) => {
    const label = (prefix ? prefix + " · " : "") + k.replace(/_/g, " ");
    if (typeof v === "number") out.push([label, v]);
    else if (v && typeof v === "object" && !Array.isArray(v) && depth < 1) out.push(...flattenNumbers(v, label, depth + 1));
  });
  return out;
}

// Money, but with a custom text when the price is missing/null (e.g. "Not published")
export const moneyOr = (v, alt = "Not published") =>
  v === null || v === undefined || v === "" || isNaN(Number(v)) ? alt : money(v);
