import { SiteHeader } from "@/components/landing/Chrome";
import { Footer } from "@/components/landing/Footer";

export function PublicShell({ children, narrow }: { children: React.ReactNode; narrow?: boolean }) {
  return (
    <>
      <SiteHeader />
      <main id="conteudo" className={`mx-auto px-4 py-14 md:px-6 md:py-20 ${narrow ? "max-w-xl" : "max-w-7xl"}`}>{children}</main>
      <Footer />
    </>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block text-sm text-slate-300">
      <span className="mb-1.5 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  );
}
