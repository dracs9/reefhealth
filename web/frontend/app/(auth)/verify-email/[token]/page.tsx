"use client";
import { useParams } from "next/navigation";

import { CheckCircle2, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { LinkButton } from "@/components/ui/Button";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";

export default function VerifyEmailPage() {
  const params = useParams<{ token: string }>();
  const { user, setUser } = useAuth();
  const [state, setState] = useState<"pending" | "ok" | "error">("pending");
  const [message, setMessage] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // tokens are single-use; StrictMode would double-fire
    started.current = true;
    api<User>("/auth/verify-email", { method: "POST", json: { token: params.token } })
      .then((u) => {
        setState("ok");
        if (user) setUser(u);
      })
      .catch((e) => {
        setState("error");
        setMessage(e instanceof ApiError ? e.message : "Verification failed.");
      });
  }, [params.token, user, setUser]);

  if (state === "pending") return <p className="text-sm text-text-muted">Confirming your email…</p>;

  return state === "ok" ? (
    <div className="text-center">
      <CheckCircle2 size={32} strokeWidth={1.5} className="mx-auto text-healthy" />
      <h1 className="mt-3 text-lg font-semibold">Email confirmed</h1>
      <p className="mt-1 text-sm text-text-muted">The 3-analysis limit is lifted.</p>
      <LinkButton href="/app" className="mt-6 w-full">
        Go to your reefs
      </LinkButton>
    </div>
  ) : (
    <div className="text-center">
      <XCircle size={32} strokeWidth={1.5} className="mx-auto text-noisy" />
      <h1 className="mt-3 text-lg font-semibold">This link didn&rsquo;t work</h1>
      <p className="mt-1 text-sm text-text-muted">{message} Sign in to send a new confirmation email.</p>
      <LinkButton href="/app" variant="secondary" className="mt-6 w-full">
        Continue
      </LinkButton>
    </div>
  );
}
