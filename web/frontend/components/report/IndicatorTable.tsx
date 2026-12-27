import { Info } from "lucide-react";
import { Table, Td, Th } from "@/components/ui/primitives";
import { Tooltip } from "@/components/ui/radix";
import { INDICATORS, formatIndicator } from "@/lib/indicators";
import type { Indicators, ReferenceRanges } from "@/lib/types";

function position(v: number, lo: number, hi: number): string {
  if (v < lo) return "below";
  if (v > hi) return "above";
  return "within";
}

export function IndicatorTable({
  indicators,
  reference,
  model,
}: {
  indicators: Indicators;
  reference: ReferenceRanges;
  model: "fast" | "full";
}) {
  const refs = reference.indicators ?? {};
  const rows = INDICATORS.filter((d) => indicators[d.key] !== undefined && indicators[d.key] !== null);
  return (
    <div>
      <Table>
        <thead>
          <tr>
            <Th>Indicator</Th>
            <Th className="text-right">Value</Th>
            <Th className="hidden text-right sm:table-cell">Typical healthy range</Th>
          </tr>
        </thead>
        <tbody>
          {rows.map((d) => {
            const v = indicators[d.key] as number;
            const r = refs[d.key];
            const help =
              d.key === "boat_noise_fraction"
                ? model === "full"
                  ? "Mean detector probability on anthropogenic sounds (boat engine, mechanical, blast), from the validated ReefSet probe."
                  : "Fast model proxy: share of band energy below 2 kHz. Also rises with fish choruses and waves; use the Full model for an actual boat-noise detection."
                : d.help;
            return (
              <tr key={d.key}>
                <Td>
                  <span className="inline-flex items-center gap-1.5">
                    {d.label}
                    <Tooltip content={help}>
                      <button type="button" className="text-text-faint hover:text-text" aria-label={`About ${d.label}`}>
                        <Info size={14} strokeWidth={1.5} />
                      </button>
                    </Tooltip>
                  </span>
                  {d.key === "boat_noise_fraction" && (
                    <span className="block text-xs text-text-faint">
                      {model === "full" ? "Sound-event detector" : "Energy proxy, not a detection"}
                    </span>
                  )}
                </Td>
                <Td className="num whitespace-nowrap text-right">
                  {formatIndicator(d, v)}
                  {d.unit && <span className="ml-1 text-xs text-text-faint">{d.unit}</span>}
                </Td>
                <Td className="num hidden whitespace-nowrap text-right text-text-muted sm:table-cell">
                  {r ? (
                    <>
                      {formatIndicator(d, r.p25)} to {formatIndicator(d, r.p75)}
                      <span className="ml-2 font-sans text-xs text-text-faint">{position(v, r.p25, r.p75)}</span>
                    </>
                  ) : (
                    <Tooltip content="No reference range is available for this indicator.">
                      <span>—</span>
                    </Tooltip>
                  )}
                </Td>
              </tr>
            );
          })}
        </tbody>
      </Table>
      {reference.n_recordings ? (
        <p className="mt-3 px-1 text-xs leading-relaxed text-text-faint">
          Range = interquartile range of {reference.n_recordings} recordings from {reference.n_plots} healthy plots
          ({reference.label}). {reference.note}
        </p>
      ) : null}
    </div>
  );
}
