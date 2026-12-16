import { useEffect, useState } from "react";
import { API_URL, api } from "../api.js";

const SOURCE = {
  saved_report: "Saved report",
  llm_sql: "LLM-written SQL",
  no_match: "No match",
};

// ---------------------------------------------------------------- formatting

const MONEY = /(^|_)(gmv|revenue|sales|amount|price|avg_order_value|aov)($|_)/;
const isMoneyColumn = (col) => MONEY.test(col);
const isPctColumn = (col) => col.endsWith("_pct") || col.endsWith("_percent");

function formatCell(col, value, row) {
  if (value === null || value === undefined) return "–";
  if (typeof value !== "number") return String(value);
  if (isPctColumn(col)) return `${col.startsWith("change") && value > 0 ? "+" : ""}${value.toFixed(1)}%`;
  // Business summary rows mix money (GMV) and counts in the same column.
  const money = row && "metric" in row ? row.metric === "GMV" && col !== "change_pct" : isMoneyColumn(col);
  if (money) return `₹${Math.round(value).toLocaleString("en-IN")}`;
  return Number.isInteger(value) ? value.toLocaleString("en-IN") : value.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

function compact(col, value) {
  const prefix = isMoneyColumn(col) ? "₹" : "";
  if (isPctColumn(col)) return `${value.toFixed(1)}%`;
  if (Math.abs(value) >= 1e7) return `${prefix}${(value / 1e7).toFixed(1)} Cr`;
  if (Math.abs(value) >= 1e5) return `${prefix}${(value / 1e5).toFixed(1)} L`;
  return `${prefix}${Math.round(value).toLocaleString("en-IN")}`;
}

const label = (col) => col.replace(/_pct$/, " %").replace(/_/g, " ").replace(/\bgmv\b/gi, "GMV");

function fmtDate(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

// ---------------------------------------------------------------- CSV

function downloadCsv(result) {
  const esc = (v) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const lines = [result.columns.map(esc).join(","), ...result.rows.map((r) => r.map(esc).join(","))];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${result.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "report"}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

// ---------------------------------------------------------------- charts (one series, one color)

function chartData(result) {
  if (!result.chart) return null;
  const li = result.columns.indexOf(result.chart.label);
  const vi = result.columns.indexOf(result.chart.value);
  if (li < 0 || vi < 0) return null;
  const points = result.rows.map((r) => ({ label: String(r[li]), value: r[vi] })).filter((p) => typeof p.value === "number");
  // Bars grow from one baseline at zero, so negative values (e.g. a % change) get the table only.
  if (points.length < 2 || points.some((p) => p.value < 0)) return null;
  return { points, valueCol: result.chart.value, isDate: /^\d{4}-\d{2}-\d{2}$/.test(points[0].label) };
}

function RankedBars({ data }) {
  const [hover, setHover] = useState(null);
  const max = Math.max(...data.points.map((p) => p.value)) || 1;
  return (
    <div className="hbars" role="img" aria-label={`Bar chart of ${label(data.valueCol)}; values are in the table below`}>
      {data.points.map((p, i) => (
        <div
          key={p.label}
          className={`hbar-row ${hover === i ? "hover" : ""}`}
          tabIndex={0}
          onMouseEnter={() => setHover(i)}
          onMouseLeave={() => setHover(null)}
          onFocus={() => setHover(i)}
          onBlur={() => setHover(null)}
        >
          <span className="hbar-label" title={p.label}>{p.label}</span>
          <div className="hbar-track">
            <div className="hbar-fill" style={{ width: `${(100 * p.value) / max}%` }} />
          </div>
          <span className="hbar-value">{i === 0 || hover === i ? formatCell(data.valueCol, p.value) : ""}</span>
        </div>
      ))}
    </div>
  );
}

function Columns({ data }) {
  const [hover, setHover] = useState(null);
  const max = Math.max(...data.points.map((p) => p.value)) || 1;
  const shown = hover === null ? null : data.points[hover];
  return (
    <div className="colchart">
      <div className="colchart-readout">
        {shown ? (
          <>
            <strong>{formatCell(data.valueCol, shown.value)}</strong> {label(data.valueCol)} on {fmtDate(shown.label)}
          </>
        ) : (
          <span className="muted">Hover a column to see the value. Peak: {compact(data.valueCol, max)}</span>
        )}
      </div>
      <div className="colchart-plot" role="img" aria-label={`Column chart of daily ${label(data.valueCol)}; values are in the table below`}>
        {data.points.map((p, i) => (
          <div
            key={p.label}
            className={`col-slot ${hover === i ? "hover" : ""}`}
            onMouseEnter={() => setHover(i)}
            onMouseLeave={() => setHover(null)}
          >
            <div className="col-fill" style={{ height: `${(100 * p.value) / max}%` }} />
          </div>
        ))}
      </div>
      <div className="colchart-axis">
        <span>{fmtDate(data.points[0].label)}</span>
        <span>{fmtDate(data.points[data.points.length - 1].label)}</span>
      </div>
    </div>
  );
}

function Chart({ result }) {
  const data = chartData(result);
  if (!data) return null;
  return data.isDate ? <Columns data={data} /> : <RankedBars data={data} />;
}

// ---------------------------------------------------------------- page

export default function ReportAgent() {
  const [catalog, setCatalog] = useState(null);
  const [llmOn, setLlmOn] = useState(false);
  const [question, setQuestion] = useState("");
  const [useLlm, setUseLlm] = useState(true);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [weekly, setWeekly] = useState(null);
  const [weeklyLoading, setWeeklyLoading] = useState(false);

  useEffect(() => {
    api.reportCatalog().then(setCatalog).catch(() => setCatalog(null));
    api.health().then((h) => setLlmOn(h.llm_enabled)).catch(() => {});
  }, []);

  const ask = async (body) => {
    setLoading(true);
    setError("");
    try {
      setResult(await api.askReport(body));
    } catch (err) {
      setError(err.message || "Could not reach the backend.");
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  const submit = (e) => {
    e.preventDefault();
    ask({ question, use_llm: useLlm });
  };

  const runSaved = (report) => {
    setQuestion("");
    ask({ report_id: report.id });
  };

  const previewWeekly = async () => {
    setWeeklyLoading(true);
    try {
      setWeekly(await api.weeklyReport());
    } catch (err) {
      setWeekly({ error: err.message || "Could not reach the backend." });
    } finally {
      setWeeklyLoading(false);
    }
  };

  const rowObjects = result ? result.rows.map((r) => Object.fromEntries(result.columns.map((c, i) => [c, r[i]]))) : [];

  return (
    <div className="page">
      <header className="page-head">
        <h1>Report Agent</h1>
        <p className="lead">
          Ask a question about merchant performance in plain English. With an LLM key, the model writes one read-only SQL
          query, a guard checks it before it runs, and the answer is summarised from the rows. Without a key, the agent
          answers from a library of tested saved reports. The same reports build the weekly email.
        </p>
        {catalog && (
          <p className="small muted">
            Data: {catalog.merchants} fictional merchants, {fmtDate(catalog.data_from)} to {fmtDate(catalog.data_through)}.
            "Today" in reports is {fmtDate(catalog.data_through)}, the last day of data.
          </p>
        )}
      </header>

      <form className="panel" onSubmit={submit}>
        <h2>Ask a question</h2>
        <div className="ask-row">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="e.g. Which cafes in Mumbai grew the most this month?"
            maxLength={500}
            aria-label="Question"
          />
          <button className="btn primary" type="submit" disabled={loading || question.trim().length < 3}>
            {loading ? "Working…" : "Ask"}
          </button>
        </div>
        <label className="check">
          <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} disabled={!llmOn} />
          {llmOn
            ? "Let the LLM write SQL (untick to use saved reports only)"
            : "Rules-only mode: questions are matched to saved reports (add LLM_API_KEY to ask anything)"}
        </label>
        {catalog && (
          <>
            <h2>Saved reports</h2>
            <div className="chips">
              {catalog.saved_reports.map((r) => (
                <button key={r.id} type="button" className="btn small" title={`${r.description} Try: "${r.example}"`}
                  onClick={() => runSaved(r)} disabled={loading}>
                  {r.title}
                </button>
              ))}
            </div>
          </>
        )}
        {error && <p className="error">{error}</p>}
      </form>

      {result && (
        <section className="panel report-result">
          <div className="row-between">
            <div>
              <h2 className="report-title">{result.title}</h2>
              <div className="small muted">
                <span className={`pill source ${result.closest_match ? "closest" : result.source}`}>
                  {result.closest_match ? "Closest saved report" : SOURCE[result.source]}
                </span>
                {result.period && <> · {result.period}</>} · run {result.run_id}
              </div>
            </div>
            {result.rows.length > 0 && (
              <button className="btn small" type="button" onClick={() => downloadCsv(result)}>Download CSV</button>
            )}
          </div>

          <p className="report-summary">{result.summary}</p>
          {result.notes.map((n) => (
            <p key={n} className="note">{n}</p>
          ))}

          <Chart result={result} />

          {result.rows.length > 0 && (
            <div className="table-wrap report-table">
              <table>
                <thead>
                  <tr>{result.columns.map((c) => <th key={c} className={typeof result.rows[0][result.columns.indexOf(c)] === "number" ? "num" : ""}>{label(c)}</th>)}</tr>
                </thead>
                <tbody>
                  {result.rows.map((r, i) => (
                    <tr key={i}>
                      {r.map((v, j) => (
                        <td key={j} className={typeof v === "number" ? "num" : ""}>{formatCell(result.columns[j], v, rowObjects[i])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {result.truncated && <p className="small muted">Showing the first {result.row_count} rows; the query returned more.</p>}

          {result.sql && (
            <details className="sql">
              <summary>Show the SQL</summary>
              <pre>{result.sql}</pre>
            </details>
          )}
        </section>
      )}

      <section className="panel">
        <div className="row-between">
          <div>
            <h2>Weekly merchant report</h2>
            <p className="small muted">
              Every Monday, n8n calls <code>/api/agents/report-agent/weekly</code> and emails the result: the week at a
              glance, the top 5 merchants, merchants with falling GMV and merchants with no orders. No LLM is involved, so
              every number comes straight from the saved reports.
            </p>
          </div>
          <button className="btn" type="button" onClick={previewWeekly} disabled={weeklyLoading}>
            {weeklyLoading ? "Building…" : "Preview this week's email"}
          </button>
        </div>
        {weekly?.error && <p className="error">{weekly.error}</p>}
        {weekly?.html && (
          <>
            <p className="small">
              <strong>Subject:</strong> {weekly.subject} ·{" "}
              <a href={`${API_URL}/api/agents/report-agent/weekly.html`} target="_blank" rel="noreferrer">Open as a page</a>
            </p>
            <iframe className="email-preview" title="Weekly report email preview" srcDoc={weekly.html} sandbox="" />
          </>
        )}
      </section>
    </div>
  );
}
