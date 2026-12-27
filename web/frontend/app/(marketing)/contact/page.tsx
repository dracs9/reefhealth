import type { Metadata } from "next";

export const metadata: Metadata = { title: "Contact" };

export default function ContactPage() {
  return (
    <article className="mx-auto max-w-prose px-4 py-16 sm:px-6">
      <h1 className="text-xl sm:text-[28px]">Contact</h1>
      <div className="mt-6 space-y-4 text-[15px] text-text-muted">
        <p>
          Questions about the methodology, a recording that gives surprising results, or interest in
          collaborating on validation data from your reef: we would like to hear from you.
        </p>
        <p>
          When reporting a result, include the analysis link, the hydrophone model and gain, and any notes on
          boat traffic or weather during the recording.
        </p>
      </div>
    </article>
  );
}
