import Image from "next/image";
import Link from "next/link";
import AuthPageClient from "../AuthPageClient";

export default function RegisterPage() {
  return (
    <main className="min-h-screen flex flex-col justify-between bg-[#071326] text-white">
      {/* Header */}
      <header className="border-b border-white/10 px-4 py-4 sm:px-8">
        <div className="mx-auto flex max-w-7xl items-center justify-between">
          <Link href="/" aria-label="PRISMXP AI home" className="flex items-center gap-2">
            <Image
              src="/images/prismxp-ai-logo-wht.png"
              alt="PRISMXP AI"
              width={180}
              height={50}
              priority
              className="h-auto w-36 sm:w-44"
            />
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
        <p>© 2026 PRISMXP AI. All rights reserved.</p>
      </footer>
    </main>
  );
}
