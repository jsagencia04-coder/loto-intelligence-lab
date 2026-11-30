"use client";

import Script from "next/script";
import { useConsent } from "@/lib/consent";

// Carrega um script de analytics (ex.: Plausible/Umami auto-hospedado) SOMENTE após consentimento.
const SRC = process.env.NEXT_PUBLIC_ANALYTICS_SRC;
const DOMAIN = process.env.NEXT_PUBLIC_ANALYTICS_DOMAIN;

export function Analytics() {
  const consent = useConsent();
  if (!SRC || !consent?.analytics) return null;
  return <Script src={SRC} data-domain={DOMAIN} strategy="afterInteractive" />;
}
