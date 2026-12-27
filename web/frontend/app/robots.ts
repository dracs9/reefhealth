import sitemap from "./sitemap";
export default function robots() {
  return { rules: { userAgent: "*", allow: "/", disallow: ["/app/", "/r/", "/api/"] }, sitemap: sitemap()[0].url + "/sitemap.xml" };
}
