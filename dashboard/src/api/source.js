// Where each endpoint's latest answer came from, so the page can say when it
// is showing demo (mock) data instead of the backend's.
const demo = new Set();
const listeners = new Set();
let snapshot = [];
export function mark(name, isDemo) {
  if (demo.has(name) === isDemo) return;
  if (isDemo) demo.add(name);
  else demo.delete(name);
  snapshot = [...demo];
  listeners.forEach((notify) => notify());
}
export const demoSources = () => snapshot;
export function subscribe(notify) {
  listeners.add(notify);
  return () => listeners.delete(notify);
}
