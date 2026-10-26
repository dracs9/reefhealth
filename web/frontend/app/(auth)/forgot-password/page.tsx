"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Field";
import { Alert } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { isEmail, useFormState } from "@/lib/useForm";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const { errors, pending, run } = useFormState<"email">();

  return (
    <>
      <h1 className="text-lg font-semibold">Reset your password</h1>
      {sent ? (
        <div className="mt-4 space-y-4">
          <Alert tone="primary">
            If an account exists for <strong className="font-medium">{email}</strong>, a reset link is on its
            way. It is valid for one hour.
          </Alert>
          <Link href="/login" className="text-sm font-medium text-primary hover:text-primary-hover">
            Back to sign in
          </Link>
        </div>
      ) : (
        <>
          <p className="mt-1 text-sm text-text-muted">We&rsquo;ll email you a link to choose a new password.</p>
          <form
            className="mt-6 flex flex-col gap-4"
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              run(
                () => (!isEmail(email) ? { email: "Enter a valid email address." } : {}),
                async () => {
                  await api("/auth/forgot-password", { method: "POST", json: { email } });
                  setSent(true);
                },
              );
            }}
          >
            {errors.form && <Alert tone="noisy">{errors.form}</Alert>}
            <Input label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} />
            <Button type="submit" loading={pending} className="w-full">
              Send reset link
            </Button>
            <Link href="/login" className="text-center text-sm text-text-muted hover:text-text">
              Back to sign in
            </Link>
          </form>
        </>
      )}
    </>
  );
}
