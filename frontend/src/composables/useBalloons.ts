import { prefersReducedMotion } from "./useReducedMotion";
import { partyColors } from "./usePartyColors";

const STAGE_ID = "party-balloon-stage";

function ensureStage(): HTMLElement {
  let el = document.getElementById(STAGE_ID);
  if (el) return el;
  el = document.createElement("div");
  el.id = STAGE_ID;
  el.className = "balloon-stage";
  document.body.appendChild(el);
  return el;
}

export function releaseBalloons(count = 8): void {
  if (typeof window === "undefined") return;
  if (prefersReducedMotion()) return;
  const stage = ensureStage();
  const colors = partyColors();
  for (let i = 0; i < count; i++) {
    const b = document.createElement("div");
    b.className = "balloon";
    b.style.left = `${5 + Math.random() * 90}%`;
    b.style.background = colors[Math.floor(Math.random() * colors.length)];
    b.style.animationDuration = `${5 + Math.random() * 3}s`;
    b.style.animationDelay = `${Math.random() * 0.5}s`;
    stage.appendChild(b);
    window.setTimeout(() => b.remove(), 9000);
  }
}
