import { getProject, types } from "@theatre/core";
import { useEffect, useRef, useState } from "react";
import flowState from "../theatre/agent-flow.json";
import { ScrollTrigger, gsap, prefersReduced } from "../motion.js";

// One campaign walking through an agent, choreographed in Theatre.js (keyframes in theatre/agent-flow.json)
// and scrubbed by scrolling (GSAP ScrollTrigger drives the sequence position). In development, open the page
// with ?studio to edit the keyframes in Theatre's studio; export the state over agent-flow.json to keep them.
// Below 1200 × 700, or with reduced motion, the same story is shown as four still cards.

const LENGTH = 4;
const STAGES = [
  ["You give it", "Paste the campaign and the offer settings it should match."],
  ["Rules check the facts", "Code compares every claim with the offer: discount, code, link, wording."],
  ["The LLM rewrites", "Using only facts from the offer settings. Then the rules check it again."],
  ["A person approves", "Nothing is sent until someone says yes."],
];
const DRAFT = "MEGA SALE. FLAT 30% OFF whey protein. GUARANTEED results. Use code FIT20. Shop: bit.ly/peakfit-sale";
const FLAGS = [
  ["30%", "the offer is 25%"],
  ["FIT20", "the code is FIT25"],
  ["bit.ly", "use the merchant's own link"],
  ["GUARANTEED", "a claim the merchant can't make"],
];
const REWRITE = "25% off whey protein at PeakFit Supplements. Use code FIT25 at checkout. T&C apply.";

function useWide() {
  const query = "(min-width: 1200px) and (min-height: 700px)";
  const [wide, setWide] = useState(() => window.matchMedia(query).matches && !prefersReduced());
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = () => setWide(mq.matches && !prefersReduced());
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return wide;
}

function Ticket({ stage }) {
  // Still version for one stage (used on phones and with reduced motion).
  return (
    <div className="flow-ticket still">
      {stage < 2 && <p className="flow-copy">{DRAFT}</p>}
      {stage === 1 && (
        <ul className="flow-flags">
          {FLAGS.map(([what, why]) => (
            <li key={what}><strong>{what}</strong> {why}</li>
          ))}
        </ul>
      )}
      {stage >= 2 && <p className="flow-copy">{REWRITE}</p>}
      {stage === 3 && <span className="flow-stamp">Approved · sent to the outbox</span>}
    </div>
  );
}

let project; // one Theatre project per page load

export default function AgentFlow() {
  const wide = useWide();
  const root = useRef(null);
  const ticket = useRef(null);
  const parts = useRef({});
  const stations = useRef([]);

  useEffect(() => {
    if (!wide) return;
    let cancelled = false;
    const cleanups = [];

    (async () => {
      if (import.meta.env.DEV && window.location.search.includes("studio")) {
        const { default: studio } = await import("@theatre/studio");
        studio.initialize();
      }
      if (cancelled) return;
      project ??= getProject("AdminZero", { state: flowState });
      const sheet = project.sheet("Agent flow");
      const objects = {
        Ticket: sheet.object("Ticket", { x: types.number(0, { range: [0, 3] }), tilt: types.number(0, { range: [-6, 6] }) }, { reconfigure: true }),
        Draft: sheet.object("Draft", { opacity: types.number(1, { range: [0, 1] }) }, { reconfigure: true }),
        Flags: sheet.object("Flags", { opacity: types.number(0, { range: [0, 1] }), y: 0 }, { reconfigure: true }),
        Rewrite: sheet.object("Rewrite", { opacity: types.number(0, { range: [0, 1] }), y: 0 }, { reconfigure: true }),
        Stamp: sheet.object("Stamp", { opacity: types.number(0, { range: [0, 1] }), scale: 1 }, { reconfigure: true }),
      };
      cleanups.push(
        objects.Ticket.onValuesChange(({ x, tilt }) => {
          if (ticket.current) ticket.current.style.transform = `translateX(${x * 100}%) rotate(${tilt}deg)`;
          stations.current.forEach((el, i) => {
            if (el) el.style.opacity = String(0.38 + 0.62 * Math.max(0, 1 - Math.abs(x - i)));
          });
        }),
      );
      for (const name of ["Draft", "Flags", "Rewrite", "Stamp"]) {
        cleanups.push(
          objects[name].onValuesChange((v) => {
            const el = parts.current[name];
            if (!el) return;
            el.style.opacity = String(v.opacity);
            el.style.transform = name === "Stamp" ? `rotate(-4deg) scale(${v.scale})` : `translateY(${v.y ?? 0}px)`;
          }),
        );
      }
      await project.ready;
      if (cancelled) return;

      const proxy = { pos: 0 };
      const tween = gsap.to(proxy, {
        pos: LENGTH,
        ease: "none",
        onUpdate: () => {
          sheet.sequence.position = proxy.pos;
        },
        scrollTrigger: { trigger: root.current, start: "top 12%", end: "+=1300", pin: true, scrub: 0.6 },
      });
      cleanups.push(() => {
        tween.scrollTrigger?.kill();
        tween.kill();
      });
      ScrollTrigger.refresh();
    })();

    return () => {
      cancelled = true;
      cleanups.forEach((fn) => fn());
    };
  }, [wide]);

  if (!wide) {
    return (
      <ol className="flow-still">
        {STAGES.map(([label, text], i) => (
          <li key={label}>
            <span className="flow-n">0{i + 1}</span>
            <h3>{label}</h3>
            <p>{text}</p>
            <Ticket stage={i} />
          </li>
        ))}
      </ol>
    );
  }

  return (
    <figure className="flow" ref={root} aria-label="One campaign going through an agent, in four steps">
      <ol className="flow-stations">
        {STAGES.map(([label, text], i) => (
          <li key={label} ref={(el) => (stations.current[i] = el)}>
            <span className="flow-n">0{i + 1}</span>
            <h3>{label}</h3>
            <p>{text}</p>
          </li>
        ))}
      </ol>
      <div className="flow-lane">
        <div className="flow-slot" ref={ticket}>
          <div className="flow-ticket">
            <span className="flow-tag">Banner offer · PeakFit Supplements (fictional)</span>
            <div className="flow-layers">
              <div ref={(el) => (parts.current.Draft = el)} className="flow-layer">
                <p className="flow-copy">{DRAFT}</p>
              </div>
              <ul ref={(el) => (parts.current.Flags = el)} className="flow-flags flow-layer-under" style={{ opacity: 0 }}>
                {FLAGS.map(([what, why]) => (
                  <li key={what}><strong>{what}</strong> {why}</li>
                ))}
              </ul>
              <div ref={(el) => (parts.current.Rewrite = el)} className="flow-layer" style={{ opacity: 0 }}>
                <p className="flow-copy">{REWRITE}</p>
              </div>
            </div>
            <span ref={(el) => (parts.current.Stamp = el)} className="flow-stamp" style={{ opacity: 0 }}>
              Approved · sent to the outbox
            </span>
          </div>
        </div>
      </div>
      <figcaption className="hint">Scroll to move the campaign along. Taken from the Campaign QC agent's banner example.</figcaption>
    </figure>
  );
}
