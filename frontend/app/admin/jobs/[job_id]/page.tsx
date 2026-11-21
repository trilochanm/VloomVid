"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { clearAuthToken, useAuthSession } from "../../../useAuthSession";
import { AdminVideoJobDetail, fetchAdminVideoJobById } from "../../adminApi";

function AdminJobDetailContent() {
  const router = useRouter();
  const params = useParams();
  const jobId = params?.job_id as string;

  const { token, loading: authLoading } = useAuthSession();
  const [job, setJob] = useState<AdminVideoJobDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [copied, setCopied] = useState(false);

  const loadJob = useCallback(
    async (jwt: string, id: string) => {
      setLoading(true);
      setErrorStatus(null);
      setErrorMessage("");

      try {
        const data = await fetchAdminVideoJobById(jwt, id);
        setJob(data);
      } catch (err: unknown) {
        const apiErr = err as { status?: number; message?: string };
        setErrorStatus(apiErr.status ?? 500);
        setErrorMessage(apiErr.message || "Failed to load video job details.");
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
    if (jobId) {
      queueMicrotask(() => {
        void loadJob(token, jobId);
      });
    }
  }, [token, authLoading, jobId, router, loadJob]);

  const copyToClipboard = (text: string) => {
    if (navigator?.clipboard) {
      void navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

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

  if (authLoading || (loading && !job && !errorMessage)) {
    return (
      <div className="space-y-6 max-w-4xl">
        <div className="h-6 w-48 bg-slate-800 rounded animate-pulse" />
        <div className="h-64 bg-slate-950 rounded-2xl border border-slate-800 animate-pulse" />
      </div>
    );
  }

  // 404 Not Found
  if (errorStatus === 404) {
    return (
      <div className="max-w-xl mx-auto my-12 text-center p-8 bg-slate-950 rounded-2xl border border-slate-800">
        <div className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-slate-800 text-slate-400 text-xl font-bold mb-4">
          ?
        </div>
        <h1 className="text-xl font-bold text-white">Video Job Not Found</h1>
        <p className="mt-2 text-sm text-slate-400">
          No generation job matches ID <span className="font-mono text-slate-300">{jobId}</span>.
        </p>
        <div className="mt-6">
          <Link
            href="/admin/jobs"
            className="px-4 py-2 text-xs font-semibold text-white bg-violet-600 hover:bg-violet-500 rounded-xl transition"
          >
            ← Back to Job Ledger
          </Link>
        </div>
      </div>
    );
  }

  // General Error
  if (errorMessage && !job) {
    return (
      <div className="p-6 bg-slate-950 rounded-2xl border border-rose-800 text-rose-200 max-w-2xl">
        <h2 className="text-lg font-bold text-white">Error Loading Job Details</h2>
        <p className="text-sm text-slate-300 mt-1">{errorMessage}</p>
        <div className="mt-4 flex gap-3">
          {token && (
            <button
              onClick={() => void loadJob(token, jobId)}
              className="px-3.5 py-1.5 text-xs font-semibold text-white bg-violet-600 rounded-lg transition"
            >
              Retry
            </button>
          )}
          <Link
            href="/admin/jobs"
            className="px-3.5 py-1.5 text-xs font-semibold text-slate-300 bg-slate-800 rounded-lg transition"
          >
            Back to Ledger
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Header and Back Link */}
      <div>
        <Link
          href="/admin/jobs"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-violet-400 hover:text-violet-300 transition"
        >
          ← Back to Job Ledger
        </Link>
        <h1 className="text-2xl font-bold tracking-tight text-white mt-2">Video Job Diagnostics</h1>
        <p className="text-sm text-slate-400 mt-0.5">
          Operational metadata and failure inspection for generation job <span className="font-mono text-slate-300">{job?.id}</span>
        </p>
      </div>

      {job && (
        <div className="bg-slate-950 rounded-2xl border border-slate-800 shadow-xl overflow-hidden divide-y divide-slate-800/80">
          {/* Identity & Status Header */}
          <div className="p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-slate-900/40">
            <div>
              <p className="text-xs uppercase font-semibold text-slate-400 tracking-wider">Job Identifier</p>
              <div className="flex items-center gap-2 mt-1">
                <span className="text-lg font-mono font-bold text-white">{job.id}</span>
                <button
                  type="button"
                  onClick={() => copyToClipboard(job.id)}
                  className="text-xs text-violet-400 hover:text-violet-300 font-medium"
                >
                  {copied ? "Copied!" : "Copy"}
                </button>
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Customer:{" "}
                <Link
                  href={`/admin/users/${encodeURIComponent(job.user_id)}`}
                  className="text-violet-400 hover:text-violet-300 font-mono underline"
                >
                  {job.user_id}
                </Link>
              </p>
            </div>

            <div className="flex flex-wrap gap-2 items-center">
              <span className="px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-violet-950 text-violet-300 border border-violet-700/80">
                {job.provider} / {job.model}
              </span>
              <span
                className={`px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider border ${getStatusBadge(
                  job.status
                )}`}
              >
                {job.status}
              </span>
            </div>
          </div>

          {/* Operational Metrics */}
          <div className="p-6 grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Requested Duration</p>
              <p className="text-sm font-medium text-slate-200 mt-1">{job.duration_seconds} seconds</p>
            </div>

            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Processing Latency</p>
              <p className="text-sm font-medium text-slate-200 mt-1">
                {job.latency_ms != null ? `${job.latency_ms.toLocaleString()} ms` : "—"}
              </p>
            </div>

            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Provider Request ID</p>
              <p className="text-sm font-mono text-slate-300 mt-1">
                {job.provider_request_id || "None / Local pipeline"}
              </p>
            </div>

            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Cost Accounting Standing</p>
              <p className="text-sm font-medium text-slate-200 mt-1 capitalize">
                {job.cost_status}
                {job.actual_cost_usd_micros != null && ` (${(job.actual_cost_usd_micros / 1_000_000).toFixed(4)} USD)`}
              </p>
            </div>
          </div>

          {/* Timestamps */}
          <div className="p-6 grid grid-cols-1 md:grid-cols-3 gap-6 bg-slate-900/20">
            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Created</p>
              <p className="text-xs font-medium text-slate-200 mt-1">
                {new Date(job.created_at).toLocaleString()}
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Started</p>
              <p className="text-xs font-medium text-slate-200 mt-1">
                {job.started_at ? new Date(job.started_at).toLocaleString() : "—"}
              </p>
            </div>
            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Completed</p>
              <p className="text-xs font-medium text-slate-200 mt-1">
                {job.completed_at ? new Date(job.completed_at).toLocaleString() : "—"}
              </p>
            </div>
          </div>

          {/* Diagnostic Error Banner (if any) */}
          {job.error ? (
            <div className="p-6 bg-rose-950/30 border-t border-rose-900/60">
              <div className="flex items-start gap-3">
                <span className="text-rose-400 text-lg">⚠</span>
                <div>
                  <h3 className="text-sm font-bold text-rose-200">Failure Diagnostic</h3>
                  <p className="text-xs text-rose-300 mt-1 font-mono leading-relaxed bg-rose-950/60 p-3 rounded-xl border border-rose-900/40">
                    {job.error}
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <div className="p-6 text-xs text-slate-400 flex items-center gap-2">
              <span className="text-emerald-400 font-bold">✓</span>
              <span>No execution errors recorded for this job.</span>
            </div>
          )}

          {/* Retry Governance & Safety Policy Card */}
          <div className="p-6 bg-slate-900/40">
            <h3 className="text-xs font-semibold uppercase text-slate-400 tracking-wider mb-2">
              Operational Governance & Retry Policy
            </h3>
            <div className="p-4 rounded-xl border border-slate-800 bg-slate-950 text-xs text-slate-300 space-y-2">
              <div className="flex items-center gap-2 text-amber-400 font-semibold">
                <span>🔒</span>
                <span>Manual Admin Retry Disabled by Design</span>
              </div>
              <p className="leading-relaxed text-slate-400">
                When a video-generation job fails, the platform worker automatically executes credit reconciliation:
                the customer&apos;s charged credits are refunded to their ledger, and temporary uploaded input assets
                are cleaned up.
              </p>
              <p className="leading-relaxed text-slate-400">
                Directly re-triggering this job from the admin portal would bypass credit deduction and risk
                unauthenticated duplicate provider execution. If the failure was transient, the customer can submit
                a new generation request through their dashboard.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function AdminJobDetailPage() {
  return (
    <Suspense fallback={<div className="p-8 text-slate-500 animate-pulse">Loading job diagnostics...</div>}>
      <AdminJobDetailContent />
    </Suspense>
  );
}
