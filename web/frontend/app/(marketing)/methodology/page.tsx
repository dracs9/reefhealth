import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = { title: "Methodology" };

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="scroll-mt-24 border-t border-border py-10 first:border-t-0 first:pt-0">
      <h2 className="text-lg sm:text-xl">{title}</h2>
      <div className="mt-4 space-y-4 text-[15px] text-text-muted">{children}</div>
    </section>
  );
}

const toc = [
  ["pipeline", "Pipeline"],
  ["features", "Acoustic indicators"],
  ["models", "Models"],
  ["score", "Health Score"],
  ["validation", "Research results"],
  ["limitations", "Comparing recordings"],
  ["data", "Data and references"],
];

export default function MethodologyPage() {
  return (
    <div className="mx-auto grid max-w-page gap-12 px-4 py-16 sm:px-6 lg:grid-cols-[200px_1fr]">
      <nav aria-label="On this page" className="hidden lg:block">
        <ul className="sticky top-24 space-y-2 text-sm">
          {toc.map(([id, label]) => (
            <li key={id}>
              <a href={`#${id}`} className="text-text-muted hover:text-text">
                {label}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      <article className="max-w-prose">
        <h1 className="text-xl sm:text-[28px]">Methodology</h1>
        <p className="mt-3 text-text-muted">
          How Marine AI turns a hydrophone recording into a report, and what each number can and cannot tell
          you.
        </p>

        <div className="mt-10">
          <Section id="pipeline" title="Pipeline">
            <ol className="list-decimal space-y-2 pl-5">
              <li>The file is checked (format, size up to 500 MB, at least 5 seconds) and decoded at its native sample rate.</li>
              <li>It is split into non-overlapping 5-second segments; a trailing partial segment is dropped.</li>
              <li>Each segment gets acoustic indicators at the native sample rate.</li>
              <li>
                Full model only: each segment is resampled to 32 kHz and passed through SurfPerch, a frozen
                convolutional network pretrained on reef and bird audio, giving a 1280-dimensional embedding.
              </li>
              <li>A health model produces class probabilities for each segment and for the whole recording.</li>
              <li>A Mel spectrogram of the full recording is rendered for display.</li>
            </ol>
          </Section>

          <Section id="features" title="Acoustic indicators">
            <p>
              Indicators are computed per segment and averaged over the recording (levels in dB are
              power-averaged). Levels are in <strong className="font-medium text-text">dBFS</strong>, relative to
              the recorder&rsquo;s full scale. They are not calibrated sound-pressure levels in dB re 1 µPa, and are
              only comparable between recordings made with the same equipment and gain.
            </p>
            <ul className="list-disc space-y-1.5 pl-5">
              <li>Acoustic Complexity Index (Pieretti et al. 2011), full band and split at 2 kHz.</li>
              <li>Spectral entropy (normalised, 0–1) and spectral centroid, from a Welch power spectrum.</li>
              <li>High-frequency energy share, 2–20 kHz.</li>
              <li>Low-frequency noise level, 20–500 Hz.</li>
              <li>Energy in six bands from 20 Hz to 20 kHz. Bands above the Nyquist frequency are left empty.</li>
            </ul>
            <p>
              The &ldquo;typical healthy range&rdquo; shown next to each indicator comes from a small set of
              recordings from healthy plots in Sulawesi. The report gives the number of recordings and plots
              behind it. It is a point of reference, not a threshold.
            </p>
          </Section>

          <Section id="models" title="Models">
            <p>
              <strong className="font-medium text-text">Fast.</strong> A deterministic heuristic on band
              levels: the score rises with the share of high-frequency energy. It is quick and needs no deep
              learning, and it is <em>not validated</em> against reef-health ground truth. Use it to compare
              recordings, not to judge a reef.
            </p>
            <p>
              <strong className="font-medium text-text">Full.</strong> SurfPerch embeddings feed a sound-event
              probe trained on ReefSet (57,074 labelled clips). The probe&rsquo;s detections, together with
              band-level indices, feed a calibrated health classifier with three classes: Degraded, Restored and
              Healthy.
            </p>
            <p>
              There is no &ldquo;noisy&rdquo; reef class. Boat noise is a confound, not a level of reef health,
              so it is reported as its own indicator.
            </p>
          </Section>

          <Section id="score" title="Health Score">
            <p className="num rounded-md border border-border bg-bg-subtle px-4 py-3 text-sm text-text">
              Score = 100 × (0 · P(Degraded) + 0.5 · P(Restored) + 1 · P(Healthy))
            </p>
            <p>
              The score is the expected condition under the model&rsquo;s probabilities. Different probability
              mixes can give the same score, so read it together with the class probabilities.
            </p>
          </Section>

          <Section id="validation" title="Research results">
            <p>
              <strong className="font-medium text-text">Reef health across sites. </strong>
              Our research model achieved <strong className="text-text">0.89 AUC</strong> and 79% balanced
              accuracy when distinguishing healthy from degraded reef plots. We trained on recordings from
              Bontosua and tested on Badi and Salisi, two separate sites in Sulawesi, Indonesia
              (Williams et al., 2025). AUC measures how well the model ranks healthy plots above degraded ones
              across decision thresholds.
            </p>
            <p>
              <strong className="font-medium text-text">Sound recognition. </strong>
              ReefSet combines recordings from 12 countries. On held-out clips, the detector achieved
              85% balanced accuracy. The correct label was among its top five predictions 98% of the time.
            </p>
            <p>
              <strong className="font-medium text-text">Your recording. </strong>
              The research results do not establish the accuracy of the Health Score on uploaded audio.
              Full mode gives an experimental estimate. Fast mode uses a rule of thumb based on acoustic indicators.
            </p>
          </Section>

          <Section id="limitations" title="Comparing recordings">
            <ul className="list-disc space-y-1.5 pl-5">
              <li>Use the same indicators across regions. Check health estimates against local field surveys
                when working at a new site, depth or season. The health study covered 15 plots at three sites.</li>
              <li>Sound levels are relative to the recorder (dBFS). Keep the hydrophone, gain and housing
                consistent when comparing levels over time.</li>
              <li>Repeat recordings at similar times of day and track moon phase and season.</li>
              <li>Check the spectrogram for boat noise, rain or handling sounds that can mask reef activity.</li>
            </ul>
          </Section>

          <Section id="data" title="Data and references">
            <ul className="list-disc space-y-1.5 pl-5">
              <li>
                Williams B. et al. (2025). Unlocking the soundscape of coral reefs with artificial intelligence.
                PLOS Computational Biology. Data: Zenodo 10.5281/zenodo.14841479.
              </li>
              <li><a className="text-primary underline" href="https://pmc.ncbi.nlm.nih.gov/articles/PMC12159673/">ReefSet and SurfPerch</a> (2025). Reef sound recordings from 12 countries and the model trained on them.</li>
              <li>SurfPerch, a reef-tuned variant of the Perch bioacoustics model.</li>
              <li>Lamont T. et al. (2021). Acoustic indices and reef-health labels (Dryad).</li>
              <li>Pieretti N., Farina A., Morri D. (2011). A new methodology to infer the singing activity of an avian community: the Acoustic Complexity Index.</li>
            </ul>
          </Section>
        </div>
      </article>
    </div>
  );
}
