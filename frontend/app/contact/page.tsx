import type { Metadata } from "next";
import { Clock, Mail, MapPin, ShieldCheck } from "lucide-react";
import LegalPageLayout from "../../components/LegalPageLayout";

export const metadata: Metadata = {
  title: "Contact Us | TRELON",
  description: "Contact TRELON Labs for customer support, billing inquiries, and enterprise partnerships.",
};

export default function ContactPage() {
  return (
    <LegalPageLayout
      title="Contact & Support"
      lastUpdated="December 30, 2026"
      activePath="/contact"
    >
      <p>
        Need help with your account, Razorpay billing, custom corporate plans, or API access?
        Reach out to the <strong>TRELON Labs</strong> team directly using the details below.
      </p>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
        <div className="rounded-2xl border border-white/10 bg-[#070b16] p-5 space-y-2">
          <div className="inline-flex items-center gap-2 text-violet-300 font-semibold">
            <Mail className="h-4 w-4" />
            <span>Support &amp; Billing Email</span>
          </div>
          <p className="text-sm text-white font-medium">
            <a href="mailto:support@trelonlabs.com" className="underline hover:text-violet-300">
              support@trelonlabs.com
            </a>
          </p>
          <p className="text-xs text-slate-400">
            For account help, Razorpay payment receipts, refund requests, and data deletion.
          </p>
        </div>

        <div className="rounded-2xl border border-white/10 bg-[#070b16] p-5 space-y-2">
          <div className="inline-flex items-center gap-2 text-violet-300 font-semibold">
            <Clock className="h-4 w-4" />
            <span>Response Time</span>
          </div>
          <p className="text-sm text-white font-medium">
            Within 24–48 business hours
          </p>
          <p className="text-xs text-slate-400">
            Monday – Saturday, 10:00 AM – 7:00 PM IST (India Standard Time).
          </p>
        </div>

        <div className="rounded-2xl border border-white/10 bg-[#070b16] p-5 space-y-2">
          <div className="inline-flex items-center gap-2 text-violet-300 font-semibold">
            <MapPin className="h-4 w-4" />
            <span>Operating Entity</span>
          </div>
          <p className="text-sm text-white font-medium">TRELON Labs</p>
          <p className="text-xs text-slate-400">
            Bhubaneswar, Odisha, India · Website: https://trelonlabs.com
          </p>
        </div>

        <div className="rounded-2xl border border-white/10 bg-[#070b16] p-5 space-y-2">
          <div className="inline-flex items-center gap-2 text-violet-300 font-semibold">
            <ShieldCheck className="h-4 w-4" />
            <span>Grievance &amp; Compliance</span>
          </div>
          <p className="text-sm text-white font-medium">
            <a href="mailto:support@trelonlabs.com" className="underline hover:text-violet-300">
              support@trelonlabs.com
            </a>
          </p>
          <p className="text-xs text-slate-400">
            Include your registered email and order/job ID for fastest resolution.
          </p>
        </div>
      </div>
    </LegalPageLayout>
  );
}
