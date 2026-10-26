"use client";

import Link from "next/link";
import { MapPin } from "lucide-react";
import { useMemo, useState } from "react";
import { CompareChart } from "@/components/sites/CompareChart";
import { SERIES, SHORT_LABEL, TREND_INDICATORS, headlineModel } from "@/components/sites/metrics";
import { Sparkline } from "@/components/sites/Sparkline";
import { Badge, Card, CardHeader, EmptyState, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { Segmented } from "@/components/ui/Segmented";
import { cn, fmtNumber } from "@/lib/format";
import { useCompare, useSites } from "@/lib/queries";
import type { ModelId, Site, TrendMetric } from "@/lib/types";

const MAX = 4;

function ComparePanel({ sites }: { sites: Site[] }) {
  const [selected, setSelected] = useState<string[]>(() => sites.filter((s) => headlineModel(s)).slice(0, 2).map((s) => s.id));
  const [metric, setMetric] = useState<TrendMetric>("health_score");
  const [model, setModel] = useState<ModelId>("fast");
  const compare = useCompare(selected, metric, model);

  const toggle = (id: string) =>
    setSelected((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : cur.length < MAX ? [...cur, id] : cur));

  return (
    <Card>
      <CardHeader
        title="Compare sites"
        description={`Pick up to ${MAX}. Colours follow the order you pick them in.`}
      />
      <div className="space-y-4 p-5">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Sites to compare">
          {sites.map((s) => {
            const idx = selected.indexOf(s.id);
            const on = idx >= 0;
            return (
              <button
                key={s.id}
                type="button"
                aria-pressed={on}
                disabled={!on && selected.length >= MAX}
                onClick={() => toggle(s.id)}
                className={cn(
                  "inline-flex items-center gap-2 rounded-full border px-3 py-1 text-sm transition-colors duration-150 disabled:opacity-40",
                  on ? "border-border-strong bg-bg text-text" : "border-border bg-bg-subtle text-text-muted hover:text-text",
                )}
              >
                <span aria-hidden className="h-2.5 w-2.5 rounded-full" style={{ background: on ? SERIES[idx] : "var(--border-strong)" }} />
                {s.name}
              </button>
            );
          })}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Segmented
            label="Metric"
            size="xs"
            value={metric}
            onChange={setMetric}
            options={(["health_score", ...TREND_INDICATORS] as TrendMetric[]).map((m) => ({ value: m, label: SHORT_LABEL[m] }))}
          />
          <Segmented label="Model" size="xs" value={model} onChange={setModel} options={[{ value: "fast", label: "Fast" }, { value: "full", label: "Full" }]} />
        </div>
        {!selected.length ? (
          <p className="py-8 text-center text-sm text-text-muted">Select a site to plot it.</p>
        ) : compare.data ? (
          <CompareChart data={compare.data} />
        ) : (
          <Skeleton className="h-[280px] w-full" />
        )}
        <p className="text-xs text-text-faint">
          Only analyses from the same model are compared. Level-based indicators are in uncalibrated dBFS and
          compare fairly only between sites recorded with the same hydrophone and gain.
        </p>
      </div>
    </Card>
  );
}

export default function SitesPage() {
  const sites = useSites();
  const list = useMemo(() => sites.data ?? [], [sites.data]);

  return (
    <div className="space-y-6">
      <h1 className="text-xl">Sites</h1>
      <Card>
        {sites.isLoading ? (
          <Skeleton className="m-5 h-24" />
        ) : !list.length ? (
          <EmptyState icon={<MapPin size={20} strokeWidth={1.5} />} title="No sites yet">
            Create a site when you upload a recording, and its analyses are grouped here.
          </EmptyState>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Site</Th>
                <Th className="hidden text-right sm:table-cell">Recordings</Th>
                <Th className="text-right">Latest score</Th>
                <Th>Recent</Th>
              </tr>
            </thead>
            <tbody>
              {list.map((s) => {
                const m = headlineModel(s);
                const st = m ? s.stats[m] : undefined;
                return (
                  <tr key={s.id} className="transition-colors duration-150 hover:bg-bg-subtle">
                    <Td>
                      <Link href={`/app/sites/${s.id}`} className="font-medium text-text hover:text-primary">
                        {s.name}
                      </Link>
                      {s.lat !== null && s.lon !== null && (
                        <span className="num block text-xs text-text-faint">
                          {s.lat.toFixed(3)}, {s.lon.toFixed(3)}
                        </span>
                      )}
                    </Td>
                    <Td className="num hidden text-right sm:table-cell">{s.n_recordings}</Td>
                    <Td className="text-right">
                      <span className="num">{st ? fmtNumber(st.latest, 0) : "—"}</span>
                      {m && (
                        <Badge className="ml-2" tone={m === "fast" ? "neutral" : "primary"}>
                          {m === "fast" ? "Fast" : "Full"}
                        </Badge>
                      )}
                    </Td>
                    <Td>
                      <Sparkline values={st?.recent ?? []} width={72} />
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </Card>
      {list.length > 0 && <ComparePanel sites={list} />}
    </div>
  );
}
