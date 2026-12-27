export default function sitemap() {
  const base = process.env.NEXT_PUBLIC_SITE_URL || "https://" + (process.env.VERCEL_PROJECT_PRODUCTION_URL || "marine-ai-vert.vercel.app");
  return ["", "/demo", "/contact", "/methodology", "/privacy"].map(path => ({ url: base + path }));
}
