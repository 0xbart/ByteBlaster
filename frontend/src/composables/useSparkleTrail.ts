// Sparkle trail behind the cursor while party mode is on. The listener is only
// attached while active — start()/stop() are driven by the party watcher in
// App.vue, so there is zero cost when party is off.

import { prefersReducedMotion } from "./useReducedMotion";
import { partyColors } from "./usePartyColors";

const THROTTLE_MS = 60;
const LIFETIME_MS = 700;

let attached = false;
let lastSpawn = 0;

function onMove(ev: PointerEvent): void {
  const now = Date.now();
  if (now - lastSpawn < THROTTLE_MS) return;
  lastSpawn = now;

  const colors = partyColors();
  const s = document.createElement("div");
  s.className = "party-sparkle";
  s.style.left = `${ev.clientX}px`;
  s.style.top = `${ev.clientY}px`;
  s.style.background = colors[Math.floor(Math.random() * colors.length)];
  document.body.appendChild(s);
  window.setTimeout(() => s.remove(), LIFETIME_MS);
}

export function startSparkleTrail(): void {
  if (attached || prefersReducedMotion()) return;
  window.addEventListener("pointermove", onMove, { passive: true });
  attached = true;
}

export function stopSparkleTrail(): void {
  if (!attached) return;
  window.removeEventListener("pointermove", onMove);
  attached = false;
  document.querySelectorAll(".party-sparkle").forEach((el) => el.remove());
}
