"use client";

import { useRouter } from "next/navigation";
import { KeyRound } from "lucide-react";
import { useState } from "react";
import { PasswordStrength } from "@/app/(auth)/PasswordStrength";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Field";
import { Alert, Badge, Card, CardHeader } from "@/components/ui/primitives";
import { Dialog } from "@/components/ui/radix";
import { api, setAccessToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/format";
import type { Session, User } from "@/lib/types";
import { useFormState } from "@/lib/useForm";

function ProfileCard({ user, onSaved }: { user: User; onSaved: (u: User) => void }) {
  const [name, setName] = useState(user.name);
  const [org, setOrg] = useState(user.organization ?? "");
  const [saved, setSaved] = useState(false);
  const { errors, pending, run } = useFormState<"name">();
  return (
    <Card>
      <CardHeader title="Profile" description={`Member since ${fmtDate(user.created_at)}`} />
      <form
        className="grid gap-4 p-5 sm:grid-cols-2"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          setSaved(false);
          run(
            () => (name.trim() ? {} : { name: "Enter your name." }),
            async () => {
              onSaved(await api<User>("/me", { method: "PATCH", json: { name: name.trim(), organization: org } }));
              setSaved(true);
            },
          );
        }}
      >
        {errors.form && <Alert tone="noisy" className="sm:col-span-2">{errors.form}</Alert>}
        <Input label="Name" value={name} onChange={(e) => setName(e.target.value)} error={errors.name} />
        <Input label="Organization" optional value={org} onChange={(e) => setOrg(e.target.value)} />
        <div className="sm:col-span-2">
          <p className="text-xs text-text-faint">Email</p>
          <p className="text-sm">
            {user.email}{" "}
            <Badge tone={user.email_verified ? "healthy" : "degraded"} className="ml-1">
              {user.email_verified ? "Confirmed" : "Not confirmed"}
            </Badge>
          </p>
        </div>
        <div className="flex items-center gap-3 sm:col-span-2">
          <Button type="submit" loading={pending}>
            Save profile
          </Button>
          {saved && <span className="text-sm text-text-muted" role="status">Saved.</span>}
        </div>
      </form>
    </Card>
  );
}

function PasswordCard() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);
  const { errors, pending, run } = useFormState<"current_password" | "new_password">();
  return (
    <Card>
      <CardHeader title="Password" description="Changing it signs you out on every other device." />
      <form
        className="grid gap-4 p-5 sm:max-w-[420px]"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          setDone(false);
          run(
            () => ({
              ...(!current && { current_password: "Enter your current password." }),
              ...(next.length < 8 && { new_password: "Use at least 8 characters." }),
            }),
            async () => {
              const s = await api<Session>("/me/password", {
                method: "POST",
                json: { current_password: current, new_password: next },
              });
              setAccessToken(s.access_token);
              setCurrent("");
              setNext("");
              setDone(true);
            },
          );
        }}
      >
        {errors.form && <Alert tone="noisy">{errors.form}</Alert>}
        {done && <Alert tone="primary">Password changed. Other sessions were signed out.</Alert>}
        <Input label="Current password" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} error={errors.current_password} />
        <div className="flex flex-col gap-2">
          <Input label="New password" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} error={errors.new_password} />
          <PasswordStrength password={next} />
        </div>
        <div>
          <Button type="submit" loading={pending}>
            Change password
          </Button>
        </div>
      </form>
    </Card>
  );
}

function DangerCard() {
  const router = useRouter();
  const { logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const { errors, pending, run } = useFormState<"password">();
  return (
    <Card>
      <CardHeader
        title="Delete account"
        description="Removes your account, sites, uploaded recordings, spectrograms and reports. Share links stop working. This cannot be undone."
      />
      <div className="p-5">
        <Button variant="danger" onClick={() => setOpen(true)}>
          Delete account…
        </Button>
      </div>
      <Dialog
        open={open}
        onOpenChange={(o) => {
          setOpen(o);
          setPassword("");
        }}
        title="Delete your account?"
        description="Everything you uploaded is deleted permanently. Enter your password to confirm."
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={pending}
              onClick={() =>
                run(
                  () => (password ? {} : { password: "Enter your password." }),
                  async () => {
                    await api("/me", { method: "DELETE", json: { password } });
                    await logout().catch(() => undefined);
                    router.replace("/");
                  },
                )
              }
            >
              Delete everything
            </Button>
          </>
        }
      >
        {errors.form && <Alert tone="noisy" className="mb-3">{errors.form}</Alert>}
        <Input label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} error={errors.password} />
      </Dialog>
    </Card>
  );
}

export default function SettingsPage() {
  const { user, setUser } = useAuth();
  if (!user) return null;
  return (
    <div className="mx-auto max-w-[760px] space-y-6">
      <h1 className="text-xl">Settings</h1>
      <ProfileCard user={user} onSaved={setUser} />
      <PasswordCard />
      <Card>
        <CardHeader
          title={
            <span className="inline-flex items-center gap-2">
              API key <Badge>Coming later</Badge>
            </span>
          }
          description="Programmatic uploads from recorders and field stations. Not available yet."
        />
        <div className="flex items-center gap-3 p-5 text-sm text-text-faint">
          <KeyRound size={18} strokeWidth={1.5} /> No key issued.
        </div>
      </Card>
      <DangerCard />
    </div>
  );
}
