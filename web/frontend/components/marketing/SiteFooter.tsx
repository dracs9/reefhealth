import Image from "next/image";
import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="border-t border-border bg-bg-subtle">
      <div className="mx-auto grid max-w-page gap-10 px-4 py-12 sm:px-6 md:grid-cols-[auto_1fr_auto] md:items-center">
        {/* The original dark logo appears exactly once, here. */}
        <Image
          src="/logo-original.png"
          alt="Marine AI — Listen, Understand, Restore"
          width={168}
          height={103}
          className="rounded-lg"
        />
        <p className="max-w-prose text-sm text-text-muted">
          Built on SurfPerch, ReefSet and the Williams et al. (2025) Indonesian reef recordings.
          Reef-condition scores are experimental estimates, not field surveys.
        </p>
        <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
          <Link href="/methodology" className="text-text-muted hover:text-text">
            Methodology
          </Link>
          <Link href="/privacy" className="text-text-muted hover:text-text">
            Privacy
          </Link>
          <Link href="/contact" className="text-text-muted hover:text-text">
            Contact
          </Link>
        </nav>
      </div>
    </footer>
  );
}
