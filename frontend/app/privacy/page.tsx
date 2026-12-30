import type { Metadata } from "next";
import LegalPageLayout from "../../components/LegalPageLayout";

export const metadata: Metadata = {
  title: "Privacy Policy | TRELON",
  description: "How TRELON Labs collects, uses, and protects your data on trelonlabs.com.",
};

export default function PrivacyPolicyPage() {
  return (
    <LegalPageLayout
      title="Privacy Policy"
      lastUpdated="December 30, 2026"
      activePath="/privacy"
    >
      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">1. Information We Collect</h2>
        <p>
          When you create an account or use TRELON (<strong>https://trelonlabs.com</strong>),
          we collect only the information necessary to provide our AI video, image, audio,
          music, and talking-avatar generation services:
        </p>
        <ul className="list-disc pl-5 space-y-1 text-slate-300">
          <li>
            <strong>Account details:</strong> Email address, authentication credentials (hashed
            passwords or Google/Apple OAuth identifiers), and account status.
          </li>
          <li>
            <strong>Generation inputs &amp; outputs:</strong> Text prompts, scripts, uploaded
            reference images/portraits, uploaded audio files, and the generated media files
            associated with your account.
          </li>
          <li>
            <strong>Billing metadata:</strong> Subscription plan, credit balance, ledger history,
            and Razorpay order/payment references. We never store raw credit/debit card numbers
            or UPI PINs—all payments are processed securely by Razorpay.
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">2. How We Use Your Information</h2>
        <ul className="list-disc pl-5 space-y-1">
          <li>Authenticate your account and protect access to your generated media.</li>
          <li>Process AI generation requests through our inference partners (such as fal.ai and Sarvam AI).</li>
          <li>Manage credit balances, subscriptions, automatic failure refunds, and payment receipts.</li>
          <li>Prevent fraud, abuse, and unauthorized access, and send transactional emails (e.g., password resets).</li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">3. Third-Party Processors</h2>
        <p>
          We share minimal request data with trusted infrastructure providers strictly to deliver
          the service: <strong>Razorpay</strong> (payment processing), <strong>Google</strong>{" "}
          (Sign-In authentication), and AI inference providers (<strong>fal.ai</strong>,{" "}
          <strong>Sarvam AI</strong>) to render your requested media. We do not sell your personal
          data to third parties.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">4. Data Retention &amp; Account Deletion</h2>
        <p>
          Generated media files are retained for convenient re-download and may be automatically
          pruned after 30 days. You may permanently delete your account and associated personal
          data at any time from your <strong>Dashboard → Profile &amp; Security</strong> settings,
          or by emailing{" "}
          <a href="mailto:support@trelonlabs.com" className="text-violet-400 underline">
            support@trelonlabs.com
          </a>
          .
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">5. Security &amp; Contact</h2>
        <p>
          All traffic to trelonlabs.com is encrypted over HTTPS (TLS). For privacy questions or
          data deletion requests, contact{" "}
          <a href="mailto:support@trelonlabs.com" className="text-violet-400 underline">
            support@trelonlabs.com
          </a>
          .
        </p>
      </section>
    </LegalPageLayout>
  );
}
