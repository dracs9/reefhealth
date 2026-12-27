import type { Metadata } from "next";
import { PublicReportView } from "./PublicReportView";

export const metadata: Metadata = {
  title: "Shared reef report",
  robots: { index: false, follow: false },
};

export default async function SharedReportPage({ params }: { params: Promise<{ token: string }> }) {
  return <PublicReportView token={(await params).token} />;
}
