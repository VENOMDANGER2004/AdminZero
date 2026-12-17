import { Suspense, lazy, useRef } from "react";
import { Link } from "react-router-dom";
import { AGENTS, agentById } from "../agents.js";
import SplineStage from "../components/SplineStage.jsx";
import CountUp from "../components/reactbits/CountUp.jsx";
import { gsap, useGSAP, useReveal } from "../motion.js";

const AgentFlow = lazy(() => import("../components/AgentFlow.jsx"));

// Hours per week in the sample task log (353 tasks over 4 weeks, fictional) that each agent could take over.
// Computed by the Workflow Miner in rules-only mode; run it on the Workflow Miner page to see the same numbers.
const LEDGER = [
  { id: "campaign-qc", hours: 6.2 },
  { id: "report-agent", hours: 5.8 },
  { id: "onboarding-agent", hours: 5.4 },
  { id: "support-copilot", hours: 4.6 },
  { id: "follow-up-agent", hours: 3.8 },
  { id: "win-back-agent", hours: 2.3 },
];
const KEPT_WITH_PEOPLE = 7.5; // meetings, reviews, negotiation
const TOTAL = 36.1;
const AUTOMATABLE = LEDGER.reduce((s, r) => s + r.hours, 0);
const MAX = Math.max(...LEDGER.map((r) => r.hours), KEPT_WITH_PEOPLE);

const PRINCIPLES = [
  ["Rules decide the facts", "Discount math, GSTIN checksums, read-only SQL, churn scores: plain code that gives the same answer every time and is tested."],
  ["The LLM handles language", "It writes, reads images and names things. Its output is checked by rules before anyone sees it."],
  ["People approve", "Nothing is sent or created without a person. Risky questions go to the right team, not to the model."],
  ["Every run is logged", "Time, outcome, LLM use and tokens for each run, in the Agent Console. With no API key, agents still run on rules."],
];

export default function Overview() {
  const root = useRef(null);

  // The page's one signature moment: the headline rises in, then the week's hours fill the ledger.
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap
          .timeline({ defaults: { ease: "power3.out" } })
          .from(".intro h1 .line", { y: 28, opacity: 0, duration: 0.6, stagger: 0.08 })
          .from(".intro .kicker, .intro .lead, .intro-actions", { y: 12, opacity: 0, duration: 0.45, stagger: 0.06 }, "-=0.35")
          .from(".ledger", { y: 14, opacity: 0, duration: 0.5 }, "-=0.45")
          .from(".ledger .bar-fill", { scaleX: 0, duration: 0.7, stagger: 0.07 }, "-=0.2");
      });
      return () => mm.revert();
    },
    { scope: root },
  );
  useReveal(root);

  return (
    <div className="page" ref={root}>
      <section className="intro">
        <div>
          <span className="kicker">AdminZero · seven agents · one ops team</span>
          <h1>
            <span className="line">The admin gets done.</span>
            <span className="line">
              <em>Your team gets the merchants.</em>
            </span>
          </h1>
          <p className="lead">
            Merchant-operations teams spend their week checking campaigns, pulling reports, typing in menus and
            answering the same questions. AdminZero is seven small agents, each taking one of those jobs, with
            rules for the facts and a person for the decisions.
          </p>
          <div className="intro-actions">
            <Link className="btn btn-primary" to="/agents/workflow-miner">
              Start with the Workflow Miner <span className="arrow">→</span>
            </Link>
            <Link className="btn btn-outline" to="/guide">How to use each agent</Link>
          </div>
        </div>

        <figure className="ledger" aria-labelledby="ledger-title">
          <div className="ledger-head">
            <span id="ledger-title">A team's week, by agent</span>
            <span>hours / week</span>
          </div>
          <div className="ledger-total">
            <CountUp to={Number(AUTOMATABLE.toFixed(1))} decimals={1} duration={1.4} delay={0.5} trigger="load" />{" "}
            <small>of {TOTAL} hours</small>
          </div>
          <p className="ledger-sub">could go to an agent each week. The rest stays with people.</p>
          {LEDGER.map((r, i) => {
            const a = agentById(r.id);
            return (
              <Link key={r.id} to={`/agents/${r.id}`} className="ledger-row">
                <span className="n">{a.n}</span>
                <span>{a.name.replace(" Agent", "").replace("Adoption & ", "")}</span>
                <span className="track" aria-hidden="true">
                  <span className="bar-fill" style={{ width: `${(100 * r.hours) / MAX}%` }} />
                </span>
                <span className="h">{r.hours.toFixed(1)}</span>
              </Link>
            );
          })}
          <div className="ledger-row human">
            <span className="n">—</span>
            <span>Kept with people</span>
            <span className="track" aria-hidden="true">
              <span className="bar-fill" style={{ width: `${(100 * KEPT_WITH_PEOPLE) / MAX}%` }} />
            </span>
            <span className="h">{KEPT_WITH_PEOPLE.toFixed(1)}</span>
          </div>
          <figcaption className="ledger-foot">
            From the sample task log: 353 fictional tasks over 4 weeks, sorted by the Workflow Miner.
          </figcaption>
        </figure>
      </section>

      <section style={{ marginTop: "var(--s7)" }}>
        <div className="section-title" data-reveal>
          <h2>One campaign, start to finish</h2>
          <span className="mono">what happens inside the Campaign QC agent</span>
        </div>
        <Suspense fallback={<div className="flow-placeholder" />}>
          <AgentFlow />
        </Suspense>
      </section>

      <SplineStage caption="AdminZero in 3D, made in Spline." />

      <section>
        <div className="section-title" data-reveal>
          <h2>How every agent is built</h2>
          <span className="mono">four rules, all seven agents</span>
        </div>
        <ol className="principles">
          {PRINCIPLES.map(([title, text], i) => (
            <li key={title} data-reveal>
              <span className="num">{i + 1}</span>
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section>
        <div className="section-title" data-reveal>
          <h2>The agents</h2>
          <span className="mono">all live · try each on fictional data</span>
        </div>
        <div className="agent-index">
          {AGENTS.map((a) => (
            <Link key={a.id} to={`/agents/${a.id}`} className="agent-line" data-reveal>
              <span className="n">{a.n}</span>
              <h3>{a.name}</h3>
              <p>
                {a.short}
                <span className="replaces">Replaces: {a.replaces}</span>
              </p>
              <span className="go">Open →</span>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
