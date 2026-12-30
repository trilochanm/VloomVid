import Link from "next/link";
import AuthPageClient from "../AuthPageClient";
import { TrelonLogo } from "../../components/brand/TrelonLogo";

export default function RegisterPage() {
  return (
    <main className="min-h-screen flex flex-col justify-between bg-[#071326] text-white">
      {/* Header */}
      <header className="border-b border-white/10 px-4 py-4 sm:px-8">
        <div className="mx-auto flex max-w-7xl items-center justify-between">
          <Link href="/" aria-label="TRELON home" className="flex items-center gap-2">
            <TrelonLogo className="h-7 w-auto" />
          </Link>
          <Link
            href="/"
            className="text-xs sm:text-sm text-slate-300 hover:text-white transition"
          >
            ← Back to generator
          </Link>
        </div>
      </header>

      {/* Main Content */}
      <div className="relative flex flex-1 items-center justify-center p-4 sm:p-8">
        <div className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-violet-900/20 via-[#071326] to-[#071326]" />
        <AuthPageClient initialMode="signup" />
      </div>

      {/* Footer */}
      <footer className="border-t border-white/10 py-6 text-center text-xs text-slate-500">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-center gap-4 px-4">
          <span>© 2026 TRELON. All rights reserved.</span>
          <Link href="/terms" className="hover:text-slate-300">Terms</Link>
          <Link href="/privacy" className="hover:text-slate-300">Privacy</Link>
          <Link href="/refund" className="hover:text-slate-300">Refund Policy</Link>
          <Link href="/contact" className="hover:text-slate-300">Contact Us</Link>
        </div>
      </footer>
    </main>
  );
}
