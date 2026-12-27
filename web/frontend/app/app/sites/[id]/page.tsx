"use client";
import { useParams } from "next/navigation";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { StatusBadge } from "@/components/report/StatusBadge";
import { ClassMonthChart } from "@/components/sites/ClassMonthChart";
import { RANGES, SHORT_LABEL, TREND_INDICATORS, headlineModel, metricDef, rangeFrom, type RangeKey } from "@/components/sites/metrics";
import { EditSiteDialog } from "@/components/sites/SiteForm";
import { TrendChart } from "@/components/sites/TrendChart";
import { Button } from "@/components/ui/Button";
import { Alert, Card, CardHeader, ClassBadge, EmptyState, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { Dialog } from "@/components/ui/radix";
import { Segmented } from "@/components/ui/Segmented";
import { api, ApiError } from "@/lib/api";
import { fmtDate, fmtNumber } from "@/lib/format";
import { keys, useAnalyses, useSite, useTrends } from "@/lib/queries";
import type { ModelId, TrendMetric } from "@/lib/types";

const SiteMap = dynamic(() => import("@/components/sites/SiteMap"), {
  ssr: false,
  loading: () => <Skeleton className="h-full w-full" />,
});

const CAVEAT =
  "Each point is one recording. Single recordings vary with time of day, moon phase and season, so read the " +
  "trend, not individual points. Level-based indicators are uncalibrated dBFS: compare only recordings made " +
  "with the same hydrophone and gain. Health scores are experimental estimates.";

export default function SitePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const site = useSite(params.id);
  const analyses = useAnalyses(params.id);

  const [model, setModel] = useState<ModelId | null>(null);
  const [range, setRange] = useState<RangeKey>("all");
  const [from, setFrom] = useState<string | undefined>(undefined);
  const [indicator, setIndicator] = useState<TrendMetric>("aci");
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const s = site.data;
  const activeModel: ModelId = model ?? (s ? headlineModel(s) ?? "fast" : "fast");
  const score = useTrends(params.id, "health_score", activeModel, from);
  const ind = useTrends(params.id, indicator, activeModel, from);

  if (site.isLoading) return <Skeleton className="h-64 w-full" />;
  if (site.error || !s) {
    return (
      <Alert tone="noisy" title="Site not found">
        {site.error instanceof ApiError && site.error.status === 404
          ? "It may have been deleted, or it belongs to another account."
          : "The site could not be loaded."}
      </Alert>
    );
  }

  const nPoints = score.data?.points.length ?? 0;
  const pickRange = (r: RangeKey) => {
    setRange(r);
    setFrom(rangeFrom(r));
  };

  return (
    <div className="space-y-6">
      <header>
        <Link href="/app/sites" className="inline-flex items-center gap-1.5 text-sm text-text-muted hover:text-text">
          <ArrowLeft size={16} strokeWidth={1.5} /> Sites
        </Link>
        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-xl">{s.name}</h1>
            {s.description && <p className="mt-1 max-w-prose text-sm text-text-muted">{s.description}</p>}
            <p className="mt-1 text-sm text-text-muted">
              <span className="num">{s.n_recordings}</span> recording{s.n_recordings === 1 ? "" : "s"}
              {s.lat !== null && s.lon !== null && (
                <span className="num">
                  {" "}
                  · {s.lat.toFixed(4)}, {s.lon.toFixed(4)}
                </span>
              )}
            </p>
          </div>
          <div className="flex gap-2">
            <Button variant="secondary" size="sm" onClick={() => setEditing(true)}>
              <Pencil size={16} strokeWidth={1.5} /> Edit
            </Button>
            <Button variant="danger" size="sm" onClick={() => setConfirmDelete(true)}>
              <Trash2 size={16} strokeWidth={1.5} /> Delete
            </Button>
          </div>
        </div>
      </header>

      {/* Filters: one row above the charts */}
      <div className="flex flex-wrap items-center gap-3">
        <Segmented
          label="Model"
          value={activeModel}
          onChange={(m) => setModel(m)}
          options={[
            { value: "fast", label: `Fast · ${s.stats.fast?.n ?? 0}`, disabled: !s.stats.fast },
            { value: "full", label: `Full · ${s.stats.full?.n ?? 0}`, disabled: !s.stats.full },
          ]}
        />
        <Segmented label="Time range" value={range} onChange={pickRange} options={RANGES.map((r) => ({ value: r.value, label: r.label }))} />
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader
            title="Health Score over time"
            description={`${activeModel === "fast" ? "Fast model (heuristic, not validated)" : "Full model (experimental)"} · ${nPoints} recording${nPoints === 1 ? "" : "s"}`}
          />
          <div className="p-5">
            {nPoints ? (
              <TrendChart points={score.data!.points} metric="health_score" />
            ) : (
              <p className="py-16 text-center text-sm text-text-muted">No analyses in this range.</p>
            )}
            {activeModel === "full" && score.data?.points.some((p) => p.in_domain === false) && (
              <p className="mt-3 text-xs text-text-muted">
                Hollow points: inputs were outside the health model&rsquo;s training range, so those scores are not
                meaningful.
              </p>
            )}
          </div>
        </Card>

        <Card className="flex flex-col">
          <CardHeader title="Location" />
          <div className="m-5 min-h-[220px] flex-1 overflow-hidden rounded-md border border-border">
            {s.lat !== null && s.lon !== null ? (
              <SiteMap lat={s.lat} lon={s.lon} name={s.name} />
            ) : (
              <EmptyState title="No coordinates">
                <button className="text-primary hover:text-primary-hover" onClick={() => setEditing(true)}>
                  Add latitude and longitude
                </button>{" "}
                to show a map.
              </EmptyState>
            )}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Acoustic indicator" description={metricDef(indicator).label} />
          <div className="space-y-4 p-5">
            <Segmented
              label="Indicator"
              size="xs"
              value={indicator}
              onChange={setIndicator}
              options={TREND_INDICATORS.map((m) => ({ value: m, label: SHORT_LABEL[m] }))}
            />
            {ind.data?.points.length ? (
              <TrendChart points={ind.data.points} metric={indicator} height={220} />
            ) : (
              <p className="py-16 text-center text-sm text-text-muted">No values in this range.</p>
            )}
          </div>
        </Card>
        <Card>
          <CardHeader title="Condition by month" description="Predicted class per recording" />
          <div className="p-5">
            {score.data?.monthly.length ? (
              <ClassMonthChart monthly={score.data.monthly} />
            ) : (
              <p className="py-16 text-center text-sm text-text-muted">No analyses in this range.</p>
            )}
          </div>
        </Card>
      </div>

      <p className="max-w-prose text-xs leading-relaxed text-text-faint">{CAVEAT}</p>

      <Card>
        <CardHeader title="Recordings" />
        <div className="mt-3">
          {analyses.data?.items.length ? (
            <Table>
              <thead>
                <tr>
                  <Th>Recording</Th>
                  <Th className="hidden sm:table-cell">Recorded</Th>
                  <Th>Condition</Th>
                  <Th className="text-right">Score</Th>
                </tr>
              </thead>
              <tbody>
                {analyses.data.items.map((a) => (
                  <tr key={a.id} className="transition-colors duration-150 hover:bg-bg-subtle">
                    <Td className="max-w-[150px] sm:max-w-[240px]">
                      <Link href={`/app/analyses/${a.id}`} className="block truncate font-medium text-text hover:text-primary">
                        {a.filename}
                      </Link>
                      <span className="text-xs text-text-faint">{a.model === "full" ? "Full" : "Fast"}</span>
                    </Td>
                    <Td className="hidden text-text-muted sm:table-cell">{fmtDate(a.recorded_at)}</Td>
                    <Td>{a.status === "done" && a.predicted_class ? <ClassBadge value={a.predicted_class} /> : <StatusBadge status={a.status} stage={a.stage} />}</Td>
                    <Td className="num text-right">{a.status === "done" ? fmtNumber(a.health_score, 0) : "—"}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          ) : (
            <p className="px-5 pb-6 text-sm text-text-muted">No recordings at this site yet.</p>
          )}
        </div>
      </Card>

      {editing && (
        <EditSiteDialog
          site={s}
          open={editing}
          onOpenChange={setEditing}
          onSaved={() => {
            qc.invalidateQueries({ queryKey: keys.sites });
          }}
        />
      )}
      <Dialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={`Delete “${s.name}”?`}
        description="The site is removed. Its recordings and analyses are kept, without a site."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmDelete(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              onClick={async () => {
                try {
                  await api(`/sites/${s.id}`, { method: "DELETE" });
                  qc.invalidateQueries({ queryKey: keys.sites });
                  qc.invalidateQueries({ queryKey: ["analyses"] });
                  router.replace("/app/sites");
                } catch (e) {
                  setDeleteError(e instanceof ApiError ? e.message : "Delete failed.");
                }
              }}
            >
              Delete site
            </Button>
          </>
        }
      >
        {deleteError && <Alert tone="noisy">{deleteError}</Alert>}
      </Dialog>
    </div>
  );
}
