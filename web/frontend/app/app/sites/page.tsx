"use client";

import { MapPin } from "lucide-react";
import { Card, EmptyState, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { fmtNumber } from "@/lib/format";
import { useSites } from "@/lib/queries";

// Site pages with trend charts arrive in the next stage; this lists sites and their scores.
export default function SitesPage() {
  const sites = useSites();
  return (
    <div className="space-y-6">
      <h1 className="text-xl">Sites</h1>
      <Card>
        {sites.isLoading ? (
          <Skeleton className="m-5 h-24" />
        ) : !sites.data?.length ? (
          <EmptyState icon={<MapPin size={20} strokeWidth={1.5} />} title="No sites yet">
            Create a site when you upload a recording, and its analyses are grouped here.
          </EmptyState>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Site</Th>
                <Th className="text-right">Recordings</Th>
                <Th className="text-right">Latest score</Th>
                <Th className="hidden text-right sm:table-cell">Coordinates</Th>
              </tr>
            </thead>
            <tbody>
              {sites.data.map((s) => (
                <tr key={s.id}>
                  <Td className="font-medium">{s.name}</Td>
                  <Td className="num text-right">{s.n_recordings}</Td>
                  <Td className="num text-right">{fmtNumber(s.latest_health_score, 0)}</Td>
                  <Td className="num hidden text-right text-text-muted sm:table-cell">
                    {s.lat !== null && s.lon !== null ? `${s.lat.toFixed(3)}, ${s.lon.toFixed(3)}` : "—"}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      <p className="text-sm text-text-muted">Trend charts and site comparison are coming in the next release.</p>
    </div>
  );
}
