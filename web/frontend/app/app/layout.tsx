"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { LayoutGrid, LogOut, MapPin, Plus, Search, Settings } from "lucide-react";
import { Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { LinkButton } from "@/components/ui/Button";
import { Logo } from "@/components/ui/Logo";
import { Skeleton } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/format";

const ICON = { size: 18, strokeWidth: 1.5 } as const;
const nav = [
  { href: "/app", label: "Overview", icon: <LayoutGrid {...ICON} />, exact: true },
  { href: "/app/upload", label: "New analysis", icon: <Plus {...ICON} /> },
  { href: "/app/sites", label: "Sites", icon: <MapPin {...ICON} /> },
  { href: "/app/settings", label: "Settings", icon: <Settings {...ICON} /> },
];

function isActive(pathname: string, href: string, exact?: boolean) {
  return exact ? pathname === href || pathname.startsWith("/app/analyses") : pathname.startsWith(href);
}

function SearchBox() {
  const router = useRouter();
  const params = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  return (
    <form
      role="search"
      className="relative w-full max-w-[360px]"
      onSubmit={(e) => {
        e.preventDefault();
        router.push(q.trim() ? `/app?q=${encodeURIComponent(q.trim())}` : "/app");
      }}
    >
      <Search size={16} strokeWidth={1.5} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-faint" />
      <input
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Search recordings and sites"
        aria-label="Search recordings and sites"
        className="h-9 w-full rounded-md border border-border bg-bg-subtle pl-9 pr-3 text-sm placeholder:text-text-faint focus:border-primary focus:bg-bg focus:outline-none"
      />
    </form>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  if (!user) return null;
  const initials = user.name.split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="flex h-9 w-9 items-center justify-center rounded-full border border-border bg-bg-tint text-xs font-medium text-primary"
      >
        {initials}
      </button>
      {open && (
        <div role="menu" className="fade-in absolute right-0 top-11 z-40 w-60 rounded-lg border border-border bg-bg p-1.5 shadow-[0_8px_24px_rgba(14,36,51,0.08)]">
          <div className="px-3 py-2">
            <p className="truncate text-sm font-medium">{user.name}</p>
            <p className="truncate text-xs text-text-muted">{user.email}</p>
          </div>
          <div className="my-1 h-px bg-border" />
          <Link role="menuitem" href="/app/settings" onClick={() => setOpen(false)} className="flex items-center gap-2 rounded-md px-3 py-2 text-sm text-text-muted hover:bg-bg-subtle hover:text-text">
            <Settings size={16} strokeWidth={1.5} /> Settings
          </Link>
          <button
            role="menuitem"
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
            className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm text-text-muted hover:bg-bg-subtle hover:text-text"
          >
            <LogOut size={16} strokeWidth={1.5} /> Sign out
          </button>
        </div>
      )}
    </div>
  );
}

function VerifyBanner() {
  const { user } = useAuth();
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!user || user.email_verified) return null;
  return (
    <div className="border-b border-border bg-degraded-soft px-4 py-2.5 text-sm sm:px-8">
      <span className="text-text">Confirm your email to run more than 3 analyses.</span>{" "}
      {sent ? (
        <span className="text-text-muted">Sent. Check {user.email}.</span>
      ) : (
        <button
          className="font-medium text-primary hover:text-primary-hover disabled:opacity-60"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await api("/auth/resend-verification", { method: "POST" });
              setSent(true);
            } finally {
              setBusy(false);
            }
          }}
        >
          Resend the link
        </button>
      )}
    </div>
  );
}

export default function AppLayout({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [loading, user, router, pathname]);

  return (
    <div className="min-h-screen bg-bg md:grid md:grid-cols-[232px_1fr]">
      <aside className="sticky top-0 hidden h-screen flex-col border-r border-border bg-bg-subtle px-3 py-5 md:flex">
        <Logo href="/app" className="px-2" />
        <nav aria-label="App" className="mt-8 flex flex-col gap-0.5">
          {nav.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              aria-current={isActive(pathname, n.href, n.exact) ? "page" : undefined}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors duration-150",
                isActive(pathname, n.href, n.exact)
                  ? "bg-bg font-medium text-text ring-1 ring-border"
                  : "text-text-muted hover:bg-bg hover:text-text",
              )}
            >
              <span className={isActive(pathname, n.href, n.exact) ? "text-primary" : ""}>{n.icon}</span>
              {n.label}
            </Link>
          ))}
        </nav>
        <p className="mt-auto px-3 text-xs leading-relaxed text-text-faint">
          Health scores are experimental estimates.{" "}
          <Link href="/methodology" className="underline-offset-2 hover:underline">
            Methodology
          </Link>
        </p>
      </aside>

      <div className="flex min-w-0 flex-col pb-20 md:pb-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-border bg-bg px-4 sm:px-8">
          <div className="md:hidden">
            <Logo href="/app" size={26} />
          </div>
          <div className="hidden flex-1 md:block">
            <Suspense>
              <SearchBox />
            </Suspense>
          </div>
          <div className="flex items-center gap-3">
            <LinkButton href="/app/upload" size="sm" className="hidden sm:inline-flex">
              <Plus size={16} strokeWidth={1.5} /> New analysis
            </LinkButton>
            <UserMenu />
          </div>
        </header>
        <VerifyBanner />
        <main className="mx-auto w-full max-w-[1120px] flex-1 px-4 py-8 sm:px-8">
          {loading || !user ? (
            <div className="space-y-4">
              <Skeleton className="h-8 w-48" />
              <Skeleton className="h-40 w-full" />
            </div>
          ) : (
            children
          )}
        </main>
      </div>

      {/* Mobile bottom navigation */}
      <nav aria-label="App (mobile)" className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-border bg-bg md:hidden">
        {nav.map((n) => (
          <Link
            key={n.href}
            href={n.href}
            aria-current={isActive(pathname, n.href, n.exact) ? "page" : undefined}
            className={cn(
              "flex flex-col items-center gap-1 py-2.5 text-[11px]",
              isActive(pathname, n.href, n.exact) ? "text-primary" : "text-text-muted",
            )}
          >
            {n.icon}
            {n.label === "New analysis" ? "New" : n.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}

