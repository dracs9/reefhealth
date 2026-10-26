"use client";

import { useState } from "react";
import { ApiError } from "./api";

/** Tiny form helper: field errors (client + server), a form-level error, pending state. */
export function useFormState<F extends string>() {
  type Errors = Partial<Record<F | "form", string>>;
  const [errors, setErrors] = useState<Errors>({});
  const [pending, setPending] = useState(false);

  async function run(validate: () => Partial<Record<F, string>>, action: () => Promise<void>) {
    const clientErrors = validate() as Errors;
    if (Object.keys(clientErrors).length) {
      setErrors(clientErrors);
      return;
    }
    setErrors({});
    setPending(true);
    try {
      await action();
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors((Object.keys(err.fields).length ? err.fields : { form: err.message }) as Errors);
      } else {
        setErrors({ form: "Something went wrong. Please try again." } as Errors);
      }
    } finally {
      setPending(false);
    }
  }

  return { errors, setErrors, pending, run };
}

export const isEmail = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim());
