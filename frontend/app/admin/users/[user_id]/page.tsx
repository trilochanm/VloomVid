"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { clearAuthToken, useAuthSession } from "../../../useAuthSession";
import {
  AdminUserSummary,
  adminGrantUserCredits,
  fetchAdminUserById,
  reactivateAdminUser,
  suspendAdminUser,
} from "../../adminApi";

function AdminUserDetailContent() {
  const router = useRouter();
  const params = useParams();
  const userId = params?.user_id as string;

  const { token, loading: authLoading } = useAuthSession();
  const [user, setUser] = useState<AdminUserSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [copied, setCopied] = useState(false);

  // Lifecycle Action State
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState("");
  const [actionSuccess, setActionSuccess] = useState("");
  const [isSuspendModalOpen, setIsSuspendModalOpen] = useState(false);
  const [suspendReason, setSuspendReason] = useState("");
  const [isReactivateModalOpen, setIsReactivateModalOpen] = useState(false);
  const [reactivateReason, setReactivateReason] = useState("");

  // Audited Credit Grant State
  const [grantCreditsAmount, setGrantCreditsAmount] = useState("50");
  const [grantCreditsReason, setGrantCreditsReason] = useState("");
  const [grantLoading, setGrantLoading] = useState(false);

  const handleGrantCredits = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !user) return;
    const creditsNum = Number.parseInt(grantCreditsAmount, 10);
    if (!Number.isFinite(creditsNum) || creditsNum < 1 || creditsNum > 100000) {
      setActionError("Enter a whole credit amount between 1 and 100,000.");
      return;
    }
    const trimmedReason = grantCreditsReason.trim();
    if (trimmedReason.length < 5) {
      setActionError("Please provide an audit reason of at least 5 characters.");
      return;
    }

    setGrantLoading(true);
    setActionError("");
    setActionSuccess("");
    try {
      const result = await adminGrantUserCredits(token, user.id, {
        credits: creditsNum,
        reason: trimmedReason,
      });
      setActionSuccess(
        `Granted ${result.granted_credits} credits. New balance: ${result.new_balance_credits} credits (Audit ID: ${result.audit_log_id}).`
      );
      setGrantCreditsReason("");
    } catch (err: unknown) {
      const apiErr = err as { status?: number; message?: string };
      if (apiErr.status === 401) {
        clearAuthToken();
        router.push("/admin/login");
        return;
      }
      setActionError(apiErr.message || "Failed to grant credits.");
    } finally {
      setGrantLoading(false);
    }
  };

  const loadUser = useCallback(
    async (jwt: string, id: string) => {
      setLoading(true);
      setErrorStatus(null);
      setErrorMessage("");

      try {
        const data = await fetchAdminUserById(jwt, id);
        setUser(data);
      } catch (err: unknown) {
        const apiErr = err as { status?: number; message?: string };
        setErrorStatus(apiErr.status ?? 500);
        setErrorMessage(apiErr.message || "Failed to load user account details.");
        if (apiErr.status === 401) {
          clearAuthToken();
          router.push("/admin/login");
          return;
        }
      } finally {
        setLoading(false);
      }
    },
    [router]
  );

  useEffect(() => {
    if (authLoading) return;
    if (!token) {
      router.push("/admin/login");
      return;
    }
    if (userId) {
      queueMicrotask(() => {
        void loadUser(token, userId);
      });
    }
  }, [token, authLoading, userId, router, loadUser]);

  const copyToClipboard = (text: string) => {
    if (navigator?.clipboard) {
      void navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleSuspendSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !user) return;
    const cleanReason = suspendReason.trim();
    if (cleanReason.length < 5 || cleanReason.length > 500) {
      setActionError("Suspension reason must be between 5 and 500 characters.");
      return;
    }

    setActionLoading(true);
    setActionError("");
    setActionSuccess("");

    try {
      const updated = await suspendAdminUser(token, user.id, cleanReason);
      setUser(updated);
      setActionSuccess("Account successfully suspended. All active sessions have been invalidated.");
      setIsSuspendModalOpen(false);
      setSuspendReason("");
    } catch (err: unknown) {
      const apiErr = err as { status?: number; message?: string };
      if (apiErr.status === 401) {
        clearAuthToken();
        router.push("/admin/login");
        return;
      }
      setActionError(apiErr.message || "Failed to suspend account.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleReactivateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !user) return;

    setActionLoading(true);
    setActionError("");
    setActionSuccess("");

    try {
      const updated = await reactivateAdminUser(token, user.id, reactivateReason.trim() || undefined);
      setUser(updated);
      setActionSuccess("Account successfully reactivated. Normal platform access has been restored.");
      setIsReactivateModalOpen(false);
      setReactivateReason("");
    } catch (err: unknown) {
      const apiErr = err as { status?: number; message?: string };
      if (apiErr.status === 401) {
        clearAuthToken();
        router.push("/admin/login");
        return;
      }
      setActionError(apiErr.message || "Failed to reactivate account.");
    } finally {
      setActionLoading(false);
    }
  };

  if (authLoading || (loading && !user && !errorMessage)) {
    return (
      <div className="space-y-6 max-w-4xl">
        <div className="h-6 w-48 bg-slate-800 rounded animate-pulse" />
        <div className="h-64 bg-slate-950 rounded-2xl border border-slate-800 animate-pulse" />
      </div>
    );
  }

  // 404 User Not Found
  if (errorStatus === 404) {
    return (
      <div className="max-w-xl mx-auto my-12 text-center p-8 bg-slate-950 rounded-2xl border border-slate-800">
        <div className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-slate-800 text-slate-400 text-xl font-bold mb-4">
          ?
        </div>
        <h1 className="text-xl font-bold text-white">User Account Not Found</h1>
        <p className="mt-2 text-sm text-slate-400">
          No account matches ID <span className="font-mono text-slate-300">{userId}</span>.
        </p>
        <div className="mt-6">
          <Link
            href="/admin/users"
            className="px-4 py-2 text-xs font-semibold text-white bg-violet-600 hover:bg-violet-500 rounded-xl transition"
          >
            ← Back to User Directory
          </Link>
        </div>
      </div>
    );
  }

  // General Error
  if (errorMessage && !user) {
    return (
      <div className="p-6 bg-slate-950 rounded-2xl border border-rose-800 text-rose-200 max-w-2xl">
        <h2 className="text-lg font-bold text-white">Error Loading User Details</h2>
        <p className="text-sm text-slate-300 mt-1">{errorMessage}</p>
        <div className="mt-4 flex gap-3">
          {token && (
            <button
              onClick={() => void loadUser(token, userId)}
              className="px-3.5 py-1.5 text-xs font-semibold text-white bg-violet-600 rounded-lg transition"
            >
              Retry
            </button>
          )}
          <Link
            href="/admin/users"
            className="px-3.5 py-1.5 text-xs font-semibold text-slate-300 bg-slate-800 rounded-lg transition"
          >
            Back to Directory
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Breadcrumb / Back link */}
      <div>
        <Link
          href="/admin/users"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-violet-400 hover:text-violet-300 transition"
        >
          ← Back to User Directory
        </Link>
        <h1 className="text-2xl font-bold tracking-tight text-white mt-2">Account Profile Details</h1>
        <p className="text-sm text-slate-400 mt-0.5">
          Administrative record inspection for account ID <span className="font-mono text-slate-300">{user?.id}</span>
        </p>
      </div>

      {user && (
        <div className="bg-slate-950 rounded-2xl border border-slate-800 shadow-xl overflow-hidden divide-y divide-slate-800/80">
          {/* Identity & Status Header */}
          <div className="p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-slate-900/40">
            <div>
              <p className="text-xs uppercase font-semibold text-slate-400 tracking-wider">Account Email</p>
              <p className="text-xl font-bold text-white mt-0.5">{user.email}</p>
              <div className="flex items-center gap-2 mt-1">
                <span className="text-xs font-mono text-slate-400">{user.id}</span>
                <button
                  type="button"
                  onClick={() => copyToClipboard(user.id)}
                  className="text-xs text-violet-400 hover:text-violet-300 font-medium"
                >
                  {copied ? "Copied!" : "Copy"}
                </button>
              </div>
            </div>

            <div className="flex flex-wrap gap-2 items-center">
              <span className="px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-violet-950 text-violet-300 border border-violet-700/80">
                {user.role}
              </span>
              <span
                className={`px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider border ${
                  user.account_status === "active"
                    ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                    : user.account_status === "suspended"
                    ? "bg-rose-950 text-rose-300 border-rose-800"
                    : "bg-slate-800 text-slate-300 border-slate-700"
                }`}
              >
                {user.account_status}
              </span>
            </div>
          </div>

          {/* Account Lifecycle & Timestamps */}
          <div className="p-6 grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Registration Date</p>
              <p className="text-sm font-medium text-slate-200 mt-1">
                {new Date(user.created_at).toLocaleString(undefined, {
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                  hour: "2-digit",
                  minute: "2-digit",
                  timeZoneName: "short",
                })}
              </p>
            </div>

            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Last Profile Update</p>
              <p className="text-sm font-medium text-slate-200 mt-1">
                {new Date(user.updated_at).toLocaleString(undefined, {
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                  hour: "2-digit",
                  minute: "2-digit",
                  timeZoneName: "short",
                })}
              </p>
            </div>

            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Active State Flag</p>
              <p className="text-sm font-medium text-slate-200 mt-1">
                {user.is_active ? (
                  <span className="text-emerald-400 font-semibold">True (Enabled)</span>
                ) : (
                  <span className="text-rose-400 font-semibold">False (Disabled)</span>
                )}
              </p>
            </div>

            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Suspension Details</p>
              <p className="text-sm font-medium text-slate-200 mt-1">
                {user.suspension_reason ? (
                  <span className="text-rose-300 font-semibold">{user.suspension_reason}</span>
                ) : (
                  <span className="text-slate-500">None (Account in normal standing)</span>
                )}
              </p>
            </div>
          </div>

          {/* Authentication & Identity Bindings */}
          <div className="p-6">
            <h2 className="text-sm font-semibold text-white uppercase tracking-wider mb-3">
              Authentication Credentials & Identities
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
                <p className="text-xs font-semibold text-slate-400">Password Authentication</p>
                <div className="mt-2 flex items-center gap-2">
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${
                      user.has_password ? "bg-emerald-400" : "bg-slate-600"
                    }`}
                  />
                  <span className="text-sm font-medium text-slate-200">
                    {user.has_password ? "Password configured (Hash stored)" : "No password (OAuth-only account)"}
                  </span>
                </div>
              </div>

              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800">
                <p className="text-xs font-semibold text-slate-400">Linked OAuth Providers</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {user.oauth_providers && user.oauth_providers.length > 0 ? (
                    user.oauth_providers.map((prov) => (
                      <span
                        key={prov}
                        className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-violet-950/80 text-violet-300 border border-violet-700/60 capitalize"
                      >
                        {prov}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-500">No external OAuth identities linked.</span>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Action Notifications */}
          {actionSuccess && (
            <div className="p-4 bg-emerald-950/60 border-y border-emerald-800 text-emerald-200 text-sm flex items-center justify-between">
              <span>✓ {actionSuccess}</span>
              <button
                type="button"
                onClick={() => setActionSuccess("")}
                className="text-emerald-400 hover:text-emerald-200 text-xs font-semibold ml-4"
              >
                Dismiss
              </button>
            </div>
          )}

          {actionError && !isSuspendModalOpen && !isReactivateModalOpen && (
            <div className="p-4 bg-rose-950/60 border-y border-rose-800 text-rose-200 text-sm flex items-center justify-between">
              <span>⚠ {actionError}</span>
              <button
                type="button"
                onClick={() => setActionError("")}
                className="text-rose-400 hover:text-rose-200 text-xs font-semibold ml-4"
              >
                Dismiss
              </button>
            </div>
          )}

          {/* Account Lifecycle Management Card */}
          <div className="p-6 bg-slate-900/50">
            <h2 className="text-sm font-semibold text-white uppercase tracking-wider mb-3">
              Account Lifecycle Management
            </h2>
            <div className="p-5 rounded-xl border border-slate-800 bg-slate-950 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-white">
                  Current Status:{" "}
                  <span
                    className={
                      user.account_status === "active"
                        ? "text-emerald-400"
                        : user.account_status === "suspended"
                        ? "text-rose-400"
                        : "text-slate-400"
                    }
                  >
                    {user.account_status.toUpperCase()}
                  </span>
                </p>
                <p className="text-xs text-slate-400 mt-1 max-w-xl">
                  {user.account_status === "active"
                    ? "Suspending will immediately revoke all active sessions and prevent sign-in. Credit balances and generated assets are preserved."
                    : user.account_status === "suspended"
                    ? `Suspended for: "${user.suspension_reason || "Administrative hold"}". Reactivating will restore normal platform access.`
                    : user.account_status === "deleted"
                    ? "This account has been anonymized following privacy workflows and cannot be modified."
                    : "This account was deactivated by the customer and cannot be modified via standard suspension."}
                </p>
              </div>

              <div className="flex items-center gap-3 shrink-0">
                {user.account_status === "active" && (
                  <button
                    type="button"
                    onClick={() => {
                      setActionError("");
                      setIsSuspendModalOpen(true);
                    }}
                    className="px-4 py-2 text-xs font-semibold text-rose-300 bg-rose-950 hover:bg-rose-900/80 border border-rose-800 rounded-xl transition shadow-sm"
                  >
                    Suspend Account
                  </button>
                )}

                {user.account_status === "suspended" && (
                  <button
                    type="button"
                    onClick={() => {
                      setActionError("");
                      setIsReactivateModalOpen(true);
                    }}
                    className="px-4 py-2 text-xs font-semibold text-emerald-300 bg-emerald-950 hover:bg-emerald-900/80 border border-emerald-800 rounded-xl transition shadow-sm"
                  >
                    Reactivate Account
                  </button>
                )}

                {user.account_status === "deleted" && (
                  <span className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-slate-900 text-slate-500 border border-slate-800">
                    Irreversible
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Audited Manual Credit Grant Card */}
          {user.account_status !== "deleted" && (
            <div className="p-6 bg-slate-900/50 border-t border-slate-800/80">
              <h2 className="text-sm font-semibold text-white uppercase tracking-wider mb-1">
                Grant Bonus / Support Credits
              </h2>
              <p className="text-xs text-slate-400 mb-3">
                Manually credit this user&apos;s wallet for refunds, promotions, or VIP onboarding. Every grant is recorded in the immutable admin audit log.
              </p>
              <form
                onSubmit={handleGrantCredits}
                className="p-4 rounded-xl border border-slate-800 bg-slate-950 grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
              >
                <div className="md:col-span-3">
                  <label className="block text-[11px] font-semibold text-slate-400 uppercase mb-1">
                    Credits (1–100,000)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={100000}
                    step={1}
                    required
                    value={grantCreditsAmount}
                    onChange={(e) => setGrantCreditsAmount(e.target.value)}
                    className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:outline-none focus:border-violet-500"
                  />
                </div>
                <div className="md:col-span-6">
                  <label className="block text-[11px] font-semibold text-slate-400 uppercase mb-1">
                    Audit Reason (min 5 chars)
                  </label>
                  <input
                    type="text"
                    required
                    minLength={5}
                    maxLength={255}
                    placeholder="e.g., Support refund for failed avatar job / New Year VIP bonus"
                    value={grantCreditsReason}
                    onChange={(e) => setGrantCreditsReason(e.target.value)}
                    className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-violet-500"
                  />
                </div>
                <div className="md:col-span-3">
                  <button
                    type="submit"
                    disabled={grantLoading}
                    className="w-full px-4 py-2 text-xs font-semibold text-white bg-violet-600 hover:bg-violet-500 rounded-xl transition shadow-sm disabled:opacity-50"
                  >
                    {grantLoading ? "Granting..." : "Grant Credits"}
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* Administrative Security Notice */}
          <div className="p-6 bg-slate-900/30 text-xs text-slate-400 leading-relaxed flex items-start gap-3">
            <span className="text-violet-400 font-bold shrink-0 text-base">🛡</span>
            <div>
              <strong className="text-slate-300 font-semibold block mb-0.5">
                Administrative Governance & Immutability Notice
              </strong>
              User credentials, password hashes, and provider tokens are strictly masked and never transmitted over administrative APIs. Role promotions, demotions, and account lifecycles are governed by audited services to prevent privilege escalation and administrator lockout.
            </div>
          </div>
        </div>
      )}

      {/* Suspend Confirmation Modal */}
      {isSuspendModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm">
          <div className="bg-slate-900 border border-rose-900/80 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-start gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-950 text-rose-400 font-bold text-lg border border-rose-800">
                ⚠
              </span>
              <div>
                <h3 className="text-lg font-bold text-white">Confirm Account Suspension</h3>
                <p className="text-xs text-slate-400 mt-1">
                  Target: <strong className="text-white">{user?.email}</strong>
                </p>
              </div>
            </div>

            <p className="text-xs text-slate-300 leading-relaxed bg-rose-950/30 p-3 rounded-xl border border-rose-900/40">
              Suspending this account immediately revokes all active authentication tokens and prevents further sign-in. Credit balances and video outputs are safely preserved.
            </p>

            {actionError && (
              <div className="p-3 bg-rose-950/80 border border-rose-800 rounded-xl text-xs text-rose-200">
                {actionError}
              </div>
            )}

            <form onSubmit={handleSuspendSubmit} className="space-y-4">
              <div>
                <label htmlFor="suspend-reason" className="block text-xs font-semibold text-slate-300 mb-1">
                  Suspension Reason (Required, 5–500 characters)
                </label>
                <textarea
                  id="suspend-reason"
                  required
                  rows={3}
                  value={suspendReason}
                  onChange={(e) => setSuspendReason(e.target.value)}
                  placeholder="e.g. Terms of Service violation: automated rate limit abuse..."
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none focus:ring-1 focus:ring-rose-500"
                />
                <p className="text-[10px] text-right text-slate-500 mt-0.5">
                  {suspendReason.trim().length}/500 characters
                </p>
              </div>

              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  disabled={actionLoading}
                  onClick={() => {
                    setIsSuspendModalOpen(false);
                    setActionError("");
                    setSuspendReason("");
                  }}
                  className="px-4 py-2 text-xs font-semibold text-slate-300 hover:text-white bg-slate-800 rounded-xl transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading || suspendReason.trim().length < 5 || suspendReason.trim().length > 500}
                  className="px-4 py-2 text-xs font-semibold text-white bg-rose-600 hover:bg-rose-500 rounded-xl transition disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
                >
                  {actionLoading ? "Suspending..." : "Confirm Suspension"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Reactivate Confirmation Modal */}
      {isReactivateModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm">
          <div className="bg-slate-900 border border-emerald-900/80 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-start gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-950 text-emerald-400 font-bold text-lg border border-emerald-800">
                ✓
              </span>
              <div>
                <h3 className="text-lg font-bold text-white">Confirm Account Reactivation</h3>
                <p className="text-xs text-slate-400 mt-1">
                  Target: <strong className="text-white">{user?.email}</strong>
                </p>
              </div>
            </div>

            <p className="text-xs text-slate-300 leading-relaxed bg-emerald-950/30 p-3 rounded-xl border border-emerald-900/40">
              Reactivating this account will restore normal customer login privileges and clear the existing suspension reason.
            </p>

            {actionError && (
              <div className="p-3 bg-rose-950/80 border border-rose-800 rounded-xl text-xs text-rose-200">
                {actionError}
              </div>
            )}

            <form onSubmit={handleReactivateSubmit} className="space-y-4">
              <div>
                <label htmlFor="reactivate-reason" className="block text-xs font-semibold text-slate-300 mb-1">
                  Reactivation Reason (Optional)
                </label>
                <textarea
                  id="reactivate-reason"
                  rows={3}
                  value={reactivateReason}
                  onChange={(e) => setReactivateReason(e.target.value)}
                  placeholder="e.g. Identity verified and compliance review passed..."
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
                />
              </div>

              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  disabled={actionLoading}
                  onClick={() => {
                    setIsReactivateModalOpen(false);
                    setActionError("");
                    setReactivateReason("");
                  }}
                  className="px-4 py-2 text-xs font-semibold text-slate-300 hover:text-white bg-slate-800 rounded-xl transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="px-4 py-2 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-500 rounded-xl transition disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
                >
                  {actionLoading ? "Reactivating..." : "Confirm Reactivation"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default function AdminUserDetailPage() {
  return (
    <Suspense fallback={<div className="p-8 text-slate-500 animate-pulse">Loading user profile...</div>}>
      <AdminUserDetailContent />
    </Suspense>
  );
}
