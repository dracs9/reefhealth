import type { Metadata } from "next";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <article className="mx-auto max-w-prose px-4 py-16 sm:px-6">
      <h1 className="text-xl sm:text-[28px]">Privacy</h1>
      <div className="mt-6 space-y-4 text-[15px] text-text-muted">
        <p>We store what the service needs to work, and nothing else.</p>
        <ul className="list-disc space-y-2 pl-5">
          <li>Account: your name, email, optional organisation, and a password hash (argon2). We never store the password itself.</li>
          <li>Recordings you upload, their metadata (site, coordinates, date, depth, notes) and the analysis results.</li>
          <li>Two cookies: an httpOnly session cookie used to keep you signed in, and a marker cookie that tells the app a session exists. No analytics or advertising cookies.</li>
        </ul>
        <p>
          Your sites, recordings and reports are visible only to you. Deleting an analysis deletes the stored
          audio file and spectrogram with it.
        </p>
      </div>
    </article>
  );
}
