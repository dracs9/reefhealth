import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { Providers } from "./providers";

const inter = localFont({ src: "../node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2", weight: "400 600", variable: "--font-inter" });
const mono = localFont({ src: "../node_modules/@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2", weight: "400 500", variable: "--font-mono" });

export const metadata: Metadata = {
  title: { default: "Marine AI | AI-Powered Coral Reef Monitoring & Restoration", template: "%s · Marine AI" },
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL || "https://" + (process.env.VERCEL_PROJECT_PRODUCTION_URL || "marine-ai-vert.vercel.app")),
  icons: { icon: "/logo-mark.png" },
  openGraph: { type: "website", images: ["/example/spectrogram.png"] },
  twitter: { card: "summary_large_image" },
  description:
    "Passive acoustic monitoring of coral reefs: spectrograms, acoustic indicators, sound-event " +
    "profiles and an experimental reef-condition estimate from hydrophone recordings.",
};

export const viewport: Viewport = { themeColor: "#ffffff", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable}`}>
      <body className="min-h-screen font-sans">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
