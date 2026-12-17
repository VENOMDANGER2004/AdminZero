import { useEffect, useRef, useState } from "react";
import { prefersReduced } from "../motion.js";

// Optional 3D scene made in Spline. Set VITE_SPLINE_SCENE to the scene's public URL
// (https://prod.spline.design/…/scene.splinecode). It loads only on wide screens, when the visitor has not asked
// for reduced motion, and only once the figure scrolls near the viewport. Without the setting nothing is shown.
const SCENE = import.meta.env.VITE_SPLINE_SCENE;

export default function SplineStage({ caption }) {
  const canvas = useRef(null);
  const [state, setState] = useState("idle");
  const wanted = SCENE && typeof window !== "undefined" && window.matchMedia("(min-width: 900px)").matches && !prefersReduced();

  useEffect(() => {
    if (!wanted || !canvas.current) return;
    let app;
    const seen = new IntersectionObserver(
      async ([entry]) => {
        if (!entry.isIntersecting) return;
        seen.disconnect();
        setState("loading");
        try {
          const { Application } = await import("@splinetool/runtime");
          app = new Application(canvas.current);
          await app.load(SCENE);
          setState("ready");
        } catch {
          setState("failed");
        }
      },
      { rootMargin: "200px" },
    );
    seen.observe(canvas.current);
    return () => {
      seen.disconnect();
      app?.dispose?.();
    };
  }, [wanted]);

  if (!wanted || state === "failed") return null;
  return (
    <figure className={`spline-stage ${state}`}>
      <canvas ref={canvas} aria-label="Interactive 3D scene" />
      {caption && <figcaption>{caption}</figcaption>}
    </figure>
  );
}
