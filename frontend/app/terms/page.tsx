import type { Metadata } from "next";
import LegalPageLayout from "../../components/LegalPageLayout";

export const metadata: Metadata = {
  title: "Terms & Conditions | TRELON",
  description: "Terms of service governing the use of TRELON Labs AI creative studio.",
};

export default function TermsPage() {
  return (
    <LegalPageLayout
      title="Terms & Conditions"
      lastUpdated="December 30, 2026"
      activePath="/terms"
    >
      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">1. Acceptance of Terms</h2>
        <p>
          By accessing or using <strong>TRELON</strong> (<strong>https://trelonlabs.com</strong>),
          you agree to be bound by these Terms &amp; Conditions and our Privacy Policy. If you do
          not agree, please discontinue use of the platform.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">2. Accounts &amp; Credits</h2>
        <ul className="list-disc pl-5 space-y-1">
          <li>You are responsible for maintaining the security of your login credentials.</li>
          <li>
            AI generations consume credits based on the selected model, duration, resolution, or
            character count shown prior to submission.
          </li>
          <li>
            Creating multiple accounts to abuse introductory free credits or bypassing rate/budget
            limits may result in account suspension.
          </li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">3. Acceptable Use</h2>
        <p>You agree not to use TRELON to generate, upload, or distribute:</p>
        <ul className="list-disc pl-5 space-y-1">
          <li>Non-consensual deepfakes, impersonation of real individuals without permission, or defamatory talking-avatar content.</li>
          <li>Illegal, abusive, sexually explicit, hateful, or copyright-infringing material.</li>
          <li>Automated scraping, denial-of-service attempts, or unauthorized resale of raw API access.</li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">4. Content Ownership</h2>
        <p>
          Subject to compliance with these Terms and applicable law, you retain rights to use
          videos, images, audio, and avatar outputs you generate on TRELON for personal and
          commercial purposes (including ads, social reels, and corporate greetings). You warrant
          that you have the necessary rights to any portrait photos, logos, or audio files you upload.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">5. Service Availability &amp; Liability</h2>
        <p>
          TRELON is provided on an &ldquo;as-is&rdquo; and &ldquo;as-available&rdquo; basis.
          Because outputs depend on upstream AI models, we automatically refund credits for failed
          jobs, but our maximum liability is limited to the amount paid by you in the preceding
          30 days.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-base font-bold text-white">6. Governing Law</h2>
        <p>
          These Terms are governed by the laws of India. Any disputes shall be subject to the
          exclusive jurisdiction of competent courts in India.
        </p>
      </section>
    </LegalPageLayout>
  );
}
