"use client";

import { Play } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { ClassBadge } from "@/components/ui/primitives";
import { Tooltip } from "@/components/ui/radix";
import { classVar, cn, fmtNumber, fmtTime } from "@/lib/format";
import { INDICATORS, formatIndicator } from "@/lib/indicators";
import { CLASSES, type SegmentResult } from "@/lib/types";
import { ClassBars } from "./Condition";

const SEGMENT_S = 5;

export function SegmentTimeline({
  segments,
  selected,
  onSelect,
  onPlay,
}: {
  segments: SegmentResult[];
  selected: number | null;
  onSelect: (i: number) => void;
  onPlay: (t: number) => void;
}) {
  const sel = selected !== null ? segments[selected] : null;
  const counts = CLASSES.map((c) => ({ c, n: segments.filter((s) => s.predicted_class === c).length }));

  return (
    <div>
      <div
        role="listbox"
        aria-label="5-second segments coloured by predicted condition"
        className="flex h-9 gap-[2px] overflow-hidden rounded-md"
        onKeyDown={(e) => {
          if (selected === null) return;
          if (e.key === "ArrowRight") onSelect(Math.min(selected + 1, segments.length - 1));
          if (e.key === "ArrowLeft") onSelect(Math.max(selected - 1, 0));
        }}
      >
        {segments.map((s) => (
          <Tooltip
            key={s.index}
            content={
              <span className="num">
                {fmtTime(s.start_s)}–{fmtTime(s.start_s + SEGMENT_S)} · {s.predicted_class} · {fmtNumber(s.health_score, 0)}
              </span>
            }
          >
            <button
              role="option"
              aria-selected={selected === s.index}
              aria-label={`${fmtTime(s.start_s)}: ${s.predicted_class}, score ${Math.round(s.health_score)}`}
              tabIndex={selected === s.index || (selected === null && s.index === 0) ? 0 : -1}
              onClick={() => onSelect(s.index)}
              className={cn(
                "min-w-[2px] flex-1 transition-opacity duration-150 hover:opacity-80",
                selected !== null && selected !== s.index && "opacity-45",
              )}
              style={{ background: classVar[s.predicted_class] }}
            />
          </Tooltip>
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-text-muted" aria-label="Legend">
        {counts.map(({ c, n }) => (
          <span key={c} className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: classVar[c] }} />
            {c} <span className="num text-text-faint">{n}</span>
          </span>
        ))}
        <span className="text-text-faint">Click a segment for details; arrow keys step through.</span>
      </div>

      {sel && (
        <div className="fade-in mt-5 grid gap-6 rounded-md border border-border p-4 md:grid-cols-[1fr_1fr]">
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="num text-sm font-medium">
                {fmtTime(sel.start_s)}–{fmtTime(sel.start_s + SEGMENT_S)}
              </p>
              <div className="flex items-center gap-2">
                <ClassBadge value={sel.predicted_class} />
                <span className="num text-sm">{fmtNumber(sel.health_score, 0)}/100</span>
              </div>
            </div>
            <div className="mt-4">
              <ClassBars probabilities={sel.probabilities} />
            </div>
            <Button variant="secondary" size="sm" className="mt-4" onClick={() => onPlay(sel.start_s)}>
              <Play size={14} strokeWidth={1.5} /> Play this segment
            </Button>
          </div>
          <dl className="grid grid-cols-2 gap-3 self-start">
            {INDICATORS.filter((d) => sel.indicators[d.key] !== undefined).slice(0, 6).map((d) => (
              <div key={d.key} className="rounded-md bg-bg-subtle px-3 py-2">
                <dt className="truncate text-xs text-text-muted" title={d.label}>
                  {d.label}
                </dt>
                <dd className="num text-sm">
                  {formatIndicator(d, sel.indicators[d.key])}
                  {d.unit && <span className="ml-1 text-xs text-text-faint">{d.unit}</span>}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </div>
  );
}
