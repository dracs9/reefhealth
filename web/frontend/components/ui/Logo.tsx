import Image from "next/image";
import Link from "next/link";
import { cn } from "@/lib/format";

/** Header lockup: the mark (recoloured to --primary) + "Marine AI" in Inter 600. */
export function Logo({ href = "/", size = 30, className }: { href?: string; size?: number; className?: string }) {
  return (
    <Link href={href} className={cn("inline-flex items-center gap-2.5 text-text", className)}>
      <Image src="/logo-mark.png" alt="" width={size} height={size} priority />
      <span className="text-[17px] font-semibold tracking-[-0.01em]">Marine AI</span>
    </Link>
  );
}
