"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AudioLines, Plus } from "lucide-react";
import { Suspense, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, LinkButton } from "@/components/ui/Button";
import { Alert, Badge, Card, CardHeader, ClassBadge, EmptyState, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { headlineModel } from "@/components/sites/metrics";
import { Sparkline } from "@/components/sites/Sparkline";
import { StatusBadge } from "@/components/report/StatusBadge";
import { api, ApiError } from "@/lib/api";
import { fmtDate, fmtNumber } from "@/lib/format";
import { useAnalyses, useSites } from "@/lib/queries";

function TrySample() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sample = useQuery({
    queryKey: ["sample-available"],
    queryFn: () => api<{ available: boolean }>("/analyses/sample"),
    staleTime: Infinity,
  });
  if (!sample.data?.available) return null;
  return (
    <>
      <Button
        variant="secondary"
        loading={busy}
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            const r = await api<{ id: string }>("/analyses/sample", { method: "POST", json: { model: "fast" } });
            router.push(`/app/analyses/${r.id}`);
          } catch (e) {
            setError(e instanceof ApiError ? e.message : "Could not start the sample analysis.");
            setBusy(false);
          }
        }}
      >
        Try with a sample recording
      </Button>
      {error && <p className="w-full text-center text-sm text-noisy">{error}</p>}
    </>
  );
}

function Overview() {
  const q = (useSearchParams().get("q") ?? "").toLowerCase();
  const analyses = useAnalyses();
  const sites = useSites();

  const rows = useMemo(
    () =>
      (analyses.data?.items ?? []).filter(
        (a) => !q || a.filename.toLowerCase().includes(q) || (a.site_name ?? "").toLowerCase().includes(q),
      ),
    [analyses.data, q],
  );
  const scoredSites = (sites.data ?? []).filter((s) => headlineModel(s) !== null);

  if (analyses.isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (analyses.error) {
    return <Alert tone="noisy">Could not load your analyses. {(analyses.error as Error).message}</Alert>;
  }

  if (!analyses.data?.total) {
    return (
      <div>
        <h1 className="text-xl">Welcome to Marine AI</h1>
        <Card className="mt-6">
          <EmptyState
            icon={<AudioLines size={20} strokeWidth={1.5} />}
            title="Analyze your first recording"
            action={
              <>
                <LinkButton href="/app/upload">
                  <Plus size={16} strokeWidth={1.5} /> New analysis
                </LinkButton>
                <TrySample />
              </>
            }
          >
            <ol className="mt-2 space-y-1 text-left">
              <li>1. Upload a WAV or FLAC from your hydrophone (at least 5 seconds; a minute or more is better).</li>
              <li>2. Pick or create the site where it was recorded.</li>
              <li>3. Read the report: spectrogram, indicators and an experimental condition estimate.</li>
            </ol>
          </EmptyState>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-xl">Overview</h1>
        <LinkButton href="/app/upload" className="sm:hidden">
          <Plus size={16} strokeWidth={1.5} /> New analysis
        </LinkButton>
      </div>

      {scoredSites.length > 0 && (
        <section aria-labelledby="sites-heading">
          <h2 id="sites-heading" className="mb-3 text-sm font-medium text-text-muted">
            Average Health Score by site
          </h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {scoredSites.map((s) => {
              // One model per card: Fast and Full scores are never averaged together.
              const m = headlineModel(s)!;
              const st = s.stats[m]!;
              return (
                <Link key={s.id} href={`/app/sites/${s.id}`} className="block">
                  <Card className="p-5 transition-colors duration-150 hover:bg-bg-subtle">
                    <div className="flex items-start justify-between gap-2">
                      <p className="truncate text-sm font-medium">{s.name}</p>
                      <Badge tone={m === "fast" ? "neutral" : "primary"}>{m === "fast" ? "Fast" : "Full"}</Badge>
                    </div>
                    <div className="mt-2 flex items-end justify-between gap-3">
                      <p className="num text-[28px] font-medium leading-none">
                        {fmtNumber(st.mean, 0)}
                        <span className="ml-1 text-sm font-normal text-text-faint">/100</span>
                      </p>
                      <Sparkline values={st.recent} />
                    </div>
                    <p className="mt-2 text-xs text-text-muted">
                      {st.n} analysis{st.n === 1 ? "" : "es"} · latest <span className="num">{fmtNumber(st.latest, 0)}</span>
                    </p>
                  </Card>
                </Link>
              );
            })}
          </div>
        </section>
      )}

      <Card>
        <CardHeader
          title="Recent analyses"
          description={q ? `Matching “${q}”` : undefined}
          action={
            q ? (
              <Link href="/app" className="text-sm text-primary hover:text-primary-hover">
                Clear search
              </Link>
            ) : undefined
          }
        />
        <div className="mt-3">
          {rows.length ? (
            <Table>
              <thead>
                <tr>
                  <Th>Recording</Th>
                  <Th className="hidden sm:table-cell">Site</Th>
                  <Th className="hidden md:table-cell">Recorded</Th>
                  <Th>Condition</Th>
                  <Th className="text-right">Score</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((a) => (
                  <tr key={a.id} className="transition-colors duration-150 hover:bg-bg-subtle">
                    <Td className="max-w-[220px]">
                      <Link href={`/app/analyses/${a.id}`} className="block truncate font-medium text-text hover:text-primary">
                        {a.filename}
                      </Link>
                      <span className="text-xs text-text-faint">
                        {a.model === "full" ? "Full" : "Fast"} · {fmtDate(a.created_at)}
                      </span>
                    </Td>
                    <Td className="hidden text-text-muted sm:table-cell">{a.site_name ?? "—"}</Td>
                    <Td className="hidden text-text-muted md:table-cell">{fmtDate(a.recorded_at)}</Td>
                    <Td>
                      {a.status === "done" && a.predicted_class ? (
                        <ClassBadge value={a.predicted_class} />
                      ) : (
                        <StatusBadge status={a.status} stage={a.stage} />
                      )}
                    </Td>
                    <Td className="num text-right">{a.status === "done" ? fmtNumber(a.health_score, 0) : "—"}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          ) : (
            <p className="px-5 pb-6 text-sm text-text-muted">No recordings match your search.</p>
          )}
        </div>
      </Card>
    </div>
  );
}

export default function OverviewPage() {
  return (
    <Suspense>
      <Overview />
    </Suspense>
  );
}
