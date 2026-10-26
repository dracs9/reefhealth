export type ReefClass = "Degraded" | "Restored" | "Healthy";
export const CLASSES: ReefClass[] = ["Healthy", "Restored", "Degraded"];

export type ModelId = "fast" | "full";
export type Status = "queued" | "processing" | "done" | "failed";
export type Stage = "uploaded" | "segmenting" | "extracting" | "classifying" | "done";

export interface User {
  id: string;
  email: string;
  name: string;
  organization: string | null;
  email_verified: boolean;
  created_at: string;
}

export interface Session {
  access_token: string;
  user: User;
}

export interface Site {
  id: string;
  name: string;
  lat: number | null;
  lon: number | null;
  description: string | null;
  created_at: string;
  n_recordings: number;
  mean_health_score: number | null;
  latest_health_score: number | null;
}

export interface ModelInfo {
  id: ModelId;
  label: string;
  description: string;
  validated: boolean;
  available: boolean;
  unavailable_reason: string | null;
}

export type Indicators = Record<string, number | string | null> & {
  bands?: Record<string, number | null>;
};

export interface SegmentResult {
  index: number;
  start_s: number;
  predicted_class: ReefClass;
  probabilities: Record<ReefClass, number>;
  health_score: number;
  indicators: Indicators;
}

export interface SpectrogramMeta {
  duration_s: number;
  sample_rate: number;
  fmax_hz: number;
  width: number;
  height: number;
  freq_scale: "mel";
  freq_ticks: { khz: number; y_frac: number }[];
}

export interface RangeStat {
  p25: number;
  median: number;
  p75: number;
  min: number;
  max: number;
  n: number;
}

export interface ReferenceRanges {
  label?: string;
  note?: string;
  n_recordings?: number;
  n_plots?: number;
  indicators?: Record<string, RangeStat>;
  bands?: Record<string, RangeStat>;
}

export interface Soundscape {
  top_sounds: { label: string; p: number }[];
  biophony_fraction: number;
  anthropogenic_fraction: number;
  detector: string;
}

/** Full model: are the health model's inputs inside its training range? */
export interface DomainCheck {
  in_domain: boolean;
  z_limit: number;
  max_abs_z: number;
  out_of_range: { feature: string; z: number; value: number; train_mean: number }[];
}

export interface Recording {
  id: string;
  filename: string;
  site_id: string | null;
  size_bytes: number | null;
  duration_s: number | null;
  sample_rate: number | null;
  recorded_at: string | null;
  depth_m: number | null;
  hydrophone: string | null;
  notes: string | null;
}

export interface Analysis {
  id: string;
  status: Status;
  stage: Stage;
  model: ModelId;
  error: string | null;
  model_version: string | null;
  validated: boolean | null;
  predicted_class: ReefClass | null;
  probabilities: Record<ReefClass, number> | null;
  health_score: number | null;
  indicators: Indicators | null;
  band_energy: Record<string, number | null> | null;
  soundscape: Soundscape | null;
  domain_check: DomainCheck | null;
  spectrogram_meta: SpectrogramMeta | null;
  created_at: string;
  finished_at: string | null;
  recording: Recording;
  site_name: string | null;
  segments: SegmentResult[];
  reference_ranges: ReferenceRanges;
}

export interface AnalysisSummary {
  id: string;
  status: Status;
  stage: Stage;
  model: ModelId;
  predicted_class: ReefClass | null;
  health_score: number | null;
  validated: boolean | null;
  created_at: string;
  finished_at: string | null;
  filename: string;
  site_id: string | null;
  site_name: string | null;
  recorded_at: string | null;
}

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}
