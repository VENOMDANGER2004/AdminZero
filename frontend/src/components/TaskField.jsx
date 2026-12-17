import { useEffect, useRef, useState } from "react";
import { prefersReduced } from "../motion.js";

// The Workflow Miner's result drawn with p5.js: one dot per task in the log. The dots start scattered (a month
// of tasks, unsorted) and settle into one block per agent, pattern by pattern, with a gap between patterns.
// Rust = an agent can take it, blue = a self-serve form would do, grey = keep with people.
// Hover or tap a dot to see its pattern. The same numbers are listed as text below the figure.

const INK = "#1b1d21";
const MUTED = "#5f6269";
const COLOR = { agent: "#b8441a", self_serve: "#3e6a8a", keep_human: "#a39a87" };
const kindOf = (o) => (o.is_agent ? "agent" : o.category === "self_serve" ? "self_serve" : "keep_human");
const easeOut = (t) => 1 - Math.pow(1 - t, 3);

function buildDots(opportunities, patterns) {
  const groups = opportunities.map((o) => ({
    ...o,
    kind: kindOf(o),
    pats: patterns.filter((p) => p.match === o.category).sort((a, b) => b.tasks - a.tasks),
  }));
  const dots = [];
  groups.forEach((g, gi) =>
    g.pats.forEach((p, pi) => {
      for (let k = 0; k < p.tasks; k++) dots.push({ g: gi, p: p.id, slot: pi, kind: g.kind });
    }),
  );
  return { groups, dots };
}

export default function TaskField({ opportunities, patterns }) {
  const host = useRef(null);
  const [tip, setTip] = useState(null);

  useEffect(() => {
    if (!host.current) return;
    let sketch;
    let cancelled = false;
    const { groups, dots } = buildDots(opportunities, patterns);
    const patternById = Object.fromEntries(patterns.map((p) => [p.id, p]));
    const still = prefersReduced();

    import("p5").then(({ default: P5 }) => {
      if (cancelled || !host.current) return;
      sketch = new P5((p) => {
        let W = 0;
        let H = 0;
        let cells = [];
        let r = 3;
        let start = null; // ms when the dots started moving
        let hovered = null;

        const layout = () => {
          W = host.current.clientWidth;
          const cols = W >= 760 ? 4 : 2;
          const gap = W >= 760 ? 28 : 16;
          const cellW = (W - gap * (cols - 1)) / cols;
          r = W >= 760 ? 3.4 : 2.8;
          const step = r * 2 + 2.4;
          const perRow = Math.max(8, Math.floor(cellW / step));
          // slots per group = tasks + one empty slot between patterns
          const rowsFor = (g) => Math.ceil((g.pats.reduce((s, x) => s + x.tasks, 0) + Math.max(0, g.pats.length - 1)) / perRow);
          const rowsByLine = [];
          groups.forEach((g, i) => {
            const line = Math.floor(i / cols);
            rowsByLine[line] = Math.max(rowsByLine[line] || 0, rowsFor(g));
          });
          const labelH = 44;
          let y = 0;
          const lineTop = rowsByLine.map((rows) => {
            const top = y;
            y += labelH + rows * step + 28;
            return top;
          });
          H = Math.max(200, y - 8);
          cells = groups.map((g, i) => ({
            x: (i % cols) * (cellW + gap),
            y: lineTop[Math.floor(i / cols)],
            w: cellW,
            labelH,
          }));
          // targets: fill each group's block row by row, skipping one slot between patterns
          const cursor = groups.map(() => ({ n: 0, last: null }));
          dots.forEach((d) => {
            const c = cursor[d.g];
            if (c.last !== null && c.last !== d.p) c.n += 1;
            c.last = d.p;
            const cell = cells[d.g];
            d.tx = cell.x + r + (c.n % perRow) * step;
            d.ty = cell.y + cell.labelH + r + Math.floor(c.n / perRow) * step;
            c.n += 1;
          });
        };

        const scatter = () => {
          p.randomSeed(7);
          dots.forEach((d, i) => {
            d.sx = p.random(r, W - r);
            d.sy = p.random(r, H - r);
            d.delay = cells[d.g] ? d.g * 70 + p.random(0, 380) + (i % 7) * 6 : 0;
          });
        };

        // shorten a label with an ellipsis until it fits the column (uses the current text size)
        const fit = (text, width) => {
          if (p.textWidth(text) <= width) return text;
          let t = text;
          while (t.length > 1 && p.textWidth(`${t}…`) > width) t = t.slice(0, -1);
          return `${t.trimEnd()}…`;
        };

        const progress = (d) => {
          if (still || start === null) return still ? 1 : 0;
          return easeOut(Math.min(1, Math.max(0, (p.millis() - start - d.delay) / 950)));
        };

        p.setup = () => {
          layout();
          p.createCanvas(W, H);
          p.textFont("Inter Tight");
          scatter();
          p.noLoop();
          if (still) {
            p.redraw();
            return;
          }
          // start moving when the field scrolls into view
          const io = new IntersectionObserver(([e]) => {
            if (!e.isIntersecting) return;
            io.disconnect();
            start = p.millis();
            p.loop();
          }, { threshold: 0.3 });
          io.observe(host.current);
          p.redraw();
        };

        p.draw = () => {
          p.clear();
          let moving = false;
          // labels
          groups.forEach((g, i) => {
            const c = cells[i];
            p.noStroke();
            p.fill(INK);
            p.textSize(13.5);
            p.textStyle(p.BOLD);
            p.textAlign(p.LEFT, p.TOP);
            p.text(fit(g.label.replace(" Agent", "").replace("Adoption & ", ""), c.w - 6), c.x, c.y);
            p.fill(MUTED);
            p.textStyle(p.NORMAL);
            p.textSize(11.5);
            p.text(`${g.hours_per_week.toFixed(1)} h/week · ${g.tasks} tasks`, c.x, c.y + 19);
          });
          // dots
          dots.forEach((d) => {
            const t = progress(d);
            if (t < 1) moving = true;
            d.x = d.sx + (d.tx - d.sx) * t;
            d.y = d.sy + (d.ty - d.sy) * t;
            const on = hovered !== null && d.p === hovered;
            p.noStroke();
            p.fill(on ? INK : COLOR[d.kind]);
            p.circle(d.x, d.y, on ? r * 2.5 : r * 2);
          });
          if (!moving && start !== null) p.noLoop();
        };

        const pick = (mx, my) => {
          if (mx < 0 || my < 0 || mx > W || my > H) return null;
          let best = null;
          let bestD = (r * 2.6) ** 2;
          dots.forEach((d) => {
            const dd = (d.x - mx) ** 2 + (d.y - my) ** 2;
            if (dd < bestD) {
              bestD = dd;
              best = d;
            }
          });
          return best;
        };

        const point = (mx, my) => {
          const d = pick(mx, my);
          const next = d ? d.p : null;
          if (next !== hovered) {
            hovered = next;
            if (d) {
              const pat = patternById[d.p];
              setTip({ x: Math.min(mx, W - 260), y: my + 14, name: pat.name, tasks: pat.tasks, hours: pat.hours_per_week, people: pat.people });
            } else {
              setTip(null);
            }
            p.redraw();
          }
        };
        p.mouseMoved = () => point(p.mouseX, p.mouseY);
        p.touchStarted = () => {
          point(p.mouseX, p.mouseY);
        };

        p.windowResized = () => {
          const w = host.current?.clientWidth;
          if (!w || w === W) return;
          layout();
          p.resizeCanvas(W, H);
          dots.forEach((d) => {
            d.sx = d.tx;
            d.sy = d.ty;
          });
          p.redraw();
        };
      }, host.current);
    });

    return () => {
      cancelled = true;
      sketch?.remove();
    };
  }, [opportunities, patterns]);

  return (
    <figure className="task-field">
      <div
        ref={host}
        className="task-canvas"
        role="img"
        aria-label="Every task in the log as a dot, grouped by the agent that could take it. The same numbers are listed below."
        onMouseLeave={() => setTip(null)}
      />
      {tip && (
        <div className="task-tip" style={{ left: tip.x, top: tip.y }}>
          <strong>{tip.name}</strong>
          <span>
            {tip.tasks} tasks · {tip.hours} h/week · {tip.people} {tip.people === 1 ? "person" : "people"}
          </span>
        </div>
      )}
      <figcaption className="task-legend">
        <span><i style={{ background: COLOR.agent }} />an agent can take it</span>
        <span><i style={{ background: COLOR.self_serve }} />a self-serve form would do</span>
        <span><i style={{ background: COLOR.keep_human }} />keep with people</span>
        <span className="muted">one dot = one task · gaps separate patterns · hover a dot</span>
      </figcaption>
    </figure>
  );
}
