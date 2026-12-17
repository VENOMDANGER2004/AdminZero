import { MotionConfig, motion } from "motion/react";
import { Suspense, lazy, useEffect, useState } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { AGENTS } from "./agents.js";
import { api } from "./api.js";
import { Spinner } from "./components.jsx";
import RiveStatus from "./components/RiveStatus.jsx";
import { scrollToTop, startSmoothScroll } from "./motion.js";
import Overview from "./pages/Overview.jsx";

// Every page but the homepage loads on first visit, so each page's libraries (p5, Lottie…) load only there.
const CampaignQC = lazy(() => import("./pages/CampaignQC.jsx"));
const Console = lazy(() => import("./pages/Console.jsx"));
const FollowUp = lazy(() => import("./pages/FollowUp.jsx"));
const Guide = lazy(() => import("./pages/Guide.jsx"));
const Onboarding = lazy(() => import("./pages/Onboarding.jsx"));
const ReportAgent = lazy(() => import("./pages/ReportAgent.jsx"));
const SupportCopilot = lazy(() => import("./pages/SupportCopilot.jsx"));
const WinBack = lazy(() => import("./pages/WinBack.jsx"));
const WorkflowMiner = lazy(() => import("./pages/WorkflowMiner.jsx"));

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
          // Serverless and free hosting can take a moment to start; keep trying for about a minute.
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
    checking: "Connecting to the API…",
    waking: "Starting the API…",
    down: "API offline",
    ok: state.llm ? `API online · LLM ${state.model}` : "API online · rules-only mode",
  }[state.kind];
  return (
    <div className={`backend-status ${state.kind}`} role="status">
      <RiveStatus state={state.kind} />
      {label}
    </div>
  );
}

function Brand({ onClick }) {
  return (
    <Link to="/" className="rail-brand" onClick={onClick}>
      <span className="brand-word">Admin<span className="zero">Zero</span></span>
      <span className="brand-sub">Agents for merchant ops</span>
    </Link>
  );
}

export default function App() {
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();
  const { pathname, hash } = location;

  useEffect(() => {
    startSmoothScroll();
  }, []);
  useEffect(() => {
    setMenuOpen(false);
    if (!hash) scrollToTop();
  }, [pathname, hash]);

  return (
    <MotionConfig reducedMotion="user">
    <div className="drawer lg:drawer-open">
      <input
        id="nav-drawer"
        type="checkbox"
        className="drawer-toggle"
        checked={menuOpen}
        onChange={(e) => setMenuOpen(e.target.checked)}
        aria-label="Open the menu"
      />
      <div className="drawer-content main">
        <a className="skip" href="#main">Skip to content</a>
        <header className="topbar lg:hidden">
          <Brand />
          <label htmlFor="nav-drawer" className="btn btn-sm btn-outline" aria-label="Open the menu">
            Menu
          </label>
        </header>
        <motion.main
          className="content"
          id="main"
          key={pathname}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: [0.33, 1, 0.68, 1] }}
        >
          <Suspense fallback={<p className="muted"><Spinner /> Loading…</p>}>
          <Routes location={location}>
            <Route path="/" element={<Overview />} />
            <Route path="/agents/workflow-miner" element={<WorkflowMiner />} />
            <Route path="/agents/campaign-qc" element={<CampaignQC />} />
            <Route path="/agents/report-agent" element={<ReportAgent />} />
            <Route path="/agents/follow-up-agent" element={<FollowUp />} />
            <Route path="/agents/win-back-agent" element={<WinBack />} />
            <Route path="/agents/onboarding-agent" element={<Onboarding />} />
            <Route path="/agents/support-copilot" element={<SupportCopilot />} />
            <Route path="/console" element={<Console />} />
            <Route path="/guide" element={<Guide />} />
            <Route path="*" element={<Overview />} />
          </Routes>
          </Suspense>
        </motion.main>
        <footer className="site-foot">
          <span>Built by Vaibhav Sharma</span>
          <span>Every merchant, person and number on this site is fictional</span>
          <a href="https://github.com/VENOMDANGER2004/AdminZero" target="_blank" rel="noreferrer">
            Source on GitHub
          </a>
        </footer>
      </div>

      <div className="drawer-side" data-lenis-prevent>
        <label htmlFor="nav-drawer" aria-label="Close the menu" className="drawer-overlay"></label>
        <aside className="rail">
          <Brand onClick={() => setMenuOpen(false)} />
          <nav aria-label="Main">
            <NavLink to="/" end>
              <span className="n">00</span>Overview
            </NavLink>
            <div className="rail-label">Agents</div>
            {AGENTS.map((a) => (
              <NavLink key={a.id} to={`/agents/${a.id}`}>
                <span className="n">{a.n}</span>
                {a.name.replace(" Agent", "")}
              </NavLink>
            ))}
            <div className="rail-label">Operations</div>
            <NavLink to="/console">
              <span className="n">—</span>Agent Console
            </NavLink>
            <NavLink to="/guide">
              <span className="n">?</span>Guide
            </NavLink>
          </nav>
          <BackendStatus />
        </aside>
      </div>
    </div>
    </MotionConfig>
  );
}
