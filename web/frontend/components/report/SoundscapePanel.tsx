import { Badge } from "@/components/ui/primitives";
import { fmtNumber, soundLabel } from "@/lib/format";
import type { Soundscape } from "@/lib/types";

export function SoundscapePanel({ soundscape }: { soundscape: Soundscape | null }) {
  if (!soundscape) {
    return (
      <div className="rounded-md bg-bg-subtle p-4 text-sm text-text-muted">
        The sound-event profile needs the <strong className="font-medium text-text">Full</strong> model, which runs
        the validated ReefSet detector on SurfPerch embeddings. Fast analyses use acoustic indices only.
      </div>
    );
  }
  const top = soundscape.top_sounds.slice(0, 6);
  const max = Math.max(...top.map((s) => s.p), 0.01);
  return (
    <div>
      <Badge tone="healthy">Validated detector · 0.85 balanced accuracy</Badge>
      <dl className="mt-4 grid grid-cols-2 gap-3">
        <div className="rounded-md bg-bg-subtle px-3 py-2.5">
          <dt className="text-xs text-text-muted">Biophony</dt>
          <dd className="num text-lg">{fmtNumber(soundscape.biophony_fraction * 100, 0)}%</dd>
        </div>
        <div className="rounded-md bg-bg-subtle px-3 py-2.5">
          <dt className="text-xs text-text-muted">Anthropogenic</dt>
          <dd className="num text-lg">{fmtNumber(soundscape.anthropogenic_fraction * 100, 0)}%</dd>
        </div>
      </dl>
      <p className="mt-5 text-xs font-medium uppercase tracking-wide text-text-faint">Most likely sounds</p>
      <ul className="mt-2 space-y-2">
        {top.map((s) => (
          <li key={s.label} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1">
            <span className="truncate text-sm">{soundLabel(s.label)}</span>
            <span className="num text-xs text-text-muted">{fmtNumber(s.p * 100, 0)}%</span>
            <span className="col-span-2 h-1.5 overflow-hidden rounded-full bg-bg-subtle" aria-hidden>
              <span className="block h-full rounded-full bg-primary" style={{ width: `${(s.p / max) * 100}%` }} />
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-text-faint">Mean detector probability across 5-second segments.</p>
    </div>
  );
}
