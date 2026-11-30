import { SiteHeader } from "@/components/landing/Chrome";
import { Footer } from "@/components/landing/Footer";

export function ProsePage({ title, intro, children }: { title: string; intro?: string; children: React.ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main id="conteudo" className="mx-auto max-w-3xl px-4 py-16 md:px-6 md:py-24">
        <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">{title}</h1>
        {intro && <p className="mt-5 text-lg text-slate-300">{intro}</p>}
        <div className="mt-10 space-y-6 leading-relaxed text-slate-300 [&_code]:rounded [&_code]:bg-navy-950 [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-sm [&_code]:text-emerald-300 [&_h2]:mt-12 [&_h2]:text-xl [&_h2]:font-semibold [&_h2]:text-white [&_li]:ml-5 [&_li]:list-disc [&_strong]:text-white">
          {children}
        </div>
      </main>
      <Footer />
    </>
  );
}
