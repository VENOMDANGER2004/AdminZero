import { Suspense, lazy } from "react";

// Optional Rive animation for the API status light. Set VITE_RIVE_STATUS to the URL of a .riv file made in the
// Rive editor (for example /rive/status.riv in frontend/public). Its state machine must be called "Status" and
// have a number input "state": 0 connecting, 1 online, 2 offline. Without the file, a plain CSS dot is shown.
const FILE = import.meta.env.VITE_RIVE_STATUS;
const LiveRive = FILE ? lazy(() => import("./RiveStatusCanvas.jsx")) : null;
const CODE = { checking: 0, waking: 0, ok: 1, down: 2 };

export default function RiveStatus({ state }) {
  if (!LiveRive) return <span className="status-dot" aria-hidden="true" />;
  return (
    <Suspense fallback={<span className="status-dot" aria-hidden="true" />}>
      <LiveRive src={FILE} value={CODE[state] ?? 0} />
    </Suspense>
  );
}
