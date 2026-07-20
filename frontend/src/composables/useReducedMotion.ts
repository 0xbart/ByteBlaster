// Shared accessibility guard. Party effects, balloons and vote glyphs all need
// the same check, so it lives here instead of being re-typed at each call site.
export function prefersReducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}
