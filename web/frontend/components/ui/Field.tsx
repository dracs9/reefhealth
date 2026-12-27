import {
  forwardRef,
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";
import { cn } from "@/lib/format";

const control =
  "w-full rounded-md border bg-bg px-3 text-sm text-text placeholder:text-text-faint " +
  "transition-colors duration-150 ease-out focus:outline-none focus-visible:outline-none " +
  "focus:border-primary focus:ring-2 focus:ring-primary-soft disabled:bg-bg-subtle";

function Wrapper({
  id,
  label,
  hint,
  error,
  optional,
  children,
}: {
  id: string;
  label?: ReactNode;
  hint?: ReactNode;
  error?: string;
  optional?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={id} className="text-sm font-medium text-text">
          {label}
          {optional && <span className="ml-1 font-normal text-text-faint">(optional)</span>}
        </label>
      )}
      {children}
      {error ? (
        <p id={`${id}-error`} className="text-xs text-noisy" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-xs text-text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

type Common = { label?: ReactNode; hint?: ReactNode; error?: string; optional?: boolean };

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & Common>(
  function Input({ label, hint, error, optional, className, id, ...rest }, ref) {
    const auto = useId();
    const fid = id ?? auto;
    return (
      <Wrapper id={fid} label={label} hint={hint} error={error} optional={optional}>
        <input
          ref={ref}
          id={fid}
          aria-invalid={!!error || undefined}
          aria-describedby={error ? `${fid}-error` : hint ? `${fid}-hint` : undefined}
          className={cn(control, "h-10", error ? "border-noisy" : "border-border-strong", className)}
          {...rest}
        />
      </Wrapper>
    );
  },
);

export const Textarea = forwardRef<
  HTMLTextAreaElement,
  TextareaHTMLAttributes<HTMLTextAreaElement> & Common
>(function Textarea({ label, hint, error, optional, className, id, ...rest }, ref) {
  const auto = useId();
  const fid = id ?? auto;
  return (
    <Wrapper id={fid} label={label} hint={hint} error={error} optional={optional}>
      <textarea
        ref={ref}
        id={fid}
        aria-invalid={!!error || undefined}
        className={cn(control, "min-h-[88px] py-2", error ? "border-noisy" : "border-border-strong", className)}
        {...rest}
      />
    </Wrapper>
  );
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement> & Common>(
  function Select({ label, hint, error, optional, className, id, children, ...rest }, ref) {
    const auto = useId();
    const fid = id ?? auto;
    return (
      <Wrapper id={fid} label={label} hint={hint} error={error} optional={optional}>
        <select
          ref={ref}
          id={fid}
          aria-invalid={!!error || undefined}
          className={cn(control, "h-10 pr-8", error ? "border-noisy" : "border-border-strong", className)}
          {...rest}
        >
          {children}
        </select>
      </Wrapper>
    );
  },
);

export function Checkbox({
  label,
  error,
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & { label: ReactNode; error?: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="flex items-start gap-2.5 text-sm text-text-muted">
        <input
          id={id}
          type="checkbox"
          className="mt-[3px] h-4 w-4 shrink-0 rounded border-border-strong accent-[var(--primary)]"
          {...rest}
        />
        <span>{label}</span>
      </label>
      {error && (
        <p className="pl-6 text-xs text-noisy" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
