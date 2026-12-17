import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { AgentHeader, Badge, Checks, Empty, ErrorBox, Notes, Spinner, UseLLM, inr } from "../components.jsx";
import { ENTER } from "../motion.js";

const START = { feature: "loyalty_program", account_manager: "", city: "", plan: "", channel: "whatsapp", limit: 3 };

function DraftCard({ draft, onDecided }) {
  const [message, setMessage] = useState(draft.message);
  const [subject, setSubject] = useState(draft.subject || "");
  const [decision, setDecision] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const edited = message !== draft.message || subject !== (draft.subject || "");
  const checks = decision?.checks || draft.checks;

  const decide = async (kind) => {
    setBusy(kind);
    setError("");
    try {
      const r = await api.decideFollowUp({
        merchant_id: draft.merchant_id,
        feature: draft.feature,
        channel: draft.channel,
        subject: draft.channel === "email" ? subject : null,
        message,
        decision: kind,
        edited,
      });
      setDecision(r);
      onDecided();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  };

  return (
    <article className="draft">
      <div className="draft-head">
        <h3>
          {draft.business_name} <span className="muted small">· {draft.category}, {draft.city}</span>
        </h3>
        <span className="flex gap-2 flex-wrap">
          <Badge outline>{draft.plan} plan</Badge>
          <Badge kind={draft.written_by === "llm" ? "llm" : undefined} outline={draft.written_by !== "llm"}>
            {draft.written_by === "llm" ? "written by LLM" : "template"}
          </Badge>
          <Badge kind={draft.verdict === "ready" ? "ready" : "needs_edits"}>{draft.verdict.replace("_", " ")}</Badge>
        </span>
      </div>
      <div className="draft-body">
        <div>
          {draft.channel === "email" && (
            <label>
              Subject
              <input value={subject} onChange={(e) => setSubject(e.target.value)} disabled={!!decision} />
            </label>
          )}
          <label>
            Message to the owner ({draft.channel === "email" ? "email" : "WhatsApp"}) — edit before approving
            <textarea value={message} onChange={(e) => setMessage(e.target.value)} disabled={!!decision} />
          </label>
          {!decision && (
            <div className="draft-actions">
              <button className="btn btn-primary btn-sm" onClick={() => decide("approve")} disabled={!!busy}>
                {busy === "approve" && <Spinner />} {edited ? "Approve edited message" : "Approve"}
              </button>
              <button className="btn btn-outline btn-sm" onClick={() => decide("reject")} disabled={!!busy}>
                Reject
              </button>
            </div>
          )}
          {decision && (
            <p className={`decision ${decision.status}`}>
              <strong>{decision.message}</strong> {decision.detail}
            </p>
          )}
          <ErrorBox error={error} />
        </div>
        <div>
          <dl className="facts">
            <dt>Account mgr</dt>
            <dd>{draft.account_manager}</dd>
            <dt>Last 30 days</dt>
            <dd>
              {draft.orders_30d} orders · {inr(draft.gmv_30d)}
            </dd>
            <dt>Not using</dt>
            <dd>{draft.unused_features.join(", ")}</dd>
          </dl>
          <Checks checks={checks} />
        </div>
      </div>
    </article>
  );
}

export default function FollowUp() {
  const [options, setOptions] = useState(null);
  const [form, setForm] = useState(START);
  const [useLLM, setUseLLM] = useState(true);
  const [result, setResult] = useState(null);
  const [outbox, setOutbox] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const loadOutbox = () => api.outbox().then(setOutbox).catch(() => {});
  useEffect(() => {
    api.followUpOptions().then(setOptions).catch((e) => setError(e.message));
    loadOutbox();
  }, []);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const run = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      setResult(
        await api.runFollowUp({
          ...form,
          feature: form.feature || null,
          account_manager: form.account_manager || null,
          city: form.city || null,
          plan: form.plan || null,
          limit: Number(form.limit),
          use_llm: useLLM,
        }),
      );
    } catch (err) {
      setError(err.message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page">
      <AgentHeader id="follow-up-agent" />

      {options && (
        <section>
          <div className="section-title">
            <h2>Feature adoption</h2>
            <span className="mono">merchants whose plan includes the feature · data to {options.as_of}</span>
          </div>
          <div className="bars">
            {options.adoption.map((a) => (
              <div key={a.feature} className="bar-row">
                <span>{a.label}</span>
                <div className="bar" title={`${a.adopted} of ${a.eligible} use it`}>
                  <div className="fill" style={{ width: `${(100 * a.adopted) / Math.max(1, a.eligible)}%` }} />
                </div>
                <span className="mono small">
                  {a.adopted}/{a.eligible}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      <form className="panel" onSubmit={run}>
        <h2>Find merchants and draft follow-ups</h2>
        <div className="filters">
          <label>
            Feature
            <select value={form.feature} onChange={set("feature")}>
              <option value="">Any unused feature</option>
              {options?.features.map((f) => (
                <option key={f.id} value={f.id}>{f.label}</option>
              ))}
            </select>
          </label>
          <label>
            Account manager
            <select value={form.account_manager} onChange={set("account_manager")}>
              <option value="">All</option>
              {options?.account_managers.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
          <label>
            City
            <select value={form.city} onChange={set("city")}>
              <option value="">All</option>
              {options?.cities.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>
            Plan
            <select value={form.plan} onChange={set("plan")}>
              <option value="">All</option>
              {options && Object.keys(options.plans).map((p) => <option key={p}>{p}</option>)}
            </select>
          </label>
          <label>
            Channel
            <select value={form.channel} onChange={set("channel")}>
              <option value="whatsapp">WhatsApp</option>
              <option value="email">Email</option>
            </select>
          </label>
          <label>
            How many
            <select value={form.limit} onChange={set("limit")}>
              {[1, 2, 3, 5, 8, 10].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <UseLLM value={useLLM} onChange={setUseLLM}>Write drafts with the LLM</UseLLM>
          <button className="btn btn-primary" type="submit" disabled={loading}>
            {loading && <Spinner />} Find merchants and draft
          </button>
        </div>
        <ErrorBox error={error} />
      </form>

      <section aria-live="polite">
        {loading && <p className="muted"><Spinner /> Finding merchants and writing drafts…</p>}
        {result && (
          <motion.div key={result.run_id} {...ENTER}>
            <div className="section-title">
              <h2>{result.drafts.length} drafts to review</h2>
              <span className="mono">
                {result.matched} matched · skipped {result.skipped_new} new and {result.skipped_inactive} inactive or declining
              </span>
            </div>
            <Notes notes={result.notes} />
            {result.drafts.length === 0 && (
              <Empty title="No merchants matched">Try another feature or remove a filter.</Empty>
            )}
            {result.drafts.map((d) => (
              <DraftCard key={`${result.run_id}-${d.merchant_id}`} draft={d} onDecided={loadOutbox} />
            ))}
          </motion.div>
        )}
      </section>

      <section>
        <div className="section-title">
          <h2>Outbox</h2>
          <span className="mono">approved messages wait here · this demo sends nothing</span>
        </div>
        {outbox.length === 0 ? (
          <p className="muted small">Nothing approved yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>When</th><th>Merchant</th><th>Feature</th><th>Channel</th><th>Status</th><th>Message</th></tr>
              </thead>
              <tbody>
                {outbox.map((o) => (
                  <tr key={o.id}>
                    <td>{new Date(o.decided_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</td>
                    <td>{o.business_name}</td>
                    <td>{o.feature.replaceAll("_", " ")}</td>
                    <td>{o.channel}</td>
                    <td><Badge kind={o.status === "queued" ? "queued" : undefined} outline={o.status !== "queued"}>{o.status}</Badge></td>
                    <td className="truncate" title={o.message}>{o.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
