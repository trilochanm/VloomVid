import type { Metadata } from "next";
import Link from "next/link";
import { TrelonLogo } from "../../components/brand/TrelonLogo";

export const metadata: Metadata = {
  title: "Contact Us",
  description:
    "Contact TRELON Labs support for billing, technical help, or enterprise AI creative studio inquiries.",
  alternates: { canonical: "/contact" },
};

export default function ContactPage() {
  return (
    <div className="min-h-screen bg-[#09090B] text-slate-200 flex flex-col">
      <header className="border-b border-white/10 bg-[#09090B]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-4 sm:px-6">
          <Link href="/" aria-label="TRELON home" className="hover:opacity-90 transition">
            <TrelonLogo className="h-6 w-auto" />
          </Link>
          <Link
            href="/"
            className="text-xs font-semibold text-violet-400 hover:text-violet-300 transition"
          >
            ← Back to Studio
          </Link>
        </div>
      </header>

      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-10 sm:px-6 sm:py-14">
        <div className="mb-8">
          <span className="text-[11px] font-semibold uppercase tracking-widest text-violet-400">
            Support
          </span>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Contact Us
          </h1>
          <p className="mt-2 text-sm text-slate-400">
            Need help with billing, credits, video generation, or business plans? Reach out anytime.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-[#121318] p-6 space-y-2">
            <h2 className="text-base font-bold text-white">Customer &amp; Billing Support</h2>
            <p className="text-xs text-slate-400">
              For account help, Razorpay billing questions, or refund requests:
            </p>
            <p className="pt-1">
              <a
                href="mailto:support@trelonlabs.com"
                className="text-sm font-bold text-violet-400 hover:text-violet-300 hover:underline"
              >
                support@trelonlabs.com
              </a>
            </p>
            <p className="text-xs text-slate-400 pt-2">
              Response time: Within 24 business hours (Mon–Sat, 10:00 AM – 7:00 PM IST).
            </p>
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#121318] p-6 space-y-2">
            <h2 className="text-base font-bold text-white">Business Details</h2>
            <p className="text-sm font-semibold text-white">TRELON Labs</p>
            <p className="text-xs text-slate-300">
              Operated by <strong>PRISMXP Technologies</strong>
            </p>
            <p className="text-xs text-slate-400">India</p>
            <p className="text-xs text-slate-400 pt-2">
              Website:{" "}
              <a href="https://trelonlabs.com" className="text-violet-400 hover:underline">
                https://trelonlabs.com
              </a>
            </p>
          </div>
        </div>
      </main>

      <footer className="border-t border-white/10 py-6 text-center text-xs text-slate-500">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-center gap-4 px-4">
          <span>© 2026 TRELON Labs. All rights reserved.</span>
          <Link href="/terms" className="hover:text-slate-300">Terms &amp; Conditions</Link>
          <Link href="/privacy" className="hover:text-slate-300">Privacy Policy</Link>
          <Link href="/refund" className="hover:text-slate-300">Refund Policy</Link>
        </div>
      </footer>
    </div>
  );
}
