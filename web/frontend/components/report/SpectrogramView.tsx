"use client";

import { Pause, Play, ZoomOut } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/primitives";
import { fmtTime } from "@/lib/format";
import type { SpectrogramMeta } from "@/lib/types";

/** Inverse of librosa's default (Slaney) mel scale, which the backend's ticks use. */
function melToHz(mel: number): number {
  const fSp = 200 / 3;
  const minLogHz = 1000;
  const minLogMel = minLogHz / fSp;
  const logstep = Math.log(6.4) / 27;
  return mel < minLogMel ? mel * fSp : minLogHz * Math.exp(logstep * (mel - minLogMel));
}
function hzToMel(hz: number): number {
  const fSp = 200 / 3;
  const minLogMel = 1000 / fSp;
  return hz < 1000 ? hz / fSp : minLogMel + Math.log(hz / 1000) / (Math.log(6.4) / 27);
}

function niceStep(span: number): number {
  const steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600];
  return steps.find((s) => span / s <= 8) ?? 7200;
}

export interface SeekRequest {
  t: number;
  play?: boolean;
  nonce: number;
}

export function SpectrogramView({
  sourceKey,
  loadSpectrogram,
  loadAudioUrl,
  meta,
  highlight,
  seek,
  onTimeClick,
}: {
  /** Changes when the underlying report changes; reloads image and audio. */
  sourceKey: string;
  /** Resolve to an image URL (object URL or plain URL). */
  loadSpectrogram: () => Promise<string>;
  /** Resolve to a playable (presigned) audio URL. */
  loadAudioUrl: () => Promise<string>;
  meta: SpectrogramMeta;
  /** Optional [start, end] seconds to shade, e.g. the selected segment. */
  highlight?: [number, number] | null;
  seek?: SeekRequest | null;
  onTimeClick?: (t: number) => void;
}) {
  const duration = meta.duration_s;
  const [img, setImg] = useState<string | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [range, setRange] = useState<[number, number]>([0, duration]);
  const [drag, setDrag] = useState<{ x0: number; x1: number } | null>(null);
  const [hover, setHover] = useState<{ x: number; y: number; t: number; hz: number } | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const plot = useRef<HTMLDivElement>(null);
  const audio = useRef<HTMLAudioElement>(null);

  useEffect(() => {
    let url: string | null = null;
    loadSpectrogram()
      .then((u) => {
        url = u;
        setImg(u);
      })
      .catch(() => setError("The spectrogram could not be loaded."));
    loadAudioUrl()
      .then(setAudioUrl)
      .catch(() => setAudioUrl(null));
    return () => {
      if (url?.startsWith("blob:")) URL.revokeObjectURL(url);
    };
    // The loaders are recreated on every render; sourceKey is the real identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceKey]);

  // Smooth cursor while playing (timeupdate fires only ~4×/s).
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    const tick = () => {
      if (audio.current) setTime(audio.current.currentTime);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing]);

  const seekTo = useCallback(
    (t: number, play = false) => {
      const a = audio.current;
      const clamped = Math.min(Math.max(t, 0), duration);
      setTime(clamped);
      if (!a) return;
      a.currentTime = clamped;
      if (play) a.play().catch(() => undefined);
      // Keep the cursor visible when zoomed.
      setRange((r) => (clamped < r[0] || clamped > r[1] ? [Math.max(0, clamped - (r[1] - r[0]) / 4), Math.min(duration, clamped + ((r[1] - r[0]) * 3) / 4)] : r));
    },
    [duration],
  );

  useEffect(() => {
    if (seek) seekTo(seek.t, seek.play);
  }, [seek, seekTo]);

  const [t0, t1] = range;
  const span = t1 - t0;
  const toFrac = (t: number) => (t - t0) / span;
  const xToTime = (x: number, w: number) => t0 + (x / w) * span;
  const melMax = hzToMel(meta.fmax_hz);

  function localX(e: React.PointerEvent) {
    const rect = plot.current!.getBoundingClientRect();
    return { x: Math.min(Math.max(e.clientX - rect.left, 0), rect.width), y: e.clientY - rect.top, w: rect.width, h: rect.height };
  }

  // Keep tick labels at least ~9% of the height apart and clear of the time axis.
  const freqTicks = [...meta.freq_ticks]
    .sort((a, b) => a.y_frac - b.y_frac)
    .filter((tk) => tk.y_frac <= 0.9)
    .reduce<typeof meta.freq_ticks>((kept, tk) => {
      if (!kept.length || tk.y_frac - kept[kept.length - 1].y_frac >= 0.09) kept.push(tk);
      return kept;
    }, []);

  const step = niceStep(span);
  const ticks: number[] = [];
  for (let t = Math.ceil(t0 / step) * step; t <= t1 + 1e-6; t += step) ticks.push(t);

  return (
    <div>
      <div className="flex">
        {/* Frequency axis */}
        <div className="relative w-12 shrink-0" aria-hidden>
          {freqTicks.map((tk) => (
            <span key={tk.khz} className="num absolute right-2 -translate-y-1/2 text-[11px] text-text-faint" style={{ top: `${tk.y_frac * 100}%` }}>
              {tk.khz < 1 ? tk.khz : Math.round(tk.khz)}
            </span>
          ))}
        </div>

        <div className="min-w-0 flex-1">
          <div
            ref={plot}
            className="relative h-[220px] cursor-crosshair touch-none select-none overflow-hidden rounded-md border border-border bg-bg-subtle sm:h-[260px]"
            onPointerDown={(e) => {
              const { x } = localX(e);
              (e.target as Element).setPointerCapture?.(e.pointerId);
              setDrag({ x0: x, x1: x });
            }}
            onPointerMove={(e) => {
              const { x, y, w, h } = localX(e);
              if (drag) setDrag({ ...drag, x1: x });
              const yf = Math.min(Math.max(y / h, 0), 1);
              setHover({ x, y, t: xToTime(x, w), hz: melToHz((1 - yf) * melMax) });
            }}
            onPointerLeave={() => setHover(null)}
            onPointerUp={(e) => {
              if (!drag) return;
              const { w } = localX(e);
              const a = Math.min(drag.x0, drag.x1);
              const b = Math.max(drag.x0, drag.x1);
              setDrag(null);
              if (b - a > 6) {
                const na = xToTime(a, w);
                const nb = xToTime(b, w);
                if (nb - na >= 1) setRange([na, nb]);
              } else {
                const t = xToTime(drag.x0, w);
                seekTo(t);
                onTimeClick?.(t);
              }
            }}
            role="img"
            aria-label={`Mel spectrogram, ${Math.round(duration)} seconds, 0 to ${Math.round(meta.fmax_hz / 1000)} kHz. Drag to zoom, click to move the playback cursor.`}
          >
            {img ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={img}
                alt=""
                draggable={false}
                className="fade-in absolute inset-y-0 h-full max-w-none"
                style={{ width: `${(duration / span) * 100}%`, left: `${(-t0 / span) * 100}%`, imageRendering: span < duration / 4 ? "pixelated" : "auto" }}
              />
            ) : error ? (
              <p className="p-4 text-sm text-noisy">{error}</p>
            ) : (
              <Skeleton className="h-full w-full" />
            )}

            {highlight && highlight[1] > t0 && highlight[0] < t1 && (
              <div
                className="pointer-events-none absolute inset-y-0 border-x border-primary bg-[rgba(20,120,184,0.10)]"
                style={{ left: `${Math.max(toFrac(highlight[0]), 0) * 100}%`, width: `${(Math.min(toFrac(highlight[1]), 1) - Math.max(toFrac(highlight[0]), 0)) * 100}%` }}
              />
            )}
            {drag && Math.abs(drag.x1 - drag.x0) > 2 && (
              <div className="pointer-events-none absolute inset-y-0 border-x border-primary bg-[rgba(20,120,184,0.16)]" style={{ left: Math.min(drag.x0, drag.x1), width: Math.abs(drag.x1 - drag.x0) }} />
            )}
            {time >= t0 && time <= t1 && (
              <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-text" style={{ left: `calc(${toFrac(time) * 100}% - 1px)` }} />
            )}
            {hover && !drag && (
              <>
                <div className="pointer-events-none absolute inset-y-0 w-px bg-[rgba(14,36,51,0.35)]" style={{ left: hover.x }} />
                <div
                  className="num pointer-events-none absolute z-10 rounded-md border border-border bg-bg px-2 py-1 text-[11px] text-text"
                  style={{ left: Math.min(hover.x + 10, (plot.current?.clientWidth ?? 0) - 130), top: Math.max(hover.y - 34, 4) }}
                >
                  {fmtTime(hover.t)} · {hover.hz >= 1000 ? `${(hover.hz / 1000).toFixed(1)} kHz` : `${Math.round(hover.hz)} Hz`}
                </div>
              </>
            )}
          </div>

          {/* Time axis */}
          <div className="relative mt-1 h-5" aria-hidden>
            {ticks.map((t) => (
              <span key={t} className="num absolute -translate-x-1/2 text-[11px] text-text-faint" style={{ left: `${toFrac(t) * 100}%` }}>
                {step < 1 ? t.toFixed(1) : fmtTime(t)}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 pl-12">
        <div className="flex items-center gap-3">
          <Button
            variant="secondary"
            size="sm"
            disabled={!audioUrl}
            onClick={() => {
              const a = audio.current;
              if (!a) return;
              if (a.paused) a.play().catch(() => undefined);
              else a.pause();
            }}
            aria-label={playing ? "Pause" : "Play"}
          >
            {playing ? <Pause size={16} strokeWidth={1.5} /> : <Play size={16} strokeWidth={1.5} />}
            {playing ? "Pause" : "Play"}
          </Button>
          <span className="num text-sm text-text-muted">
            {fmtTime(time)} / {fmtTime(duration)}
          </span>
        </div>
        <div className="flex items-center gap-3 text-xs text-text-faint">
          <span>Frequency (kHz, mel scale) · Time (min:s)</span>
          {span < duration - 0.01 && (
            <Button variant="ghost" size="sm" onClick={() => setRange([0, duration])}>
              <ZoomOut size={16} strokeWidth={1.5} /> Reset zoom
            </Button>
          )}
        </div>
      </div>

      {audioUrl && (
        <audio
          ref={audio}
          src={audioUrl}
          preload="metadata"
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onEnded={() => setPlaying(false)}
          onTimeUpdate={(e) => !playing && setTime(e.currentTarget.currentTime)}
          className="hidden"
        />
      )}
    </div>
  );
}
