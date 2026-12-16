import { Link, useParams } from "react-router-dom";
import { AGENTS } from "../agents.js";

export default function Planned() {
  const { agentId } = useParams();
  const agent = AGENTS.find((a) => a.id === agentId);

  if (!agent) {
    return (
      <div className="page">
        <h1>Agent not found</h1>
        <Link to="/">Back to overview</Link>
      </div>
    );
  }

  return (
    <div className="page narrow">
      <h1>{agent.name}</h1>
      <span className="pill planned">In development</span>
      <p className="lead">{agent.summary}</p>
      <p>
        <strong>Replaces:</strong> {agent.replaces}
      </p>
      <p className="muted">
        This agent is being built. Meanwhile, try the <Link to="/agents/campaign-qc">Campaign QC Agent</Link>.
      </p>
    </div>
  );
}
