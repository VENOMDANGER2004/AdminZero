export const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

async function request(path, options = {}) {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (Array.isArray(body.detail)) {
        detail = body.detail.map((d) => `${d.loc?.slice(1).join(".")}: ${d.msg}`).join("; ");
      } else if (body.detail) {
        detail = body.detail;
      }
    } catch {
      /* keep status text */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: () => request("/api/health"),
  qcExamples: () => request("/api/agents/campaign-qc/examples"),
  runQC: (campaign) => request("/api/agents/campaign-qc/run", { method: "POST", body: JSON.stringify(campaign) }),
  reportCatalog: () => request("/api/agents/report-agent/catalog"),
  askReport: (body) => request("/api/agents/report-agent/ask", { method: "POST", body: JSON.stringify(body) }),
  weeklyReport: () => request("/api/agents/report-agent/weekly"),
  stats: () => request("/api/console/stats"),
  runs: (limit = 50) => request(`/api/console/runs?limit=${limit}`),
};
