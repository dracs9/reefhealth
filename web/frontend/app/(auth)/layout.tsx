import Image from "next/image";
import { Logo } from "@/components/ui/Logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen bg-bg-subtle lg:grid-cols-[1fr_minmax(480px,1fr)]">
      <aside className="hidden flex-col justify-end border-r border-border bg-bg p-10 lg:flex">
        <div className="overflow-hidden rounded-lg border border-border">
          <Image
            src="/example/spectrogram.png"
            alt=""
            width={1200}
            height={256}
            className="h-56 w-full object-fill"
            priority
          />
        </div>
        <p className="mt-4 max-w-prose text-sm text-text-muted">
          One minute on a healthy reef plot in Sulawesi. The thin vertical lines are broadband clicks, the
          signature crackle of snapping shrimp on a living reef.
        </p>
      </aside>
      <main className="flex flex-col items-center justify-center px-4 py-12">
        <Logo className="mb-8" />
        <div className="w-full max-w-[400px] rounded-lg border border-border bg-bg p-6 sm:p-8">{children}</div>
      </main>
    </div>
  );
}
