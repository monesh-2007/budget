const j = (r) => (r.ok ? r.json() : r.json().then((e) => Promise.reject(new Error(e.detail || "Request failed")), () => Promise.reject(new Error(`HTTP ${r.status}`))));
const post = (url, text) => fetch(url, { method: "POST", headers: { "Content-Type": "text/csv" }, body: text }).then(j);
export const getHealth = () => fetch("/api/health").then(j);
export const listRequests = (p) => fetch("/api/requests?" + new URLSearchParams(Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "" && v != null)))).then(j);
export const runCase = (id) => fetch(`/api/run/${id}`).then(j);
export const runEvals = () => fetch("/api/evals").then(j);
export const importRequests = (t) => post("/api/import/requests", t);
export const importPerformance = (t) => post("/api/import/performance", t);
export const resetPerformance = () => fetch("/api/import/performance", { method: "DELETE" }).then(j);
