"use client";

import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { fmtDate } from "@/lib/format";
import type { Compare, TrendPoint } from "@/lib/types";
import { SERIES, formatMetric } from "./metrics";

type Datum = TrendPoint & { x: number; site: string };
const DAY = 86_400_000;

/**
 * Up to four sites on one chart. Series colours follow the site's position in
 * the selection (fixed order, never cycled). Each series is drawn as points
 * joined by a line, because sites are sampled at different times.
 */
export function CompareChart({ data }: { data: Compare }) {
  const series = data.series.map((s, i) => ({
    ...s,
    color: SERIES[i],
    rows: s.points.map((p) => ({ ...p, x: Date.parse(p.t), site: s.name })) as Datum[],
  }));
  const xs = series.flatMap((s) => s.rows.map((r) => r.x));
  if (!xs.length) {
    return <p className="py-10 text-center text-sm text-text-muted">No analyses for these sites with this model yet.</p>;
  }
  let [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  if (x0 === x1) [x0, x1] = [x0 - DAY, x1 + DAY];
  const spanDays = (x1 - x0) / DAY;
  const isScore = data.metric === "health_score";

  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-4 text-xs text-text-muted" aria-label="Legend">
        {series.map((s) => (
          <span key={s.site_id} className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-0.5 w-4 rounded-full" style={{ background: s.color }} />
            {s.name}
            <span className="num text-text-faint">{s.rows.length}</span>
          </span>
        ))}
      </div>
      <div className="h-[280px]">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 8, right: 28, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="x"
              type="number"
              scale="time"
              domain={[x0, x1]}
              tickFormatter={(v: number) =>
                new Date(v).toLocaleDateString("en-GB", spanDays > 400 ? { month: "short", year: "2-digit" } : { day: "numeric", month: "short" })
              }
              tickLine={false}
              axisLine={{ stroke: "var(--border-strong)" }}
              tick={{ fontSize: 11, fill: "var(--text-muted)" }}
              minTickGap={24}
            />
            <YAxis
              dataKey="value"
              type="number"
              width={44}
              domain={isScore ? [0, 100] : ["auto", "auto"]}
              ticks={isScore ? [0, 25, 50, 75, 100] : undefined}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 11, fill: "var(--text-faint)", fontFamily: "var(--font-mono)" }}
              tickFormatter={(v: number) => formatMetric(data.metric, v).replace(/ (dBFS|Hz|%)$/, "")}
            />
            <Tooltip
              cursor={{ strokeDasharray: "3 3", stroke: "var(--border-strong)" }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const d = payload[0].payload as Datum;
                return (
                  <div className="rounded-md border border-border bg-bg px-3 py-2 text-xs">
                    <p className="font-medium text-text">{d.site}</p>
                    <p className="text-text-muted">
                      {fmtDate(d.t)}
                      {d.t_source === "created_at" && " (upload date)"}
                    </p>
                    <p className="num mt-0.5 text-text">{formatMetric(data.metric, d.value)}</p>
                  </div>
                );
              }}
            />
            {series.map((s) => (
              <Scatter
                key={s.site_id}
                name={s.name}
                data={s.rows}
                fill={s.color}
                line={{ stroke: s.color, strokeWidth: 2 }}
                isAnimationActive={false}
                shape={(p: { cx?: number; cy?: number }) =>
                  p.cx === undefined || p.cy === undefined ? <g /> : (
                    <circle cx={p.cx} cy={p.cy} r={4} fill={s.color} stroke="var(--bg)" strokeWidth={2} />
                  )
                }
              />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
