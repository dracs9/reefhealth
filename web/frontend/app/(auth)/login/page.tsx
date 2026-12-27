"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Field";
import { Alert } from "@/components/ui/primitives";
import { useAuth } from "@/lib/auth";
import { isEmail, useFormState } from "@/lib/useForm";

function safeNext(next: string | null) {
  return next && next.startsWith("/app") ? next : "/app";
}

function LoginForm() {
  const { login } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { errors, pending, run } = useFormState<"email" | "password">();

  return (
    <>
      <h1 className="text-lg font-semibold">Sign in</h1>
      <p className="mt-1 text-sm text-text-muted">
        New here?{" "}
        <Link href="/signup" className="font-medium text-primary hover:text-primary-hover">
          Create an account
        </Link>
      </p>
      <form
        className="mt-6 flex flex-col gap-4"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          run(
            () => ({
              ...(!isEmail(email) && { email: "Enter a valid email address." }),
              ...(!password && { password: "Enter your password." }),
            }),
            async () => {
              await login(email, password);
              router.replace(safeNext(params.get("next")));
            },
          );
        }}
      >
        {errors.form && <Alert tone="noisy">{errors.form}</Alert>}
        <Input label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} />
        <div className="flex flex-col gap-1.5">
          <Input
            label="Password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={errors.password}
          />
          <Link href="/forgot-password" className="self-end text-xs text-primary hover:text-primary-hover">
            Forgot password?
          </Link>
        </div>
        <Button type="submit" loading={pending} className="mt-1 w-full">
          Sign in
        </Button>
      </form>
    </>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
