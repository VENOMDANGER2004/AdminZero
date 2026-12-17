import { motion } from "motion/react";
import { Suspense, lazy, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { AgentHeader, Badge, Empty, ErrorBox, Notes, Spinner, Tabs, UseLLM } from "../components.jsx";
import CountUp from "../components/reactbits/CountUp.jsx";
import { ENTER } from "../motion.js";

const TaskField = lazy(() => import("../components/TaskField.jsx"));

const ROUTE = {
  "campaign-qc": "campaign-qc",
  "report-agent": "report-agent",
  "onboarding-agent": "onboarding-agent",
  "support-copilot": "support-copilot",
  "follow-up-agent": "follow-up-agent",
  "win-back-agent": "win-back-agent",
};
const FIT = { high: "pass", medium: "warn", low: undefined };

export default function WorkflowMiner() {
  const [sample, setSample] = useState(null);
  const [source, setSource] = useState("sample");
  const [csv, setCsv] = useState("");
  const [useLLM, setUseLLM] = useState(true);
  const [result, setResult] = useState(null);
  const [showAll, setShowAll] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.minerSample().then(setSample).catch(() => {});
  }, []);

  const run = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      setResult(await api.mine({ csv_text: source === "mine" ? csv : null, use_llm: useLLM }));
      setShowAll(false);
    } catch (err) {
      setError(err.message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  const readFile = (file) => {
    if (!file) return;
    if (file.size > 300_000) {
      setError("That file is over 300 KB. Paste or upload a shorter log.");
      return;
    }
    file.text().then(setCsv);
  };

  const s = result?.summary;
  const maxHours = result ? Math.max(...result.opportunities.map((o) => o.hours_per_week)) : 1;
  const patterns = result ? (showAll ? result.patterns : result.patterns.slice(0, 12)) : [];

  return (
    <div className="page">
      <AgentHeader id="workflow-miner" />

      <form className="panel" onSubmit={run}>
        <h2>Your task log</h2>
        <Tabs
          label="Which log"
          value={source}
          onChange={setSource}
          options={[
            { id: "sample", text: "Sample log" },
            { id: "mine", text: "My own CSV" },
          ]}
        />
        {source === "sample" ? (
          sample && (
            <>
              <p className="small">
                {sample.rows} fictional tasks from a 6-person ops team over four weeks. Columns:{" "}
                {sample.columns.map((c) => (
                  <code key={c} className="mr-1">{c}</code>
                ))}
              </p>
              <pre className="block max-h-48 overflow-auto">{sample.preview}</pre>
            </>
          )
        ) : (
          <>
            <p className="small">
              One row per task. It needs a task description column (<code>task</code>, <code>description</code> or{" "}
              <code>activity</code>); <code>minutes</code>, <code>date</code> and <code>person</code> columns make the
              hours more accurate. At least 10 tasks.
            </p>
            <label>
              Paste CSV
              <textarea rows={8} value={csv} onChange={(e) => setCsv(e.target.value)} placeholder={"date,person,task,minutes\n2026-11-16,Asha,Checked Kesar Kitchen WhatsApp promo,15"} />
            </label>
            <div className="upload">
              <span>Or choose a .csv file:</span>
              <input type="file" accept=".csv,text/csv" className="file-input file-input-sm" onChange={(e) => readFile(e.target.files?.[0])} aria-label="Choose a CSV file" />
            </div>
          </>
        )}
        <div className="flex flex-wrap items-center gap-4">
          <UseLLM value={useLLM} onChange={setUseLLM}>Name the patterns with the LLM</UseLLM>
          <button className="btn btn-primary" type="submit" disabled={loading || (source === "mine" && csv.trim().length < 20)}>
            {loading && <Spinner />} Mine the log
          </button>
        </div>
        <ErrorBox error={error} />
      </form>

      {!result && !loading && <Empty title="No results yet">Mine the sample log to see where a team's week goes.</Empty>}
      {loading && <p className="muted"><Spinner /> Grouping tasks into patterns…</p>}

      {result && (
        <motion.div key={result.run_id} {...ENTER}>
          <Notes notes={result.notes} />
          <div className="stats stats-vertical sm:stats-horizontal w-full bg-base-100 border border-base-300 mb-8">
            <div className="stat">
              <div className="stat-title">Logged work</div>
              <div className="stat-value font-serif font-normal"><CountUp to={s.hours_per_week} decimals={1} duration={1.2} /> h</div>
              <div className="stat-desc">per week · {s.tasks} tasks over {s.weeks} weeks</div>
            </div>
            <div className="stat">
              <div className="stat-title">An agent could take</div>
              <div className="stat-value font-serif font-normal text-accent"><CountUp to={s.automatable_hours_per_week} decimals={1} duration={1.2} /> h</div>
              <div className="stat-desc">per week · {Math.round(s.automatable_share * 100)}% of the work</div>
            </div>
            <div className="stat">
              <div className="stat-title">Patterns found</div>
              <div className="stat-value font-serif font-normal"><CountUp to={s.patterns} duration={1.2} /></div>
              <div className="stat-desc">repeated kinds of task</div>
            </div>
            <div className="stat">
              <div className="stat-title">Cluster quality</div>
              <div className="stat-value font-serif font-normal"><CountUp to={s.silhouette} decimals={2} duration={1.2} /></div>
              <div className="stat-desc">silhouette, −1 to 1; above 0.5 is clear</div>
            </div>
          </div>

          <section>
            <div className="section-title">
              <h2>A month of tasks, sorted</h2>
              <span className="mono">{s.method}</span>
            </div>
            <Suspense fallback={<div className="task-canvas" style={{ height: 320 }} />}>
              <TaskField opportunities={result.opportunities} patterns={result.patterns} />
            </Suspense>
          </section>

          <section>
            <div className="section-title">
              <h2>Where the hours go</h2>
              <span className="mono">hours per week · best fit first</span>
            </div>
            {result.opportunities.map((o) => (
              <div key={o.category} className={`opp ${o.fit}`}>
                <span>
                  {ROUTE[o.category] ? <Link to={`/agents/${ROUTE[o.category]}`}>{o.label}</Link> : o.label}
                </span>
                <div className="track" aria-hidden="true">
                  <div style={{ width: `${(100 * o.hours_per_week) / maxHours}%` }} />
                </div>
                <span className="pillcell">
                  <Badge kind={FIT[o.fit]} outline={!FIT[o.fit]}>{o.fit} fit</Badge>
                </span>
                <span className="h">{o.hours_per_week.toFixed(1)} h</span>
                <span className="why">{o.why} {o.tasks} tasks.</span>
              </div>
            ))}
          </section>

          <section>
            <div className="section-title">
              <h2>Patterns</h2>
              <span className="mono">{result.llm_used ? "named by the LLM" : "named after their most typical task"}</span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Pattern</th><th className="num">Tasks</th><th className="num">h/week</th><th className="num">People</th><th>Goes to</th></tr>
                </thead>
                <tbody>
                  {patterns.map((p) => (
                    <tr key={p.id}>
                      <td className="wrap">
                        {p.name}
                        <div className="hint">{p.examples.slice(0, 2).join(" · ")}</div>
                      </td>
                      <td className="num">{p.tasks}</td>
                      <td className="num">{p.hours_per_week}</td>
                      <td className="num">{p.people}</td>
                      <td>{result.opportunities.find((o) => o.category === p.match)?.label || p.match}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {result.patterns.length > 12 && (
              <button className="btn btn-sm btn-outline mt-3" onClick={() => setShowAll(!showAll)}>
                {showAll ? "Show the top 12" : `Show all ${result.patterns.length} patterns`}
              </button>
            )}
          </section>
        </motion.div>
      )}
    </div>
  );
}
