import Link from "next/link";
import type { ReactNode } from "react";
import { TrelonLogo } from "./brand/TrelonLogo";

type LegalPageLayoutProps = {
  title: string;
  lastUpdated: string;
  activePath: "/privacy" | "/terms" | "/refund" | "/contact";
  children: ReactNode;
};

const NAV_LINKS: Array<{ href: "/privacy" | "/terms" | "/refund" | "/contact"; label: string }> = [
  { href: "/privacy", label: "Privacy Policy" },
  { href: "/terms", label: "Terms & Conditions" },
  { href: "/refund", label: "Refund Policy" },
  { href: "/contact", label: "Contact Us" },
];

export default function LegalPageLayout({
  title,
  lastUpdated,
  activePath,
  children,
}: LegalPageLayoutProps) {
  return (
    <div className="min-h-screen bg-[#040711] text-slate-200 flex flex-col">
      <header className="sticky top-0 z-30 border-b border-white/[0.08] bg-[#040711]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-4 sm:px-6">
          <Link href="/" className="inline-flex items-center gap-2.5">
            <TrelonLogo className="h-7 w-auto" />
          </Link>
          <Link
            href="/"
            className="rounded-full border border-white/15 bg-white/5 px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-white/10"
          >
            ← Back to Studio
          </Link>
        </div>
      </header>

      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-10 sm:px-6 sm:py-14">
        <div className="mb-8 flex flex-wrap gap-2">
          {NAV_LINKS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                activePath === item.href
                  ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow"
                  : "border border-white/10 bg-white/[0.03] text-slate-300 hover:border-violet-500/40 hover:text-white"
              }`}
            >
              {item.label}
            </Link>
          ))}
        </div>

        <article className="rounded-3xl border border-white/10 bg-[#0b1020]/90 p-6 sm:p-10 shadow-2xl space-y-6">
          <div className="border-b border-white/10 pb-5">
            <h1 className="text-2xl sm:text-3xl font-extrabold text-white">
              {title}
            </h1>
            <p className="mt-2 text-xs text-slate-400">
              Last updated: {lastUpdated} · Applies to{" "}
              <span className="text-slate-200">trelonlabs.com</span>
            </p>
          </div>
          <div className="space-y-5 text-sm leading-relaxed text-slate-300">
            {children}
          </div>
        </article>
      </main>

      <footer className="border-t border-white/[0.08] py-6 text-center text-xs text-slate-500">
        © {new Date().getFullYear()} TRELON Labs (trelonlabs.com). All rights reserved.
      </footer>
    </div>
  );
}
