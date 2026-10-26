/** Display metadata for the acoustic indicators computed by the backend. */

export interface IndicatorDef {
  key: string;
  label: string;
  unit: string;
  digits: number;
  /** One or two sentences for the tooltip. */
  help: string;
  /** Multiply the raw value for display (e.g. ratio → %). */
  scale?: number;
}

export const INDICATORS: IndicatorDef[] = [
  {
    key: "aci",
    label: "Acoustic Complexity Index",
    unit: "",
    digits: 1,
    help:
      "How much sound intensity changes from moment to moment in each frequency bin (Pieretti et al. 2011). " +
      "Biological sound is irregular and raises ACI; steady engine noise does not.",
  },
  {
    key: "hf_energy_ratio",
    label: "High-frequency energy (2–20 kHz)",
    unit: "%",
    digits: 1,
    scale: 100,
    help:
      "Share of acoustic energy between 2 and 20 kHz, where snapping shrimp and much reef biophony sit. " +
      "Depends on the hydrophone's frequency response.",
  },
  {
    key: "lf_noise_dbfs",
    label: "Low-frequency noise (<500 Hz)",
    unit: "dBFS",
    digits: 1,
    help:
      "Level below 500 Hz, where boat engines, waves and many fish calls overlap. " +
      "dBFS is relative to the recorder's full scale: uncalibrated, comparable only with the same equipment and gain.",
  },
  {
    key: "spectral_entropy",
    label: "Spectral entropy",
    unit: "",
    digits: 3,
    help:
      "How evenly energy is spread across frequencies, from 0 (a single tone) to 1 (flat noise). " +
      "High values can mean a rich soundscape or broadband noise, so read it next to the other indicators.",
  },
  {
    key: "spectral_centroid_hz",
    label: "Spectral centroid",
    unit: "Hz",
    digits: 0,
    help: "The spectrum's centre of mass. It shifts down when low-frequency noise dominates.",
  },
  {
    key: "rms_dbfs",
    label: "Overall level (RMS)",
    unit: "dBFS",
    digits: 1,
    help: "Root-mean-square level of the whole signal, relative to full scale. Uncalibrated.",
  },
  {
    key: "boat_noise_fraction",
    label: "Boat-noise fraction",
    unit: "%",
    digits: 1,
    scale: 100,
    help:
      "Full model: mean detector probability on anthropogenic sounds (boat engine, mechanical, blast). " +
      "Fast model: share of energy below 2 kHz, a rough proxy that also rises with fish choruses and waves.",
  },
];

export const BAND_ORDER = ["20–100 Hz", "100–500 Hz", "0.5–2 kHz", "2–5 kHz", "5–10 kHz", "10–20 kHz"];

export function formatIndicator(def: IndicatorDef, v: unknown): string {
  if (typeof v !== "number" || Number.isNaN(v)) return "—";
  const x = v * (def.scale ?? 1);
  return x.toLocaleString("en-US", { minimumFractionDigits: def.digits, maximumFractionDigits: def.digits });
}
