import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { AgentHeader, Badge, Empty, ErrorBox, Notes, Spinner, UseLLM, Verdict } from "../components.jsx";
import { ENTER } from "../motion.js";

const DECISION = {
  answered: ["Answered", "From the policies, with sources."],
  answered_and_escalated: ["Answered and handed off", "The policy part is answered; a team checks the account."],
  escalated: ["Handed to a person", "The copilot does not answer this one itself."],
};

export default function SupportCopilot() {
  const [lib, setLib] = useState(null);
  const [question, setQuestion] = useState("");
  const [useLLM, setUseLLM] = useState(true);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.policies().then(setLib).catch((e) => setError(e.message));
  }, []);

  const ask = async (q) => {
    const text = (q ?? question).trim();
    if (text.length < 3) return;
    setQuestion(text);
    setLoading(true);
    setError("");
    try {
      setResult(await api.ask({ question: text, use_llm: useLLM }));
    } catch (e) {
      setError(e.message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page">
      <AgentHeader id="support-copilot" />

      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          ask();
        }}
      >
        <h2>Ask as a merchant would</h2>
        <div className="ask-row">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="When will I get my money from yesterday's UPI payments?"
            aria-label="Merchant question"
            maxLength={1000}
          />
          <button className="btn btn-primary" type="submit" disabled={loading || question.trim().length < 3}>
            {loading && <Spinner />} Ask
          </button>
        </div>
        <div className="chips" aria-label="Example questions">
          {lib?.examples.map((q) => (
            <button key={q} type="button" className="btn btn-sm btn-outline" onClick={() => ask(q)} disabled={loading}>
              {q}
            </button>
          ))}
        </div>
        <UseLLM value={useLLM} onChange={setUseLLM}>Write the answer with the LLM</UseLLM>
        <ErrorBox error={error} />
      </form>

      <section aria-live="polite">
        {loading && <p className="muted"><Spinner /> Searching the policies…</p>}
        {result && (
          <motion.div key={result.run_id} {...ENTER} className="two-col wide-right">
            <div className="panel">
              <Verdict kind={result.decision} label={DECISION[result.decision][0]} detail={DECISION[result.decision][1]}>
                {result.upset && <Badge kind="warn">merchant sounds upset</Badge>}
              </Verdict>
              <Notes notes={result.notes} />
              {result.answer && (
                <>
                  <p className="answer">{result.answer}</p>
                  <Badge kind={result.written_by === "llm" ? "llm" : undefined} outline={result.written_by !== "llm"}>
                    {result.written_by === "llm" ? "written by LLM, numbers checked" : "quoted from the policy"}
                  </Badge>
                </>
              )}
              {result.handoff && (
                <div className="handoff">
                  <h3>
                    Hand-off to {result.handoff.team} <Badge kind={result.handoff.priority === "high" ? "high" : "medium"}>{result.handoff.priority} priority</Badge>
                  </h3>
                  <p className="small">{result.handoff.reason}</p>
                  <p className="small muted mb-1">Reply the merchant gets now:</p>
                  <div className="message-box">{result.handoff.holding_reply}</div>
                </div>
              )}
            </div>
            <div className="panel">
              <h2>Policy sections found</h2>
              {result.citations.length === 0 && <p className="muted small">No policy section matched this question.</p>}
              <ul className="sources">
                {result.citations.map((c) => (
                  <li key={c.id} className={c.cited ? "cited" : ""}>
                    <div className="src-head">
                      <strong>
                        {c.doc} · {c.section}
                      </strong>
                      <span className="flex gap-1">
                        {c.cited && <Badge kind="accent">cited</Badge>}
                        <Badge outline>score {c.score}</Badge>
                      </span>
                    </div>
                    <span className="muted">{c.text}</span>
                  </li>
                ))}
              </ul>
            </div>
          </motion.div>
        )}
        {!result && !loading && <Empty title="No question yet">Type one, or pick an example above.</Empty>}
      </section>

      {lib && (
        <section>
          <div className="section-title">
            <h2>The policy library</h2>
            <span className="mono">{lib.documents.length} fictional documents the copilot may answer from</span>
          </div>
          <div className="join join-vertical w-full">
            {lib.documents.map((d) => (
              <div key={d.title} className="collapse collapse-arrow join-item border border-base-300 bg-base-100">
                <input type="checkbox" aria-label={`Show ${d.title}`} />
                <div className="collapse-title font-semibold">
                  {d.title} <span className="mono muted text-xs">{d.sections.length} sections</span>
                </div>
                <div className="collapse-content policy-doc">
                  {d.sections.map((s) => (
                    <div key={s.id}>
                      <h4>{s.section}</h4>
                      <p>{s.text}</p>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
