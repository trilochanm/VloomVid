"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { clearAuthToken, useAuthSession } from "../../useAuthSession";
import { AdminVideoJobSummary, fetchAdminVideoJobs } from "../adminApi";
import { AdminMediaJobsSection } from "./AdminMediaJobsSection";

const PAGE_SIZE = 20;

export default function AdminJobsPage() {
  const router = useRouter();
  const { token, loading: authLoading } = useAuthSession();

  const [jobs, setJobs] = useState<AdminVideoJobSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");

  // Filters
  const [statusFilter, setStatusFilter] = useState("");
  const [providerFilter, setProviderFilter] = useState("");
  const [modelFilter, setModelFilter] = useState("");
  const [userIdFilter, setUserIdFilter] = useState("");

  const [appliedFilters, setAppliedFilters] = useState({
    status: "",
    provider: "",
    model: "",
    userId: "",
  });

  const loadJobs = useCallback(
    async (
      jwt: string,
      currentOffset: number,
      filters: { status: string; provider: string; model: string; userId: string }
    ) => {
      setLoading(true);
      setErrorMessage("");

      try {
        const data = await fetchAdminVideoJobs(jwt, {
          limit: PAGE_SIZE,
          offset: currentOffset,
          status: filters.status || undefined,
          provider: filters.provider.trim() || undefined,
          model: filters.model.trim() || undefined,
          user_id: filters.userId.trim() || undefined,
        });

        setJobs(data.items);
        setTotal(data.total);
      } catch (err: unknown) {
        const apiErr = err as { status?: number; message?: string };
        if (apiErr.status === 401) {
          clearAuthToken();
          router.push("/admin/login");
          return;
        }
        setErrorMessage(apiErr.message || "Failed to load video jobs ledger.");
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
      void loadJobs(token, offset, appliedFilters);
    });
  }, [token, authLoading, router, offset, appliedFilters, loadJobs]);

  const handleFilterSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setOffset(0);
    setAppliedFilters({
      status: statusFilter,
      provider: providerFilter,
      model: modelFilter,
      userId: userIdFilter,
    });
  };

  const handleClearFilters = () => {
    setStatusFilter("");
    setProviderFilter("");
    setModelFilter("");
    setUserIdFilter("");
    setAppliedFilters({ status: "", provider: "", model: "", userId: "" });
    setOffset(0);
  };

  const totalPages = Math.ceil(total / PAGE_SIZE) || 1;
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  const hasActiveFilters = Boolean(
    appliedFilters.status || appliedFilters.provider || appliedFilters.model || appliedFilters.userId
  );

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "completed":
        return "bg-emerald-950/80 text-emerald-300 border-emerald-800";
      case "processing":
        return "bg-sky-950/80 text-sky-300 border-sky-800 animate-pulse";
      case "queued":
        return "bg-amber-950/80 text-amber-300 border-amber-800";
      case "failed":
        return "bg-rose-950/80 text-rose-300 border-rose-800";
      case "cancelled":
        return "bg-slate-800 text-slate-400 border-slate-700";
      default:
        return "bg-slate-800 text-slate-300 border-slate-700";
    }
  };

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
            <span className="text-xs text-slate-200">Video Jobs</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white mt-1">Video Job Operations</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Inspect platform generation jobs, monitor pipeline states, and review failure diagnostics.
          </p>
        </div>

        <div className="text-xs text-slate-400 bg-slate-950 px-3 py-2 rounded-xl border border-slate-800 self-start sm:self-auto">
          Total matched: <strong className="text-white">{total}</strong>
        </div>
      </div>

      {/* Filter Bar */}
      <form
        onSubmit={handleFilterSubmit}
        className="p-4 bg-slate-950 rounded-2xl border border-slate-800 shadow-sm flex flex-col md:flex-row gap-3 items-stretch md:items-center justify-between"
      >
        <div className="flex-1 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 focus:outline-none focus:border-violet-500"
          >
            <option value="">All Statuses</option>
            <option value="queued">Queued</option>
            <option value="processing">Processing</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
            <option value="cancelled">Cancelled</option>
          </select>

          <input
            type="text"
            value={providerFilter}
            onChange={(e) => setProviderFilter(e.target.value)}
            placeholder="Filter by provider (e.g. fal-ai)"
            className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-violet-500"
          />

          <input
            type="text"
            value={modelFilter}
            onChange={(e) => setModelFilter(e.target.value)}
            placeholder="Filter by model (e.g. wan2.2)"
            className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-violet-500"
          />

          <input
            type="text"
            value={userIdFilter}
            onChange={(e) => setUserIdFilter(e.target.value)}
            placeholder="Filter by customer ID"
            className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-violet-500"
          />
        </div>

        <div className="flex items-center gap-2">
          <button
            type="submit"
            className="px-4 py-2 bg-violet-600 hover:bg-violet-500 text-white rounded-xl text-xs font-semibold shadow-sm transition shrink-0"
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
              onClick={() => void loadJobs(token, offset, appliedFilters)}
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
                <th className="px-5 py-3.5">Job ID</th>
                <th className="px-5 py-3.5">Customer</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5">Provider / Model</th>
                <th className="px-5 py-3.5">Created</th>
                <th className="px-5 py-3.5">Completed</th>
                <th className="px-5 py-3.5">Diagnostic Error</th>
                <th className="px-5 py-3.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {loading && jobs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-5 py-12 text-center text-slate-500">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <span className="h-6 w-6 border-2 border-violet-500/20 border-t-violet-500 rounded-full animate-spin" />
                      <span>Loading video jobs ledger...</span>
                    </div>
                  </td>
                </tr>
              ) : jobs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-5 py-12 text-center text-slate-500">
                    <p className="font-semibold text-slate-400">No video jobs found</p>
                    <p className="text-xs text-slate-500 mt-1">
                      {hasActiveFilters
                        ? "No generation jobs match the specified criteria."
                        : "There are currently no recorded video jobs."}
                    </p>
                  </td>
                </tr>
              ) : (
                jobs.map((job) => (
                  <tr key={job.id} className="hover:bg-slate-900/40 transition">
                    <td className="px-5 py-4 font-mono text-xs text-slate-200">
                      <Link
                        href={`/admin/jobs/${encodeURIComponent(job.id)}`}
                        className="font-medium text-violet-400 hover:text-violet-300 hover:underline truncate max-w-[120px] inline-block"
                        title={job.id}
                      >
                        {job.id}
                      </Link>
                    </td>
                    <td className="px-5 py-4 font-mono text-xs text-slate-300">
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
                    <td className="px-5 py-4">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${getStatusBadge(
                          job.status
                        )}`}
                      >
                        {job.status.toUpperCase()}
                      </span>
                    </td>
                    <td className="px-5 py-4 text-xs text-slate-300">
                      <span className="font-semibold text-white">{job.provider}</span>
                      <span className="text-slate-500 mx-1">/</span>
                      <span className="font-mono text-slate-400">{job.model}</span>
                    </td>
                    <td className="px-5 py-4 text-xs text-slate-300 whitespace-nowrap">
                      {new Date(job.created_at).toLocaleString(undefined, {
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td className="px-5 py-4 text-xs text-slate-400 whitespace-nowrap">
                      {job.completed_at ? (
                        new Date(job.completed_at).toLocaleString(undefined, {
                          month: "short",
                          day: "numeric",
                          hour: "2-digit",
                          minute: "2-digit",
                        })
                      ) : job.started_at ? (
                        <span className="text-sky-400 italic">In progress...</span>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>
                    <td className="px-5 py-4 text-xs text-rose-300 max-w-xs truncate" title={job.error || ""}>
                      {job.error ? job.error : <span className="text-slate-600">—</span>}
                    </td>
                    <td className="px-5 py-4 text-right whitespace-nowrap">
                      <Link
                        href={`/admin/jobs/${encodeURIComponent(job.id)}`}
                        className="text-xs font-semibold text-violet-400 hover:text-violet-300 hover:underline transition"
                      >
                        View Details →
                      </Link>
                    </td>
                  </tr>
                ))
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

      {/* Multi-Studio Media Jobs (Image, Audio & Music, Avatar) */}
      <AdminMediaJobsSection token={token} />
    </div>
  );
}
