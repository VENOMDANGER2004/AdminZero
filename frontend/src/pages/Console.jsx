import { useCallback, useEffect, useState } from "react";
import { AGENTS } from "../agents.js";
import { api } from "../api.js";
import CountUp from "../components/reactbits/CountUp.jsx";

const OUTCOME_LABEL = {
  saved_report: "Saved report",
  llm_sql: "LLM-written SQL",
  no_match: "No match",
  weekly_report: "Weekly email",
  needs_review: "Needs review",
  answered_and_escalated: "Answered + handed off",
  needs_fixes: "Needs fixes",
  no_candidates: "No merchants",
  bad_input: "Bad input",
  edited_and_approved: "Edited + approved",
  mined: "Logs mined",
  scored: "Lists scored",
  plan: "Plans drafted",
  drafts: "Drafts written",
  escalated: "Handed to a person",
};

// Known outcomes get a written label; anything else reads as a sentence ("needs_more" -> "Needs more").
const outcomeLabel = (key) => {
  if (!key) return "–";
  if (OUTCOME_LABEL[key]) return OUTCOME_LABEL[key];
  const text = key.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

const STATUS_BADGE = { success: "badge-success", degraded: "badge-warning", error: "badge-error" };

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

  const outcomes = stats?.outcomes || {};

  return (
    <div className="page">
      <header className="page-head row-between">
        <div>
          <h1>Agent Console</h1>
          <p className="lead">Every agent run is logged here: volume, success rate, speed, LLM usage and outcomes.</p>
        </div>
        <button className="btn btn-outline" onClick={load}>Refresh</button>
      </header>
      {error && <p className="alert alert-error alert-soft mt-3" role="alert">{error}</p>}

      {stats && (
        <>
          <div className="stats stats-vertical sm:stats-horizontal w-full bg-base-100 border border-base-300 mb-6">
            <div className="stat"><div className="stat-title">Total runs</div><div className="stat-value font-serif font-normal"><CountUp to={stats.totals.runs} separator="," duration={1.2} /></div></div>
            <div className="stat"><div className="stat-title">LLM calls</div><div className="stat-value font-serif font-normal"><CountUp to={stats.totals.llm_calls} separator="," duration={1.2} /></div></div>
            <div className="stat"><div className="stat-title">Tokens used</div><div className="stat-value font-serif font-normal"><CountUp to={stats.totals.tokens} separator="," duration={1.2} /></div></div>
            <div className="stat"><div className="stat-title">Errors</div><div className="stat-value font-serif font-normal"><CountUp to={stats.totals.errors} separator="," duration={1.2} /></div></div>
          </div>

          <section className="panel">
            <h2>By agent</h2>
            {stats.agents.length === 0 ? (
              <p className="muted">No runs yet. Try any agent and its runs appear here.</p>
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

          {Object.keys(outcomes).length > 0 && (
            <section className="panel">
              <h2>Outcomes by agent</h2>
              <div className="grid gap-6 md:grid-cols-2">
                {AGENTS.filter((a) => outcomes[a.id]).map((a) => {
                  const counts = outcomes[a.id];
                  const total = Object.values(counts).reduce((x, y) => x + y, 0);
                  return (
                    <div key={a.id}>
                      <h3 className="mb-2">
                        <span className="mono muted">{a.n}</span> {a.name}
                      </h3>
                      <div className="bars">
                        {Object.entries(counts)
                          .sort((x, y) => y[1] - x[1])
                          .map(([key, n]) => (
                            <div key={key} className="bar-row">
                              <span>{outcomeLabel(key)}</span>
                              <div className="bar">
                                <div className={`fill ${key}`} style={{ width: `${(100 * n) / total}%` }} />
                              </div>
                              <span className="mono">{n}</span>
                            </div>
                          ))}
                      </div>
                    </div>
                  );
                })}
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
                      <td><span className={`badge badge-sm badge-soft ${STATUS_BADGE[r.status] || ""}`}>{r.status}</span></td>
                      <td>{outcomeLabel(r.outcome)}</td>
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
