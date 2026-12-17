// Motion for the site. Each library has one job:
//   Lenis          smooth wheel and keyboard scrolling (touch keeps native scrolling)
//   GSAP           the homepage hero timeline, scroll reveals, and scroll-scrubbing the Theatre.js sequence
//   Motion         page transitions, results sliding in, the sliding tab highlight
//   Lottie         the verdict marks that draw themselves (components/LottieMark.jsx)
//   React Bits     CountUp numbers and SplitText page titles (components/reactbits)
//   Theatre.js     the "how an agent works" sequence on the homepage (components/AgentFlow.jsx)
//   p5.js          the Workflow Miner's task field (components/TaskField.jsx)
//   Spline, Rive   optional 3D scene and status animation, used when their files are configured
// Everything respects prefers-reduced-motion.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";

gsap.registerPlugin(ScrollTrigger, useGSAP);

export { gsap, ScrollTrigger, useGSAP };

const REDUCED = "(prefers-reduced-motion: reduce)";
export const prefersReduced = () => typeof window !== "undefined" && window.matchMedia(REDUCED).matches;

/** Props for a block that slides in when it appears (Motion). Give the element a key that changes per result. */
export const ENTER = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.28, ease: [0.33, 1, 0.68, 1] },
};

let lenis = null;

/** Start Lenis once. */
export function startSmoothScroll() {
  if (lenis || prefersReduced()) return lenis;
  lenis = new Lenis({ lerp: 0.12, anchors: { offset: -80 } });
  lenis.on("scroll", ScrollTrigger.update);
  gsap.ticker.add((time) => lenis.raf(time * 1000));
  gsap.ticker.lagSmoothing(0);
  // Content loads after the API answers, so refresh scroll positions when the page height changes.
  let t;
  new ResizeObserver(() => {
    clearTimeout(t);
    t = setTimeout(() => ScrollTrigger.refresh(), 150);
  }).observe(document.body);
  return lenis;
}

export function scrollToTop() {
  if (lenis) lenis.scrollTo(0, { immediate: true });
  else window.scrollTo(0, 0);
}

/** Fade elements marked data-reveal up by 16px, once, as they enter the viewport. */
export function useReveal(scope, deps = []) {
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        const els = scope.current?.querySelectorAll("[data-reveal]");
        if (!els?.length) return;
        ScrollTrigger.batch(els, {
          start: "top 90%",
          once: true,
          onEnter: (batch) =>
            gsap.from(batch, { y: 16, opacity: 0, duration: 0.45, ease: "power2.out", stagger: 0.06, overwrite: true }),
        });
      });
      return () => mm.revert();
    },
    { scope, dependencies: deps },
  );
}
