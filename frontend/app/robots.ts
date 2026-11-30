import type { MetadataRoute } from "next";
import { SITE } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: "*", allow: "/", disallow: ["/api/", "/lab/entrar", "/lab/analista", "/lab/admin"] }],
    sitemap: `${SITE.url}/sitemap.xml`,
  };
}
