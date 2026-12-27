import { cn } from "@/lib/format";

/** Rough strength from length and character variety. Guidance, not a policy. */
export function passwordStrength(pw: string): { score: 0 | 1 | 2 | 3 | 4; label: string } {
  if (!pw) return { score: 0, label: "" };
  let s = 0;
  if (pw.length >= 8) s++;
  if (pw.length >= 12) s++;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) s++;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) s++;
  if (pw.length >= 16) s = Math.max(s, 3);
  const score = Math.min(Math.max(s, 1), 4) as 1 | 2 | 3 | 4;
  return { score, label: ["", "Weak", "Fair", "Good", "Strong"][score] };
}

export function PasswordStrength({ password }: { password: string }) {
  const { score, label } = passwordStrength(password);
  const color = score <= 1 ? "bg-noisy" : score === 2 ? "bg-degraded" : "bg-healthy";
  return (
    <div className="flex items-center gap-3" aria-live="polite">
      <div className="grid flex-1 grid-cols-4 gap-1">
        {[1, 2, 3, 4].map((i) => (
          <span key={i} className={cn("h-1 rounded-full transition-colors duration-150", i <= score ? color : "bg-border")} />
        ))}
      </div>
      <span className="w-12 text-right text-xs text-text-muted">{label}</span>
    </div>
  );
}
