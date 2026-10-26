"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Trash2 } from "lucide-react";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { BandChart } from "@/components/report/BandChart";
import { ClassBars, HealthGauge, confidenceLine } from "@/components/report/Condition";
import { IndicatorTable } from "@/components/report/IndicatorTable";
import { SegmentTimeline } from "@/components/report/SegmentTimeline";
import { SoundscapePanel } from "@/components/report/SoundscapePanel";
import { SpectrogramView, type SeekRequest } from "@/components/report/SpectrogramView";
import { StatusBadge } from "@/components/report/StatusBadge";
import { Stepper } from "@/components/report/Stepper";
import { Button, LinkButton } from "@/components/ui/Button";
import { Alert, Badge, Card, CardHeader, ClassBadge, Skeleton } from "@/components/ui/primitives";
import { Dialog } from "@/components/ui/radix";
import { api, ApiError } from "@/lib/api";
import { fmtBytes, fmtDate, fmtDuration } from "@/lib/format";
import { useAnalysis } from "@/lib/queries";
import type { Analysis } from "@/lib/types";

const CAPTION =
  "Experimental estimate — not a validated health measurement. The health model was developed on " +
  "Indonesian (Sulawesi) reef recordings; scores for other regions, hydrophones or depths are unvalidated. " +
  "Sound-event detections (Full model) are validated at 0.85 balanced accuracy on ReefSet.";

function Header({ a, onDelete }: { a: Analysis; onDelete: () => void }) {
  const r = a.recording;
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
          </div>
        </div>
        <Button variant="danger" size="sm" onClick={onDelete}>
          <Trash2 size={16} strokeWidth={1.5} /> Delete
        </Button>
      </div>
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

function Report({ a }: { a: Analysis }) {
  const [selected, setSelected] = useState<number | null>(null);
  const [seek, setSeek] = useState<SeekRequest | null>(null);
  const seg = selected !== null ? a.segments[selected] : null;

  return (
    <div className="fade-in space-y-6">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader title="Reef condition estimate" description="Whole recording" />
          <div className="grid gap-6 p-5 sm:grid-cols-[200px_1fr] sm:items-center">
            <div className="flex flex-col items-center gap-3">
              <HealthGauge score={a.health_score!} cls={a.predicted_class!} />
              <ClassBadge value={a.predicted_class!} />
            </div>
            <div>
              <ClassBars probabilities={a.probabilities!} />
              {a.domain_check && !a.domain_check.in_domain ? null : (
                <p className="mt-4 text-sm text-text-muted">{confidenceLine(a.probabilities!)}</p>
              )}
            </div>
          </div>
          {a.domain_check && !a.domain_check.in_domain && (
            <div className="px-5 pb-5">
              <Alert tone="degraded" title="Outside the health model's training range">
                This recording&rsquo;s inputs are far from what the health model was trained on (
                {a.domain_check.out_of_range
                  .slice(0, 2)
                  .map((f) => `${f.feature} is ${Math.abs(f.z).toFixed(0)} SD from the training mean`)
                  .join("; ")}

                ).{" "}
                {a.domain_check.out_of_range.some((f) => f.feature.startsWith("SPL")) &&
                  "The model was fitted to calibrated levels in dB re 1 µPa, while uploads are uncalibrated dBFS. "}
                Its probabilities saturate out here, so do not read them as confidence. The sound-event profile is
                unaffected.
              </Alert>
            </div>
          )}
          <p className="border-t border-border px-5 py-3 text-xs leading-relaxed text-text-muted">
            {a.model === "fast" && (
              <strong className="font-medium text-text">Fast model: a heuristic on band levels, not trained on health labels. </strong>
            )}
            {CAPTION}
          </p>
        </Card>
        <Card>
          <CardHeader title="Soundscape" description="Which sounds the detector hears" />
          <div className="p-5">
            <SoundscapePanel soundscape={a.soundscape} />
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title="Spectrogram" description="Drag across the image to zoom; click to move the playback cursor." />
        <div className="p-5">
          {a.spectrogram_meta && (
            <SpectrogramView
              analysisId={a.id}
              meta={a.spectrogram_meta}
              seek={seek}
              highlight={seg ? [seg.start_s, seg.start_s + 5] : null}
              onTimeClick={(t) => {
                const i = a.segments.findIndex((s) => t >= s.start_s && t < s.start_s + 5);
                if (i >= 0) setSelected(i);
              }}
            />
          )}
        </div>
      </Card>

      <Card>
        <CardHeader title="Segment timeline" description={`${a.segments.length} segments of 5 seconds`} />
        <div className="p-5">
          <SegmentTimeline
            segments={a.segments}
            selected={selected}
            onSelect={(i) => {
              setSelected(i);
              setSeek({ t: a.segments[i].start_s, nonce: Date.now() });
            }}
            onPlay={(t) => setSeek({ t, play: true, nonce: Date.now() })}
          />
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader title="Acoustic indicators" description="Whole-recording averages" />
          <div className="mt-2 pb-4">
            {a.indicators && <IndicatorTable indicators={a.indicators} reference={a.reference_ranges} model={a.model} />}
          </div>
        </Card>
        <Card>
          <CardHeader title="Frequency bands" description="Energy per band" />
          <div className="p-5">
            {a.band_energy && <BandChart bands={a.band_energy} reference={a.reference_ranges.bands} />}
          </div>
        </Card>
      </div>

      <p className="text-xs text-text-faint">
        Model version <span className="num">{a.model_version}</span> · analysed {fmtDate(a.finished_at, true)}
      </p>
    </div>
  );
}

export default function AnalysisPage({ params }: { params: { id: string } }) {
  const router = useRouter();
  const qc = useQueryClient();
  const { data: a, isLoading, error } = useAnalysis(params.id);
  const [confirm, setConfirm] = useState(false);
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
      <Header a={a} onDelete={() => setConfirm(true)} />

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

      {a.status === "done" && <Report a={a} />}

      <Dialog
        open={confirm}
        onOpenChange={setConfirm}
        title="Delete this analysis?"
        description="The report, the spectrogram and the uploaded audio file are removed permanently."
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
                  qc.invalidateQueries({ queryKey: ["sites"] });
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
