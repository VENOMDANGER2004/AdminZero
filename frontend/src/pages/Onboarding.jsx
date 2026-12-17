import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { api, assetUrl } from "../api.js";
import { AgentHeader, Checks, Empty, ErrorBox, ImageUpload, Notes, Spinner, UseLLM, Verdict } from "../components.jsx";
import { ENTER } from "../motion.js";

export default function Onboarding() {
  const [lib, setLib] = useState(null);
  const [pick, setPick] = useState(null);
  const [image, setImage] = useState(null);
  const [useLLM, setUseLLM] = useState(true);
  const [result, setResult] = useState(null);
  const [fields, setFields] = useState({});
  const [submitted, setSubmitted] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.onboardingSamples().then(setLib).catch((e) => setError(e.message));
  }, []);

  const extract = async () => {
    setLoading(true);
    setError("");
    setSubmitted(null);
    try {
      const r = await api.extractDoc(image ? { image, use_llm: useLLM } : { sample_id: pick, use_llm: useLLM });
      setResult(r);
      setFields(r.fields || {});
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const submit = async () => {
    setError("");
    try {
      setSubmitted(await api.submitDoc({ fields, items: result.items }));
    } catch (e) {
      setError(e.message);
    }
  };

  const preview = image || (pick && lib && assetUrl(lib.samples.find((s) => s.id === pick)?.image || ""));

  return (
    <div className="page">
      <AgentHeader id="onboarding-agent" />
      <div className="two-col">
        <section className="panel">
          <h2>1 · Pick or upload a sign-up form</h2>
          <div className="thumbs">
            {lib?.samples.map((s) => (
              <button type="button" key={s.id} className={`thumb ${pick === s.id && !image ? "on" : ""}`} onClick={() => { setPick(s.id); setImage(null); setResult(null); }}>
                <img src={assetUrl(s.image)} alt={`Sample: ${s.label}`} loading="lazy" />
                <strong>{s.label}</strong>
                <span>{s.description}</span>
              </button>
            ))}
          </div>
          <ImageUpload label="Or upload a photo of a form:" onImage={(u) => { setImage(u); setPick(null); setResult(null); }} onError={setError} />
          {preview && <div className="doc-view"><img src={preview} alt="The form being read" /></div>}
          <div className="flex flex-wrap items-center gap-4">
            <UseLLM value={useLLM} onChange={setUseLLM}>Read the image with the vision LLM</UseLLM>
            <button className="btn btn-primary" onClick={extract} disabled={loading || (!pick && !image)}>
              {loading && <Spinner />} Read and check
            </button>
          </div>
          <ErrorBox error={error} />
        </section>
        <section className="panel" aria-live="polite">
          {!result && <Empty title="Results">Pick a sample form, then select Read and check.</Empty>}
          {result && (
            <motion.div key={result.run_id} {...ENTER}>
              <Verdict
                kind={(submitted?.status === "queued" && "queued") || result.verdict}
                label={submitted?.status === "queued" ? "Queued for setup" : result.verdict === "ready" ? "Ready" : "Needs fixes"}
                detail={
                  submitted?.status === "queued"
                    ? `Read by ${result.read_by}. The setup team has it; nothing else to do here.`
                    : result.verdict === "ready"
                      ? `Read by ${result.read_by}. Check the fields, then submit.`
                      : `Read by ${result.read_by}. Fix the fields marked below, then submit.`
                }
              />
              <Notes notes={result.notes} />
              <div className="field-grid">
                {(lib?.fields || []).map((f) => (
                  <label key={f.id}>
                    {f.label}
                    <input value={fields[f.id] ?? ""} onChange={(e) => setFields({ ...fields, [f.id]: e.target.value })} />
                  </label>
                ))}
              </div>
              <Checks checks={submitted?.checks || result.checks} />
              <button className="btn btn-primary" onClick={submit}>Submit for account setup</button>
              {submitted && <p className={`decision ${submitted.status}`}><strong>{submitted.message}</strong></p>}
            </motion.div>
          )}
        </section>
      </div>
    </div>
  );
}
