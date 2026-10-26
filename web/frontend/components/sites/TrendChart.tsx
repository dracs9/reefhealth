"use client";

import { useRouter } from "next/navigation";
import { CartesianGrid, ComposedChart, Line, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";
import { classVar, fmtDate } from "@/lib/format";
import type { TrendMetric, TrendPoint } from "@/lib/types";
import { formatMetric } from "./metrics";

type Datum = TrendPoint & { x: number };

const DAY = 86_400_000;

function dateTick(ms: number, spanDays: number) {
  const d = new Date(ms);
  return spanDays > 400
    ? d.toLocaleDateString("en-GB", { month: "short", year: "2-digit" })
    : d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

/** Mean value per calendar day (UTC), so same-day recordings don't zig-zag the line. */
function dailyMeans(data: Datum[]): { x: number; value: number }[] {
  const days = new Map<number, Datum[]>();
  for (const d of data) {
    const day = Math.floor(d.x / DAY);
    days.set(day, [...(days.get(day) ?? []), d]);
  }
  // Each mean sits at the mean time of its own points, so it lines up with the dots.
  const mean = (v: number[]) => v.reduce((s, n) => s + n, 0) / v.length;
  return [...days.values()]
    .map((ds) => ({ x: mean(ds.map((d) => d.x)), value: mean(ds.map((d) => d.value)) }))
    .sort((a, b) => a.x - b.x);
}

/**
 * One metric over time for one site and one model. Each recording is a dot
 * (click to open its report); the line joins daily means. Hollow dots: the
 * health model's inputs were outside its training range.
 */
export function TrendChart({ points, metric, height = 260 }: { points: TrendPoint[]; metric: TrendMetric; height?: number }) {
  const router = useRouter();
  const data: Datum[] = points.map((p) => ({ ...p, x: Date.parse(p.t) }));
  const means = dailyMeans(data);
  const xs = data.map((d) => d.x);
  let [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  if (x1 - x0 < 2 * DAY) [x0, x1] = [x0 - DAY, x1 + DAY];
  const spanDays = (x1 - x0) / DAY;
  const isScore = metric === "health_score";
  const sameDay = means.length < data.length;

  return (
    <div>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart margin={{ top: 8, right: 28, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="x"
              type="number"
              scale="time"
              domain={[x0, x1]}
              tickFormatter={(v: number) => dateTick(v, spanDays)}
              tickLine={false}
              axisLine={{ stroke: "var(--border-strong)" }}
              tick={{ fontSize: 11, fill: "var(--text-muted)" }}
              minTickGap={32}
              allowDuplicatedCategory={false}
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
              tickFormatter={(v: number) => formatMetric(metric, v).replace(/ (dBFS|Hz|%)$/, "")}
            />
            <Tooltip
              shared={false}
              cursor={{ stroke: "var(--border-strong)", strokeWidth: 1 }}
              content={({ active, payload }) => {
                const d = payload?.[0]?.payload as Datum | undefined;
                if (!active || !d || !("analysis_id" in d)) return null;
                return (
                  <div className="max-w-[240px] rounded-md border border-border bg-bg px-3 py-2 text-xs">
                    <p className="font-medium text-text">
                      {fmtDate(d.t)}
                      {d.t_source === "created_at" && <span className="font-normal text-text-faint"> (upload date)</span>}
                    </p>
                    <p className="num mt-0.5 text-text">{formatMetric(metric, d.value)}</p>
                    <p className="mt-0.5 flex items-center gap-1.5 text-text-muted">
                      <span aria-hidden className="h-2 w-2 shrink-0 rounded-full" style={{ background: classVar[d.predicted_class] }} />
                      {d.predicted_class} · <span className="truncate">{d.filename}</span>
                    </p>
                    {d.in_domain === false && (
                      <p className="mt-1 text-degraded">Outside the health model&rsquo;s training range</p>
                    )}
                    <p className="mt-1 text-text-faint">Click to open the report</p>
                  </div>
                );
              }}
            />
            <Line
              data={means}
              dataKey="value"
              type="linear"
              stroke="var(--primary)"
              strokeWidth={2}
              dot={false}
              activeDot={false}
              isAnimationActive={false}
            />
            <Scatter
              data={data}
              isAnimationActive={false}
              onClick={(d: { payload?: Datum }) => d.payload && router.push(`/app/analyses/${d.payload.analysis_id}`)}
              shape={(p: { cx?: number; cy?: number; payload?: Datum }) => {
                if (p.cx === undefined || p.cy === undefined || !p.payload) return <g />;
                const hollow = p.payload.in_domain === false;
                return (
                  <circle
                    cx={p.cx}
                    cy={p.cy}
                    r={4.5}
                    fill={hollow ? "var(--bg)" : "var(--primary)"}
                    stroke={hollow ? "var(--primary)" : "var(--bg)"}
                    strokeWidth={2}
                    style={{ cursor: "pointer" }}
                  />
                );
              }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {sameDay && (
        <p className="mt-2 text-xs text-text-faint">Dots are recordings; the line joins daily means.</p>
      )}
    </div>
  );
}
