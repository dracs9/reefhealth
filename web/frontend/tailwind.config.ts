import type { Config } from "tailwindcss";

// Every colour is a CSS variable (styles/tokens.css) so a dark theme can be
// added later by redefining the variables, without touching components.
const v = (name: string) => `var(--${name})`;

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    fontSize: {
      xs: ["12px", "1.5"],
      sm: ["14px", "1.55"],
      base: ["16px", "1.6"],
      lg: ["20px", "1.4"],
      xl: ["28px", "1.25"],
      "2xl": ["40px", "1.15"],
      hero: ["48px", "1.1"],
    },
    extend: {
      colors: {
        bg: { DEFAULT: v("bg"), subtle: v("bg-subtle"), tint: v("bg-tint") },
        border: { DEFAULT: v("border"), strong: v("border-strong") },
        text: { DEFAULT: v("text"), muted: v("text-muted"), faint: v("text-faint") },
        primary: { DEFAULT: v("primary"), hover: v("primary-hover"), soft: v("primary-soft") },
        brand: { cyan: v("brand-cyan") },
        healthy: { DEFAULT: v("healthy"), soft: v("healthy-soft") },
        restored: { DEFAULT: v("restored"), soft: v("restored-soft") },
        degraded: { DEFAULT: v("degraded"), soft: v("degraded-soft") },
        noisy: { DEFAULT: v("noisy"), soft: v("noisy-soft") },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      borderRadius: { DEFAULT: "8px", md: "8px", lg: "12px" },
      maxWidth: { prose: "68ch", page: "1200px" },
      transitionTimingFunction: { out: "cubic-bezier(0.16, 1, 0.3, 1)" },
    },
  },
  plugins: [],
};

export default config;
