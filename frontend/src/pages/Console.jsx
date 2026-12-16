import { useCallback, useEffect, useState } from "react";
import { AGENTS } from "../agents.js";
import { api } from "../api.js";

const REPORT_OUTCOMES = {
  saved_report: "Saved report",
  llm_sql: "LLM-written SQL",
  no_match: "No match",
  weekly_report: "Weekly email",
};

const agentName = (id) => AGENTS.find((a) => a.id === id)?.name || id;

function timeAgo(iso) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${Math.round(s)}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

export default function Console() {
  const [stats, setStats] = useState(null);
  const [runs, setRuns] = useState([]);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    Promise.all([api.stats(), api.runs(50)])
      .then(([s, r]) => {
        setStats(s);
        setRuns(r);
        setError("");
      })
      .catch((e) => setError(e.message || "Could not reach the backend."));
  }, []);

  useEffect(load, [load]);

  const verdicts = stats?.campaign_qc_verdicts || {};
  const reportOutcomes = stats?.report_agent_outcomes || {};
  const reportTotal = Object.values(reportOutcomes).reduce((a, b) => a + b, 0);
  const verdictTotal = Object.values(verdicts).reduce((a, b) => a + b, 0);

  return (
    <div className="page">
      <header className="page-head row-between">
        <div>
          <h1>Agent Console</h1>
          <p className="lead">Every agent run is logged here: volume, success rate, speed, LLM usage and outcomes.</p>
        </div>
        <button className="btn" onClick={load}>Refresh</button>
      </header>
      {error && <p className="error">{error}</p>}

      {stats && (
        <>
          <div className="stat-row">
            <div className="stat"><span>Total runs</span><strong>{stats.totals.runs}</strong></div>
            <div className="stat"><span>LLM calls</span><strong>{stats.totals.llm_calls}</strong></div>
            <div className="stat"><span>Tokens used</span><strong>{stats.totals.tokens.toLocaleString("en-IN")}</strong></div>
            <div className="stat"><span>Errors</span><strong>{stats.totals.errors}</strong></div>
          </div>

          <section className="panel">
            <h2>By agent</h2>
            {stats.agents.length === 0 ? (
              <p className="muted">No runs yet. Run the Campaign QC Agent to see data here.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Agent</th><th>Runs</th><th>Success rate</th><th>Degraded</th><th>Errors</th>
                      <th>Avg time</th><th>LLM calls</th><th>Last run</th>
                    </tr>
                  </thead>
                  <tbody>
                    {stats.agents.map((a) => (
                      <tr key={a.agent}>
                        <td>{agentName(a.agent)}</td>
                        <td>{a.runs}</td>
                        <td>{a.success_rate}%</td>
                        <td>{a.degraded}</td>
                        <td>{a.errors}</td>
                        <td>{a.avg_latency_ms} ms</td>
                        <td>{a.llm_calls}</td>
                        <td>{timeAgo(a.last_run_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {verdictTotal > 0 && (
            <section className="panel">
              <h2>Campaign QC outcomes</h2>
              <div className="bars">
                {["approved", "needs_review", "blocked"].map((v) => (
                  <div key={v} className="bar-row">
                    <span>{v.replace("_", " ")}</span>
                    <div className="bar">
                      <div className={`fill ${v}`} style={{ width: `${(100 * (verdicts[v] || 0)) / verdictTotal}%` }} />
                    </div>
                    <span>{verdicts[v] || 0}</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {reportTotal > 0 && (
            <section className="panel">
              <h2>Report Agent outcomes</h2>
              <div className="bars">
                {Object.entries(REPORT_OUTCOMES).map(([key, name]) => (
                  <div key={key} className="bar-row">
                    <span>{name}</span>
                    <div className="bar">
                      <div className="fill single" style={{ width: `${(100 * (reportOutcomes[key] || 0)) / reportTotal}%` }} />
                    </div>
                    <span>{reportOutcomes[key] || 0}</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="panel">
            <h2>Recent runs</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>When</th><th>Agent</th><th>Status</th><th>Outcome</th><th>Time</th><th>LLM</th><th>Input</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id} title={r.note || ""}>
                      <td>{timeAgo(r.started_at)}</td>
                      <td>{agentName(r.agent)}</td>
                      <td><span className={`pill ${r.status}`}>{r.status}</span></td>
                      <td>{r.outcome?.replace("_", " ") || "–"}</td>
                      <td>{r.latency_ms} ms</td>
                      <td>{r.llm_used ? `${r.tokens_in + r.tokens_out} tok` : "–"}</td>
                      <td className="truncate">{r.input_summary}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
