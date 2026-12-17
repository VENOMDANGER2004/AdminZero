import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { AgentHeader, Tabs, Verdict } from "../components.jsx";
import { ENTER } from "../motion.js";
import { smsSegments } from "../sms.js";
import BannerCheck from "./BannerCheck.jsx";

const EMPTY = {
  merchant_name: "",
  channel: "whatsapp",
  subject: "",
  message: "",
  discount_type: "none",
  discount_value: "",
  original_price: "",
  final_price: "",
  promo_code: "",
  start_date: "",
  end_date: "",
  run_llm_review: true,
};

const VERDICT = {
  approved: { label: "Approved", text: "Ready to send." },
  needs_review: { label: "Needs review", text: "No blockers, but fix the warnings before sending." },
  blocked: { label: "Blocked", text: "Do not send until the failed checks are fixed." },
};
const ICON = { pass: "✓", warn: "!", fail: "✕" };

function toPayload(form) {
  const num = (v) => (v === "" || v === null || v === undefined ? null : Number(v));
  const str = (v) => (v && String(v).trim() ? String(v).trim() : null);
  return {
    merchant_name: form.merchant_name.trim(),
    channel: form.channel,
    subject: form.channel === "email" ? str(form.subject) : null,
    message: form.message,
    discount_type: form.discount_type,
    discount_value: form.discount_type === "none" ? null : num(form.discount_value),
    original_price: form.discount_type === "none" ? null : num(form.original_price),
    final_price: form.discount_type === "none" ? null : num(form.final_price),
    promo_code: str(form.promo_code),
    start_date: str(form.start_date),
    end_date: str(form.end_date),
    run_llm_review: form.run_llm_review,
  };
}

function fromExample(campaign) {
  const f = { ...EMPTY };
  for (const [k, v] of Object.entries(campaign)) f[k] = v ?? "";
  return f;
}

function CopyButton({ text }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="btn btn-sm btn-outline"
      onClick={() => navigator.clipboard.writeText(text).then(() => {
        setDone(true);
        setTimeout(() => setDone(false), 1500);
      })}
    >
      {done ? "Copied" : "Copy"}
    </button>
  );
}

export default function CampaignQC() {
  const [form, setForm] = useState(EMPTY);
  const [examples, setExamples] = useState([]);
  const [report, setReport] = useState(null);
  const [tab, setTab] = useState("copy");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.qcExamples().then(setExamples).catch(() => setExamples([]));
  }, []);

  const set = (key) => (e) =>
    setForm({ ...form, [key]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  const run = async (e) => {
    e?.preventDefault();
    setLoading(true);
    setError("");
    try {
      setReport(await api.runQC(toPayload(form)));
    } catch (err) {
      setError(err.message || "Could not reach the backend.");
      setReport(null);
    } finally {
      setLoading(false);
    }
  };

  const useSuggestion = () => {
    const r = report.llm_review;
    setForm({ ...form, message: r.suggested_copy, subject: r.suggested_subject || form.subject });
    setReport(null);
  };

  const counter =
    form.channel === "sms"
      ? (() => {
          const s = smsSegments(form.message);
          return `${s.units} characters · ${s.encoding} · ${s.segments} SMS segment${s.segments > 1 ? "s" : ""}`;
        })()
      : form.channel === "whatsapp"
        ? `${form.message.length} / 1,024 characters`
        : `${form.message.length} characters`;

  return (
    <div className="page">
      <AgentHeader id="campaign-qc">
        Paste a merchant campaign and its offer settings, or upload a banner image. Rule tools check discount
        math, dates, promo codes, links, SMS length and compliance; an LLM reviews the language and rewrites the
        copy using only the facts in the offer settings.
      </AgentHeader>

      <Tabs
        label="What to check"
        value={tab}
        onChange={setTab}
        options={[
          { id: "copy", text: "Campaign copy" },
          { id: "banner", text: "Banner image" },
        ]}
      />

      {tab === "banner" ? (
        <BannerCheck />
      ) : (
        <>

      {examples.length > 0 && (
        <div className="examples">
          <span className="muted">Load an example:</span>
          {examples.map((ex) => (
            <button
              key={ex.label}
              className="btn btn-sm btn-outline"
              title={ex.description}
              onClick={() => {
                setForm(fromExample(ex.campaign));
                setReport(null);
              }}
            >
              {ex.label}
            </button>
          ))}
        </div>
      )}

      <div className="qc-grid">
        <form className="panel" onSubmit={run}>
          <h2>Campaign</h2>
          <div className="row">
            <label>
              Merchant name
              <input value={form.merchant_name} onChange={set("merchant_name")} required maxLength={120} />
            </label>
            <label>
              Channel
              <select value={form.channel} onChange={set("channel")}>
                <option value="whatsapp">WhatsApp</option>
                <option value="sms">SMS</option>
                <option value="email">Email</option>
              </select>
            </label>
          </div>
          {form.channel === "email" && (
            <label>
              Email subject
              <input value={form.subject} onChange={set("subject")} maxLength={300} />
            </label>
          )}
          <label>
            Message
            <textarea rows={7} value={form.message} onChange={set("message")} required maxLength={5000} />
            <span className="hint">{counter}</span>
          </label>

          <h2>Offer settings</h2>
          <p className="hint">These are the source of truth. The copy is checked against them.</p>
          <div className="row">
            <label>
              Discount type
              <select value={form.discount_type} onChange={set("discount_type")}>
                <option value="none">No discount</option>
                <option value="percent">Percent off</option>
                <option value="flat">Flat amount off (₹)</option>
              </select>
            </label>
            {form.discount_type !== "none" && (
              <label>
                Discount {form.discount_type === "percent" ? "(%)" : "(₹)"}
                <input type="number" min="0" step="any" value={form.discount_value} onChange={set("discount_value")} />
              </label>
            )}
          </div>
          {form.discount_type !== "none" && (
            <div className="row">
              <label>
                Original price (₹)
                <input type="number" min="0" step="any" value={form.original_price} onChange={set("original_price")} />
              </label>
              <label>
                Final price (₹)
                <input type="number" min="0" step="any" value={form.final_price} onChange={set("final_price")} />
              </label>
            </div>
          )}
          <div className="row">
            <label>
              Promo code
              <input value={form.promo_code} onChange={set("promo_code")} maxLength={40} />
            </label>
            <label>
              Start date
              <input type="date" value={form.start_date} onChange={set("start_date")} />
            </label>
            <label>
              End date
              <input type="date" value={form.end_date} onChange={set("end_date")} />
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <label className="check">
              <input type="checkbox" className="toggle toggle-sm toggle-accent" checked={form.run_llm_review} onChange={set("run_llm_review")} />
              Run LLM language review and rewrite
            </label>
            <button className="btn btn-primary" type="submit" disabled={loading}>
              {loading ? "Checking…" : "Run QC"}
            </button>
          </div>
          {error && <p className="alert alert-error alert-soft mt-3" role="alert">{error}</p>}
        </form>

        <section className="panel results">
          {!report && !loading && (
            <div className="empty">
              <h2>Results</h2>
              <p className="muted">Load an example or paste a campaign, then select Run QC.</p>
            </div>
          )}
          {loading && <p className="muted">Running checks…</p>}
          {report && (
            <motion.div key={report.run_id} {...ENTER}>
              <Verdict kind={report.verdict} label={VERDICT[report.verdict].label} detail={VERDICT[report.verdict].text}>
                <div className="score">
                  {report.score}
                  <span>/100</span>
                </div>
              </Verdict>
              <p className="small muted">
                {report.counts.fail} failed · {report.counts.warn} warnings · {report.counts.pass} passed · run{" "}
                {report.run_id}
              </p>
              {report.notes.map((n) => (
                <p key={n} className="alert alert-soft text-sm my-2">{n}</p>
              ))}

              <ul className="checks">
                {[...report.checks]
                  .sort((a, b) => ({ fail: 0, warn: 1, pass: 2 })[a.status] - ({ fail: 0, warn: 1, pass: 2 })[b.status])
                  .map((c) => (
                    <li key={c.id} className={c.status}>
                      <span className="icon">{ICON[c.status]}</span>
                      <div>
                        <strong>{c.name}</strong>
                        <p>{c.detail}</p>
                        {c.fix && <p className="fix">Fix: {c.fix}</p>}
                      </div>
                    </li>
                  ))}
              </ul>

              {report.llm_review && (
                <div className="llm">
                  <h2>LLM review</h2>
                  <p>{report.llm_review.summary}</p>
                  {report.llm_review.issues.length > 0 && (
                    <ul>
                      {report.llm_review.issues.map((i) => (
                        <li key={i}>{i}</li>
                      ))}
                    </ul>
                  )}
                  {report.llm_review.suggested_subject && (
                    <p>
                      <strong>Suggested subject:</strong> {report.llm_review.suggested_subject}
                    </p>
                  )}
                  {report.llm_review.suggested_copy && (
                    <>
                      <div className="suggest-head">
                        <strong>Suggested copy</strong>
                        <div>
                          <CopyButton text={report.llm_review.suggested_copy} />
                          <button className="btn btn-sm btn-outline" type="button" onClick={useSuggestion}>
                            Use this copy
                          </button>
                        </div>
                      </div>
                      <pre className="suggested">{report.llm_review.suggested_copy}</pre>
                    </>
                  )}
                </div>
              )}
            </motion.div>
          )}
        </section>
      </div>
        </>
      )}
    </div>
  );
}
