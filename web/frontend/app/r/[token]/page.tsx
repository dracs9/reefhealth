import type { Metadata } from "next";
import { PublicReportView } from "./PublicReportView";

export const metadata: Metadata = {
  title: "Shared reef report",
  robots: { index: false, follow: false },
};

export default function SharedReportPage({ params }: { params: { token: string } }) {
  return <PublicReportView token={params.token} />;
}
