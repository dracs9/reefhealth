"use client";
import { useParams } from "next/navigation";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, FileDown, FileSpreadsheet, Link2, Trash2 } from "lucide-react";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ReportView } from "@/components/report/ReportView";
import { ShareDialog } from "@/components/report/ShareDialog";
import { StatusBadge } from "@/components/report/StatusBadge";
import { Stepper } from "@/components/report/Stepper";
import { Button, LinkButton } from "@/components/ui/Button";
import { Alert, Badge, Card, Skeleton } from "@/components/ui/primitives";
import { Dialog } from "@/components/ui/radix";
import { api, apiBlobUrl, ApiError, downloadFile } from "@/lib/api";
import { fmtBytes, fmtDate, fmtDuration } from "@/lib/format";
import { keys, useAnalysis } from "@/lib/queries";
import type { Analysis } from "@/lib/types";

function Header({
  a,
  onDelete,
  onShare,
}: {
  a: Analysis;
  onDelete: () => void;
  onShare: () => void;
}) {
  const r = a.recording;
  const [exporting, setExporting] = useState<"pdf" | "csv" | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const done = a.status === "done";

  async function exportAs(kind: "pdf" | "csv") {
    setExporting(kind);
    setExportError(null);
    try {
      await downloadFile(
        kind === "pdf" ? `/analyses/${a.id}/report.pdf` : `/analyses/${a.id}/segments.csv`,
        `marine-ai-report.${kind}`,
      );
    } catch (e) {
      setExportError(e instanceof ApiError ? e.message : "The export failed.");
    } finally {
      setExporting(null);
    }
  }

  const facts: [string, string][] = [
    ["Site", a.site_name ?? "—"],
    ["Recorded", fmtDate(r.recorded_at, true)],
    ["Duration", fmtDuration(r.duration_s)],
    ["Sample rate", r.sample_rate ? `${(r.sample_rate / 1000).toLocaleString("en-US")} kHz` : "—"],
    ["Depth", r.depth_m !== null ? `${r.depth_m} m` : "—"],
    ["Size", fmtBytes(r.size_bytes)],
  ];
  return (
    <header>
      <Link href="/app" className="inline-flex items-center gap-1.5 text-sm text-text-muted hover:text-text">
        <ArrowLeft size={16} strokeWidth={1.5} /> Overview
      </Link>
      <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="break-all text-lg sm:text-xl">{r.filename}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <StatusBadge status={a.status} stage={a.stage} />
            <Badge tone={a.model === "full" ? "primary" : "neutral"}>
              {a.model === "full" ? "Full model · experimental" : "Fast model · heuristic, not validated"}
            </Badge>
            {a.share_url && <Badge tone="primary">Shared</Badge>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" disabled={!done} loading={exporting === "pdf"} onClick={() => exportAs("pdf")}>
            <FileDown size={16} strokeWidth={1.5} /> PDF
          </Button>
          <Button variant="secondary" size="sm" disabled={!done} loading={exporting === "csv"} onClick={() => exportAs("csv")}>
            <FileSpreadsheet size={16} strokeWidth={1.5} /> CSV
          </Button>
          <Button variant="secondary" size="sm" disabled={!done} onClick={onShare}>
            <Link2 size={16} strokeWidth={1.5} /> Share
          </Button>
          <Button variant="danger" size="sm" onClick={onDelete}>
            <Trash2 size={16} strokeWidth={1.5} /> Delete
          </Button>
        </div>
      </div>
      {exportError && (
        <Alert tone="noisy" className="mt-4">
          {exportError}
        </Alert>
      )}
      <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:grid-cols-6">
        {facts.map(([k, v]) => (
          <div key={k}>
            <dt className="text-xs text-text-faint">{k}</dt>
            <dd className="num truncate text-sm">{v}</dd>
          </div>
        ))}
      </dl>
      {(r.hydrophone || r.notes) && (
        <p className="mt-3 max-w-prose text-sm text-text-muted">
          {r.hydrophone && <span>{r.hydrophone}. </span>}
          {r.notes}
        </p>
      )}
    </header>
  );
}

export default function AnalysisPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { data: a, isLoading, error } = useAnalysis(params.id);
  const [confirm, setConfirm] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-10 w-2/3" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }
  if (error || !a) {
    return (
      <Alert tone="noisy" title="Analysis not found">
        {error instanceof ApiError && error.status === 404
          ? "It may have been deleted, or it belongs to another account."
          : "The report could not be loaded. Try again in a moment."}
      </Alert>
    );
  }

  return (
    <div className="space-y-8">
      <Header a={a} onDelete={() => setConfirm(true)} onShare={() => setSharing(true)} />

      {(a.status === "queued" || a.status === "processing") && (
        <Card className="p-5 sm:p-6">
          <Stepper status={a.status} stage={a.stage} />
        </Card>
      )}

      {a.status === "failed" && (
        <Alert tone="noisy" title="The analysis failed">
          <p>{a.error}</p>
          <div className="mt-3">
            <LinkButton href="/app/upload" variant="secondary" size="sm">
              Upload another file
            </LinkButton>
          </div>
        </Alert>
      )}

      {a.status === "done" && (
        <ReportView
          a={a}
          sourceKey={a.id}
          loadSpectrogram={() => apiBlobUrl(`/analyses/${a.id}/spectrogram.png`)}
          loadAudioUrl={() => api<{ url: string }>(`/analyses/${a.id}/audio`).then((r) => r.url)}
        />
      )}

      <ShareDialog
        analysisId={a.id}
        shareUrl={a.share_url}
        open={sharing}
        onOpenChange={setSharing}
        onChanged={() => qc.invalidateQueries({ queryKey: keys.analysis(a.id) })}
      />

      <Dialog
        open={confirm}
        onOpenChange={setConfirm}
        title="Delete this analysis?"
        description="The report, the spectrogram and the uploaded audio file are removed permanently. Any share link stops working."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirm(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={deleting}
              onClick={async () => {
                setDeleting(true);
                try {
                  await api(`/analyses/${a.id}`, { method: "DELETE" });
                  qc.invalidateQueries({ queryKey: ["analyses"] });
                  qc.invalidateQueries({ queryKey: keys.sites });
                  router.replace("/app");
                } catch (e) {
                  setDeleteError(e instanceof ApiError ? e.message : "Delete failed.");
                  setDeleting(false);
                }
              }}
            >
              Delete
            </Button>
          </>
        }
      >
        {deleteError && <Alert tone="noisy">{deleteError}</Alert>}
      </Dialog>
    </div>
  );
}
