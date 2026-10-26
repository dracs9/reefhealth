"use client";

import Link from "next/link";
import { Link2Off } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { ReportView } from "@/components/report/ReportView";
import { LinkButton } from "@/components/ui/Button";
import { Logo } from "@/components/ui/Logo";
import { Badge, Card, EmptyState, Skeleton } from "@/components/ui/primitives";
import { API, ApiError } from "@/lib/api";
import { fmtBytes, fmtDate, fmtDuration } from "@/lib/format";
import type { PublicReport } from "@/lib/types";

async function getPublic<T>(path: string): Promise<T> {
  // Deliberately no credentials: a shared link must work for strangers.
  const res = await fetch(`${API}/public/reports/${path}`, { credentials: "omit" });
  if (!res.ok) throw new ApiError(res.status, "Not found");
  return (await res.json()) as T;
}

export function PublicReportView({ token }: { token: string }) {
  const q = useQuery({
    queryKey: ["public-report", token],
    queryFn: () => getPublic<PublicReport>(encodeURIComponent(token)),
    retry: false,
  });
  const a = q.data;
  const r = a?.recording;

  return (
    <div className="min-h-screen bg-bg">
      <header className="border-b border-border">
        <div className="mx-auto flex h-16 max-w-[1120px] items-center justify-between px-4 sm:px-8">
          <Logo />
          <LinkButton href="/signup" variant="secondary" size="sm">
            Analyze your own recordings
          </LinkButton>
        </div>
      </header>

      <main className="mx-auto max-w-[1120px] space-y-8 px-4 py-8 sm:px-8">
        {q.isLoading && (
          <div className="space-y-6">
            <Skeleton className="h-10 w-2/3" />
            <Skeleton className="h-64 w-full" />
          </div>
        )}

        {q.isError && (
          <Card>
            <EmptyState icon={<Link2Off size={20} strokeWidth={1.5} />} title="This shared report isn't available">
              The link may have been revoked by its owner, or the report was deleted.
            </EmptyState>
          </Card>
        )}

        {a && r && (
          <>
            <div className="rounded-md bg-bg-tint px-4 py-2.5 text-sm text-text">
              Shared, read-only report. The exact location and the owner&rsquo;s notes are not included.
            </div>
            <header>
              <h1 className="break-all text-lg sm:text-xl">{r.filename}</h1>
              <div className="mt-2 flex flex-wrap gap-2">
                <Badge tone={a.model === "full" ? "primary" : "neutral"}>
                  {a.model === "full" ? "Full model · experimental" : "Fast model · heuristic, not validated"}
                </Badge>
              </div>
              <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:grid-cols-6">
                {(
                  [
                    ["Site", a.site_name ?? "—"],
                    ["Recorded", fmtDate(r.recorded_at)],
                    ["Duration", fmtDuration(r.duration_s)],
                    ["Sample rate", r.sample_rate ? `${(r.sample_rate / 1000).toLocaleString("en-US")} kHz` : "—"],
                    ["Depth", r.depth_m !== null ? `${r.depth_m} m` : "—"],
                    ["Size", fmtBytes(r.size_bytes)],
                  ] as [string, string][]
                ).map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-xs text-text-faint">{k}</dt>
                    <dd className="num truncate text-sm">{v}</dd>
                  </div>
                ))}
              </dl>
              {r.hydrophone && <p className="mt-3 text-sm text-text-muted">{r.hydrophone}.</p>}
            </header>
            <ReportView
              a={a}
              sourceKey={token}
              loadSpectrogram={async () => `${API}/public/reports/${encodeURIComponent(token)}/spectrogram.png`}
              loadAudioUrl={() => getPublic<{ url: string }>(`${encodeURIComponent(token)}/audio`).then((x) => x.url)}
            />
          </>
        )}
      </main>

      <footer className="border-t border-border bg-bg-subtle">
        <p className="mx-auto max-w-[1120px] px-4 py-6 text-xs text-text-muted sm:px-8">
          Made with Marine AI.{" "}
          <Link href="/methodology" className="text-primary hover:text-primary-hover">
            How these numbers are produced, and their limits
          </Link>
          .
        </p>
      </footer>
    </div>
  );
}
