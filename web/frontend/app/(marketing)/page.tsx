import fs from "node:fs";
import path from "node:path";
import Image from "next/image";
import Link from "next/link";
import {
  Activity,
  AudioLines,
  BarChart3,
  Gauge,
  LineChart,
  Mic,
  Upload,
  Waves,
} from "lucide-react";
import { LinkButton } from "@/components/ui/Button";
import { Badge, ClassBadge } from "@/components/ui/primitives";
import { INDICATORS, formatIndicator } from "@/lib/indicators";
import type { ReefClass } from "@/lib/types";

interface Snapshot {
  source_note: string;
  model: "fast" | "full";
  validated: boolean;
  health_score: number;
  predicted_class: ReefClass;
  duration_s: number;
  indicators: Record<string, number | string | null>;
}

/** The hero shows a real analysis written by scripts/build_example_snapshot.py. */
function loadSnapshot(): Snapshot | null {
  try {
    const p = path.join(process.cwd(), "public", "example", "report.json");
    return JSON.parse(fs.readFileSync(p, "utf-8")) as Snapshot;
  } catch {
    return null;
  }
}

const ICON = { size: 20, strokeWidth: 1.5 } as const;

const demo = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

export default function LandingPage() {
  const snap = loadSnapshot();
  const heroIndicators = ["aci", "hf_energy_ratio", "lf_noise_dbfs"]
    .map((k) => INDICATORS.find((d) => d.key === k)!)
    .filter(Boolean);

  return (
    <>
      {/* 2. Hero */}
      <section className="mx-auto grid max-w-page grid-cols-1 items-center gap-12 px-4 pb-24 pt-16 sm:px-6 md:pt-24 lg:grid-cols-[1.05fr_1fr]">
        <div>
          <p className="mb-4 text-sm font-medium text-primary">Listen · Understand · Restore</p>
          <h1 className="text-[36px] leading-[1.1] tracking-[-0.02em] sm:text-hero">Listen to the reef.</h1>
          <p className="mt-5 max-w-[34rem] text-base text-text-muted sm:text-lg sm:leading-relaxed">
            Explore coral reef soundscapes across regions. Upload a hydrophone recording to see a spectrogram,
            track acoustic indicators and get an experimental estimate of reef condition.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <LinkButton href={demo ? "/demo" : "/signup"} size="lg">
              {demo ? "Explore Demo" : "Analyze a recording"}
            </LinkButton>
            <LinkButton href="#example" variant="secondary" size="lg">
              See example report
            </LinkButton>
          </div>
        </div>

        {snap && (
          <figure id="example" className="scroll-mt-24 rounded-lg border border-border bg-bg p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ClassBadge value={snap.predicted_class} />
                <span className="num text-sm font-medium">{Math.round(snap.health_score)}/100</span>
              </div>
              <Badge tone="neutral">
                {snap.model === "fast" ? "Fast model · heuristic, not validated" : "Full model · experimental"}
              </Badge>
            </div>
            <div className="mt-4 overflow-hidden rounded-md border border-border">
              <Image
                src="/example/spectrogram.png"
                alt={`Mel spectrogram of a ${Math.round(snap.duration_s)}-second reef recording`}
                width={1200}
                height={256}
                className="h-28 w-full object-fill"
              />
            </div>
            <div className="mt-1 flex justify-between text-xs text-text-faint">
              <span className="num">0 s</span>
              <span className="num">{Math.round(snap.duration_s)} s</span>
            </div>
            <dl className="mt-4 grid grid-cols-3 gap-3">
              {heroIndicators.map((d) => (
                <div key={d.key} className="rounded-md bg-bg-subtle px-3 py-2.5">
                  <dt className="truncate text-xs text-text-muted" title={d.label}>
                    {d.key === "aci" ? "ACI" : d.key === "hf_energy_ratio" ? "HF energy" : "LF noise"}
                  </dt>
                  <dd className="num mt-0.5 text-sm font-medium">
                    {formatIndicator(d, snap.indicators[d.key])}
                    {d.unit && <span className="ml-1 text-xs font-normal text-text-faint">{d.unit}</span>}
                  </dd>
                </div>
              ))}
            </dl>
            <figcaption className="mt-4 text-xs leading-relaxed text-text-muted">
              Real output for a {Math.round(snap.duration_s)}-second recording. {snap.source_note}.
            </figcaption>
          </figure>
        )}
      </section>

      {/* 3. How it works */}
      <section id="how-it-works" className="scroll-mt-20 border-t border-border bg-bg-subtle">
        <div className="mx-auto max-w-page px-4 py-24 sm:px-6">
          <h2 className="text-xl sm:text-[28px]">How it works</h2>
          <ol className="mt-10 grid gap-6 md:grid-cols-3">
            {[
              {
                icon: <Upload {...ICON} />,
                title: "Upload",
                text: "WAV, FLAC, AIFF or MP3 from any hydrophone, up to 500 MB. Add the site, date and depth.",
              },
              {
                icon: <Activity {...ICON} />,
                title: "Analyze",
                text: "The recording is cut into 5-second segments. Each gets acoustic indices and, with the Full model, SurfPerch embeddings scored by a sound-event detector and a health model.",
              },
              {
                icon: <LineChart {...ICON} />,
                title: "Monitor",
                text: "Every analysis is filed under its site, so you can follow the soundscape across visits and seasons.",
              },
            ].map((s, i) => (
              <li key={s.title} className="rounded-lg border border-border bg-bg p-6">
                <div className="flex items-center gap-3">
                  <span className="flex h-9 w-9 items-center justify-center rounded-full bg-bg-tint text-primary">
                    {s.icon}
                  </span>
                  <span className="num text-xs text-text-faint">0{i + 1}</span>
                </div>
                <h3 className="mt-4 text-base">{s.title}</h3>
                <p className="mt-1.5 text-sm text-text-muted">{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* 4. What you get */}
      <section id="indicators" className="mx-auto max-w-page scroll-mt-20 px-4 py-24 sm:px-6">
        <h2 className="text-xl sm:text-[28px]">What you get</h2>
        <p className="mt-3 max-w-prose text-text-muted">
          Four views of every recording, from raw signal to a single number, each labelled with how far it can
          be trusted.
        </p>
        <div className="mt-10 grid gap-5 sm:grid-cols-2">
          {[
            {
              icon: <AudioLines {...ICON} />,
              title: "Spectrogram",
              text: "A Mel spectrogram of the whole recording with time and frequency axes, synced to an audio player.",
            },
            {
              icon: <BarChart3 {...ICON} />,
              title: "Acoustic indicators",
              text: "ACI, spectral entropy and centroid, high-frequency share, low-frequency noise and energy per band, each with a plain-language explanation.",
            },
            {
              icon: <Gauge {...ICON} />,
              title: "Reef condition estimate",
              text: "Healthy, Restored or Degraded with class probabilities and a 0–100 score, per recording and per 5-second segment. Experimental.",
            },
            {
              icon: <Waves {...ICON} />,
              title: "Sound-event profile",
              text: "With the Full model: which fish calls, invertebrate sounds and boat noise the detector hears. This is the validated output.",
            },
          ].map((c) => (
            <div key={c.title} className="rounded-lg border border-border p-6">
              <span className="text-primary">{c.icon}</span>
              <h3 className="mt-3 text-base">{c.title}</h3>
              <p className="mt-1.5 text-sm text-text-muted">{c.text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* 5. The science */}
      <section className="border-t border-border bg-bg-subtle">
        <div className="mx-auto grid max-w-page grid-cols-1 gap-12 px-4 py-24 sm:px-6 lg:grid-cols-2">
          <div>
            <h2 className="text-xl sm:text-[28px]">The science</h2>
            <div className="mt-5 max-w-prose space-y-4 text-text-muted">
              <p>
                A healthy reef is loud and complex: snapping shrimp crackle across 2–20 kHz, and fish knock,
                growl and croak at lower frequencies. Degraded reefs tend to be quieter and acoustically poorer.
              </p>
              <p>
                Marine AI uses SurfPerch and ReefSet to identify reef sounds. ReefSet brings together
                recordings from 12 countries.
              </p>
              <p>
                In a separate study of reef health, our research model achieved <strong className="text-text">0.89 AUC</strong> when
                distinguishing healthy from degraded reefs at two sites excluded from training. Health scores
                for uploaded recordings are experimental.
              </p>
            </div>
            <Link href="/methodology" className="mt-6 inline-block text-sm font-medium text-primary hover:text-primary-hover">
              Read the methodology →
            </Link>
          </div>
          <div className="min-w-0 self-center rounded-lg border border-border bg-bg p-6">
            <p className="text-xs font-medium uppercase tracking-wide text-text-faint">Health Score</p>
            <p className="num mt-3 text-sm leading-relaxed sm:text-base">
              Score = 100 × ( 0 · P(Degraded)
              <br />
              <span className="pl-[6.5ch]">+ 0.5 · P(Restored)</span>
              <br />
              <span className="pl-[6.5ch]">+ 1 · P(Healthy) )</span>
            </p>
            <p className="mt-4 text-sm text-text-muted">
              The expected condition under the model&rsquo;s class probabilities. A score of 50 can mean
              &ldquo;probably restored&rdquo; or &ldquo;the model is unsure&rdquo;, so the report always shows
              the probabilities next to it.
            </p>
          </div>
        </div>
      </section>

      {/* 6. Recording guidelines */}
      <section className="mx-auto max-w-page px-4 py-24 sm:px-6">
        <h2 className="text-xl sm:text-[28px]">Recording guidelines</h2>
        <ul className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Sample rate", "44.1 kHz or higher, so the 2–20 kHz band is captured."],
            ["Duration", "At least 1 minute. Analysis works on 5-second segments; longer is steadier."],
            ["Placement", "Hydrophone 1–2 m above the seabed, still, and away from the anchor line."],
            ["Noise", "Record away from running engines. Note boat traffic in the recording notes."],
          ].map(([t, d]) => (
            <li key={t} className="flex gap-3 rounded-lg border border-border p-5">
              <Mic size={18} strokeWidth={1.5} className="mt-0.5 shrink-0 text-primary" />
              <div>
                <p className="text-sm font-medium">{t}</p>
                <p className="mt-1 text-sm text-text-muted">{d}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>

      {/* 7. CTA */}
      <section className="bg-bg-tint">
        <div className="mx-auto flex max-w-page flex-col items-start gap-6 px-4 py-20 sm:px-6 md:flex-row md:items-center md:justify-between">
          <div>
            <h2 className="text-xl sm:text-[28px]">{demo ? "Explore reef monitoring" : "Start monitoring your reef"}</h2>
            <p className="mt-2 text-text-muted">{demo ? "Try the dashboard with simulated recordings." : "Free for researchers, dive centres, students and NGOs."}</p>
          </div>
          <LinkButton href={demo ? "/demo" : "/signup"} size="lg">
            {demo ? "Explore Demo" : "Create free account"}
          </LinkButton>
        </div>
      </section>
    </>
  );
}
