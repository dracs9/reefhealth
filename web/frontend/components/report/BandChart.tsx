"use client";

import { useState } from "react";
import { Bar, CartesianGrid, ComposedChart, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";
import { Table, Td, Th } from "@/components/ui/primitives";
import { fmtNumber } from "@/lib/format";
import { BAND_ORDER } from "@/lib/indicators";
import type { RangeStat } from "@/lib/types";

/**
 * Energy per frequency band (dBFS). Bars are drawn up from a common floor
 * (not from 0 dB, which would make every bar hang downward), and the typical
 * healthy median is a tick mark on each bar.
 */
/** "0.5–2 kHz" → "0.5–2k", "20–100 Hz" → "20–100": fits six bands at 390 px. */
function shortBand(b: string): string {
  return b.replace(" kHz", "k").replace(" Hz", "");
}

export function BandChart({
  bands,
  reference,
}: {
  bands: Record<string, number | null>;
  reference?: Record<string, RangeStat>;
}) {
  const [asTable, setAsTable] = useState(false);
  const rows = BAND_ORDER.filter((b) => b in bands).map((b) => ({
    band: b,
    value: bands[b],
    ref: reference?.[b]?.median ?? null,
  }));
  const all = rows.flatMap((r) => [r.value, r.ref]).filter((v): v is number => v !== null);
  const floor = Math.floor((Math.min(...all) - 6) / 10) * 10;
  const data = rows.map((r) => ({
    ...r,
    bar: r.value === null ? null : r.value - floor,
    tick: r.ref === null ? null : r.ref - floor,
  }));
  const hasRef = data.some((d) => d.tick !== null);
  const top = Math.ceil((Math.max(...all) - floor) / 10) * 10;
  const yTicks = Array.from({ length: top / 10 + 1 }, (_, i) => i * 10);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-4 text-xs text-text-muted" aria-label="Legend">
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-2.5 w-2.5 rounded-sm bg-primary" /> This recording
          </span>
          {hasRef && (
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden className="h-0.5 w-3 bg-text" /> Typical healthy median
            </span>
          )}
        </div>
        <button className="text-xs text-primary hover:text-primary-hover" onClick={() => setAsTable((t) => !t)}>
          {asTable ? "Show chart" : "Show table"}
        </button>
      </div>

      {asTable ? (
        <Table>
          <thead>
            <tr>
              <Th>Band</Th>
              <Th className="text-right">This recording (dBFS)</Th>
              {hasRef && <Th className="text-right">Healthy median</Th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.band}>
                <Td>{r.band}</Td>
                <Td className="num text-right">{r.value === null ? "above Nyquist" : fmtNumber(r.value)}</Td>
                {hasRef && <Td className="num text-right text-text-muted">{fmtNumber(r.ref)}</Td>}
              </tr>
            ))}
          </tbody>
        </Table>
      ) : (
        <div className="h-[240px]">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap="28%">
              <CartesianGrid vertical={false} stroke="var(--border)" />
              <XAxis
                dataKey="band"
                tickLine={false}
                axisLine={{ stroke: "var(--border-strong)" }}
                tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                tickFormatter={shortBand}
                interval={0}
              />
              <YAxis
                width={44}
                domain={[0, top]}
                ticks={yTicks}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "var(--text-faint)", fontFamily: "var(--font-mono)" }}
                tickFormatter={(v: number) => `${v + floor}`}
              />
              <Tooltip
                cursor={{ fill: "var(--bg-subtle)" }}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const d = payload[0].payload as (typeof data)[number];
                  return (
                    <div className="rounded-md border border-border bg-bg px-3 py-2 text-xs">
                      <p className="font-medium text-text">{d.band}</p>
                      <p className="num text-text-muted">
                        {d.value === null ? "Above Nyquist" : `${fmtNumber(d.value)} dBFS`}
                      </p>
                      {d.ref !== null && <p className="num text-text-faint">Healthy median {fmtNumber(d.ref)} dBFS</p>}
                    </div>
                  );
                }}
              />
              <Bar dataKey="bar" fill="var(--primary)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              {hasRef && (
                <Scatter
                  dataKey="tick"
                  isAnimationActive={false}
                  shape={(p: { cx?: number; cy?: number }) =>
                    p.cx === undefined || p.cy === undefined ? <g /> : (
                      <line x1={p.cx - 14} x2={p.cx + 14} y1={p.cy} y2={p.cy} stroke="var(--text)" strokeWidth={2} />
                    )
                  }
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
      <p className="mt-2 text-xs text-text-faint">
        Bands in Hz (k = kHz). dBFS: relative to the recorder&rsquo;s full scale, uncalibrated.
      </p>
    </div>
  );
}
