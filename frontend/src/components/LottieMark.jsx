import { useEffect, useRef } from "react";
import { markAnimation } from "../lottie/marks.js";
import { prefersReduced } from "../motion.js";

/** A check, exclamation mark or cross that draws itself (Lottie, SVG renderer, loaded on first use). */
export default function LottieMark({ kind }) {
  const box = useRef(null);
  useEffect(() => {
    let anim;
    let cancelled = false;
    import("lottie-web/build/player/esm/lottie_light.min.js").then(({ default: lottie }) => {
      if (cancelled || !box.current) return;
      const still = prefersReduced();
      anim = lottie.loadAnimation({
        container: box.current,
        renderer: "svg",
        loop: false,
        autoplay: !still,
        animationData: markAnimation(kind),
      });
      if (still) anim.goToAndStop(39, true);
    });
    return () => {
      cancelled = true;
      anim?.destroy();
    };
  }, [kind]);
  return <span ref={box} className="lottie-mark" aria-hidden="true" />;
}
