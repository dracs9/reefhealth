import type { ReefClass } from "./types";

export function cn(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(" ");
}

export const classTone: Record<ReefClass, { fg: string; bg: string; label: string }> = {
  Healthy: { fg: "text-healthy", bg: "bg-healthy-soft", label: "Healthy" },
  Restored: { fg: "text-restored", bg: "bg-restored-soft", label: "Restored" },
  Degraded: { fg: "text-degraded", bg: "bg-degraded-soft", label: "Degraded" },
};

export const classVar: Record<ReefClass, string> = {
  Healthy: "var(--healthy)",
  Restored: "var(--restored)",
  Degraded: "var(--degraded)",
};

export function fmtNumber(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtDuration(s: number | null | undefined): string {
  if (s === null || s === undefined) return "—";
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return m ? `${m} min ${sec.toString().padStart(2, "0")} s` : `${sec} s`;
}

export function fmtTime(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
}

export function fmtDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

export function fmtBytes(n: number | null | undefined): string {
  if (!n) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toFixed(i ? 1 : 0)} ${units[i]}`;
}

/** Readable name for a ReefSet probe label such as "bioph_damselfish". */
export function soundLabel(raw: string): string {
  const map: Record<string, string> = {
    bioph: "Biophony (unspecified)",
    anthrop: "Anthropogenic (unspecified)",
    ambient: "Ambient",
    geoph: "Geophony",
  };
  if (map[raw]) return map[raw];
  const [group, ...rest] = raw.split("_");
  const name = rest.join(" ").replace(/\b\w/g, (c) => c.toUpperCase());
  const prefixes: Record<string, string> = { bioph: "", anthrop: "Anthropogenic: ", geoph: "Geophony: " };
  return (prefixes[group] ?? `${group}: `) + name;
}
