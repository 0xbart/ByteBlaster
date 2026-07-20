// Party effects are skin-aware: the palette comes from --party-1..4, which
// party.css maps onto the active skin's Bulma vars (and to a fixed rainbow on
// the default skin). Read at call time, not module load — the skin can change
// while the page is open.
const VARS = ["--party-1", "--party-2", "--party-3", "--party-4"];
const FALLBACK = ["#ff6b6b", "#ffd93d", "#6bcb77", "#4d96ff"];

export function partyColors(): string[] {
  const css = getComputedStyle(document.documentElement);
  const resolved = VARS.map((v) => css.getPropertyValue(v).trim()).filter(Boolean);
  return resolved.length ? resolved : FALLBACK;
}
