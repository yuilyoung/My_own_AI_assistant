import { useSyncExternalStore } from "react";

const query = () => window.matchMedia?.("(prefers-reduced-motion: reduce)");
function subscribe(update: () => void) {
  const preference = query();
  preference?.addEventListener("change", update);
  return () => preference?.removeEventListener("change", update);
}
const reduced = () => Boolean(query()?.matches);

export function useReducedMotion() {
  return useSyncExternalStore(subscribe, reduced);
}
