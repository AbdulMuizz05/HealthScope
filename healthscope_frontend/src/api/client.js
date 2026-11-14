import axios from "axios";

export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

const client = axios.create({ baseURL: API_URL, timeout: 25000 });

// Drop empty values so the backend never receives ?q=&category=
export function clean(params = {}) {
  const out = {};
  Object.entries(params).forEach(([k, v]) => {
    if (v !== "" && v !== null && v !== undefined) out[k] = v;
  });
  return out;
}

// Write endpoints (/claims POST/PUT/PATCH/DELETE) need the X-API-Key header.
client.interceptors.request.use((cfg) => {
  try {
    const key = localStorage.getItem("hs_api_key");
    if (key && cfg.method && cfg.method.toLowerCase() !== "get") {
      cfg.headers["X-API-Key"] = key;
    }
  } catch {
    /* localStorage unavailable - ignore */
  }
  return cfg;
});

// Turn every kind of failure into one readable message.
client.interceptors.response.use(
  (r) => r,
  (err) => {
    let msg = err.message || "Request failed";
    if (!err.response) {
      msg = `Cannot reach the backend at ${API_URL}. Is it running (uvicorn app.main:app --reload)?`;
    } else {
      const { status, data } = err.response;
      const d = data && (data.detail ?? data.message ?? data.error);
      if (Array.isArray(d)) {
        msg = d.map((x) => `${(x.loc || []).slice(1).join(".") || "field"}: ${x.msg}`).join("; ");
      } else if (typeof d === "string") {
        msg = d;
      } else if (d && typeof d === "object") {
        msg = JSON.stringify(d);
      } else if (status === 429) {
        msg = "Too many requests - wait a moment and try again.";
      } else {
        msg = `Request failed (${status})`;
      }
      if (status === 401 || status === 403) {
        msg = "Write access denied. Set the correct API key on the CRUD Lab page. (" + msg + ")";
      }
    }
    const e = new Error(msg);
    e.status = err.response?.status;
    return Promise.reject(e);
  }
);

export default client;
