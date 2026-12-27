"use client";

import { useState } from "react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "@/components/ui/primitives";

const stations = [
  { name: "Lagoon", scores: [61, 65, 64, 70, 68, 73, 76] },
  { name: "Outer reef", scores: [78, 74, 79, 82, 77, 80, 84] },
].map(({ name, scores }, site) => ({
  name,
  records: scores.map((score, i) => ({
    date: "Jun " + (i + 1), score,
    fish: [42, 38, 51, 48, 50, 54, 59][i] + site * 7,
    noise: [14, 16, 10, 12, 8, 11, 7][i] - site * 3,
  })),
}));

export default function Demo() {
  const [site, setSite] = useState(0);
  const [day, setDay] = useState(6);
  const { records, name } = stations[site];
  const selected = records[day];
  return (
    <section className="mx-auto max-w-page space-y-6 px-4 py-10 sm:px-6">
      <p className="rounded-xl bg-bg-tint p-4 text-sm">
        <strong>Demo Mode — Simulated data</strong> · Fictional sites and recordings. Live analysis and accounts are unavailable here.
      </p>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl">Reef monitoring</h1>
        <select aria-label="Monitoring site" className="rounded-lg border border-border p-2" value={site}
          onChange={e => setSite(Number(e.target.value))}>
          {stations.map((s, i) => <option key={s.name} value={i}>{s.name}</option>)}
        </select>
      </div>
      <h2>{name} · {selected.date} · 06:00 UTC</h2>
      <div className="grid gap-4 sm:grid-cols-3">
        {[["Condition score", selected.score + " / 100"], ["Fish calls", selected.fish + " / min"], ["Boat noise", selected.noise + "% of clip"]].map(([label, value]) =>
          <Card key={label} className="p-5"><p className="text-sm text-text-muted">{label}</p>
            <strong className="text-2xl text-primary">{value}</strong></Card>)}
      </div>
      <Card className="p-5">
        <h2 className="mb-4">Condition score · 7 days</h2>
        <ResponsiveContainer width="100%" height={220}>
          <AreaChart data={records}>
            <XAxis dataKey="date" fontSize={12} />
            <YAxis domain={[0,100]} width={32} fontSize={12} />
            <Tooltip />
            <Area dataKey="score" stroke="#03786f" strokeWidth={3} fill="#bcebe4" dot />
          </AreaChart>
        </ResponsiveContainer>
      </Card>
      <h2>Recording history · Select a clip to inspect its indicators</h2>
      <Card>{records.map((r,i) =>
        <button key={r.date} aria-pressed={day === i} onClick={() => setDay(i)}
          className="flex w-full justify-between border-b border-border p-4 text-sm hover:bg-bg-tint aria-pressed:bg-bg-tint">
          <span>{r.date} · 60 s</span><span>Score {r.score} / 100</span>
        </button>)}</Card>
    </section>
  );
}
