import type { Metadata } from "next";
import Link from "next/link";
import { TrelonLogo } from "../../components/brand/TrelonLogo";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description:
    "Privacy Policy for TRELON AI Creative Studio (trelonlabs.com) — how we collect, protect, and manage your data.",
  alternates: { canonical: "/privacy" },
};

export default function PrivacyPage() {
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
            Legal
          </span>
          <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Privacy Policy
          </h1>
          <p className="mt-2 text-xs text-slate-400">
            Effective Date: December 30, 2026 &bull; Operated by PRISMXP Technologies (TRELON Labs)
          </p>
        </div>

        <div className="space-y-6 rounded-2xl border border-white/10 bg-[#121318] p-6 sm:p-8 text-sm leading-relaxed text-slate-300">
          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">1. Information We Collect</h2>
            <p>
              When you create an account or use <strong>TRELON</strong> (<strong>trelonlabs.com</strong>),
              we collect:
            </p>
            <ul className="list-disc pl-5 space-y-1 text-slate-300">
              <li>Account details such as your email address and authentication identifiers (including Google Sign-In profile ID if used).</li>
              <li>Generation inputs including text prompts, uploaded reference images, and optional brand logos.</li>
              <li>Billing and transaction references (plan ID, order ID, payment status, credit ledger entries).</li>
            </ul>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">2. Payment Security</h2>
            <p>
              All payments are processed securely by <strong>Razorpay</strong>. TRELON does{" "}
              <strong>not</strong> collect, process, or store your debit/credit card numbers, CVV,
              netbanking passwords, or UPI PINs on our servers.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">3. How We Use Your Information</h2>
            <p>
              We use your data strictly to authenticate your account, execute your requested AI video
              generations through vetted inference providers, manage your credit balance and
              subscriptions, prevent fraud, and deliver transactional emails (such as password resets).
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">4. Data Retention &amp; Account Deletion</h2>
            <p>
              You may permanently delete your account and associated generated media assets at any
              time from your <strong>Customer Dashboard → Profile &amp; Security</strong>, or by
              emailing{" "}
              <a
                href="mailto:support@trelonlabs.com"
                className="font-semibold text-violet-400 hover:underline"
              >
                support@trelonlabs.com
              </a>
              . Minimal anonymized billing audit records may be retained as required by Indian tax and
              accounting regulations.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">5. Security</h2>
            <p>
              All traffic to trelonlabs.com is encrypted via HTTPS/TLS, passwords are hashed using
              Argon2, and production databases are encrypted and backed up privately on AWS.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">6. Contact Us</h2>
            <p>
              For privacy inquiries or data requests, email{" "}
              <a
                href="mailto:support@trelonlabs.com"
                className="font-semibold text-violet-400 hover:underline"
              >
                support@trelonlabs.com
              </a>
              .
            </p>
          </section>
        </div>
      </main>

      <footer className="border-t border-white/10 py-6 text-center text-xs text-slate-500">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-center gap-4 px-4">
          <span>© 2026 TRELON Labs. All rights reserved.</span>
          <Link href="/terms" className="hover:text-slate-300">Terms &amp; Conditions</Link>
          <Link href="/refund" className="hover:text-slate-300">Refund Policy</Link>
          <Link href="/contact" className="hover:text-slate-300">Contact Us</Link>
        </div>
      </footer>
    </div>
  );
}
