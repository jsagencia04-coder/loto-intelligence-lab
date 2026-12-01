import type { MetadataRoute } from "next";
import { SITE } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: "*", allow: "/", disallow: ["/api/", "/lab/entrar", "/lab/analista", "/lab/admin", "/lab/assinatura", "/lab/seguranca", "/assinar", "/checkout/", "/verificar-email", "/redefinir-senha"] }],
    sitemap: `${SITE.url}/sitemap.xml`,
  };
}
