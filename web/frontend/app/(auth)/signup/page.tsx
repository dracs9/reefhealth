"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Checkbox, Input } from "@/components/ui/Field";
import { Alert } from "@/components/ui/primitives";
import { useAuth } from "@/lib/auth";
import { isEmail, useFormState } from "@/lib/useForm";
import { PasswordStrength } from "../PasswordStrength";

type F = "name" | "email" | "password" | "organization" | "consent";

export default function SignupPage() {
  const { signup } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({ name: "", email: "", password: "", organization: "", consent: false });
  const { errors, pending, run } = useFormState<F>();
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));

  return (
    <>
      <h1 className="text-lg font-semibold">Create your account</h1>
      <p className="mt-1 text-sm text-text-muted">
        Already have one?{" "}
        <Link href="/login" className="font-medium text-primary hover:text-primary-hover">
          Sign in
        </Link>
      </p>
      <form
        className="mt-6 flex flex-col gap-4"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          run(
            () => ({
              ...(!form.name.trim() && { name: "Enter your name." }),
              ...(!isEmail(form.email) && { email: "Enter a valid email address." }),
              ...(form.password.length < 8 && { password: "Use at least 8 characters." }),
              ...(!form.consent && { consent: "You need to accept the terms to continue." }),
            }),
            async () => {
              await signup({ ...form, organization: form.organization.trim() || undefined });
              router.replace("/app");
            },
          );
        }}
      >
        {errors.form && <Alert tone="noisy">{errors.form}</Alert>}
        <Input label="Name" autoComplete="name" value={form.name} onChange={set("name")} error={errors.name} />
        <Input label="Email" type="email" autoComplete="email" value={form.email} onChange={set("email")} error={errors.email} />
        <div className="flex flex-col gap-2">
          <Input
            label="Password"
            type="password"
            autoComplete="new-password"
            value={form.password}
            onChange={set("password")}
            error={errors.password}
            hint="At least 8 characters. A short phrase works well."
          />
          <PasswordStrength password={form.password} />
        </div>
        <Input
          label="Organization"
          optional
          autoComplete="organization"
          value={form.organization}
          onChange={set("organization")}
          error={errors.organization}
        />
        <Checkbox
          checked={form.consent}
          onChange={set("consent")}
          error={errors.consent}
          label={
            <>
              I agree to the processing of my recordings as described in the{" "}
              <Link href="/privacy" className="text-primary hover:text-primary-hover">
                privacy notice
              </Link>
              .
            </>
          }
        />
        <Button type="submit" loading={pending} className="mt-1 w-full">
          Create account
        </Button>
      </form>
    </>
  );
}
