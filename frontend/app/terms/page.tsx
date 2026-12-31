import type { Metadata } from "next";
import Link from "next/link";
import { TrelonLogo } from "../../components/brand/TrelonLogo";

export const metadata: Metadata = {
  title: "Terms & Conditions",
  description:
    "Terms and Conditions governing use of TRELON AI Creative Studio (trelonlabs.com), credits, and commercial rights.",
  alternates: { canonical: "/terms" },
};

export default function TermsPage() {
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
            Terms &amp; Conditions
          </h1>
          <p className="mt-2 text-xs text-slate-400">
            Effective Date: December 30, 2026 &bull; Operated by PRISMXP Technologies (TRELON Labs)
          </p>
        </div>

        <div className="space-y-6 rounded-2xl border border-white/10 bg-[#121318] p-6 sm:p-8 text-sm leading-relaxed text-slate-300">
          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">1. Acceptance of Terms</h2>
            <p>
              By accessing or using <strong>TRELON</strong> (<strong>https://trelonlabs.com</strong>),
              operated by <strong>PRISMXP Technologies (TRELON Labs)</strong>, you agree to be bound by
              these Terms &amp; Conditions. If you do not agree, please do not use the service.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">2. Description of Service</h2>
            <p>
              TRELON is a cloud-based AI creative studio enabling registered users to generate videos
              from text prompts and reference images, apply optional brand logo overlays, and manage
              rendered media assets using a credit-based subscription system.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">3. Accounts &amp; Eligibility</h2>
            <p>
              You must provide accurate registration details and keep your login credentials secure.
              You are responsible for all activity carried out under your account. Automated abuse,
              multi-account bonus farming, or unauthorized access attempts may result in account
              suspension.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">4. Credits, Pricing &amp; Payments</h2>
            <p>
              Paid plans and credit allowances are displayed clearly in USD and INR before checkout.
              Payments are processed securely via <strong>Razorpay</strong> (supporting UPI,
              Netbanking, and Cards). Monthly subscription credits are released per billing cycle and
              unused monthly cycle credits do not roll over unless explicitly stated. Failed or
              cancelled generation jobs are automatically refunded in credits to your account balance.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">5. Acceptable Use</h2>
            <p>
              You agree not to use TRELON to generate unlawful, defamatory, non-consensual, hateful,
              fraudulent, or copyright-infringing content, or to impersonate individuals without
              authorization. We reserve the right to suspend accounts violating this policy.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">6. Intellectual Property</h2>
            <p>
              You retain rights to the prompts, reference images, and brand logos you upload. Subject
              to your compliance with these Terms and applicable third-party AI model terms, you may
              use your generated outputs for personal and commercial marketing purposes.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">7. Limitation of Liability</h2>
            <p>
              The service is provided on an &ldquo;as is&rdquo; and &ldquo;as available&rdquo; basis.
              To the maximum extent permitted by law, TRELON Labs shall not be liable for indirect,
              incidental, or consequential damages arising from your use of the platform.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">8. Governing Law &amp; Contact</h2>
            <p>
              These Terms are governed by the laws of India. For questions regarding these Terms,
              contact us at{" "}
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
          <Link href="/privacy" className="hover:text-slate-300">Privacy Policy</Link>
          <Link href="/refund" className="hover:text-slate-300">Refund Policy</Link>
          <Link href="/contact" className="hover:text-slate-300">Contact Us</Link>
        </div>
      </footer>
    </div>
  );
}
