import client, { clean } from "./client";

const get = (url, params) => client.get(url, { params: clean(params) }).then((r) => r.data);
const enc = encodeURIComponent;

// One function per backend endpoint (from the backend's openapi.json).
export const api = {
  // health
  health: () => get("/health"),
  healthDb: () => get("/health/db"),

  // medicines (Domain A)
  searchMedicines: (p) => get("/medicines", p),
  medicine: (reg) => get(`/medicines/${enc(reg)}`),
  medicinePacks: (reg) => get(`/medicines/${enc(reg)}/packs`),
  medicineHistory: (reg, p) => get(`/medicines/${enc(reg)}/history`, p),
  medicineAlternatives: (reg, p) => get(`/medicines/${enc(reg)}/alternatives`, p),
  packs: (p) => get("/packs", p),

  // companies
  companies: (p) => get("/companies", p),
  company: (id) => get(`/companies/${enc(id)}`),
  companyProducts: (id, p) => get(`/companies/${enc(id)}/products`, p),

  // price changes + crawl runs
  priceChanges: (p) => get("/price-changes", p),
  priceChangeSummary: () => get("/price-changes/summary"),
  crawlRuns: (p) => get("/crawl-runs", p),
  crawlRun: (id) => get(`/crawl-runs/${enc(id)}`),

  // lab tests
  labTests: (p) => get("/lab-tests", p),
  labProviders: (p) => get("/lab-tests/providers", p),
  labCompare: (p) => get("/lab-tests/compare", p),
  labTest: (id) => get(`/lab-tests/${enc(id)}`),

  // facilities (Domain B)
  facilities: (p) => get("/facilities", p),
  facilityTypes: () => get("/facilities/types"),
  facility: (id) => get(`/facilities/${enc(id)}`),
  facilityServices: (id) => get(`/facilities/${enc(id)}/services`),
  osmFacilities: (p) => get("/osm-facilities", p),
  osmNearby: (p) => get("/osm-facilities/nearby", p),
  osmFacility: (id) => get(`/osm-facilities/${enc(id)}`),

  // services
  services: (p) => get("/services", p),
  serviceCategories: () => get("/services/categories"),
  service: (ref) => get(`/services/${enc(ref)}`),

  // claims (CRUD - writes need the API key)
  claims: (p) => get("/claims", p),
  claim: (id) => get(`/claims/${enc(id)}`),
  createClaim: (body) => client.post("/claims", body).then((r) => r.data),
  updateClaim: (id, body) => client.patch(`/claims/${enc(id)}`, body).then((r) => r.data),
  deleteClaim: (id) => client.delete(`/claims/${enc(id)}`).then((r) => r.data),

  // stats + analytics
  stats: () => get("/stats"),
  companyProductCounts: (p) => get("/analytics/company-products", p),
  categories: () => get("/analytics/categories"),
  priceBands: () => get("/analytics/price-bands"),
  priceExtremes: (p) => get("/analytics/price-extremes", p),
  dataQuality: () => get("/analytics/data-quality"),
};
