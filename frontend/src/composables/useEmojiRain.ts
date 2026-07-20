// Party emoji rain — same shape as useBalloons: one shared fixed stage on
// <body>, elements animate via CSS and remove themselves on a timer.

import { prefersReducedMotion } from "./useReducedMotion";

const EMOJI = ["🎉", "🕺", "🍻", "🪩", "✨", "💃", "🎊"];
const STAGE_ID = "party-emoji-stage";

function ensureStage(): HTMLElement {
  let el = document.getElementById(STAGE_ID);
  if (el) return el;
  el = document.createElement("div");
  el.id = STAGE_ID;
  el.className = "emoji-stage";
  document.body.appendChild(el);
  return el;
}

export function releaseEmoji(count = 10): void {
  if (typeof window === "undefined") return;
  if (prefersReducedMotion()) return;
  const stage = ensureStage();
  for (let i = 0; i < count; i++) {
    const e = document.createElement("div");
    e.className = "party-emoji";
    e.textContent = EMOJI[Math.floor(Math.random() * EMOJI.length)];
    e.style.left = `${Math.random() * 96}%`;
    e.style.fontSize = `${1.1 + Math.random() * 1.4}rem`;
    e.style.animationDuration = `${3.5 + Math.random() * 2.5}s`;
    e.style.animationDelay = `${Math.random() * 0.6}s`;
    e.style.setProperty("--spin", `${Math.random() > 0.5 ? 360 : -360}deg`);
    stage.appendChild(e);
    window.setTimeout(() => e.remove(), 7000);
  }
}
