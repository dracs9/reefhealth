"use client";

import { AudioLines } from "lucide-react";
import { useState } from "react";
import { ClassBars, HealthGauge } from "@/components/report/Condition";
import { Stepper } from "@/components/report/Stepper";
import { Button } from "@/components/ui/Button";
import { Checkbox, Input, Select, Textarea } from "@/components/ui/Field";
import { Logo } from "@/components/ui/Logo";
import { Alert, Badge, Card, CardHeader, ClassBadge, EmptyState, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { Dialog, Tabs, Tooltip } from "@/components/ui/radix";

const swatches = [
  "bg", "bg-subtle", "bg-tint", "border", "border-strong", "text", "text-muted", "text-faint",
  "primary", "primary-hover", "primary-soft", "brand-cyan",
  "healthy", "healthy-soft", "restored", "restored-soft", "degraded", "degraded-soft", "noisy", "noisy-soft",
];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-border py-10">
      <h2 className="mb-5 text-sm font-medium uppercase tracking-wide text-text-faint">{title}</h2>
      {children}
    </section>
  );
}

export default function UiPreview() {
  const [open, setOpen] = useState(false);
  return (
    <main className="mx-auto max-w-page px-4 py-12 sm:px-6">
      <Logo />
      <h1 className="mt-8 text-xl sm:text-[28px]">Design system</h1>
      <p className="mt-2 text-text-muted">Tokens and base components. Internal preview page.</p>

      <Section title="Colour tokens">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-5">
          {swatches.map((s) => (
            <div key={s} className="overflow-hidden rounded-md border border-border">
              <div className="h-12" style={{ background: `var(--${s})` }} />
              <p className="num px-2 py-1.5 text-xs text-text-muted">--{s}</p>
            </div>
          ))}
        </div>
      </Section>

      <Section title="Type scale">
        <div className="space-y-2">
          <p className="text-hero font-semibold">48 Listen to the reef.</p>
          <p className="text-2xl font-semibold">40 Heading</p>
          <p className="text-xl font-semibold">28 Heading</p>
          <p className="text-lg font-semibold">20 Heading</p>
          <p className="text-base">16 Body text, line height 1.6.</p>
          <p className="text-sm">14 Secondary text</p>
          <p className="text-xs">12 Caption</p>
          <p className="num text-base">ACI 236.0 · 12.4 kHz · −41.2 dBFS</p>
        </div>
      </Section>

      <Section title="Buttons">
        <div className="flex flex-wrap gap-3">
          <Button>Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="danger">Danger</Button>
          <Button loading>Loading</Button>
          <Button disabled>Disabled</Button>
          <Button size="sm">Small</Button>
          <Button size="lg">Large</Button>
        </div>
      </Section>

      <Section title="Form fields">
        <div className="grid max-w-[720px] gap-4 sm:grid-cols-2">
          <Input label="Email" placeholder="you@example.org" />
          <Input label="Depth (m)" optional hint="Metres below the surface." />
          <Input label="With error" error="Enter a valid email address." defaultValue="ana@" />
          <Select label="Site">
            <option>Badi, Spermonde</option>
            <option>House reef</option>
          </Select>
          <Textarea label="Notes" optional className="sm:col-span-2" />
          <Checkbox label="I agree to the processing of my recordings." />
        </div>
      </Section>

      <Section title="Badges">
        <div className="flex flex-wrap gap-2">
          <ClassBadge value="Healthy" />
          <ClassBadge value="Restored" />
          <ClassBadge value="Degraded" />
          <Badge>Neutral</Badge>
          <Badge tone="primary">Experimental</Badge>
          <Badge tone="noisy">Failed</Badge>
        </div>
      </Section>

      <Section title="Cards, tabs, table">
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader title="Card title" description="Cards use a 1px border and no shadow." />
            <div className="p-5">
              <Tabs
                tabs={[
                  { value: "a", label: "Indicators", content: <p className="text-sm text-text-muted">Tab one content.</p> },
                  { value: "b", label: "Bands", content: <p className="text-sm text-text-muted">Tab two content.</p> },
                ]}
              />
            </div>
          </Card>
          <Card>
            <Table>
              <thead>
                <tr>
                  <Th>Recording</Th>
                  <Th className="text-right">Score</Th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <Td>H.BaF1.wav</Td>
                  <Td className="num text-right">94</Td>
                </tr>
                <tr>
                  <Td>house_reef_0600.flac</Td>
                  <Td className="num text-right">61</Td>
                </tr>
              </tbody>
            </Table>
          </Card>
        </div>
      </Section>

      <Section title="Report pieces">
        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="grid gap-6 p-5 sm:grid-cols-[200px_1fr] sm:items-center">
            <HealthGauge score={72} cls="Healthy" />
            <ClassBars probabilities={{ Healthy: 0.58, Restored: 0.3, Degraded: 0.12 }} />
          </Card>
          <Card className="p-5">
            <Stepper status="processing" stage="extracting" />
          </Card>
        </div>
      </Section>

      <Section title="Feedback">
        <div className="grid gap-4 lg:grid-cols-2">
          <Alert tone="primary" title="Note">Health scores are experimental estimates.</Alert>
          <Alert tone="noisy" title="The analysis failed">The recording is 3.0 s long; at least 5 s is needed.</Alert>
          <Card>
            <EmptyState icon={<AudioLines size={20} strokeWidth={1.5} />} title="No analyses yet" action={<Button>New analysis</Button>}>
              Upload a recording to get started.
            </EmptyState>
          </Card>
          <div className="space-y-3">
            <Skeleton className="h-6 w-1/2" />
            <Skeleton className="h-24 w-full" />
            <div className="flex gap-3">
              <Tooltip content="Tooltips: 150 ms delay, 1px border, no glow.">
                <Button variant="secondary">Hover for tooltip</Button>
              </Tooltip>
              <Button variant="secondary" onClick={() => setOpen(true)}>
                Open dialog
              </Button>
            </div>
          </div>
        </div>
        <Dialog
          open={open}
          onOpenChange={setOpen}
          title="Delete this analysis?"
          description="The report and the uploaded audio are removed permanently."
          footer={
            <>
              <Button variant="secondary" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button variant="danger" onClick={() => setOpen(false)}>
                Delete
              </Button>
            </>
          }
        />
      </Section>
    </main>
  );
}
