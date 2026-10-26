import { Badge } from "@/components/ui/primitives";
import type { Stage, Status } from "@/lib/types";

const stageLabel: Record<Stage, string> = {
  uploaded: "Uploaded",
  segmenting: "Segmenting",
  extracting: "Extracting features",
  classifying: "Classifying",
  done: "Done",
};

export function StatusBadge({ status, stage }: { status: Status; stage: Stage }) {
  if (status === "failed") return <Badge tone="noisy">Failed</Badge>;
  if (status === "queued") return <Badge>Queued</Badge>;
  if (status === "processing") return <Badge tone="primary">{stageLabel[stage]}…</Badge>;
  return <Badge tone="healthy">Done</Badge>;
}
