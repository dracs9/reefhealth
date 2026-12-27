/** Reef-condition visuals: semicircular Health Score gauge and class probability bars. */
import { classVar, fmtNumber } from "@/lib/format";
import { CLASSES, type ReefClass } from "@/lib/types";

export function HealthGauge({ score, cls }: { score: number; cls: ReefClass }) {
  // Semicircle from 180° to 0°; r=80 in a 200×110 box.
  const r = 80;
  const cx = 100;
  const cy = 96;
  const frac = Math.min(Math.max(score / 100, 0), 1);
  const angle = Math.PI * (1 - frac);
  const x = cx + r * Math.cos(angle);
  const y = cy - r * Math.sin(angle);
  const track = `M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`;
  const value = `M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${x.toFixed(2)} ${y.toFixed(2)}`;
  return (
    <figure className="relative mx-auto w-full max-w-[240px]" role="img" aria-label={`Health Score ${Math.round(score)} out of 100`}>
      <svg viewBox="0 0 200 110" className="w-full">
        <path d={track} fill="none" stroke="var(--border)" strokeWidth={12} strokeLinecap="round" />
        {frac > 0.005 && (
          <path d={value} fill="none" stroke={classVar[cls]} strokeWidth={12} strokeLinecap="round" />
        )}
      </svg>
      <figcaption className="absolute inset-x-0 bottom-0 text-center">
        <span className="num text-[40px] font-medium leading-none text-text">{fmtNumber(score, 0)}</span>
        <span className="num ml-1 text-sm text-text-faint">/100</span>
      </figcaption>
    </figure>
  );
}

export function ClassBars({ probabilities }: { probabilities: Record<ReefClass, number> }) {
  return (
    <dl className="space-y-2.5">
      {CLASSES.map((c) => {
        const p = probabilities[c] ?? 0;
        return (
          <div key={c} className="grid grid-cols-[84px_1fr_48px] items-center gap-3">
            <dt className="flex items-center gap-2 text-sm text-text">
              <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: classVar[c] }} />
              {c}
            </dt>
            <div className="h-2 overflow-hidden rounded-full bg-bg-subtle" aria-hidden>
              <div className="h-full rounded-full" style={{ width: `${p * 100}%`, background: classVar[c] }} />
            </div>
            <dd className="num text-right text-sm text-text-muted">{fmtNumber(p * 100, 0)}%</dd>
          </div>
        );
      })}
    </dl>
  );
}

/** A plain-language read of how decisive the probabilities are. */
export function confidenceLine(probabilities: Record<ReefClass, number>): string {
  const sorted = [...CLASSES].sort((a, b) => (probabilities[b] ?? 0) - (probabilities[a] ?? 0));
  const top = probabilities[sorted[0]] ?? 0;
  const margin = top - (probabilities[sorted[1]] ?? 0);
  const word = top >= 0.7 && margin >= 0.3 ? "Clear" : top >= 0.5 && margin >= 0.15 ? "Moderate" : "Low";
  return `${word} separation: ${sorted[0]} at ${Math.round(top * 100)}%, ${Math.round(margin * 100)} points ahead of ${sorted[1]}.`;
}
