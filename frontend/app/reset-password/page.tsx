"use client";

import { type FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { Lock, CheckCircle2, ArrowLeft } from "lucide-react";
import { TrelonLogo } from "../../components/brand/TrelonLogo";

function extractTokenFromHash(): string {
  if (typeof window === "undefined") return "";
  const hash = window.location.hash.replace(/^#/, "");
  const params = new URLSearchParams(hash);
  return params.get("token")?.trim() || "";
}

export default function ResetPasswordPage() {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setToken(extractTokenFromHash());
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

    if (!token) {
      setError("Missing or invalid reset link. Please request a new password reset.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch("/api/v1/auth/customer/password-reset/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, new_password: password }),
      });

      if (!response.ok) {
        const data = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(data?.detail || "This reset link is invalid, expired, or already used.");
      }

      if (typeof window !== "undefined") {
        window.history.replaceState(null, "", "/reset-password");
      }
      setSuccess(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset password.");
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
            Set a new password
          </h1>
          <p className="mt-1.5 text-sm text-slate-400">
            Choose a strong password (at least 8 characters) for your TRELON account.
          </p>

          {success ? (
            <div className="mt-6 space-y-4">
              <div className="rounded-2xl border border-emerald-500/30 bg-emerald-950/30 p-4 space-y-1.5">
                <div className="flex items-center gap-2 text-emerald-300 font-semibold text-sm">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span>Password updated</span>
                </div>
                <p className="text-xs text-slate-300">
                  Your password has been reset successfully. You can now sign in with your new password.
                </p>
              </div>
              <Link
                href="/login"
                className="flex w-full min-h-12 items-center justify-center rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] py-3 text-sm font-bold text-white shadow-lg"
              >
                Continue to Sign In →
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label
                  htmlFor="new-password"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5"
                >
                  New Password
                </label>
                <div className="flex items-center gap-2 rounded-xl border border-white/15 bg-[#070b16] px-3.5 min-h-12 focus-within:border-violet-500">
                  <Lock className="h-4 w-4 text-slate-400 shrink-0" />
                  <input
                    id="new-password"
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="At least 8 characters"
                    className="w-full bg-transparent text-base sm:text-sm text-white placeholder-slate-500 outline-none"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="confirm-password"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5"
                >
                  Confirm New Password
                </label>
                <div className="flex items-center gap-2 rounded-xl border border-white/15 bg-[#070b16] px-3.5 min-h-12 focus-within:border-violet-500">
                  <Lock className="h-4 w-4 text-slate-400 shrink-0" />
                  <input
                    id="confirm-password"
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter your password"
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
                {loading ? "Updating Password..." : "Reset Password"}
              </button>
            </form>
          )}

          <div className="mt-6 border-t border-white/10 pt-4 text-xs text-slate-400">
            <Link
              href="/forgot-password"
              className="inline-flex items-center gap-1.5 font-semibold text-violet-300 hover:text-white transition"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Request a new reset link</span>
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
