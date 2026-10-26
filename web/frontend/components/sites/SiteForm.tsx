"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Input, Textarea } from "@/components/ui/Field";
import { Alert } from "@/components/ui/primitives";
import { Dialog } from "@/components/ui/radix";
import { api, ApiError } from "@/lib/api";
import type { Site } from "@/lib/types";

/** Edit a site's name, coordinates and description. */
export function EditSiteDialog({
  site,
  open,
  onOpenChange,
  onSaved,
}: {
  site: Site;
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onSaved: (s: Site) => void;
}) {
  const [form, setForm] = useState({
    name: site.name,
    lat: site.lat?.toString() ?? "",
    lon: site.lon?.toString() ?? "",
    description: site.description ?? "",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  async function save() {
    const e: Record<string, string> = {};
    const lat = form.lat.trim() === "" ? null : Number(form.lat);
    const lon = form.lon.trim() === "" ? null : Number(form.lon);
    if (!form.name.trim()) e.name = "A site needs a name.";
    if (lat !== null && (Number.isNaN(lat) || lat < -90 || lat > 90)) e.lat = "Latitude is between -90 and 90.";
    if (lon !== null && (Number.isNaN(lon) || lon < -180 || lon > 180)) e.lon = "Longitude is between -180 and 180.";
    if ((lat === null) !== (lon === null)) e[lat === null ? "lat" : "lon"] = "Enter both coordinates or neither.";
    setErrors(e);
    if (Object.keys(e).length) return;
    setBusy(true);
    try {
      const saved = await api<Site>(`/sites/${site.id}`, {
        method: "PATCH",
        json: { name: form.name.trim(), lat, lon, description: form.description.trim() || null },
      });
      onSaved(saved);
      onOpenChange(false);
    } catch (err) {
      setErrors({ form: err instanceof ApiError ? err.message : "Could not save the site." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Edit site"
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button loading={busy} onClick={save}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {errors.form && <Alert tone="noisy">{errors.form}</Alert>}
        <Input label="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} error={errors.name} />
        <div className="grid grid-cols-2 gap-3">
          <Input label="Latitude" optional inputMode="decimal" className="num" value={form.lat} onChange={(e) => setForm({ ...form, lat: e.target.value })} error={errors.lat} />
          <Input label="Longitude" optional inputMode="decimal" className="num" value={form.lon} onChange={(e) => setForm({ ...form, lon: e.target.value })} error={errors.lon} />
        </div>
        <Textarea label="Description" optional value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
      </div>
    </Dialog>
  );
}
