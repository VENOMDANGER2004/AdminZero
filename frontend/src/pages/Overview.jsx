import { Link } from "react-router-dom";
import { AGENTS } from "../agents.js";

const STEPS = [
  ["Map", "Sit with the team, list every repetitive task and pick the ones worth automating."],
  ["Build", "Turn each workflow into an agent: rule tools for facts, an LLM for language, a human where judgement matters."],
  ["Monitor", "Every run is logged with its time, cost and outcome in the Agent Console."],
  ["Document", "Each agent ships with a playbook so the team can use it without help."],
];

export default function Overview() {
  return (
    <div className="page">
      <section className="hero">
        <h1>Agents take the admin. Your team takes the merchants.</h1>
        <p className="lead">
          AdminZero is a hub of AI agents for merchant-operations teams. Each agent takes over one repetitive
          workflow (campaign QC, reports, adoption follow-ups, onboarding data entry) so people spend their time
          on merchants instead of admin.
        </p>
        <div className="hero-actions">
          <Link className="btn primary" to="/agents/campaign-qc">Try the Campaign QC Agent</Link>
          <Link className="btn" to="/console">Open the Agent Console</Link>
        </div>
      </section>

      <section>
        <h2>How each agent is built</h2>
        <ol className="steps">
          {STEPS.map(([title, text], i) => (
            <li key={title}>
              <span className="step-num">{i + 1}</span>
              <div>
                <strong>{title}</strong>
                <p>{text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section>
        <h2>Agents</h2>
        <div className="cards">
          {AGENTS.map((a) => (
            <Link key={a.id} to={`/agents/${a.id}`} className={`card ${a.status}`}>
              <div className="card-head">
                <h3>{a.name}</h3>
                <span className={`pill ${a.status}`}>{a.status === "live" ? "Live" : "In development"}</span>
              </div>
              <p>{a.summary}</p>
              <p className="muted small">Replaces: {a.replaces}</p>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
