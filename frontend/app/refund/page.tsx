import type { Metadata } from "next";
import Link from "next/link";
import { TrelonLogo } from "../../components/brand/TrelonLogo";

export const metadata: Metadata = {
  title: "Cancellation & Refund Policy",
  description:
    "Cancellation and Refund Policy for subscriptions and credit purchases on TRELON AI Creative Studio (trelonlabs.com).",
  alternates: { canonical: "/refund" },
};

export default function RefundPage() {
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
            Cancellation &amp; Refund Policy
          </h1>
          <p className="mt-2 text-xs text-slate-400">
            Effective Date: December 30, 2026 &bull; Operated by PRISMXP Technologies (TRELON Labs)
          </p>
        </div>

        <div className="space-y-6 rounded-2xl border border-white/10 bg-[#121318] p-6 sm:p-8 text-sm leading-relaxed text-slate-300">
          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">1. Automatic Credit Refunds for Failed Generations</h2>
            <p>
              If a video generation fails due to a provider error or is cancelled before completion,
              <strong> 100% of the credits deducted for that job are automatically refunded</strong>{" "}
              to your TRELON credit balance immediately.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">2. Subscription Cancellations</h2>
            <p>
              You may cancel your paid subscription at any time from your{" "}
              <Link href="/dashboard?tab=plans" className="font-semibold text-violet-400 hover:underline">
                Customer Dashboard → Plans &amp; Pricing
              </Link>
              . Upon cancellation, your plan remains active through the end of the current paid
              billing period and will not renew thereafter.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">3. Payment Refund Eligibility</h2>
            <p>
              Because AI video generation incurs real-time third-party GPU compute costs, credits
              that have already been consumed for completed video generations are non-refundable.
              However, you are eligible for a full refund in the following cases:
            </p>
            <ul className="list-disc pl-5 space-y-1 text-slate-300">
              <li>Duplicate or accidental double payment charges.</li>
              <li>Payment captured by Razorpay where credits were not delivered to your account.</li>
              <li>Unused subscription plans where <strong>zero paid credits</strong> have been spent and a refund request is submitted within <strong>7 days</strong> of purchase.</li>
            </ul>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-bold text-white">4. Refund Processing Timeline</h2>
            <p>
              To request a refund, email{" "}
              <a
                href="mailto:support@trelonlabs.com"
                className="font-semibold text-violet-400 hover:underline"
              >
                support@trelonlabs.com
              </a>{" "}
              with your registered email address and Razorpay Payment / Order ID. Approved refunds
              are initiated via Razorpay back to your original payment method and typically reflect
              within <strong>5–7 business days</strong> depending on your bank or card issuer.
            </p>
          </section>
        </div>
      </main>

      <footer className="border-t border-white/10 py-6 text-center text-xs text-slate-500">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-center gap-4 px-4">
          <span>© 2026 TRELON Labs. All rights reserved.</span>
          <Link href="/terms" className="hover:text-slate-300">Terms &amp; Conditions</Link>
          <Link href="/privacy" className="hover:text-slate-300">Privacy Policy</Link>
          <Link href="/contact" className="hover:text-slate-300">Contact Us</Link>
        </div>
      </footer>
    </div>
  );
}
