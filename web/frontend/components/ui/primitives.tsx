/** Small presentational primitives: Card, Badge, Table, EmptyState, Skeleton, Alert. */
import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/format";
import type { ReefClass } from "@/lib/types";
import { classTone } from "@/lib/format";

export function Card({ className, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-lg border border-border bg-bg", className)} {...rest} />;
}

export function CardHeader({
  title,
  description,
  action,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-3 px-5 pt-5", className)}>
      <div className="min-w-0">
        <h2 className="text-base font-semibold text-text">{title}</h2>
        {description && <p className="mt-0.5 text-sm text-text-muted">{description}</p>}
      </div>
      {action}
    </div>
  );
}

type Tone = "neutral" | "primary" | "healthy" | "restored" | "degraded" | "noisy";
const tones: Record<Tone, string> = {
  neutral: "bg-bg-subtle text-text-muted border-border",
  // Tinted backgrounds carry the tone; text stays in ink so 12px labels meet AA.
  primary: "bg-primary-soft text-primary-hover border-transparent",
  healthy: "bg-healthy-soft text-text border-transparent",
  restored: "bg-restored-soft text-text border-transparent",
  degraded: "bg-degraded-soft text-text border-transparent",
  noisy: "bg-noisy-soft text-text border-transparent",
};

export function Badge({
  tone = "neutral",
  className,
  children,
}: {
  tone?: Tone;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Reef condition: always colour AND text. Text stays in ink for AA contrast;
 *  the dot carries the class colour. */
export function ClassBadge({ value, className }: { value: ReefClass; className?: string }) {
  const t = classTone[value];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium text-text",
        t.bg,
        className,
      )}
    >
      <span aria-hidden className={cn("h-2 w-2 rounded-full bg-current", t.fg)} />
      {t.label}
    </span>
  );
}

export function Table({ className, ...rest }: HTMLAttributes<HTMLTableElement>) {
  return (
    <div className="w-full overflow-x-auto">
      <table className={cn("w-full border-collapse text-sm", className)} {...rest} />
    </div>
  );
}

export function Th({ className, ...rest }: HTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      className={cn(
        "border-b border-border px-4 py-2.5 text-left text-xs font-medium uppercase tracking-wide text-text-faint",
        className,
      )}
      {...rest}
    />
  );
}

export function Td({ className, ...rest }: HTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn("border-b border-border px-4 py-3 align-middle", className)} {...rest} />;
}

export function EmptyState({
  icon,
  title,
  children,
  action,
}: {
  icon?: ReactNode;
  title: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      {icon && (
        <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-full bg-bg-tint text-primary">
          {icon}
        </div>
      )}
      <h3 className="text-base font-semibold">{title}</h3>
      {children && <div className="mt-1.5 max-w-prose text-sm text-text-muted">{children}</div>}
      {action && <div className="mt-5 flex flex-wrap justify-center gap-3">{action}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded-md bg-bg-subtle", className)} />;
}

export function Alert({
  tone = "neutral",
  title,
  children,
  className,
}: {
  tone?: "neutral" | "noisy" | "degraded" | "primary";
  title?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const t = {
    neutral: "bg-bg-subtle border-border text-text-muted",
    primary: "bg-primary-soft border-transparent text-text",
    degraded: "bg-degraded-soft border-transparent text-text",
    noisy: "bg-noisy-soft border-transparent text-text",
  }[tone];
  return (
    <div role={tone === "noisy" ? "alert" : "note"} className={cn("rounded-md border px-4 py-3 text-sm", t, className)}>
      {title && <p className="mb-0.5 font-medium text-text">{title}</p>}
      <div>{children}</div>
    </div>
  );
}
