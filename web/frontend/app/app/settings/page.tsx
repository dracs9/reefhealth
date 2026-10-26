"use client";

import { Card, CardHeader } from "@/components/ui/primitives";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/format";

// Profile editing, password change and account deletion arrive in a later stage.
export default function SettingsPage() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <div className="space-y-6">
      <h1 className="text-xl">Settings</h1>
      <Card>
        <CardHeader title="Profile" />
        <dl className="grid gap-4 p-5 sm:grid-cols-2">
          {[
            ["Name", user.name],
            ["Email", `${user.email}${user.email_verified ? "" : " (not confirmed)"}`],
            ["Organization", user.organization ?? "—"],
            ["Member since", fmtDate(user.created_at)],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="text-xs text-text-faint">{k}</dt>
              <dd className="text-sm">{v}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <p className="text-sm text-text-muted">Editing your profile, changing your password and deleting your account are coming in the next release.</p>
    </div>
  );
}
