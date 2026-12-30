import type { Metadata } from "next";
import LegalPageLayout from "../../components/LegalPageLayout";

export const metadata: Metadata = {
  title: "Cancellation & Refund Policy | TRELON",
  description: "Credit refund, subscription cancellation, and billing resolution policy for TRELON.",
};

export default function RefundPolicyPage() {
  return (
    <LegalPageLayout
      title="Cancellation & Refund Policy"
      lastUpdated="December 30, 2026"
      activePath="/refund"
    >
      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">1. Automatic Credit Refunds for Failed Generations</h2>
        <p>
          If an AI video, image, audio, music, or talking-avatar job fails due to an upstream
          provider error or timeout, <strong>100% of the deducted credits are automatically refunded</strong>{" "}
          to your TRELON credit balance immediately.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">2. Subscription Cancellation</h2>
        <p>
          You may cancel an active subscription at any time from your{" "}
          <strong>Dashboard → Billing &amp; Subscription</strong> section. Upon cancellation, you
          retain access to your remaining credits through the end of your current billing period,
          and no further recurring charges will be billed.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">3. Payment Refund Eligibility</h2>
        <ul className="list-disc pl-5 space-y-1">
          <li>
            <strong>Duplicate or failed-credit payments:</strong> If your card/UPI account was
            debited via Razorpay due to a network issue and credits were not added, we will either
            credit your account or issue a full refund to the original payment method.
          </li>
          <li>
            <strong>Unused plan purchases:</strong> Refund requests for unused paid plans submitted
            within <strong>7 days</strong> of purchase (with zero credits consumed) are eligible
            for a full refund.
          </li>
          <li>
            <strong>Consumed credits:</strong> Credits already spent on completed AI generations are
            non-refundable because upstream GPU inference costs are incurred immediately.
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">4. Refund Processing Timeline</h2>
        <p>
          Approved refunds are initiated via Razorpay to your original payment method (UPI, card,
          or netbanking) within <strong>2 business days</strong> and typically reflect in your
          account within <strong>5–7 business days</strong> depending on your bank.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">5. How to Request a Refund</h2>
        <p>
          Email{" "}
          <a href="mailto:support@trelonlabs.com" className="text-violet-400 underline">
            support@trelonlabs.com
          </a>{" "}
          with your registered email address and Razorpay Payment/Order ID.
        </p>
      </section>
    </LegalPageLayout>
  );
}
