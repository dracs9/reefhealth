/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_URL?.replace(/\/$/, "") || (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");
const demo = process.env.NEXT_PUBLIC_DEMO_MODE === "true" || !backend;
if (!demo && process.env.VERCEL && !backend.startsWith("https://")) throw Error("HTTPS backend required");

const nextConfig = {
  ...(process.env.VERCEL ? {} : { output: "standalone" }),
  env: { NEXT_PUBLIC_DEMO_MODE: String(demo) },
  outputFileTracingRoot: process.cwd(),
  reactStrictMode: true,
  // The browser talks to the API same-origin through /api, so the httpOnly
  // refresh cookie and the session marker cookie both live on this origin.
  async rewrites() {
    if (demo) return [];
    return [{ source: "/api/:path*", destination: `${backend}/:path*` }];
  },
};

export default nextConfig;
