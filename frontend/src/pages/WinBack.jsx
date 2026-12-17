import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { AgentHeader, Badge, Checks, Empty, ErrorBox, Notes, Spinner, Tabs, UseLLM, inr } from "../components.jsx";
import CountUp from "../components/reactbits/CountUp.jsx";
import { ENTER } from "../motion.js";

const BANDS = [
  ["high", "High risk"],
  ["medium", "Medium"],
  ["low", "Low"],
  ["all", "All"],
];

const pct = (p) => (p >= 0.995 ? ">99%" : p < 0.005 ? "<1%" : `${Math.round(p * 100)}%`);
const change = (now, before) => (before > 0 ? Math.round((100 * (now - before)) / before) : 0);

function Drivers({ drivers }) {
  const max = Math.max(...drivers.map((d) => Math.abs(d.contribution)), 0.01);
  return (
    <>
      <div className="driver-legend">
        <span><i style={{ background: "var(--accent)" }} />raises risk</span>
        <span><i style={{ background: "var(--cool)" }} />lowers risk</span>
        <span>bar length = effect on the score (log-odds)</span>
      </div>
      <div className="drivers">
        {drivers.map((d) => {
          const w = `${(100 * Math.abs(d.contribution)) / max}%`;
          return (
            <div key={d.feature} className="driver" title={`${d.label}: ${d.contribution > 0 ? "+" : ""}${d.contribution}`}>
              <span>{d.text}</span>
              <span className="half left">{d.contribution < 0 && <span className="down" style={{ width: w }} />}</span>
              <span className="half">{d.contribution > 0 && <span className="up" style={{ width: w }} />}</span>
            </div>
          );
        })}
      </div>
    </>
  );
}

export default function WinBack() {
  const [data, setData] = useState(null);
  const [band, setBand] = useState("high");
  const [selected, setSelected] = useState(null);
  const [plan, setPlan] = useState(null);
  const [useLLM, setUseLLM] = useState(true);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .atRisk("all", 100)
      .then((d) => {
        setData(d);
        setSelected(d.merchants[0] || null);
      })
      .catch((e) => setError(e.message));
  }, []);

  const rows = data ? data.merchants.filter((m) => band === "all" || m.band === band) : [];
  const m = data?.model;

  const makePlan = async () => {
    setLoading(true);
    setError("");
    try {
      setPlan(await api.winBackPlan({ merchant_id: selected.merchant_id, use_llm: useLLM }));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page">
      <AgentHeader id="win-back-agent" />

      {m && (
        <section>
          <div className="section-title">
            <h2>The model</h2>
            <span className="mono">logistic regression · trained on earlier dates, tested on later ones</span>
          </div>
          <div className="stats stats-vertical sm:stats-horizontal w-full bg-base-100 border border-base-300">
            <div className="stat">
              <div className="stat-title">Test AUC</div>
              <div className="stat-value font-serif font-normal"><CountUp to={m.test_auc} decimals={2} duration={1.2} /></div>
              <div className="stat-desc">1.0 = perfect ranking, 0.5 = chance</div>
            </div>
            <div className="stat">
              <div className="stat-title">Precision at k</div>
              <div className="stat-value font-serif font-normal"><CountUp to={Math.round(m.test_precision_at_k * 100)} suffix="%" duration={1.2} /></div>
              <div className="stat-desc">of the top {m.test_positives} flagged really dropped</div>
            </div>
            <div className="stat">
              <div className="stat-title">Examples</div>
              <div className="stat-value font-serif font-normal"><CountUp to={m.train_examples + m.test_examples} separator="," duration={1.2} /></div>
              <div className="stat-desc">{m.train_examples} train · {m.test_examples} test</div>
            </div>
            <div className="stat">
              <div className="stat-title">Merchants now</div>
              <div className="stat-value font-serif font-normal"><CountUp to={data.counts.high} duration={1.2} /></div>
              <div className="stat-desc">high risk · {data.counts.medium} medium · {data.counts.low} low</div>
            </div>
          </div>
          <p className="hint mt-2">
            Churn signal: {m.label}. Train {m.train_dates}; test {m.test_dates}. Data as of {data.as_of}. Fictional data.
          </p>
        </section>
      )}
      <ErrorBox error={error} />

      {data && (
        <div className="two-col wide-right">
          <section className="panel">
            <Tabs
              small
              label="Risk band"
              value={band}
              onChange={setBand}
              options={BANDS.map(([id, text]) => ({
                id,
                text,
                extra: id !== "all" && <span className="mono ml-1 opacity-70">{data.counts[id]}</span>,
              }))}
            />
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Merchant</th><th className="num">Risk</th><th className="num">GMV 28d</th></tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr
                      key={r.merchant_id}
                      className={`clickable ${selected?.merchant_id === r.merchant_id ? "selected" : ""}`}
                      onClick={() => {
                        setSelected(r);
                        setPlan(null);
                      }}
                      tabIndex={0}
                      onKeyDown={(e) => e.key === "Enter" && (setSelected(r), setPlan(null))}
                    >
                      <td>
                        {r.business_name}
                        <div className="hint">{r.category} · {r.city}</div>
                      </td>
                      <td className={`num risk ${r.band}`}>{pct(r.probability)}</td>
                      <td className="num">
                        {inr(r.gmv_28d)}
                        <div className="hint">{change(r.gmv_28d, r.gmv_prev_28d)}% vs prior</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {rows.length === 0 && <p className="muted small mt-3">No merchants in this band.</p>}
            </div>
          </section>

          <section className="panel" aria-live="polite">
            {!selected && <Empty title="Pick a merchant">Select a row to see why it scored that way.</Empty>}
            {selected && (
              <>
                <div className="row-between">
                  <div>
                    <span className="kicker">{selected.merchant_id} · {selected.plan} plan · {selected.account_manager}</span>
                    <h2 className="font-serif font-normal text-3xl">{selected.business_name}</h2>
                  </div>
                  <div className="text-right">
                    <div className={`risk ${selected.band} text-3xl`}>{pct(selected.probability)}</div>
                    <Badge kind={selected.band}>{selected.band} risk</Badge>
                  </div>
                </div>
                <h3 className="mt-4">Why: the biggest factors</h3>
                <Drivers drivers={plan?.drivers || selected.drivers} />
                <div className="flex flex-wrap items-center gap-4 mt-5">
                  <UseLLM value={useLLM} onChange={setUseLLM}>Write the plan with the LLM</UseLLM>
                  <button className="btn btn-primary" onClick={makePlan} disabled={loading}>
                    {loading && <Spinner />} Draft a win-back plan
                  </button>
                </div>
                {plan && (
                  <motion.div key={plan.run_id} {...ENTER} className="mt-5">
                    <Notes notes={plan.notes} />
                    <h3>
                      Actions{" "}
                      <Badge kind={plan.written_by === "llm" ? "llm" : undefined} outline={plan.written_by !== "llm"}>
                        {plan.written_by === "llm" ? "picked by LLM from the playbook" : "rule-based"}
                      </Badge>
                    </h3>
                    <ol className="actions-list mt-2">
                      {plan.actions.map((a) => (
                        <li key={a.id}>
                          <strong>{a.title}</strong>
                          <span className="muted">{a.why}</span>
                        </li>
                      ))}
                    </ol>
                    <h3>Call notes</h3>
                    <ul className="bullets mt-2">
                      {plan.talking_points.map((t) => (
                        <li key={t}>{t}</li>
                      ))}
                    </ul>
                    <h3>Check-in message (WhatsApp)</h3>
                    <div className="message-box">{plan.message}</div>
                    <Checks checks={plan.checks} />
                  </motion.div>
                )}
              </>
            )}
          </section>
        </div>
      )}
      {!data && !error && <p className="muted"><Spinner /> Scoring merchants…</p>}
    </div>
  );
}
