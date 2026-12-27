"use client";

import { cn } from "@/lib/format";

/** A row of mutually exclusive options (radio group semantics). */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
  size = "sm",
}: {
  label: string;
  value: T;
  options: { value: T; label: string; disabled?: boolean; title?: string }[];
  onChange: (v: T) => void;
  size?: "sm" | "xs";
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap rounded-md border border-border bg-bg-subtle p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          disabled={o.disabled}
          title={o.title}
          onClick={() => onChange(o.value)}
          className={cn(
            "rounded-[6px] font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-40",
            size === "sm" ? "px-3 py-1 text-sm" : "px-2.5 py-0.5 text-xs",
            value === o.value ? "bg-bg text-text ring-1 ring-border" : "text-text-muted hover:text-text",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
