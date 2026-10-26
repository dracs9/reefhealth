"use client";

import { useState } from "react";
import { BandChart } from "@/components/report/BandChart";
import { ClassBars, HealthGauge, confidenceLine } from "@/components/report/Condition";
import { IndicatorTable } from "@/components/report/IndicatorTable";
import { SegmentTimeline } from "@/components/report/SegmentTimeline";
import { SoundscapePanel } from "@/components/report/SoundscapePanel";
import { SpectrogramView, type SeekRequest } from "@/components/report/SpectrogramView";
import { Alert, Card, CardHeader, ClassBadge } from "@/components/ui/primitives";
import { fmtDate } from "@/lib/format";
import type { ReportData } from "@/lib/types";

export const CAPTION =
  "Experimental estimate — not a validated health measurement. The health model was developed on " +
  "Indonesian (Sulawesi) reef recordings; scores for other regions, hydrophones or depths are unvalidated. " +
  "Sound-event detections (Full model) are validated at 0.85 balanced accuracy on ReefSet.";

/** The body of a finished report. Used by the owner page and by public share links. */
export function ReportView({
  a,
  sourceKey,
  loadSpectrogram,
  loadAudioUrl,
}: {
  a: ReportData;
  sourceKey: string;
  loadSpectrogram: () => Promise<string>;
  loadAudioUrl: () => Promise<string>;
}) {
  const [selected, setSelected] = useState<number | null>(null);
  const [seek, setSeek] = useState<SeekRequest | null>(null);
  const seg = selected !== null ? a.segments[selected] : null;
  const outOfDomain = a.domain_check && !a.domain_check.in_domain;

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
              {!outOfDomain && <p className="mt-4 text-sm text-text-muted">{confidenceLine(a.probabilities!)}</p>}
            </div>
          </div>
          {outOfDomain && (
            <div className="px-5 pb-5">
              <Alert tone="degraded" title="Outside the health model's training range">
                This recording&rsquo;s inputs are far from what the health model was trained on (
                {a.domain_check!.out_of_range
                  .slice(0, 2)
                  .map((f) => `${f.feature} is ${Math.abs(f.z).toFixed(0)} SD from the training mean`)
                  .join("; ")}
                ).{" "}
                {a.domain_check!.out_of_range.some((f) => f.feature.startsWith("SPL")) &&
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
              sourceKey={sourceKey}
              loadSpectrogram={loadSpectrogram}
              loadAudioUrl={loadAudioUrl}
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
