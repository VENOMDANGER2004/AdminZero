import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { AGENTS } from "./agents.js";
import { api } from "./api.js";
import CampaignQC from "./pages/CampaignQC.jsx";
import Console from "./pages/Console.jsx";
import Overview from "./pages/Overview.jsx";
import Planned from "./pages/Planned.jsx";
import ReportAgent from "./pages/ReportAgent.jsx";

function BackendStatus() {
  const [state, setState] = useState({ kind: "checking" });

  useEffect(() => {
    let cancelled = false;
    let timer;
    const check = (attempt = 0) => {
      api
        .health()
        .then((h) => !cancelled && setState({ kind: "ok", llm: h.llm_enabled, model: h.llm_model }))
        .catch(() => {
          if (cancelled) return;
          // Free hosting sleeps when idle; keep trying for about a minute while it wakes.
          if (attempt < 12) {
            setState({ kind: "waking" });
            timer = setTimeout(() => check(attempt + 1), 5000);
          } else {
            setState({ kind: "down" });
          }
        });
    };
    check();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  const label = {
    checking: "Connecting to backend…",
    waking: "Waking up the backend…",
    down: "Backend offline",
    ok: state.llm ? `Backend online · LLM: ${state.model}` : "Backend online · rules-only mode",
  }[state.kind];
  return <div className={`backend-status ${state.kind}`}>{label}</div>;
}

export default function App() {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div className="layout">
      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div className="brand">
          <span className="brand-mark">A0</span>
          <div>
            <div className="brand-name">AdminZero</div>
            <div className="brand-sub">AI agents for merchant ops</div>
          </div>
          <button className="menu-toggle" onClick={() => setMenuOpen(!menuOpen)} aria-label="Toggle menu">
            ☰
          </button>
        </div>
        <nav onClick={() => setMenuOpen(false)}>
          <NavLink to="/" end>Overview</NavLink>
          <div className="nav-label">Agents</div>
          {AGENTS.map((a) => (
            <NavLink key={a.id} to={`/agents/${a.id}`} className={a.status === "planned" ? "planned" : ""}>
              {a.name}
              {a.status === "planned" && <span className="tag">Soon</span>}
            </NavLink>
          ))}
          <div className="nav-label">Operations</div>
          <NavLink to="/console">Agent Console</NavLink>
        </nav>
        <BackendStatus />
      </aside>

      <main className="content">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/agents/campaign-qc" element={<CampaignQC />} />
          <Route path="/agents/report-agent" element={<ReportAgent />} />
          <Route path="/agents/:agentId" element={<Planned />} />
          <Route path="/console" element={<Console />} />
          <Route path="*" element={<Overview />} />
        </Routes>
        <footer className="footer">
          Built by Vaibhav Sharma · All merchant data on this site is fictional ·{" "}
          <a href="https://github.com/VENOMDANGER2004/AdminZero" target="_blank" rel="noreferrer">
            Source on GitHub
          </a>
        </footer>
      </main>
    </div>
  );
}
