import { motion } from "motion/react";
import { useId, useState } from "react";
import { agentById } from "./agents.js";
import LottieMark from "./components/LottieMark.jsx";
import SplitText from "./components/reactbits/SplitText.jsx";

export const ICON = { pass: "✓", warn: "!", fail: "✕" };

/** Page header for an agent: number, name, one-line purpose and the four-part "how it works" strip. */
export function AgentHeader({ id, children }) {
  const a = agentById(id);
  return (
    <header className="page-head agent-head">
      <span className="kicker">
        Agent <span className="n">{a.n}</span> · {a.replaces}
      </span>
      <SplitText
        tag="h1"
        text={a.name}
        className="page-title"
        splitType="words"
        from={{ opacity: 0, y: 24 }}
        to={{ opacity: 1, y: 0 }}
        duration={0.6}
        delay={70}
        textAlign="left"
        trigger="load"
      />
      <p className="lead">{children || a.summary}</p>
      <div className="how">
        <div><span className="lbl">You give it</span><p>{a.input}</p></div>
        <div><span className="lbl">Rules check</span><p>{a.rules}</p></div>
        <div><span className="lbl">The LLM</span><p>{a.llm}</p></div>
        <div><span className="lbl">A person</span><p>{a.person}</p></div>
      </div>
    </header>
  );
}

export function Checks({ checks }) {
  return (
    <ul className="checks">
      {checks.map((c, i) => (
        <li key={c.id || c.name || i} className={c.status}>
          <span className="icon" aria-label={c.status}>{ICON[c.status]}</span>
          <div>
            <strong>{c.name}</strong>
            <p>{c.detail}</p>
            {c.fix && <p className="fix">Fix: {c.fix}</p>}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function Notes({ notes }) {
  if (!notes?.length) return null;
  return notes.map((n) => (
    <p key={n} className="alert alert-soft text-sm my-2">
      {n}
    </p>
  ));
}

export function ErrorBox({ error }) {
  return error ? (
    <p className="alert alert-error alert-soft mt-3 text-sm" role="alert">
      {error}
    </p>
  ) : null;
}

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      <p className="muted">{children}</p>
    </div>
  );
}

export function UseLLM({ value, onChange, children }) {
  return (
    <label className="check">
      <input type="checkbox" className="toggle toggle-sm toggle-accent" checked={value} onChange={(e) => onChange(e.target.checked)} />
      {children || "Use the LLM (when the backend has a key)"}
    </label>
  );
}

/** Read an image file and shrink it (max 1600px, JPEG) so uploads stay small. Returns a data URL. */
export function shrinkImage(file, maxSide = 1600) {
  return new Promise((resolve, reject) => {
    if (!/^image\/(png|jpeg|webp)$/.test(file.type)) {
      reject(new Error("Choose a PNG, JPEG or WEBP image."));
      return;
    }
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read the file."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("That file is not an image we can read."));
      img.onload = () => {
        const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        resolve(canvas.toDataURL("image/jpeg", 0.86));
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

export function ImageUpload({ label, onImage, onError }) {
  const [name, setName] = useState("");
  return (
    <div className="upload">
      <span>{label}</span>
      <input
        type="file"
        className="file-input file-input-sm"
        accept="image/png,image/jpeg,image/webp"
        aria-label={label}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          setName(file.name);
          shrinkImage(file).then(onImage).catch((err) => onError(err.message));
        }}
      />
      {name && <span className="muted small">{name}</span>}
    </div>
  );
}

export const inr = (n) => `₹${Math.round(n).toLocaleString("en-IN")}`;

const BADGE = {
  pass: "badge-success", ready: "badge-success", queued: "badge-success", answered: "badge-success", low: "badge-success",
  warn: "badge-warning", medium: "badge-warning", needs_edits: "badge-warning", answered_and_escalated: "badge-warning",
  fail: "badge-error", high: "badge-error", blocked: "badge-error", escalated: "badge-error", needs_fixes: "badge-error",
  llm: "badge-accent", accent: "badge-accent",
};

export function Badge({ kind, children, outline }) {
  return (
    <span className={`badge badge-sm ${outline ? "badge-outline" : `badge-soft ${BADGE[kind] || ""}`}`}>
      {children ?? kind}
    </span>
  );
}

export function Spinner() {
  return <span className="loading loading-spinner loading-xs" aria-hidden="true" />;
}

const MARK = {
  approved: "check", ready: "check", answered: "check", queued: "check",
  needs_review: "warn", answered_and_escalated: "warn",
  blocked: "cross", needs_fixes: "cross", escalated: "cross",
};

/** The coloured result banner, with a Lottie mark that draws itself. */
export function Verdict({ kind, label, detail, children }) {
  return (
    <div className={`verdict ${kind}`}>
      <LottieMark kind={MARK[kind] || "check"} />
      <div className="verdict-text">
        <div className="verdict-label">{label}</div>
        {detail && <div className="small">{detail}</div>}
      </div>
      {children}
    </div>
  );
}

/** Segmented tabs; the highlight slides between options (Motion layout animation). */
export function Tabs({ value, onChange, options, label, small }) {
  const group = useId();
  return (
    <div role="tablist" aria-label={label} className={`tabs tabs-box seg-tabs ${small ? "tabs-sm" : ""}`}>
      {options.map(({ id, text, extra }) => (
        <button key={id} type="button" role="tab" aria-selected={value === id} className="tab" onClick={() => onChange(id)}>
          {value === id && (
            <motion.span layoutId={`ink-${group}`} className="tab-ink" transition={{ duration: 0.22, ease: [0.33, 1, 0.68, 1] }} />
          )}
          <span className="tab-label">
            {text}
            {extra}
          </span>
        </button>
      ))}
    </div>
  );
}
