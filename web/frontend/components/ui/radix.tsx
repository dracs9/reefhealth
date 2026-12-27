"use client";

/** Thin styled wrappers over Radix primitives: Tooltip, Tabs, Dialog. */
import * as RDialog from "@radix-ui/react-dialog";
import * as RTabs from "@radix-ui/react-tabs";
import * as RTooltip from "@radix-ui/react-tooltip";
import { X } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/format";

export const TooltipProvider = RTooltip.Provider;

export function Tooltip({ content, children }: { content: ReactNode; children: ReactNode }) {
  return (
    <RTooltip.Root delayDuration={150}>
      <RTooltip.Trigger asChild>{children}</RTooltip.Trigger>
      <RTooltip.Portal>
        <RTooltip.Content
          sideOffset={6}
          className="fade-in z-50 max-w-[280px] rounded-md border border-border bg-bg px-3 py-2 text-xs leading-relaxed text-text-muted"
        >
          {content}
        </RTooltip.Content>
      </RTooltip.Portal>
    </RTooltip.Root>
  );
}

export function Tabs({
  tabs,
  defaultValue,
  value,
  onValueChange,
}: {
  tabs: { value: string; label: ReactNode; content: ReactNode }[];
  defaultValue?: string;
  value?: string;
  onValueChange?: (v: string) => void;
}) {
  return (
    <RTabs.Root defaultValue={defaultValue ?? tabs[0]?.value} value={value} onValueChange={onValueChange}>
      <RTabs.List className="flex gap-1 border-b border-border">
        {tabs.map((t) => (
          <RTabs.Trigger
            key={t.value}
            value={t.value}
            className={cn(
              "-mb-px border-b-2 border-transparent px-3 py-2 text-sm text-text-muted transition-colors duration-150",
              "hover:text-text data-[state=active]:border-primary data-[state=active]:text-text",
            )}
          >
            {t.label}
          </RTabs.Trigger>
        ))}
      </RTabs.List>
      {tabs.map((t) => (
        <RTabs.Content key={t.value} value={t.value} className="pt-4 focus-visible:outline-none">
          {t.content}
        </RTabs.Content>
      ))}
    </RTabs.Root>
  );
}

export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <RDialog.Root open={open} onOpenChange={onOpenChange}>
      <RDialog.Portal>
        <RDialog.Overlay className="fade-in fixed inset-0 z-40 bg-[rgba(14,36,51,0.32)]" />
        <RDialog.Content className="fade-in fixed left-1/2 top-1/2 z-50 w-[calc(100vw-32px)] max-w-[440px] -translate-x-1/2 -translate-y-1/2 rounded-lg border border-border bg-bg p-6 shadow-[0_8px_24px_rgba(14,36,51,0.12)]">
          <div className="flex items-start justify-between gap-4">
            <RDialog.Title className="text-lg font-semibold">{title}</RDialog.Title>
            <RDialog.Close className="rounded p-1 text-text-faint hover:text-text" aria-label="Close">
              <X size={18} strokeWidth={1.5} />
            </RDialog.Close>
          </div>
          {description && (
            <RDialog.Description className="mt-2 text-sm text-text-muted">{description}</RDialog.Description>
          )}
          {children && <div className="mt-4">{children}</div>}
          {footer && <div className="mt-6 flex justify-end gap-3">{footer}</div>}
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  );
}
