"use client";
import { useParams } from "next/navigation";

import Link from "next/link";
import { useState } from "react";
import { Button, LinkButton } from "@/components/ui/Button";
import { Input } from "@/components/ui/Field";
import { Alert } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useFormState } from "@/lib/useForm";
import { PasswordStrength } from "../../PasswordStrength";

export default function ResetPasswordPage() {
  const params = useParams<{ token: string }>();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const { errors, pending, run } = useFormState<"password" | "confirm">();

  if (done) {
    return (
      <>
        <h1 className="text-lg font-semibold">Password updated</h1>
        <p className="mt-2 text-sm text-text-muted">You have been signed out everywhere. Sign in with your new password.</p>
        <LinkButton href="/login" className="mt-6 w-full">
          Sign in
        </LinkButton>
      </>
    );
  }

  return (
    <>
      <h1 className="text-lg font-semibold">Choose a new password</h1>
      <form
        className="mt-6 flex flex-col gap-4"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          run(
            () => ({
              ...(password.length < 8 && { password: "Use at least 8 characters." }),
              ...(confirm !== password && { confirm: "The passwords don't match." }),
            }),
            async () => {
              await api("/auth/reset-password", { method: "POST", json: { token: params.token, password } });
              setDone(true);
            },
          );
        }}
      >
        {errors.form && (
          <Alert tone="noisy">
            {errors.form}{" "}
            <Link href="/forgot-password" className="font-medium text-primary">
              Request a new link
            </Link>
          </Alert>
        )}
        <div className="flex flex-col gap-2">
          <Input label="New password" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} error={errors.password} />
          <PasswordStrength password={password} />
        </div>
        <Input label="Confirm password" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} error={errors.confirm} />
        <Button type="submit" loading={pending} className="w-full">
          Update password
        </Button>
      </form>
    </>
  );
}
