"use client";

import { type FormEvent, useState } from "react";
import Link from "next/link";
import { Mail, ArrowLeft, CheckCircle2 } from "lucide-react";
import { TrelonLogo } from "../../components/brand/TrelonLogo";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const cleanEmail = email.trim();
    if (!cleanEmail) {
      setError("Enter your registered email address.");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch("/api/v1/auth/customer/password-reset/request", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: cleanEmail }),
      });

      if (!response.ok) {
        const data = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(data?.detail || "Could not submit password reset request.");
      }

      setSubmitted(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#040711] text-slate-200 flex flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-md space-y-6">
        <div className="flex justify-center">
          <Link href="/">
            <TrelonLogo className="h-7 w-auto" />
          </Link>
        </div>

        <div className="rounded-3xl border border-white/10 bg-[#0b1020]/95 p-6 sm:p-8 shadow-2xl">
          <h1 className="text-xl sm:text-2xl font-extrabold text-white">
            Forgot your password?
          </h1>
          <p className="mt-1.5 text-sm text-slate-400">
            Enter your account email and we&apos;ll send you a secure link to reset your password.
          </p>

          {submitted ? (
            <div className="mt-6 rounded-2xl border border-emerald-500/30 bg-emerald-950/30 p-4 space-y-2">
              <div className="flex items-center gap-2 text-emerald-300 font-semibold text-sm">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>Check your email</span>
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                If an account exists for <strong>{email.trim()}</strong>, password reset
                instructions have been sent. Check your spam folder if you don&apos;t see it within
                a minute.
              </p>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label
                  htmlFor="reset-email"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5"
                >
                  Email Address
                </label>
                <div className="flex items-center gap-2 rounded-xl border border-white/15 bg-[#070b16] px-3.5 min-h-12 focus-within:border-violet-500">
                  <Mail className="h-4 w-4 text-slate-400 shrink-0" />
                  <input
                    id="reset-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@company.com"
                    className="w-full bg-transparent text-base sm:text-sm text-white placeholder-slate-500 outline-none"
                  />
                </div>
              </div>

              {error && (
                <p role="alert" className="text-xs text-red-400">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full min-h-12 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] py-3 text-sm font-bold text-white shadow-lg shadow-purple-950/50 transition hover:brightness-110 disabled:opacity-50"
              >
                {loading ? "Sending Reset Link..." : "Send Reset Link"}
              </button>
            </form>
          )}

          <div className="mt-6 border-t border-white/10 pt-4 flex items-center justify-between text-xs text-slate-400">
            <Link
              href="/login"
              className="inline-flex items-center gap-1.5 font-semibold text-violet-300 hover:text-white transition"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Back to Sign In</span>
            </Link>
            <span>Used Google? Sign in with Google</span>
          </div>
        </div>
      </div>
    </div>
  );
}
