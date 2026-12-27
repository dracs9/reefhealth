"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Alert } from "@/components/ui/primitives";
import { Dialog } from "@/components/ui/radix";
import { api, ApiError } from "@/lib/api";

/** Create, copy or revoke the public read-only link for one analysis. */
export function ShareDialog({
  analysisId,
  shareUrl,
  open,
  onOpenChange,
  onChanged,
}: {
  analysisId: string;
  shareUrl: string | null;
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onChanged: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        setCopied(false);
        onOpenChange(o);
      }}
      title="Share this report"
      description="Anyone with the link can view the report and play the recording. Site coordinates, your notes and your identity are not shown."
      footer={
        shareUrl ? (
          <>
            <Button variant="danger" loading={busy} onClick={() => run(() => api(`/analyses/${analysisId}/share`, { method: "DELETE" }))}>
              Revoke link
            </Button>
            <Button variant="secondary" onClick={() => onOpenChange(false)}>
              Done
            </Button>
          </>
        ) : (
          <>
            <Button variant="secondary" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button loading={busy} onClick={() => run(() => api(`/analyses/${analysisId}/share`, { method: "POST" }))}>
              Create link
            </Button>
          </>
        )
      }
    >
      {error && <Alert tone="noisy" className="mb-3">{error}</Alert>}
      {shareUrl ? (
        <div className="flex gap-2">
          <input
            readOnly
            value={shareUrl}
            aria-label="Share link"
            onFocus={(e) => e.currentTarget.select()}
            className="num h-10 min-w-0 flex-1 rounded-md border border-border-strong bg-bg-subtle px-3 text-xs"
          />
          <Button
            variant="secondary"
            aria-label="Copy link"
            onClick={async () => {
              await navigator.clipboard.writeText(shareUrl);
              setCopied(true);
            }}
          >
            {copied ? <Check size={16} strokeWidth={1.5} /> : <Copy size={16} strokeWidth={1.5} />}
            {copied ? "Copied" : "Copy"}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-text-muted">No public link exists yet. You can revoke it at any time.</p>
      )}
    </Dialog>
  );
}
