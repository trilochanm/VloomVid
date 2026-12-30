"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { clearAuthToken, useAuthSession } from "../useAuthSession";
import {
  AdminAuditLogEntry,
  AdminOverviewResponse,
  fetchAdminAuditLogs,
  fetchAdminOverview,
} from "./adminApi";

export default function AdminOverviewPage() {
  const router = useRouter();
  const { token, loading: authLoading } = useAuthSession();

  const [overview, setOverview] = useState<AdminOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState("");

  const [recentLogs, setRecentLogs] = useState<AdminAuditLogEntry[]>([]);
  const [logsLoading, setLogsLoading] = useState(true);
  const [logsError, setLogsError] = useState("");

  const loadDashboardData = useCallback(async (jwt: string) => {
    setLoading(true);
    setErrorStatus(null);
    setErrorMessage("");

    try {
      const data = await fetchAdminOverview(jwt);
      setOverview(data);
    } catch (err: unknown) {
      const apiErr = err as { status?: number; message?: string };
      setErrorStatus(apiErr.status ?? 500);
      setErrorMessage(apiErr.message || "Failed to load administrative overview.");
      if (apiErr.status === 401) {
        clearAuthToken();
        router.push("/admin/login");
        return;
      }
    } finally {
      setLoading(false);
    }

    setLogsLoading(true);
    setLogsError("");
    try {
      const auditData = await fetchAdminAuditLogs(jwt, { limit: 50 });
      const filtered = (auditData.items || [])
        .filter(
          (entry) =>
            entry.action === "admin.suspend_user" ||
            entry.action === "admin.reactivate_user"
        )
        .slice(0, 5);
      setRecentLogs(filtered);
    } catch (err: unknown) {
      const apiErr = err as { message?: string };
      setLogsError(apiErr.message || "Failed to load recent lifecycle activity.");
    } finally {
      setLogsLoading(false);
    }
  }, [router]);

  useEffect(() => {
    if (authLoading) return;
    if (!token) {
      router.push("/admin/login");
      return;
    }
    queueMicrotask(() => {
      void loadDashboardData(token);
    });
  }, [token, authLoading, router, loadDashboardData]);

  if (authLoading || (loading && !overview && !errorMessage)) {
    return (
      <div className="space-y-6">
        <div className="h-8 w-64 bg-slate-800 rounded animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-32 bg-slate-800/60 rounded-2xl animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  // 403 Forbidden Access-Denied State
  if (errorStatus === 403) {
    return (
      <div className="max-w-xl mx-auto my-12 text-center p-8 bg-slate-950 rounded-2xl border border-rose-900/60 shadow-xl">
        <div className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-rose-950 text-rose-400 text-2xl font-bold mb-4">
          ✕
        </div>
        <h1 className="text-xl font-bold text-white">Administrator Access Required</h1>
        <p className="mt-2 text-sm text-slate-300 leading-relaxed">
          {errorMessage || "You do not have permission to view administrative telemetry."}
        </p>
        <p className="mt-1 text-xs text-slate-400">
          This portal is restricted to authorized platform administrators.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Link
            href="/dashboard"
            className="px-4 py-2 text-sm font-semibold text-white bg-slate-800 hover:bg-slate-700 rounded-xl transition"
          >
            Go to Customer Dashboard
          </Link>
          <Link
            href="/admin/login"
            className="px-4 py-2 text-sm font-semibold text-violet-300 bg-violet-950/60 hover:bg-violet-900/60 border border-violet-800/60 rounded-xl transition"
          >
            Switch Account
          </Link>
        </div>
      </div>
    );
  }

  // Generic Error State
  if (errorMessage && !overview) {
    return (
      <div className="p-6 bg-slate-950 rounded-2xl border border-rose-800/80 text-rose-200">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-white">Error Loading Administration Data</h2>
            <p className="text-sm text-slate-300 mt-1">{errorMessage}</p>
          </div>
          {token && (
            <button
              onClick={() => void loadDashboardData(token)}
              className="px-4 py-2 text-xs font-semibold text-white bg-violet-600 hover:bg-violet-500 rounded-xl transition"
            >
              Retry
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Header & Refresh */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">System Overview</h1>
          <p className="text-sm text-slate-400 mt-1">
            Real-time platform telemetry, user standing, and audit activity.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {token && (
            <button
              onClick={() => void loadDashboardData(token)}
              disabled={loading || logsLoading}
              className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-semibold text-slate-300 bg-slate-800/80 hover:bg-slate-700 hover:text-white rounded-xl border border-slate-700/60 transition disabled:opacity-50"
            >
              <span className={`text-sm ${loading || logsLoading ? "animate-spin" : ""}`}>↻</span>
              <span>Refresh Metrics</span>
            </button>
          )}
        </div>
      </div>

      {/* Pending Privacy Requests Alert (if any) */}
      {overview && overview.pending_deletion_requests > 0 && (
        <div className="p-4 rounded-2xl bg-amber-950/40 border border-amber-700/60 text-amber-200 flex items-center justify-between gap-4 shadow-lg">
          <div className="flex items-center gap-3">
            <span className="text-xl">⚠</span>
            <div>
              <p className="font-semibold text-sm text-amber-100">
                {overview.pending_deletion_requests} Pending Account Deletion Request
                {overview.pending_deletion_requests > 1 ? "s" : ""}
              </p>
              <p className="text-xs text-amber-300/80 mt-0.5">
                Customer privacy workflows requiring administrative review.
              </p>
            </div>
          </div>
          <Link
            href="/admin/users?account_status=deleted"
            className="px-3 py-1.5 text-xs font-semibold text-amber-950 bg-amber-400 hover:bg-amber-300 rounded-lg transition shrink-0"
          >
            Review Accounts →
          </Link>
        </div>
      )}

      {/* Metric Cards Grid */}
      {overview && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {/* Card 1: Total Users & New Registrations */}
          <div className="p-5 bg-slate-950/80 rounded-2xl border border-slate-800/80 shadow-md">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Total Accounts</p>
            <p className="text-3xl font-extrabold text-white mt-2">{overview.total_users}</p>
            <div className="mt-3 pt-3 border-t border-slate-800/60 flex items-center justify-between text-xs text-slate-400">
              <span>Customers: <strong className="text-slate-200">{overview.total_customers}</strong></span>
              <span>Admins: <strong className="text-violet-400">{overview.total_admins + overview.total_superadmins}</strong></span>
            </div>
            <div className="mt-2 pt-2 border-t border-slate-800/40 flex items-center justify-between text-[11px] text-slate-400">
              <span>New (7d): <strong className="text-emerald-400">{overview.new_registrations_7d}</strong></span>
              <span>New (30d): <strong className="text-emerald-400">{overview.new_registrations_30d}</strong></span>
            </div>
          </div>

          {/* Card 2: Active vs Inactive */}
          <div className="p-5 bg-slate-950/80 rounded-2xl border border-slate-800/80 shadow-md">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Active Standing</p>
            <p className="text-3xl font-extrabold text-emerald-400 mt-2">{overview.active_users}</p>
            <div className="mt-3 pt-3 border-t border-slate-800/60 text-xs text-slate-400">
              <span className="text-slate-400">
                Inactive / Suspended: <strong className="text-slate-200">{overview.total_users - overview.active_users}</strong>
              </span>
            </div>
          </div>

          {/* Card 3: Suspended & Deactivated */}
          <div className="p-5 bg-slate-950/80 rounded-2xl border border-slate-800/80 shadow-md">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Status Breakdown</p>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-2xl font-bold text-rose-400">{overview.suspended_users}</span>
              <span className="text-xs text-slate-400">suspended</span>
              <span className="text-slate-600">·</span>
              <span className="text-2xl font-bold text-slate-300">{overview.deactivated_users}</span>
              <span className="text-xs text-slate-400">deactivated</span>
            </div>
            <div className="mt-3 pt-3 border-t border-slate-800/60 text-xs text-slate-400">
              <span>Deleted / Anonymized: <strong className="text-slate-300">{overview.deleted_users}</strong></span>
            </div>
          </div>

          {/* Card 4: Audit Logs */}
          <div className="p-5 bg-slate-950/80 rounded-2xl border border-slate-800/80 shadow-md">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Audit Events</p>
            <p className="text-3xl font-extrabold text-indigo-400 mt-2">{overview.total_audit_logs}</p>
            <div className="mt-3 pt-3 border-t border-slate-800/60 text-xs text-slate-400 flex items-center justify-between">
              <span>Immutable Ledger</span>
              <Link href="/admin/audit-logs" className="text-violet-400 hover:text-violet-300 transition">
                View Logs →
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* Recent Suspension & Reactivation Activity */}
      <div className="bg-slate-950 rounded-2xl border border-slate-800 shadow-md overflow-hidden">
        <div className="p-5 border-b border-slate-800/80 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-white">Recent Account Lifecycle Activity</h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Five most recent account suspension and reactivation events recorded in the audit trail.
            </p>
          </div>
          <Link
            href="/admin/audit-logs"
            className="text-xs font-semibold text-violet-400 hover:text-violet-300 transition self-start sm:self-auto"
          >
            View All Audit Logs →
          </Link>
        </div>

        {logsError && (
          <div className="p-4 bg-rose-950/40 border-b border-rose-800 text-rose-200 text-xs flex items-center justify-between">
            <span>{logsError}</span>
            {token && (
              <button
                onClick={() => void loadDashboardData(token)}
                className="text-xs font-semibold text-white underline ml-4"
              >
                Retry
              </button>
            )}
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 border-b border-slate-800 text-xs font-semibold text-slate-400 uppercase tracking-wider">
              <tr>
                <th className="px-5 py-3">Timestamp</th>
                <th className="px-5 py-3">Action</th>
                <th className="px-5 py-3">Operator</th>
                <th className="px-5 py-3">Target Account</th>
                <th className="px-5 py-3">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {logsLoading && recentLogs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-slate-500">
                    <div className="flex items-center justify-center gap-2">
                      <span className="h-4 w-4 border-2 border-indigo-500/20 border-t-indigo-500 rounded-full animate-spin" />
                      <span className="text-xs">Loading lifecycle activity...</span>
                    </div>
                  </td>
                </tr>
              ) : recentLogs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-slate-500">
                    <p className="font-semibold text-slate-400 text-xs">No recent lifecycle events</p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      No account suspension or reactivation events have been logged yet.
                    </p>
                  </td>
                </tr>
              ) : (
                recentLogs.map((log) => {
                  const isSuspend = log.action === "admin.suspend_user";
                  return (
                    <tr key={log.id} className="hover:bg-slate-900/40 transition">
                      <td className="px-5 py-3.5 text-xs text-slate-300 whitespace-nowrap">
                        {new Date(log.created_at).toLocaleString(undefined, {
                          month: "short",
                          day: "numeric",
                          hour: "2-digit",
                          minute: "2-digit",
                          second: "2-digit",
                        })}
                      </td>
                      <td className="px-5 py-3.5">
                        <span
                          className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-mono font-semibold border ${
                            isSuspend
                              ? "bg-rose-950/80 text-rose-300 border-rose-800/60"
                              : "bg-emerald-950/80 text-emerald-300 border-emerald-800/60"
                          }`}
                        >
                          {log.action}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-xs font-mono text-slate-300">
                        {log.admin_user_id.startsWith("system:") ? (
                          <span className="text-amber-400 font-semibold">{log.admin_user_id}</span>
                        ) : (
                          <span className="truncate max-w-[120px] inline-block" title={log.admin_user_id}>
                            {log.admin_user_id}
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-xs font-mono text-slate-300">
                        {log.target_user_id ? (
                          <Link
                            href={`/admin/users/${encodeURIComponent(log.target_user_id)}`}
                            className="text-violet-400 hover:text-violet-300 hover:underline truncate max-w-[120px] inline-block"
                            title={log.target_user_id}
                          >
                            {log.target_user_id}
                          </Link>
                        ) : (
                          <span className="text-slate-600">—</span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-xs text-slate-300 max-w-xs truncate" title={log.reason}>
                        {log.reason || "—"}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Video Generation Operational Telemetry */}
      {overview && (
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-white">Video Generation Operations</h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Aggregate pipeline health, job lifecycle states, and failure diagnostics.
              </p>
            </div>
            <div className="flex items-center gap-3 self-start sm:self-auto">
              <Link
                href="/admin/jobs"
                className="text-xs font-semibold text-violet-400 hover:text-violet-300 transition"
              >
                View All Jobs →
              </Link>
              <div className="text-xs text-slate-400 bg-slate-950 px-3 py-1.5 rounded-xl border border-slate-800">
                Total Recorded: <strong className="text-white">{overview.total_video_jobs}</strong>
              </div>
            </div>
          </div>

          {/* Jobs Grouped by Status */}
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
            <div className="p-3.5 bg-slate-950 rounded-xl border border-slate-800 shadow-sm">
              <span className="text-[11px] font-semibold text-emerald-400 uppercase tracking-wider block">Completed</span>
              <p className="text-2xl font-bold text-white mt-1">{overview.video_jobs_by_status?.completed ?? 0}</p>
            </div>
            <div className="p-3.5 bg-slate-950 rounded-xl border border-slate-800 shadow-sm">
              <span className="text-[11px] font-semibold text-sky-400 uppercase tracking-wider block">Processing</span>
              <p className="text-2xl font-bold text-white mt-1">{overview.video_jobs_by_status?.processing ?? 0}</p>
            </div>
            <div className="p-3.5 bg-slate-950 rounded-xl border border-slate-800 shadow-sm">
              <span className="text-[11px] font-semibold text-amber-400 uppercase tracking-wider block">Queued</span>
              <p className="text-2xl font-bold text-white mt-1">{overview.video_jobs_by_status?.queued ?? 0}</p>
            </div>
            <div className="p-3.5 bg-slate-950 rounded-xl border border-slate-800 shadow-sm">
              <span className="text-[11px] font-semibold text-rose-400 uppercase tracking-wider block">Failed</span>
              <p className="text-2xl font-bold text-white mt-1">{overview.video_jobs_by_status?.failed ?? 0}</p>
            </div>
            <div className="p-3.5 bg-slate-950 rounded-xl border border-slate-800 shadow-sm">
              <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider block">Cancelled</span>
              <p className="text-2xl font-bold text-white mt-1">{overview.video_jobs_by_status?.cancelled ?? 0}</p>
            </div>
          </div>

          {/* Recently Failed Jobs Table */}
          <div className="bg-slate-950 rounded-2xl border border-slate-800 shadow-md overflow-hidden">
            <div className="p-5 border-b border-slate-800/80 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-white">Recently Failed Jobs</h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Safe diagnostic telemetry for failed generation requests.
                </p>
              </div>
              <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-rose-950/80 text-rose-300 border border-rose-800/60">
                {overview.recent_failed_jobs?.length ?? 0} Recorded
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-900/80 border-b border-slate-800 text-xs font-semibold text-slate-400 uppercase tracking-wider">
                  <tr>
                    <th className="px-5 py-3">Timestamp</th>
                    <th className="px-5 py-3">Job ID</th>
                    <th className="px-5 py-3">Customer ID</th>
                    <th className="px-5 py-3">Provider / Model</th>
                    <th className="px-5 py-3">Latency</th>
                    <th className="px-5 py-3">Diagnostic Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {(!overview.recent_failed_jobs || overview.recent_failed_jobs.length === 0) ? (
                    <tr>
                      <td colSpan={6} className="px-5 py-8 text-center text-slate-500">
                        <p className="font-semibold text-slate-400 text-xs">No failed generation jobs</p>
                        <p className="text-xs text-slate-500 mt-0.5">
                          All video jobs in the system completed successfully or are currently active.
                        </p>
                      </td>
                    </tr>
                  ) : (
                    overview.recent_failed_jobs.map((job) => (
                      <tr key={job.id} className="hover:bg-slate-900/40 transition">
                        <td className="px-5 py-3.5 text-xs text-slate-300 whitespace-nowrap">
                          {new Date(job.created_at).toLocaleString(undefined, {
                            month: "short",
                            day: "numeric",
                            hour: "2-digit",
                            minute: "2-digit",
                            second: "2-digit",
                          })}
                        </td>
                        <td className="px-5 py-3.5 text-xs font-mono text-slate-300">
                          <Link
                            href={`/admin/jobs/${encodeURIComponent(job.id)}`}
                            className="font-medium text-violet-400 hover:text-violet-300 hover:underline truncate max-w-[130px] inline-block"
                            title={job.id}
                          >
                            {job.id}
                          </Link>
                        </td>
                        <td className="px-5 py-3.5 text-xs font-mono text-slate-300">
                          {job.user_id ? (
                            <Link
                              href={`/admin/users/${encodeURIComponent(job.user_id)}`}
                              className="text-violet-400 hover:text-violet-300 hover:underline truncate max-w-[120px] inline-block"
                              title={job.user_id}
                            >
                              {job.user_id}
                            </Link>
                          ) : (
                            <span className="text-slate-600">—</span>
                          )}
                        </td>
                        <td className="px-5 py-3.5 text-xs text-slate-300">
                          <span className="font-semibold text-slate-200">{job.provider}</span>
                          <span className="text-slate-500 mx-1">/</span>
                          <span className="font-mono text-slate-400">{job.model}</span>
                        </td>
                        <td className="px-5 py-3.5 text-xs text-slate-400 whitespace-nowrap font-mono">
                          {job.latency_ms != null ? `${job.latency_ms.toLocaleString()} ms` : "—"}
                        </td>
                        <td className="px-5 py-3.5 text-xs text-rose-300 max-w-xs truncate" title={job.error || "No diagnostic details provided"}>
                          {job.error || "Unknown failure reason"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Launch & Provider Readiness Strip */}
      {overview?.launch_readiness && (
        <div className="p-5 bg-slate-950/80 rounded-2xl border border-slate-800/80 shadow-md space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-white uppercase tracking-wider">
                Commercial Launch &amp; Provider Readiness
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Live environment configuration checks (non-secret indicators).
              </p>
            </div>
            <span className="text-xs text-slate-300 bg-slate-900 px-3 py-1.5 rounded-xl border border-slate-800 self-start sm:self-auto">
              Free Welcome Credits:{" "}
              <strong className="text-amber-300">{overview.launch_readiness.welcome_credits} cr</strong>
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-300">Fal.ai Studio</span>
              <span
                className={`px-2 py-0.5 text-[10px] font-bold rounded-full border uppercase ${
                  overview.launch_readiness.fal_configured
                    ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                    : "bg-rose-950 text-rose-300 border-rose-800"
                }`}
              >
                {overview.launch_readiness.fal_configured ? "Ready" : "Missing"}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-300">Sarvam Odia</span>
              <span
                className={`px-2 py-0.5 text-[10px] font-bold rounded-full border uppercase ${
                  overview.launch_readiness.sarvam_configured
                    ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                    : "bg-amber-950 text-amber-300 border-amber-800"
                }`}
              >
                {overview.launch_readiness.sarvam_configured ? "Ready" : "Optional"}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-300">Razorpay</span>
              <span
                className={`px-2 py-0.5 text-[10px] font-bold rounded-full border uppercase ${
                  overview.launch_readiness.razorpay_mode === "live"
                    ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                    : overview.launch_readiness.razorpay_mode === "test"
                    ? "bg-amber-950 text-amber-300 border-amber-800"
                    : "bg-rose-950 text-rose-300 border-rose-800"
                }`}
              >
                {overview.launch_readiness.razorpay_mode}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-300">Email SMTP</span>
              <span
                className={`px-2 py-0.5 text-[10px] font-bold rounded-full border uppercase ${
                  overview.launch_readiness.mail_configured
                    ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                    : "bg-amber-950 text-amber-300 border-amber-800"
                }`}
              >
                {overview.launch_readiness.mail_configured ? "Ready" : "Not Set"}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-slate-300">Google OAuth</span>
              <span
                className={`px-2 py-0.5 text-[10px] font-bold rounded-full border uppercase ${
                  overview.launch_readiness.google_oauth_configured
                    ? "bg-emerald-950 text-emerald-300 border-emerald-800"
                    : "bg-slate-800 text-slate-400 border-slate-700"
                }`}
              >
                {overview.launch_readiness.google_oauth_configured ? "Ready" : "Off"}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Multi-Studio Operations & Cash Burn */}
      {overview?.studio_telemetry && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-white">Multi-Studio Operations &amp; Provider Spend</h2>
              <p className="text-xs text-slate-400">
                Aggregate job throughput, credits billed, and upstream provider USD cost across Image, Audio/Music, and Avatar studios.
              </p>
            </div>
            <Link
              href="/admin/jobs"
              className="text-xs font-semibold text-violet-400 hover:text-violet-300 transition"
            >
              Inspect All Studio Jobs →
            </Link>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {(
              [
                { key: "image", title: "Image Generation", icon: "🖼️", accent: "text-cyan-300" },
                { key: "audio", title: "Audio & Music (Indic/Odia)", icon: "🎵", accent: "text-fuchsia-300" },
                { key: "avatar", title: "Talking Avatars", icon: "🎭", accent: "text-amber-300" },
              ] as const
            ).map((studio) => {
              const stats = overview.studio_telemetry?.[studio.key];
              return (
                <div
                  key={studio.key}
                  className="p-5 bg-slate-950/80 rounded-2xl border border-slate-800/80 shadow-md space-y-3"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="text-lg">{studio.icon}</span>
                      <h3 className="text-sm font-bold text-white">{studio.title}</h3>
                    </div>
                    <span className={`text-xl font-extrabold ${studio.accent}`}>
                      {stats?.total_jobs ?? 0}
                    </span>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-center bg-slate-900/60 p-2.5 rounded-xl border border-slate-800/70">
                    <div>
                      <p className="text-[10px] uppercase text-slate-400">Done</p>
                      <p className="text-sm font-bold text-emerald-400">{stats?.completed_jobs ?? 0}</p>
                    </div>
                    <div>
                      <p className="text-[10px] uppercase text-slate-400">Active</p>
                      <p className="text-sm font-bold text-sky-400">
                        {Math.max(0, (stats?.total_jobs ?? 0) - (stats?.completed_jobs ?? 0) - (stats?.failed_jobs ?? 0))}
                      </p>
                    </div>
                    <div>
                      <p className="text-[10px] uppercase text-slate-400">Failed</p>
                      <p className="text-sm font-bold text-rose-400">{stats?.failed_jobs ?? 0}</p>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-xs pt-1 border-t border-slate-800/60">
                    <span className="text-slate-400">
                      Billed:{" "}
                      <strong className="text-amber-300 font-mono">
                        {stats?.charged_credits ?? 0} cr
                      </strong>
                    </span>
                    <span className="text-slate-400">
                      Cost:{" "}
                      <strong className="text-emerald-300 font-mono">
                        ${(stats?.provider_cost_usd ?? 0).toFixed(4)}
                      </strong>
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Quick Navigation Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5 pt-4">
        <Link
          href="/admin/users"
          className="group p-5 bg-slate-950/70 hover:bg-slate-900/90 rounded-2xl border border-slate-800 hover:border-violet-600/50 shadow-md transition duration-200"
        >
          <div className="flex items-center justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-950 text-violet-300 text-lg group-hover:scale-105 transition">
              👥
            </span>
            <span className="text-xs font-semibold text-violet-400 group-hover:translate-x-0.5 transition">
              Manage Users →
            </span>
          </div>
          <h2 className="text-base font-bold text-white mt-3">User Directory</h2>
          <p className="text-xs text-slate-400 mt-1 leading-relaxed">
            Inspect all registered user accounts, search by email address, filter by role, and inspect standing.
          </p>
        </Link>

        <Link
          href="/admin/jobs"
          className="group p-5 bg-slate-950/70 hover:bg-slate-900/90 rounded-2xl border border-slate-800 hover:border-violet-600/50 shadow-md transition duration-200"
        >
          <div className="flex items-center justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-950 text-violet-300 text-lg group-hover:scale-105 transition">
              🎬
            </span>
            <span className="text-xs font-semibold text-violet-400 group-hover:translate-x-0.5 transition">
              Inspect Jobs →
            </span>
          </div>
          <h2 className="text-base font-bold text-white mt-3">Video Job Ledger</h2>
          <p className="text-xs text-slate-400 mt-1 leading-relaxed">
            Monitor queued, processing, and failed generation jobs with provider and model filtering.
          </p>
        </Link>

        <Link
          href="/admin/audit-logs"
          className="group p-5 bg-slate-950/70 hover:bg-slate-900/90 rounded-2xl border border-slate-800 hover:border-indigo-600/50 shadow-md transition duration-200"
        >
          <div className="flex items-center justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-950 text-indigo-300 text-lg group-hover:scale-105 transition">
              📋
            </span>
            <span className="text-xs font-semibold text-indigo-400 group-hover:translate-x-0.5 transition">
              View Trail →
            </span>
          </div>
          <h2 className="text-base font-bold text-white mt-3">Audit Trail</h2>
          <p className="text-xs text-slate-400 mt-1 leading-relaxed">
            Immutable administrative audit logs for role changes, lifecycle actions, and CLI operations.
          </p>
        </Link>
      </div>
    </div>
  );
}
