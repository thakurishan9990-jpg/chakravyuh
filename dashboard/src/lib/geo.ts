// Shared helpers for the two geo visualizations (the abstract GeoScatter used
// for a single account's trail, and the real GeoMap used on the Geography
// page) so bubble size and risk color stay consistent between them.

export function riskColor(risk: number): string {
  if (risk >= 0.7) return "var(--color-yes)";
  if (risk >= 0.4) return "var(--color-maybe)";
  return "var(--color-no)";
}

export function radiusFor(count: number, maxCount: number, min = 5, max = 22): number {
  return min + Math.sqrt(count / Math.max(1, maxCount)) * max;
}
