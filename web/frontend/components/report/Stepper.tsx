import { Check } from "lucide-react";
import { cn } from "@/lib/format";
import type { Stage, Status } from "@/lib/types";

const STEPS: { key: Stage; label: string }[] = [
  { key: "uploaded", label: "Uploaded" },
  { key: "segmenting", label: "Segmenting" },
  { key: "extracting", label: "Extracting features" },
  { key: "classifying", label: "Classifying" },
  { key: "done", label: "Done" },
];

export function Stepper({ status, stage }: { status: Status; stage: Stage }) {
  const current = status === "queued" ? 0 : STEPS.findIndex((s) => s.key === stage);
  return (
    <div>
      <ol className="grid gap-3 sm:grid-cols-5" aria-label="Analysis progress">
        {STEPS.map((s, i) => {
          const done = i < current || stage === "done";
          const active = i === current && stage !== "done";
          return (
            <li key={s.key} className="flex items-center gap-2.5 sm:flex-col sm:items-start" aria-current={active ? "step" : undefined}>
              <span
                className={cn(
                  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs",
                  done && "border-primary bg-primary text-white",
                  active && "border-primary text-primary",
                  !done && !active && "border-border-strong text-text-faint",
                )}
              >
                {done ? <Check size={14} strokeWidth={2} /> : active ? <span className="h-2 w-2 animate-pulse rounded-full bg-primary" /> : i + 1}
              </span>
              <span className={cn("text-sm", active ? "font-medium text-text" : done ? "text-text" : "text-text-faint")}>{s.label}</span>
            </li>
          );
        })}
      </ol>
      <p className="mt-4 text-sm text-text-muted" aria-live="polite">
        {status === "queued"
          ? "Waiting for a worker to pick up the job…"
          : "This page updates on its own. A one-minute recording takes a few seconds with the Fast model."}
      </p>
    </div>
  );
}
