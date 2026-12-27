"use client";

import Link from "next/link";
import { Menu, X } from "lucide-react";
import { useState } from "react";
import { LinkButton } from "@/components/ui/Button";
import { Logo } from "@/components/ui/Logo";

const links = [
  { href: "/#how-it-works", label: "How it works" },
  { href: "/#indicators", label: "Indicators" },
  { href: "/methodology", label: "For researchers" },
];

const demo = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-bg">
      <div className="mx-auto flex h-16 max-w-page items-center justify-between gap-6 px-4 sm:px-6">
        <Logo />
        <nav aria-label="Main" className="hidden items-center gap-7 md:flex">
          {links.map((l) => (
            <Link key={l.href} href={l.href} className="text-sm text-text-muted transition-colors duration-150 hover:text-text">
              {l.label}
            </Link>
          ))}
        </nav>
        <div className="hidden items-center gap-2 md:flex">
          {!demo && <LinkButton href="/login" variant="ghost">
            Sign in
          </LinkButton>}
          <LinkButton href={demo ? "/demo" : "/signup"}>{demo ? "Explore Demo" : "Get started"}</LinkButton>
        </div>
        <button
          className="rounded-md p-2 text-text-muted md:hidden"
          aria-label={open ? "Close menu" : "Open menu"}
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
        >
          {open ? <X size={20} strokeWidth={1.5} /> : <Menu size={20} strokeWidth={1.5} />}
        </button>
      </div>
      {open && (
        <div className="fade-in border-t border-border px-4 pb-4 md:hidden">
          <nav aria-label="Mobile" className="flex flex-col py-2">
            {links.map((l) => (
              <Link key={l.href} href={l.href} onClick={() => setOpen(false)} className="py-2.5 text-sm text-text-muted">
                {l.label}
              </Link>
            ))}
          </nav>
          <div className="grid grid-cols-2 gap-2">
            {!demo && <LinkButton href="/login" variant="secondary">
              Sign in
            </LinkButton>}
            <LinkButton href={demo ? "/demo" : "/signup"}>{demo ? "Explore Demo" : "Get started"}</LinkButton>
          </div>
        </div>
      )}
    </header>
  );
}
