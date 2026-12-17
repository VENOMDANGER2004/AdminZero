import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { api, assetUrl } from "../api.js";
import { Badge, Checks, Empty, ErrorBox, ImageUpload, Notes, Spinner, UseLLM, Verdict } from "../components.jsx";
import { ENTER } from "../motion.js";

const EMPTY = {
  merchant_name: "",
  discount_type: "percent",
  discount_value: "",
  original_price: "",
  final_price: "",
  promo_code: "",
  start_date: "",
  end_date: "",
};
const VERDICT = {
  approved: ["Approved", "The banner matches the offer."],
  needs_review: ["Needs review", "No blockers, but fix the warnings first."],
  blocked: ["Blocked", "The banner says something the offer does not. Fix it before it goes out."],
};

export default function BannerCheck() {
  const [samples, setSamples] = useState([]);
  const [sampleId, setSampleId] = useState(null);
  const [image, setImage] = useState(null);
  const [text, setText] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [useLLM, setUseLLM] = useState(true);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.bannerSamples().then(setSamples).catch(() => setSamples([]));
  }, []);

  const pick = (s) => {
    setSampleId(s.id);
    setImage(null);
    setText(s.text.trim());
    setForm({ ...EMPTY, ...Object.fromEntries(Object.entries(s.settings).map(([k, v]) => [k, v ?? ""])) });
    setResult(null);
  };
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const preview = image || (sampleId && assetUrl(samples.find((s) => s.id === sampleId)?.image || ""));

  const run = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    const num = (v) => (v === "" ? null : Number(v));
    try {
      setResult(
        await api.checkBanner({
          sample_id: image ? null : sampleId,
          image,
          banner_text: text.trim() || null,
          merchant_name: form.merchant_name.trim(),
          discount_type: form.discount_type,
          discount_value: form.discount_type === "none" ? null : num(form.discount_value),
          original_price: num(form.original_price),
          final_price: num(form.final_price),
          promo_code: form.promo_code.trim() || null,
          start_date: form.start_date || null,
          end_date: form.end_date || null,
          use_llm: useLLM,
        }),
      );
    } catch (err) {
      setError(err.message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="qc-grid">
      <form className="panel" onSubmit={run}>
        <h2>1 · Pick or upload a banner</h2>
        <div className="thumbs">
          {samples.map((s) => (
            <button type="button" key={s.id} className={`thumb banner ${sampleId === s.id && !image ? "on" : ""}`} onClick={() => pick(s)}>
              <img src={assetUrl(s.image)} alt={`Sample: ${s.label}`} loading="lazy" />
              <strong>{s.label}</strong>
              <span>{s.description}</span>
            </button>
          ))}
        </div>
        <ImageUpload
          label="Or upload your own banner:"
          onImage={(url) => {
            setImage(url);
            setSampleId(null);
            setText("");
            setResult(null);
          }}
          onError={setError}
        />
        {preview && (
          <div className="doc-view">
            <img src={preview} alt="The banner being checked" />
          </div>
        )}

        <h2>2 · Offer settings</h2>
        <p className="hint">The source of truth. Whatever the banner says is checked against these.</p>
        <label>
          Merchant name
          <input value={form.merchant_name} onChange={set("merchant_name")} required />
        </label>
        <div className="row">
          <label>
            Discount type
            <select value={form.discount_type} onChange={set("discount_type")}>
              <option value="percent">Percent off</option>
              <option value="flat">Flat amount off</option>
              <option value="none">No discount</option>
            </select>
          </label>
          <label>
            Discount value
            <input type="number" min="0" step="any" value={form.discount_value} onChange={set("discount_value")} />
          </label>
        </div>
        <div className="row">
          <label>
            Original price (₹)
            <input type="number" min="0" step="any" value={form.original_price} onChange={set("original_price")} />
          </label>
          <label>
            Final price (₹)
            <input type="number" min="0" step="any" value={form.final_price} onChange={set("final_price")} />
          </label>
        </div>
        <div className="row">
          <label>
            Promo code
            <input value={form.promo_code} onChange={set("promo_code")} />
          </label>
          <label>
            Starts
            <input type="date" value={form.start_date} onChange={set("start_date")} />
          </label>
          <label>
            Ends
            <input type="date" value={form.end_date} onChange={set("end_date")} />
          </label>
        </div>
        <details className="mb-3">
          <summary>Banner text (used in rules-only mode)</summary>
          <label className="mt-2">
            Type the words on the banner
            <textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} />
          </label>
        </details>
        <div className="flex flex-wrap items-center gap-4">
          <UseLLM value={useLLM} onChange={setUseLLM}>Read the image with the vision LLM</UseLLM>
          <button className="btn btn-primary" type="submit" disabled={loading || (!sampleId && !image && !text.trim())}>
            {loading && <Spinner />} Check banner
          </button>
        </div>
        <ErrorBox error={error} />
      </form>

      <section className="panel" aria-live="polite">
        {!result && !loading && (
          <Empty title="Results">Pick a sample banner, or upload one and fill in its offer, then select Check banner.</Empty>
        )}
        {loading && <p className="muted"><Spinner /> Reading the banner and running the checks…</p>}
        {result && (
          <motion.div key={result.run_id} {...ENTER}>
            <Verdict kind={result.verdict} label={VERDICT[result.verdict][0]} detail={VERDICT[result.verdict][1]}>
              <div className="score">
                {result.score}
                <span>/100</span>
              </div>
            </Verdict>
            <Notes notes={result.notes} />
            <h3 className="mt-4">
              Text on the banner <Badge kind={result.read_by === "vision LLM" ? "llm" : "info"}>read by {result.read_by}</Badge>
            </h3>
            <pre className="suggested">{result.banner_text}</pre>
            <Checks checks={result.checks} />
            <p className="hint">SMS length and opt-out checks are skipped: they apply to the message the banner is sent with.</p>
          </motion.div>
        )}
      </section>
    </div>
  );
}
