"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { classVar } from "@/lib/format";
import { CLASSES, type MonthlyCounts } from "@/lib/types";

function monthLabel(m: string) {
  const [y, mo] = m.split("-").map(Number);
  return new Date(Date.UTC(y, mo - 1, 1)).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
}

/** Predicted class per recording, counted by month (stacked; 2 px surface gaps between segments). */
export function ClassMonthChart({ monthly }: { monthly: MonthlyCounts[] }) {
  // Stack bottom → top in CLASSES order: Healthy, Restored, Degraded.
  const order = CLASSES;
  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-4 text-xs text-text-muted" aria-label="Legend">
        {order.map((c) => (
          <span key={c} className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-2.5 w-2.5 rounded-sm" style={{ background: classVar[c] }} />
            {c}
          </span>
        ))}
      </div>
      <div className="h-[220px]">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={monthly} margin={{ top: 4, right: 8, bottom: 0, left: 0 }} barCategoryGap="30%">
            <CartesianGrid vertical={false} stroke="var(--border)" />
            <XAxis dataKey="month" tickFormatter={monthLabel} tickLine={false} axisLine={{ stroke: "var(--border-strong)" }} tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
            <YAxis width={32} allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "var(--text-faint)", fontFamily: "var(--font-mono)" }} />
            <Tooltip
              cursor={{ fill: "var(--bg-subtle)" }}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const m = payload[0].payload as MonthlyCounts;
                return (
                  <div className="rounded-md border border-border bg-bg px-3 py-2 text-xs">
                    <p className="font-medium text-text">{monthLabel(String(label))}</p>
                    {order.map((c) => (
                      <p key={c} className="mt-0.5 flex items-center gap-1.5 text-text-muted">
                        <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: classVar[c] }} />
                        {c} <span className="num ml-auto pl-3 text-text">{m[c]}</span>
                      </p>
                    ))}
                  </div>
                );
              }}
            />
            {order.map((c, i) => (
              <Bar
                key={c}
                dataKey={c}
                stackId="classes"
                fill={classVar[c]}
                stroke="var(--bg)"
                strokeWidth={2}
                radius={i === order.length - 1 ? [4, 4, 0, 0] : 0}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
