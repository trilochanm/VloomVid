"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AdminMediaJobSummary, fetchAdminMediaJobs } from "../adminApi";

type MediaType = "image" | "audio" | "avatar";

const MEDIA_TABS: { id: MediaType; label: string; icon: string }[] = [
  { id: "image", label: "Image Jobs", icon: "🖼️" },
  { id: "audio", label: "Audio & Music Jobs", icon: "🎵" },
  { id: "avatar", label: "Avatar Video Jobs", icon: "🎭" },
];

const PAGE_SIZE = 15;

export function AdminMediaJobsSection({ token }: { token: string | null }) {
  const [mediaType, setMediaType] = useState<MediaType>("image");
  const [statusFilter, setStatusFilter] = useState("");
  const [items, setItems] = useState<AdminMediaJobSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const loadMediaJobs = useCallback(
    async (jwt: string, type: MediaType, status: string, currentOffset: number) => {
      setLoading(true);
      setErrorMessage("");
      try {
        const data = await fetchAdminMediaJobs(jwt, {
          media_type: type,
          status: status || undefined,
          limit: PAGE_SIZE,
          offset: currentOffset,
        });
        setItems(data.items);
        setTotal(data.total);
      } catch (err: unknown) {
        const apiErr = err as { message?: string };
        setErrorMessage(apiErr.message || "Failed to load multi-studio media jobs.");
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    if (!token) return;
    queueMicrotask(() => {
      void loadMediaJobs(token, mediaType, statusFilter, offset);
    });
  }, [token, mediaType, statusFilter, offset, loadMediaJobs]);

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
      default:
        return "bg-slate-800 text-slate-300 border-slate-700";
    }
  };

  const totalPages = Math.ceil(total / PAGE_SIZE) || 1;
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <section className="space-y-4 pt-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold tracking-tight text-white">
            Multi-Studio Media Jobs (Image, Audio &amp; Avatar)
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Sanitized operational telemetry across Image, Audio/Music (Indian &amp; Odia TTS), and Talking Avatar pipelines.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setOffset(0);
            }}
            className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 focus:outline-none focus:border-violet-500"
          >
            <option value="">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="processing">Processing</option>
            <option value="queued">Queued</option>
            <option value="failed">Failed</option>
          </select>

          {token && (
            <button
              type="button"
              onClick={() => void loadMediaJobs(token, mediaType, statusFilter, offset)}
              disabled={loading}
              className="px-3 py-1.5 text-xs font-semibold text-slate-300 bg-slate-800 hover:bg-slate-700 rounded-xl border border-slate-700 transition disabled:opacity-50"
            >
              {loading ? "Loading..." : "↻ Refresh"}
            </button>
          )}
        </div>
      </div>

      {/* Studio Switcher Tabs */}
      <div className="flex flex-wrap items-center gap-2">
        {MEDIA_TABS.map((tab) => {
          const active = mediaType === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => {
                setMediaType(tab.id);
                setOffset(0);
              }}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold border transition ${
                active
                  ? "bg-violet-600/20 text-violet-200 border-violet-500/60 shadow-sm"
                  : "bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200 hover:border-slate-700"
              }`}
            >
              <span>{tab.icon}</span>
              <span>{tab.label}</span>
            </button>
          );
        })}
        <span className="ml-auto text-xs text-slate-400 bg-slate-950 px-3 py-1.5 rounded-xl border border-slate-800">
          Matched: <strong className="text-white">{total}</strong>
        </span>
      </div>

      {errorMessage && (
        <div className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-800 text-rose-200 text-xs">
          ⚠ {errorMessage}
        </div>
      )}

      {/* Jobs Table */}
      <div className="bg-slate-950 rounded-2xl border border-slate-800 overflow-hidden shadow-lg">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-900/70 border-b border-slate-800 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                <th className="px-4 py-3">Job / User</th>
                <th className="px-4 py-3">Model &amp; Provider</th>
                <th className="px-4 py-3">Details</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Credits</th>
                <th className="px-4 py-3">Provider Cost</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3">Error</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-xs text-slate-400">
                    Loading {mediaType} jobs...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-xs text-slate-500">
                    No {mediaType} jobs found matching the selected filter.
                  </td>
                </tr>
              ) : (
                items.map((job) => (
                  <tr key={job.id} className="hover:bg-slate-900/40 transition">
                    <td className="px-4 py-3 text-xs font-mono">
                      <div className="text-slate-200 truncate max-w-[130px]" title={job.id}>
                        {job.id}
                      </div>
                      <Link
                        href={`/admin/users/${encodeURIComponent(job.user_id)}`}
                        className="text-[11px] text-violet-400 hover:underline truncate max-w-[130px] block"
                        title={job.user_id}
                      >
                        {job.user_id}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-mono text-slate-200">{job.model}</div>
                      <div className="text-[11px] text-slate-500">{job.provider}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-300 whitespace-nowrap">
                      {job.detail_label || "—"}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-flex px-2 py-0.5 text-[11px] font-semibold rounded-full border uppercase ${getStatusBadge(
                          job.status
                        )}`}
                      >
                        {job.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs font-mono text-amber-300 whitespace-nowrap">
                      {job.charged_credits} cr
                    </td>
                    <td className="px-4 py-3 text-xs font-mono text-emerald-300 whitespace-nowrap">
                      ${job.provider_cost_usd.toFixed(4)}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400 whitespace-nowrap">
                      {new Date(job.created_at).toLocaleString(undefined, {
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </td>
                    <td
                      className="px-4 py-3 text-xs text-rose-300 max-w-[200px] truncate"
                      title={job.error || ""}
                    >
                      {job.error || <span className="text-slate-600">—</span>}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {total > 0 && (
          <div className="px-4 py-3 bg-slate-900/60 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
            <div>
              Page <strong className="text-white">{currentPage}</strong> of{" "}
              <strong className="text-white">{totalPages}</strong>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={offset === 0 || loading}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                className="px-3 py-1 rounded-lg border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40"
              >
                ← Prev
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total || loading}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
                className="px-3 py-1 rounded-lg border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40"
              >
                Next →
              </button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
