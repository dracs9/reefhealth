import { INDICATORS, formatIndicator, type IndicatorDef } from "@/lib/indicators";
import type { ModelId, Site, TrendMetric } from "@/lib/types";

const HEALTH: IndicatorDef = {
  key: "health_score",
  label: "Health Score",
  unit: "/100",
  digits: 0,
  help: "Model estimate, 0–100. Experimental; see the methodology.",
};

export const TREND_INDICATORS: TrendMetric[] = [
  "aci",
  "hf_energy_ratio",
  "lf_noise_dbfs",
  "spectral_entropy",
  "boat_noise_fraction",
];

export const SHORT_LABEL: Record<TrendMetric, string> = {
  health_score: "Health Score",
  aci: "ACI",
  hf_energy_ratio: "HF ratio",
  lf_noise_dbfs: "LF noise",
  spectral_entropy: "Entropy",
  boat_noise_fraction: "Boat noise",
};

export function metricDef(metric: TrendMetric): IndicatorDef {
  return metric === "health_score" ? HEALTH : INDICATORS.find((d) => d.key === metric)!;
}

export function formatMetric(metric: TrendMetric, v: number): string {
  const d = metricDef(metric);
  const s = formatIndicator(d, v);
  return d.unit && d.unit !== "/100" ? `${s} ${d.unit}` : s;
}

export const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)"];

export const RANGES = [
  { value: "7d", label: "7d", days: 7 },
  { value: "30d", label: "30d", days: 30 },
  { value: "90d", label: "90d", days: 90 },
  { value: "all", label: "All", days: null },
] as const;
export type RangeKey = (typeof RANGES)[number]["value"];

export function rangeFrom(range: RangeKey): string | undefined {
  const days = RANGES.find((r) => r.value === range)?.days;
  return days ? new Date(Date.now() - days * 86_400_000).toISOString() : undefined;
}

/** The model a site's headline numbers come from: Fast when it has any, else Full. */
export function headlineModel(s: Site): ModelId | null {
  return s.stats.fast ? "fast" : s.stats.full ? "full" : null;
}
