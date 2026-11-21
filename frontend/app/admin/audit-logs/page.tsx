"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { clearAuthToken, useAuthSession } from "../../useAuthSession";
import { AdminAuditLogEntry, fetchAdminAuditLogs } from "../adminApi";

const PAGE_SIZE = 20;

export default function AdminAuditLogsPage() {
  const router = useRouter();
  const { token, loading: authLoading } = useAuthSession();

  const [logs, setLogs] = useState<AdminAuditLogEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");

  // Filters
  const [actionFilter, setActionFilter] = useState("");
  const [adminIdFilter, setAdminIdFilter] = useState("");
  const [targetIdFilter, setTargetIdFilter] = useState("");
  const [appliedFilters, setAppliedFilters] = useState({ action: "", adminId: "", targetId: "" });

  // Expanded details rows
  const [expandedRows, setExpandedRows] = useState<Record<string, boolean>>({});

  const loadLogs = useCallback(
    async (jwt: string, currentOffset: number, action: string, adminId: string, targetId: string) => {
      setLoading(true);
      setErrorMessage("");

      try {
        const data = await fetchAdminAuditLogs(jwt, {
          limit: PAGE_SIZE,
          offset: currentOffset,
          action: action.trim() || undefined,
          admin_user_id: adminId.trim() || undefined,
          target_user_id: targetId.trim() || undefined,
        });

        setLogs(data.items);
        setTotal(data.total);
      } catch (err: unknown) {
        const apiErr = err as { status?: number; message?: string };
        if (apiErr.status === 401) {
          clearAuthToken();
          router.push("/admin/login");
          return;
        }
        setErrorMessage(apiErr.message || "Failed to load administrative audit logs.");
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
    queueMicrotask(() => {
      void loadLogs(
        token,
        offset,
        appliedFilters.action,
        appliedFilters.adminId,
        appliedFilters.targetId
      );
    });
  }, [token, authLoading, router, offset, appliedFilters, loadLogs]);

  const handleFilterSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setOffset(0);
    setAppliedFilters({
      action: actionFilter,
      adminId: adminIdFilter,
      targetId: targetIdFilter,
    });
  };

  const handleClearFilters = () => {
    setActionFilter("");
    setAdminIdFilter("");
    setTargetIdFilter("");
    setAppliedFilters({ action: "", adminId: "", targetId: "" });
    setOffset(0);
  };

  const toggleRow = (id: string) => {
    setExpandedRows((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const totalPages = Math.ceil(total / PAGE_SIZE) || 1;
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  const hasActiveFilters = Boolean(
    appliedFilters.action || appliedFilters.adminId || appliedFilters.targetId
  );

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Link href="/admin" className="text-xs text-slate-400 hover:text-slate-200 transition">
              Overview
            </Link>
            <span className="text-slate-600">/</span>
            <span className="text-xs text-slate-200">Audit Logs</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white mt-1">Audit Trail</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Immutable administrative event ledger enforcing non-repudiation and traceability.
          </p>
        </div>

        <div className="text-xs text-slate-400 bg-slate-950 px-3 py-2 rounded-xl border border-slate-800 self-start sm:self-auto">
          Total recorded events: <strong className="text-white">{total}</strong>
        </div>
      </div>

      {/* Filter Bar */}
      <form
        onSubmit={handleFilterSubmit}
        className="p-4 bg-slate-950 rounded-2xl border border-slate-800 shadow-sm flex flex-col md:flex-row gap-3 items-stretch md:items-center justify-between"
      >
        <div className="flex-1 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <input
            type="text"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            placeholder="Filter by action (e.g. admin.provision_role)"
            className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-violet-500"
          />
          <input
            type="text"
            value={adminIdFilter}
            onChange={(e) => setAdminIdFilter(e.target.value)}
            placeholder="Filter by operator / admin ID"
            className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-violet-500"
          />
          <input
            type="text"
            value={targetIdFilter}
            onChange={(e) => setTargetIdFilter(e.target.value)}
            placeholder="Filter by target user ID"
            className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-violet-500"
          />
        </div>

        <div className="flex items-center gap-2">
          <button
            type="submit"
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold shadow-sm transition shrink-0"
          >
            Apply Filters
          </button>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={handleClearFilters}
              className="text-xs text-rose-400 hover:text-rose-300 underline underline-offset-2 px-2"
            >
              Reset
            </button>
          )}
        </div>
      </form>

      {/* Error Alert */}
      {errorMessage && (
        <div className="p-4 bg-rose-950/40 border border-rose-800 text-rose-200 rounded-2xl text-sm flex items-center justify-between">
          <span>{errorMessage}</span>
          {token && (
            <button
              onClick={() =>
                void loadLogs(
                  token,
                  offset,
                  appliedFilters.action,
                  appliedFilters.adminId,
                  appliedFilters.targetId
                )
              }
              className="text-xs font-semibold text-white underline ml-4"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {/* Table Container */}
      <div className="bg-slate-950 rounded-2xl border border-slate-800 shadow-md overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 border-b border-slate-800 text-xs font-semibold text-slate-400 uppercase tracking-wider">
              <tr>
                <th className="px-5 py-3.5">Timestamp</th>
                <th className="px-5 py-3.5">Action</th>
                <th className="px-5 py-3.5">Operator</th>
                <th className="px-5 py-3.5">Target Account</th>
                <th className="px-5 py-3.5">Reason</th>
                <th className="px-5 py-3.5">Outcome</th>
                <th className="px-5 py-3.5 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {loading && logs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-12 text-center text-slate-500">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <span className="h-6 w-6 border-2 border-indigo-500/20 border-t-indigo-500 rounded-full animate-spin" />
                      <span>Loading audit trail...</span>
                    </div>
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-12 text-center text-slate-500">
                    <p className="font-semibold text-slate-400">No audit records found</p>
                    <p className="text-xs text-slate-500 mt-1">
                      {hasActiveFilters
                        ? "No events match the specified filter criteria."
                        : "No administrative operations have been logged yet."}
                    </p>
                  </td>
                </tr>
              ) : (
                logs.map((log) => {
                  const isExpanded = Boolean(expandedRows[log.id]);

                  return (
                    <React.Fragment key={log.id}>
                      <tr className="hover:bg-slate-900/40 transition">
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
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-mono font-semibold bg-indigo-950/80 text-indigo-300 border border-indigo-800/60">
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
                          {log.reason}
                        </td>
                        <td className="px-5 py-3.5">
                          <span
                            className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold border ${
                              log.outcome === "success"
                                ? "bg-emerald-950 text-emerald-300 border-emerald-800/80"
                                : "bg-rose-950 text-rose-300 border-rose-800/80"
                            }`}
                          >
                            {log.outcome.toUpperCase()}
                          </span>
                        </td>
                        <td className="px-5 py-3.5 text-right">
                          <button
                            type="button"
                            onClick={() => toggleRow(log.id)}
                            className="text-xs font-medium text-slate-400 hover:text-white transition"
                          >
                            {isExpanded ? "Hide Details" : "View Details"}
                          </button>
                        </td>
                      </tr>

                      {/* Expandable JSON Details View */}
                      {isExpanded && (
                        <tr className="bg-slate-900/60">
                          <td colSpan={7} className="px-6 py-4">
                            <div className="p-3 bg-slate-950 rounded-xl border border-slate-800 text-xs font-mono text-slate-300">
                              <p className="text-[10px] text-slate-500 uppercase tracking-wider mb-1 font-semibold">
                                Event Payload (Log ID: {log.id})
                              </p>
                              <pre className="overflow-x-auto text-slate-200">
                                {JSON.stringify(log.details, null, 2)}
                              </pre>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        {total > 0 && (
          <div className="px-5 py-3.5 bg-slate-900/60 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
            <div>
              Page <strong className="text-white">{currentPage}</strong> of{" "}
              <strong className="text-white">{totalPages}</strong>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={offset === 0 || loading}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                className="px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition"
              >
                ← Previous
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total || loading}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
                className="px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition"
              >
                Next →
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
