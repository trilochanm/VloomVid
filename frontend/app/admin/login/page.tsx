"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { setAuthToken, clearAuthToken } from "../../useAuthSession";
import { fetchAdminOverview } from "../adminApi";

export default function AdminLoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMessage("");
    setLoading(true);

    try {
      // 1. Authenticate against existing auth endpoint
      const response = await fetch("/api/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
      });

      if (!response.ok) {
        let detail = "Invalid credentials. Please verify your email and password.";
        try {
          const body = await response.json();
          if (body?.detail) detail = body.detail;
        } catch {
          // ignore json parse error
        }
        setErrorMessage(detail);
        setLoading(false);
        return;
      }

      const data = (await response.json()) as { access_token: string };
      const token = data.access_token;

      // 2. Validate administrator privileges against backend RBAC boundary
      try {
        await fetchAdminOverview(token);
        // Authorization verified: persist token and enter dashboard
        setAuthToken(token);
        router.push("/admin");
      } catch (authErr: unknown) {
        clearAuthToken();
        const err = authErr as { status?: number; message?: string };
        if (err.status === 403) {
          setErrorMessage(
            "Access Denied: Administrator privileges are required for this portal. Ordinary customer accounts are restricted from accessing the administration engine."
          );
        } else if (err.status === 401) {
          setErrorMessage("Authentication failed: Your administrative account is inactive or suspended.");
        } else {
          setErrorMessage("Unable to verify administrative authorization. Please try again later.");
        }
        setLoading(false);
      }
    } catch {
      setErrorMessage("Network error: Unable to connect to the authentication server. Please check your connection.");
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
          <span className="h-1.5 w-1.5 rounded-full bg-violet-400 animate-pulse" />
          ADMINISTRATION PORTAL
        </div>
        <h2 className="text-2xl font-bold tracking-tight text-white">Administrator Sign In</h2>
        <p className="mt-2 text-sm text-slate-400">
          Sign in to access platform telemetry, user management, and audit records.
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md px-4">
        <div className="bg-slate-900 py-8 px-6 shadow-2xl rounded-2xl sm:px-10 border border-slate-800">
          {errorMessage && (
            <div
              role="alert"
              className="mb-6 p-4 rounded-xl bg-rose-950/50 border border-rose-800/80 text-rose-200 text-sm flex gap-3 leading-relaxed"
            >
              <span className="text-rose-400 font-bold shrink-0">⚠</span>
              <div>{errorMessage}</div>
            </div>
          )}

          <form className="space-y-5" onSubmit={handleSubmit}>
            <div>
              <label htmlFor="admin-email" className="block text-sm font-medium text-slate-300">
                Administrator Email
              </label>
              <div className="mt-1">
                <input
                  id="admin-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@prismxp.com"
                  className="block w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-white placeholder-slate-500 shadow-sm focus:border-violet-500 focus:outline-none focus:ring-2 focus:ring-violet-500/20 text-sm transition"
                />
              </div>
            </div>

            <div>
              <label htmlFor="admin-password" className="block text-sm font-medium text-slate-300">
                Password
              </label>
              <div className="mt-1">
                <input
                  id="admin-password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="block w-full rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-white placeholder-slate-500 shadow-sm focus:border-violet-500 focus:outline-none focus:ring-2 focus:ring-violet-500/20 text-sm transition"
                />
              </div>
            </div>

            <div>
              <button
                type="submit"
                disabled={loading}
                className="w-full flex justify-center py-2.5 px-4 border border-transparent rounded-xl shadow-lg shadow-violet-600/30 text-sm font-semibold text-white bg-gradient-to-r from-violet-600 to-indigo-600 hover:from-violet-500 hover:to-indigo-500 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-violet-500 transition disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {loading ? (
                  <span className="flex items-center gap-2">
                    <span className="h-4 w-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    Authenticating...
                  </span>
                ) : (
                  "Authenticate Administrator"
                )}
              </button>
            </div>
          </form>

          <div className="mt-4 text-center">
            <Link
              href="/admin/forgot-password"
              className="text-sm font-medium text-violet-300 hover:text-violet-200 transition"
            >
              Forgot your password?
            </Link>
          </div>

          <div className="mt-6 pt-6 border-t border-slate-800 text-center">
            <Link
              href="/"
              className="text-xs font-medium text-slate-400 hover:text-slate-200 transition"
            >
              ← Return to PRISMXP Customer Home
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
