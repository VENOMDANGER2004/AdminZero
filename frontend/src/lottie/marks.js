// Lottie animations for the verdict marks, generated in code instead of exported from After Effects:
// a ring draws itself, then a check, an exclamation mark or a cross. 48×48, 60 fps, under a second.
// Every call builds fresh objects: lottie-web edits the data in place and tells shapes apart by identity.
const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).concat(1);
const still = (k) => ({ a: 0, k });
const EASE = { o: { x: [0.33], y: [0] }, i: { x: [0.2], y: [1] } };

const trim = (from, to) => ({
  ty: "tm",
  nm: "draw",
  s: still(0),
  e: { a: 1, k: [{ t: from, s: [0], ...EASE }, { t: to, s: [100] }] },
  o: still(0),
  m: 1,
});
const stroke = (color, width) => ({ ty: "st", nm: "ink", c: still(hex(color)), o: still(100), w: still(width), lc: 2, lj: 2, ml: 4 });
const transform = () => ({ ty: "tr", p: still([0, 0]), a: still([0, 0]), s: still([100, 100]), r: still(0), o: still(100), sk: still(0), sa: still(0) });
const line = (points) => ({ ty: "sh", nm: "line", ks: still({ i: points.map(() => [0, 0]), o: points.map(() => [0, 0]), v: points, c: false }) });
const ring = () => ({ ty: "el", nm: "ring", d: 1, p: still([24, 24]), s: still([38, 38]) });
const group = (shape, from, to, color, width) => ({ ty: "gr", nm: "part", it: [shape, trim(from, to), stroke(color, width), transform()] });

const COLORS = { check: "#2d6a4f", warn: "#855600", cross: "#b3261e" };
const STROKES = {
  check: () => [[line([[15, 24.5], [21.5, 31], [33.5, 18]]), 14, 34]],
  warn: () => [[line([[24, 15], [24, 27]]), 14, 28], [line([[24, 32.4], [24, 32.6]]), 27, 30]],
  cross: () => [[line([[18, 18], [30, 30]]), 14, 26], [line([[30, 18], [18, 30]]), 20, 32]],
};

export function markAnimation(kind) {
  const color = COLORS[kind] || COLORS.check;
  const parts = [group(ring(), 0, 22, color, 2), ...(STROKES[kind] || STROKES.check)().map(([shape, from, to]) => group(shape, from, to, color, 3.4))];
  return {
    v: "5.7.4", fr: 60, ip: 0, op: 40, w: 48, h: 48, nm: `${kind} mark`, ddd: 0, assets: [],
    layers: [{
      ddd: 0, ind: 1, ty: 4, nm: "mark", sr: 1, ao: 0, ip: 0, op: 40, st: 0, bm: 0,
      ks: { o: still(100), r: still(0), p: still([24, 24, 0]), a: still([24, 24, 0]), s: still([100, 100, 100]) },
      shapes: parts.reverse(),
    }],
  };
}
