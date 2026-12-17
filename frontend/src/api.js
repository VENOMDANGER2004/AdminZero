// In production the site and the API share one domain (Vercel), so requests go to the same origin.
const fallback = import.meta.env.PROD ? "" : "http://localhost:8000";
export const API_URL = (import.meta.env.VITE_API_URL ?? fallback).replace(/\/$/, "");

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

const post = (path, body) => request(path, { method: "POST", body: JSON.stringify(body) });

export const assetUrl = (path) => `${API_URL}${path}`;

export const api = {
  health: () => request("/api/health"),
  // Campaign QC
  qcExamples: () => request("/api/agents/campaign-qc/examples"),
  runQC: (campaign) => post("/api/agents/campaign-qc/run", campaign),
  bannerSamples: () => request("/api/agents/campaign-qc/banner-samples"),
  checkBanner: (body) => post("/api/agents/campaign-qc/banner", body),
  // Report Agent
  reportCatalog: () => request("/api/agents/report-agent/catalog"),
  askReport: (body) => post("/api/agents/report-agent/ask", body),
  weeklyReport: () => request("/api/agents/report-agent/weekly"),
  // Follow-up
  followUpOptions: () => request("/api/agents/follow-up-agent/options"),
  runFollowUp: (body) => post("/api/agents/follow-up-agent/run", body),
  decideFollowUp: (body) => post("/api/agents/follow-up-agent/decide", body),
  outbox: () => request("/api/agents/follow-up-agent/outbox"),
  // Win-back
  atRisk: (band = "all", limit = 60) => request(`/api/agents/win-back-agent/at-risk?band=${band}&limit=${limit}`),
  winBackPlan: (body) => post("/api/agents/win-back-agent/plan", body),
  // Onboarding
  onboardingSamples: () => request("/api/agents/onboarding-agent/samples"),
  extractDoc: (body) => post("/api/agents/onboarding-agent/extract", body),
  submitDoc: (body) => post("/api/agents/onboarding-agent/submit", body),
  onboardingQueue: () => request("/api/agents/onboarding-agent/queue"),
  // Support
  policies: () => request("/api/agents/support-copilot/policies"),
  ask: (body) => post("/api/agents/support-copilot/ask", body),
  // Workflow Miner
  minerSample: () => request("/api/agents/workflow-miner/sample"),
  mine: (body) => post("/api/agents/workflow-miner/mine", body),
  // Console
  stats: () => request("/api/console/stats"),
  runs: (limit = 50) => request(`/api/console/runs?limit=${limit}`),
};
