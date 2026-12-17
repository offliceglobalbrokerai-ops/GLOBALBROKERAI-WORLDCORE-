import type { PicoObservation } from "./api";

export function sparklinePoints(observations: PicoObservation[], width = 640, height = 120): string {
  if (observations.length === 0) return "";
  const values = observations.map((item) => item.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  return values.map((value, index) => {
    const x = observations.length === 1 ? width / 2 : (index / (observations.length - 1)) * width;
    const y = height - ((value - min) / range) * (height - 16) - 8;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
}

export function formatMetricValue(value: number | null): string {
  if (value === null) return "N/A";
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 4 }).format(value);
}
