"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

type ResetState = "loading" | "ready" | "invalid" | "success";

export default function AdminResetPasswordPage() {
  const router = useRouter();
  const hasProcessedFragment = useRef(false);
  const resetTokenRef = useRef("");
  const [state, setState] = useState<ResetState>("loading");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (hasProcessedFragment.current) {
      return;
    }
    hasProcessedFragment.current = true;

    const fragment = window.location.hash;
    const resetToken = new URLSearchParams(fragment.slice(1)).get("token");
    resetTokenRef.current = resetToken ?? "";
    window.history.replaceState(null, "", window.location.pathname);

    queueMicrotask(() => setState(resetToken ? "ready" : "invalid"));
  }, []);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setMessage("");

    if (password !== confirmation) {
      setMessage("The passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch("/api/v1/auth/password-reset/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: resetTokenRef.current,
          new_password: password,
        }),
      });

      if (response.ok) {
        resetTokenRef.current = "";
        setPassword("");
        setConfirmation("");
        setState("success");
        window.setTimeout(() => router.replace("/admin/login"), 1500);
      } else if (response.status === 400) {
        resetTokenRef.current = "";
        setState("invalid");
      } else {
        setMessage(
          response.status === 429
            ? "Too many attempts. Please wait before trying again."
            : "Unable to reset your password right now. Please try again later."
        );
      }
    } catch {
      setMessage("Unable to connect to the authentication server. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <Link href="/" className="inline-flex items-center gap-2 mb-4">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-tr from-violet-600 to-indigo-500 text-white font-extrabold text-lg shadow-lg shadow-violet-500/30">
            XP
          </span>
          <span className="text-white font-extrabold text-2xl tracking-tight">PRISMXP AI</span>
        </Link>
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-violet-950/80 text-violet-300 border border-violet-800/60 mb-3">
          ADMINISTRATION PORTAL
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-white">Choose a new password</h1>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-slate-900 py-8 px-6 shadow-2xl rounded-2xl sm:px-10 border border-slate-800">
          {state === "loading" && (
            <p className="text-sm text-slate-400">Checking your reset link...</p>
          )}
          {state === "invalid" && (
            <div role="alert" className="text-sm leading-relaxed text-rose-200">
              This reset link is invalid, expired, or already used. Request a new link to continue.
            </div>
          )}
          {state === "success" && (
            <div role="status" className="text-sm leading-relaxed text-emerald-200">
              Your password has been reset. Redirecting you to administrator sign in...
            </div>
          )}
          {state === "ready" && (
            <form className="space-y-5" onSubmit={handleSubmit}>
              <div>
                <label htmlFor="new-password" className="block text-sm font-medium text-slate-300">
                  New Password
                </label>
                <input
                  id="new-password"
                  name="new-password"
                  type="password"
                  autoComplete="new-password"
                  minLength={8}
                  maxLength={128}
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className="mt-1 block w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-white focus:border-violet-500 focus:outline-none focus:ring-2 focus:ring-violet-500/20 text-sm transition"
                />
              </div>
              <div>
                <label htmlFor="confirm-password" className="block text-sm font-medium text-slate-300">
                  Confirm New Password
                </label>
                <input
                  id="confirm-password"
                  name="confirm-password"
                  type="password"
                  autoComplete="new-password"
                  minLength={8}
                  maxLength={128}
                  required
                  value={confirmation}
                  onChange={(event) => setConfirmation(event.target.value)}
                  className="mt-1 block w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-white focus:border-violet-500 focus:outline-none focus:ring-2 focus:ring-violet-500/20 text-sm transition"
                />
              </div>
              {message && (
                <p role="alert" className="text-sm text-rose-200">
                  {message}
                </p>
              )}
              <button
                type="submit"
                disabled={loading}
                className="w-full flex justify-center py-2.5 px-4 rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-indigo-600 hover:from-violet-500 hover:to-indigo-500 transition disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {loading ? "Updating password..." : "Reset password"}
              </button>
            </form>
          )}

          <div className="mt-6 pt-6 border-t border-slate-800 text-center">
            <Link
              href="/admin/login"
              className="text-xs font-medium text-slate-400 hover:text-slate-200 transition"
            >
              Return to administrator sign in
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
