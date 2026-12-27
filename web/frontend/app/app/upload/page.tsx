"use client";

import { useRouter } from "next/navigation";
import { FileAudio, UploadCloud, X } from "lucide-react";
import { useRef, useState } from "react";
import { useDropzone } from "react-dropzone";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/Button";
import { Input, Select, Textarea } from "@/components/ui/Field";
import { Alert, Badge, Card } from "@/components/ui/primitives";
import { api, ApiError, uploadWithProgress } from "@/lib/api";
import { cn, fmtBytes } from "@/lib/format";
import { keys, useModels, useSites } from "@/lib/queries";
import type { ModelId, Site } from "@/lib/types";

const MAX_BYTES = 500 * 1024 * 1024;
const ACCEPT = {
  "audio/wav": [".wav"],
  "audio/x-wav": [".wav"],
  "audio/flac": [".flac"],
  "audio/aiff": [".aif", ".aiff"],
  "audio/x-aiff": [".aif", ".aiff"],
  "audio/mpeg": [".mp3"],
};
const NEW_SITE = "__new__";

type Phase = "idle" | "uploading" | "creating";

export default function UploadPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const sites = useSites();
  const models = useModels();
  const abort = useRef<AbortController | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [siteId, setSiteId] = useState("");
  const [newSite, setNewSite] = useState({ name: "", lat: "", lon: "" });
  const [meta, setMeta] = useState({ recorded_at: "", depth_m: "", hydrophone: "", notes: "" });
  const [model, setModel] = useState<ModelId>("fast");
  const [phase, setPhase] = useState<Phase>("idle");
  const [progress, setProgress] = useState(0);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: ACCEPT,
    maxSize: MAX_BYTES,
    multiple: false,
    disabled: phase !== "idle",
    onDropAccepted: ([f]) => {
      setFile(f);
      setFileError(null);
    },
    onDropRejected: ([r]) => {
      const code = r?.errors[0]?.code;
      setFileError(
        code === "file-too-large"
          ? `This file is ${fmtBytes(r.file.size)}; the limit is 500 MB.`
          : "Unsupported file. Use .wav, .flac, .aiff or .mp3.",
      );
    },
  });

  function validate() {
    const e: Record<string, string> = {};
    if (!file) e.file = "Choose a recording to analyze.";
    if (siteId === NEW_SITE) {
      if (!newSite.name.trim()) e.siteName = "Give the new site a name.";
      const lat = newSite.lat === "" ? null : Number(newSite.lat);
      const lon = newSite.lon === "" ? null : Number(newSite.lon);
      if (lat !== null && (Number.isNaN(lat) || lat < -90 || lat > 90)) e.lat = "Latitude is between -90 and 90.";
      if (lon !== null && (Number.isNaN(lon) || lon < -180 || lon > 180)) e.lon = "Longitude is between -180 and 180.";
      if ((lat === null) !== (lon === null)) e[lat === null ? "lat" : "lon"] = "Enter both coordinates or neither.";
    }
    if (meta.depth_m !== "" && (Number.isNaN(Number(meta.depth_m)) || Number(meta.depth_m) < 0))
      e.depth = "Depth is a positive number of metres.";
    return e;
  }

  async function submit() {
    const e = validate();
    setErrors(e);
    if (Object.keys(e).length || !file) return;
    abort.current = new AbortController();
    try {
      let site: string | null = siteId || null;
      if (siteId === NEW_SITE) {
        const created = await api<Site>("/sites", {
          method: "POST",
          json: {
            name: newSite.name.trim(),
            lat: newSite.lat === "" ? null : Number(newSite.lat),
            lon: newSite.lon === "" ? null : Number(newSite.lon),
          },
        });
        site = created.id;
        setSiteId(created.id);
        qc.invalidateQueries({ queryKey: keys.sites });
      }

      setPhase("uploading");
      setProgress(0);
      const presign = await api<{ upload_url: string; fields: Record<string, string>; object_key: string }>(
        "/uploads/presign",
        { method: "POST", json: { filename: file.name, content_type: file.type, size_bytes: file.size } },
      );
      await uploadWithProgress(presign.upload_url, presign.fields, file, setProgress, abort.current.signal);

      setPhase("creating");
      const created = await api<{ id: string }>("/analyses", {
        method: "POST",
        json: {
          object_key: presign.object_key,
          filename: file.name,
          site_id: site,
          model,
          metadata: {
            recorded_at: meta.recorded_at ? new Date(meta.recorded_at).toISOString() : null,
            depth_m: meta.depth_m === "" ? null : Number(meta.depth_m),
            hydrophone: meta.hydrophone.trim() || null,
            notes: meta.notes.trim() || null,
          },
        },
      });
      qc.invalidateQueries({ queryKey: ["analyses"] });
      router.push(`/app/analyses/${created.id}`);
    } catch (err) {
      setPhase("idle");
      setErrors({ form: err instanceof ApiError ? err.message : "Something went wrong. Please try again." });
    }
  }

  const busy = phase !== "idle";

  return (
    <div className="mx-auto max-w-[760px]">
      <h1 className="text-xl">New analysis</h1>
      <p className="mt-1 text-sm text-text-muted">Upload a hydrophone recording and describe where it was made.</p>

      <form
        className="mt-8 space-y-6"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        {errors.form && <Alert tone="noisy">{errors.form}</Alert>}

        {/* Recording */}
        <Card className="p-5 sm:p-6">
          <h2 className="text-base">Recording</h2>
          {file ? (
            <div className="mt-4 flex items-center gap-3 rounded-md border border-border bg-bg-subtle p-3">
              <FileAudio size={20} strokeWidth={1.5} className="shrink-0 text-primary" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{file.name}</p>
                <p className="num text-xs text-text-muted">{fmtBytes(file.size)}</p>
              </div>
              {!busy && (
                <button type="button" onClick={() => setFile(null)} className="rounded p-1 text-text-faint hover:text-text" aria-label="Remove file">
                  <X size={18} strokeWidth={1.5} />
                </button>
              )}
            </div>
          ) : (
            <div
              {...getRootProps()}
              className={cn(
                "mt-4 flex cursor-pointer flex-col items-center rounded-md border border-dashed px-6 py-10 text-center transition-colors duration-150",
                isDragActive ? "border-primary bg-primary-soft" : "border-border-strong hover:bg-bg-subtle",
                (errors.file || fileError) && "border-noisy",
              )}
            >
              <input {...getInputProps()} aria-label="Recording file" />
              <UploadCloud size={28} strokeWidth={1.5} className="text-primary" />
              <p className="mt-3 text-sm font-medium">{isDragActive ? "Drop the file here" : "Drag a recording here, or click to choose"}</p>
              <p className="mt-1 text-xs text-text-muted">.wav, .flac, .aiff, .mp3 · up to 500 MB · at least 5 seconds</p>
            </div>
          )}
          {(fileError || errors.file) && <p className="mt-2 text-xs text-noisy">{fileError ?? errors.file}</p>}
        </Card>

        {/* Metadata */}
        <Card className="space-y-4 p-5 sm:p-6">
          <h2 className="text-base">Where and when</h2>
          <Select label="Site" optional value={siteId} onChange={(e) => setSiteId(e.target.value)} disabled={busy}>
            <option value="">No site</option>
            {(sites.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
            <option value={NEW_SITE}>+ New site…</option>
          </Select>
          {siteId === NEW_SITE && (
            <div className="fade-in grid gap-4 rounded-md bg-bg-subtle p-4 sm:grid-cols-[2fr_1fr_1fr]">
              <Input label="Site name" value={newSite.name} onChange={(e) => setNewSite({ ...newSite, name: e.target.value })} error={errors.siteName} />
              <Input label="Latitude" optional inputMode="decimal" placeholder="-4.966" value={newSite.lat} onChange={(e) => setNewSite({ ...newSite, lat: e.target.value })} error={errors.lat} className="num" />
              <Input label="Longitude" optional inputMode="decimal" placeholder="119.283" value={newSite.lon} onChange={(e) => setNewSite({ ...newSite, lon: e.target.value })} error={errors.lon} className="num" />
            </div>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Recorded at" optional type="datetime-local" value={meta.recorded_at} onChange={(e) => setMeta({ ...meta, recorded_at: e.target.value })} disabled={busy} />
            <Input label="Depth (m)" optional inputMode="decimal" value={meta.depth_m} onChange={(e) => setMeta({ ...meta, depth_m: e.target.value })} error={errors.depth} disabled={busy} className="num" />
          </div>
          <Input label="Hydrophone" optional placeholder="e.g. HydroMoth, SoundTrap ST300" value={meta.hydrophone} onChange={(e) => setMeta({ ...meta, hydrophone: e.target.value })} disabled={busy} />
          <Textarea label="Notes" optional placeholder="Boat traffic, weather, time of day…" value={meta.notes} onChange={(e) => setMeta({ ...meta, notes: e.target.value })} disabled={busy} />
        </Card>

        {/* Model */}
        <Card className="p-5 sm:p-6">
          <fieldset>
            <legend className="text-base font-semibold">Model</legend>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {(models.data ?? []).map((m) => (
                <label
                  key={m.id}
                  className={cn(
                    "flex cursor-pointer flex-col rounded-md border p-4 transition-colors duration-150",
                    model === m.id ? "border-primary bg-primary-soft" : "border-border hover:bg-bg-subtle",
                    !m.available && "cursor-not-allowed opacity-60",
                  )}
                >
                  <span className="flex items-center gap-2">
                    <input
                      type="radio"
                      name="model"
                      value={m.id}
                      checked={model === m.id}
                      disabled={!m.available || busy}
                      onChange={() => setModel(m.id)}
                      className="accent-[var(--primary)]"
                    />
                    <span className="text-sm font-medium">{m.label}</span>
                    <Badge tone={m.id === "fast" ? "neutral" : "primary"} className="ml-auto">
                      {m.id === "fast" ? "Heuristic" : "Experimental"}
                    </Badge>
                  </span>
                  <span className="mt-2 text-xs leading-relaxed text-text-muted">{m.description}</span>
                  {!m.available && m.unavailable_reason && (
                    <span className="mt-2 text-xs text-degraded">Unavailable: {m.unavailable_reason}</span>
                  )}
                </label>
              ))}
            </div>
          </fieldset>
        </Card>

        {phase === "uploading" && (
          <div aria-live="polite">
            <div className="flex justify-between text-xs text-text-muted">
              <span>Uploading…</span>
              <span className="num">{Math.round(progress * 100)}%</span>
            </div>
            <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-bg-subtle">
              <div className="h-full rounded-full bg-primary transition-[width] duration-150" style={{ width: `${progress * 100}%` }} />
            </div>
          </div>
        )}

        <div className="flex flex-wrap justify-end gap-3">
          {phase === "uploading" && (
            <Button type="button" variant="ghost" onClick={() => abort.current?.abort()}>
              Cancel upload
            </Button>
          )}
          <Button type="submit" size="lg" loading={busy}>
            {phase === "creating" ? "Starting analysis…" : phase === "uploading" ? "Uploading…" : "Upload and analyze"}
          </Button>
        </div>
      </form>
    </div>
  );
}
