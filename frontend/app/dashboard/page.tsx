"use client";

import { TrelonLogo } from "../../components/brand/TrelonLogo";
import { ThemeToggle } from "../../components/ThemeToggle";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuthSession } from "../useAuthSession";
import { startRazorpayCheckout } from "../razorpayCheckout";
import {
  convertPlanAmountForCurrency,
  formatPlanPrice,
  resolvePlanPricing,
  type BillingInterval,
  type CheckoutCurrency,
  type PlanItem,
} from "./planPricing";
import StudioAssetsSection from "./StudioAssetsSection";
import { isNewYearSaleActive } from "../../components/NewYearSaleRibbon";

interface VideoJobItem {
  job_id: string;
  status: "queued" | "processing" | "completed" | "failed" | "cancelled";
  prompt: string;
  provider: string;
  model: string;
  output_path?: string | null;
  error?: string | null;
  latency_ms?: number | null;
  generation_settings?: Record<string, unknown>;
  created_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}

interface CreditLedgerItem {
  id: string;
  amount_credits: number;
  amount_microcredits: number;
  entry_type: string;
  reference_id?: string | null;
  description?: string | null;
  created_at: string;
}

interface ConcurrencyInfo {
  concurrency_limit: number;
  active_jobs: number;
}

interface UserProfile {
  id: string;
  email: string;
  is_active: boolean;
  has_password: boolean;
  created_at: string;
  oauth_providers: string[];
}

interface SubscriptionSummaryItem {
  subscription_id: string;
  plan_id: string;
  plan_name: string;
  status: string;
  billing_interval: string;
  amount_cents: number;
  currency: string;
  monthly_credits: number;
  concurrency_limit: number;
  started_at?: string | null;
  current_period_start?: string | null;
  current_period_end?: string | null;
  cancelled_at?: string | null;
}

interface BillingSummaryResponse {
  razorpay_enabled: boolean;
  active_subscription: SubscriptionSummaryItem | null;
  latest_subscription: SubscriptionSummaryItem | null;
  effective_concurrency_limit: number;
}

interface BillingOrderItem {
  order_id: string;
  razorpay_order_id: string;
  razorpay_payment_id?: string | null;
  subscription_id?: string | null;
  plan_id: string;
  plan_name: string;
  billing_interval: string;
  amount_cents: number;
  currency: string;
  status: string;
  created_at?: string | null;
  paid_at?: string | null;
}

interface BillingOrdersResponse {
  total: number;
  limit: number;
  offset: number;
  orders: BillingOrderItem[];
}

const PAGE_SIZE = 10;

export default function DashboardPage() {
  const { token, credits, loading: authLoading, logout } = useAuthSession();
  const [activeTab, setActiveTab] = useState<"videos" | "credits" | "plans" | "security">(() => {
    if (typeof window !== "undefined") {
      const requestedTab = new URLSearchParams(window.location.search).get("tab");
      if (
        requestedTab === "videos" ||
        requestedTab === "credits" ||
        requestedTab === "plans" ||
        requestedTab === "security"
      ) {
        return requestedTab;
      }
    }
    return "videos";
  });

  // Profile & Security state
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState("");

  // Password change form state
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordLoading, setPasswordLoading] = useState(false);
  const [passwordError, setPasswordError] = useState("");
  const [passwordSuccess, setPasswordSuccess] = useState("");

  // Concurrency capacity state
  const [concurrency, setConcurrency] = useState<ConcurrencyInfo | null>(null);

  // Video jobs state
  const [videos, setVideos] = useState<VideoJobItem[]>([]);
  const [videosLoading, setVideosLoading] = useState(false);
  const [videosError, setVideosError] = useState("");
  const [videosOffset, setVideosOffset] = useState(0);
  const [videosTotal, setVideosTotal] = useState(0);

  // Credit ledger state
  const [ledger, setLedger] = useState<CreditLedgerItem[]>([]);
  const [ledgerLoading, setLedgerLoading] = useState(false);
  const [ledgerError, setLedgerError] = useState("");
  const [ledgerOffset, setLedgerOffset] = useState(0);
  const [ledgerTotal, setLedgerTotal] = useState(0);

  // Plans & billing lifecycle state
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [plansLoading, setPlansLoading] = useState(false);
  const [plansError, setPlansError] = useState("");
  const [billingInterval, setBillingInterval] =
    useState<BillingInterval>("monthly");
  const [checkoutCurrency, setCheckoutCurrency] =
    useState<CheckoutCurrency>("USD");
  const [usdToInrRate, setUsdToInrRate] = useState<number>(86);
  const [checkoutPlanId, setCheckoutPlanId] = useState<string | null>(null);
  const [checkoutError, setCheckoutError] = useState("");
  const [checkoutSuccess, setCheckoutSuccess] = useState("");
  const [billingSummary, setBillingSummary] =
    useState<BillingSummaryResponse | null>(null);
  const [billingOrders, setBillingOrders] = useState<BillingOrderItem[]>([]);
  const [billingOrdersLoading, setBillingOrdersLoading] = useState(false);
  const [billingOrdersError, setBillingOrdersError] = useState("");
  const [billingOrdersOffset, setBillingOrdersOffset] = useState(0);
  const [billingOrdersTotal, setBillingOrdersTotal] = useState(0);
  const [cancellingSubscriptionId, setCancellingSubscriptionId] = useState<
    string | null
  >(null);

  // Video preview, download & cancellation states
  const [previewVideoUrl, setPreviewVideoUrl] = useState<string | null>(null);
  const [previewPrompt, setPreviewPrompt] = useState<string>("");
  const [downloadingJobId, setDownloadingJobId] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState("");
  const [cancellingVideoJobId, setCancellingVideoJobId] = useState<
    string | null
  >(null);
  const [videoActionMessage, setVideoActionMessage] = useState("");

  // Account deletion state
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [deleteConfirmationPhrase, setDeleteConfirmationPhrase] = useState("");
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  // Clean up object URLs on unmount
  useEffect(() => {
    return () => {
      if (previewVideoUrl) {
        URL.revokeObjectURL(previewVideoUrl);
      }
    };
  }, [previewVideoUrl]);

  // Load user profile
  const fetchProfile = useCallback(async () => {
    if (!token) return;
    setProfileLoading(true);
    setProfileError("");
    try {
      const response = await fetch("/api/v1/users/me", {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error("Failed to load user profile.");
      }
      const data = (await response.json()) as UserProfile;
      setProfile(data);
    } catch (err) {
      setProfileError(err instanceof Error ? err.message : "Could not load user profile.");
    } finally {
      setProfileLoading(false);
    }
  }, [token]);

  // Load concurrency capacity and active job count
  const fetchConcurrency = useCallback(async () => {
    if (!token) return;
    try {
      const response = await fetch("/api/v1/videos/concurrency", {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      if (response.ok) {
        const data = (await response.json()) as ConcurrencyInfo;
        setConcurrency(data);
      }
    } catch {
      // Concurrency display failure is non-blocking
    }
  }, [token]);

  // Load video jobs
  const fetchVideos = useCallback(
    async (offset: number, options?: { silent?: boolean }) => {
      if (!token) return;
      const silent = options?.silent === true;
      if (!silent) {
        setVideosLoading(true);
        setVideosError("");
      }
      try {
        const response = await fetch(
          `/api/v1/videos?limit=${PAGE_SIZE}&offset=${offset}`,
          {
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
          },
        );
        if (!response.ok) {
          throw new Error("Failed to load video generations.");
        }
        const totalHeader = response.headers.get("X-Total-Count");
        if (totalHeader !== null) {
          setVideosTotal(parseInt(totalHeader, 10) || 0);
        }
        const data = (await response.json()) as VideoJobItem[];
        setVideos((prev) => {
          const prevActiveIds = new Set(
            prev
              .filter(
                (item) =>
                  item.status === "queued" || item.status === "processing",
              )
              .map((item) => item.job_id),
          );
          const finishedNow = data.some(
            (item) =>
              prevActiveIds.has(item.job_id) &&
              item.status !== "queued" &&
              item.status !== "processing",
          );
          if (finishedNow && typeof window !== "undefined") {
            window.dispatchEvent(new Event("prismxp:credits-updated"));
          }
          return data;
        });
      } catch (err) {
        if (!silent) {
          setVideosError(
            err instanceof Error ? err.message : "Could not load videos.",
          );
        }
      } finally {
        if (!silent) {
          setVideosLoading(false);
        }
      }
    },
    [token],
  );

  // Load credit ledger
  const fetchLedger = useCallback(
    async (offset: number) => {
      if (!token) return;
      setLedgerLoading(true);
      setLedgerError("");
      try {
        const response = await fetch(
          `/api/v1/credits/ledger?limit=${PAGE_SIZE}&offset=${offset}`,
          {
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
          },
        );
        if (!response.ok) {
          throw new Error("Failed to load credit history.");
        }
        const totalHeader = response.headers.get("X-Total-Count");
        if (totalHeader !== null) {
          setLedgerTotal(parseInt(totalHeader, 10) || 0);
        }
        const data = (await response.json()) as CreditLedgerItem[];
        setLedger(data);
      } catch (err) {
        setLedgerError(
          err instanceof Error ? err.message : "Could not load credit ledger.",
        );
      } finally {
        setLedgerLoading(false);
      }
    },
    [token],
  );

  // Load public active plans
  const fetchPlans = useCallback(async () => {
    setPlansLoading(true);
    setPlansError("");
    try {
      const response = await fetch("/api/v1/plans", { cache: "no-store" });
      if (!response.ok) {
        throw new Error("Failed to load available plans.");
      }
      const data = (await response.json()) as PlanItem[];
      setPlans(data);
    } catch (err) {
      setPlansError(
        err instanceof Error ? err.message : "Could not load plans.",
      );
    } finally {
      setPlansLoading(false);
    }
  }, []);

  // Load authenticated subscription & billing summary
  const fetchBillingSummary = useCallback(async () => {
    try {
      const currRes = await fetch("/api/v1/billing/currencies", {
        cache: "no-store",
      });
      if (currRes.ok) {
        const curr = (await currRes.json()) as { usd_to_inr_rate?: number };
        if (
          typeof curr.usd_to_inr_rate === "number" &&
          curr.usd_to_inr_rate > 0
        ) {
          setUsdToInrRate(curr.usd_to_inr_rate);
        }
      }
    } catch {
      // Non-fatal
    }
    if (!token) return;
    try {
      const response = await fetch("/api/v1/billing/summary", {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
      if (!response.ok) return;
      const data = (await response.json()) as BillingSummaryResponse;
      setBillingSummary(data);
    } catch {
      // Non-fatal: plans catalog still renders if summary fails
    }
  }, [token]);

  // Load authenticated payment order history
  const fetchBillingOrders = useCallback(
    async (offset: number) => {
      if (!token) return;
      setBillingOrdersLoading(true);
      setBillingOrdersError("");
      try {
        const response = await fetch(
          `/api/v1/billing/orders?limit=${PAGE_SIZE}&offset=${offset}`,
          {
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
          },
        );
        if (!response.ok) {
          throw new Error("Failed to load payment history.");
        }
        const data = (await response.json()) as BillingOrdersResponse;
        setBillingOrders(Array.isArray(data.orders) ? data.orders : []);
        setBillingOrdersTotal(Number(data.total) || 0);
      } catch (err) {
        setBillingOrdersError(
          err instanceof Error
            ? err.message
            : "Could not load payment history.",
        );
      } finally {
        setBillingOrdersLoading(false);
      }
    },
    [token],
  );

  // Cancel active subscription
  async function handleCancelSubscription(
    subscriptionId: string,
    planName: string,
  ) {
    if (!token || cancellingSubscriptionId) return;
    setCheckoutError("");
    setCheckoutSuccess("");
    setCancellingSubscriptionId(subscriptionId);
    try {
      const response = await fetch(
        `/api/v1/subscriptions/${encodeURIComponent(subscriptionId)}/cancel`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        },
      );
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(
          (body && typeof body.detail === "string" && body.detail) ||
            "Could not cancel subscription.",
        );
      }
      setCheckoutSuccess(`${planName} subscription has been cancelled.`);
      await Promise.all([fetchBillingSummary(), fetchConcurrency()]);
      window.dispatchEvent(new Event("prismxp:credits-updated"));
    } catch (err) {
      setCheckoutError(
        err instanceof Error
          ? err.message
          : "Could not cancel subscription.",
      );
    } finally {
      setCancellingSubscriptionId(null);
    }
  }

  // Trigger paid plan checkout / renewal and refresh billing views
  async function handlePlanCheckout(
    planId: string,
    planName: string,
    interval: BillingInterval,
  ) {
    if (!token) return;
    setCheckoutError("");
    setCheckoutSuccess("");
    setCheckoutPlanId(planId);
    try {
      const res = await startRazorpayCheckout({
        token,
        planId,
        billingInterval: interval,
        currency: checkoutCurrency,
      });
      setCheckoutSuccess(
        `${planName} (${interval}) activated! New balance: ${res.balance_credits.toLocaleString()} credits.`,
      );
      setBillingOrdersOffset(0);
      await Promise.all([
        fetchBillingSummary(),
        fetchBillingOrders(0),
        fetchConcurrency(),
      ]);
      window.dispatchEvent(new Event("prismxp:credits-updated"));
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Checkout could not be completed.";
      if (msg !== "Checkout cancelled.") {
        setCheckoutError(msg);
      }
    } finally {
      setCheckoutPlanId(null);
    }
  }

  // Fetch data on active tab change or token change
  useEffect(() => {
    if (!token) return;
    queueMicrotask(() => {
      fetchConcurrency();
      if (activeTab === "videos") {
        fetchVideos(videosOffset);
      } else if (activeTab === "credits") {
        fetchLedger(ledgerOffset);
      } else if (activeTab === "plans") {
        fetchPlans();
        fetchBillingSummary();
        fetchBillingOrders(billingOrdersOffset);
      } else if (activeTab === "security") {
        fetchProfile();
      }
    });
  }, [
    token,
    activeTab,
    videosOffset,
    ledgerOffset,
    billingOrdersOffset,
    fetchVideos,
    fetchLedger,
    fetchPlans,
    fetchBillingSummary,
    fetchBillingOrders,
    fetchProfile,
    fetchConcurrency,
  ]);

  // Handle password change form submission
  async function handlePasswordChange(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setPasswordError("");
    setPasswordSuccess("");

    if (newPassword.length < 8) {
      setPasswordError("New password must be at least 8 characters long.");
      return;
    }

    if (newPassword !== confirmPassword) {
      setPasswordError("New passwords do not match.");
      return;
    }

    setPasswordLoading(true);
    try {
      const response = await fetch("/api/v1/users/me/password", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || "Password change failed.");
      }

      setPasswordSuccess("Your password has been changed successfully.");
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setPasswordError(err instanceof Error ? err.message : "Password update failed.");
    } finally {
      setPasswordLoading(false);
    }
  }

  // Handle account deletion submission
  async function handleDeleteAccount(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setDeleteError("");
    setDeleteLoading(true);

    try {
      const res = await fetch("/api/v1/users/me", {
        method: "DELETE",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          password: profile?.has_password ? deletePassword : null,
          confirmation_phrase: !profile?.has_password ? deleteConfirmationPhrase : null,
        }),
      });

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Account deletion failed. Please check your credentials.");
      }

      // Successful deletion: clear auth session and navigate to login
      logout();
      window.location.href = "/login?deleted=1";
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : "Account deletion failed.");
    } finally {
      setDeleteLoading(false);
    }
  }

  // Authorized video download
  async function handleDownload(jobId: string, filenamePrompt: string) {
    if (!token) return;
    setDownloadingJobId(jobId);
    setDownloadError("");
    try {
      const response = await fetch(`/api/v1/videos/${jobId}/download`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        throw new Error("Failed to download video file. Please verify job completion.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      const sanitized = filenamePrompt
        .slice(0, 30)
        .replace(/[^a-zA-Z0-9_-]/g, "_")
        .toLowerCase();
      link.download = `prismxp_${sanitized || "video"}_${jobId.slice(0, 8)}.mp4`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setDownloadError(
        err instanceof Error ? err.message : "Could not download video.",
      );
    } finally {
      setDownloadingJobId(null);
    }
  }

  // Authorized video preview
  async function handlePreview(jobId: string, promptText: string) {
    if (!token) return;
    setDownloadingJobId(jobId);
    setDownloadError("");
    try {
      const response = await fetch(`/api/v1/videos/${jobId}/download`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        throw new Error("Failed to load video for preview.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      setPreviewPrompt(promptText);
      setPreviewVideoUrl(url);
    } catch (err) {
      setDownloadError(
        err instanceof Error ? err.message : "Could not open video preview.",
      );
    } finally {
      setDownloadingJobId(null);
    }
  }

  // Cancel queued or processing video job and refund credits
  async function handleCancelVideoJob(jobId: string) {
    if (!token || cancellingVideoJobId) return;
    setDownloadError("");
    setVideoActionMessage("");
    setCancellingVideoJobId(jobId);
    try {
      const response = await fetch(
        `/api/v1/videos/${encodeURIComponent(jobId)}/cancel`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        },
      );
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new Error(
          (payload &&
            typeof payload.detail === "string" &&
            payload.detail) ||
            "Could not cancel video generation.",
        );
      }
      const updated = (await response.json()) as VideoJobItem;
      setVideos((prev) =>
        prev.map((item) => (item.job_id === jobId ? updated : item)),
      );
      setVideoActionMessage(
        "Video generation cancelled and reserved credits refunded.",
      );
      await fetchConcurrency();
      window.dispatchEvent(new Event("prismxp:credits-updated"));
    } catch (err) {
      setDownloadError(
        err instanceof Error
          ? err.message
          : "Could not cancel video generation.",
      );
    } finally {
      setCancellingVideoJobId(null);
    }
  }

  const primaryActiveVideoId =
    videos.find(
      (item) => item.status === "processing" || item.status === "queued",
    )?.job_id ?? null;
  const hasActiveVideoJobs =
    primaryActiveVideoId !== null || (concurrency?.active_jobs ?? 0) > 0;

  // Live SSE stream for primary active job + background multi-job sync poll
  useEffect(() => {
    if (!token || activeTab !== "videos" || !hasActiveVideoJobs) return;

    const abortController = new AbortController();

    if (primaryActiveVideoId) {
      void (async () => {
        try {
          const response = await fetch(
            `/api/v1/videos/${encodeURIComponent(primaryActiveVideoId)}/events`,
            {
              headers: {
                Authorization: `Bearer ${token}`,
                Accept: "text/event-stream",
              },
              cache: "no-store",
              signal: abortController.signal,
            },
          );
          if (!response.ok || !response.body) return;
          const reader = response.body.getReader();
          const decoder = new TextDecoder();
          let buffer = "";

          while (!abortController.signal.aborted) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const frames = buffer.split("\n\n");
            buffer = frames.pop() ?? "";
            for (const frame of frames) {
              const dataLine = frame
                .split("\n")
                .find((line) => line.startsWith("data: "));
              if (!dataLine) continue;
              try {
                const jobUpdate = JSON.parse(
                  dataLine.slice(6),
                ) as VideoJobItem;
                setVideos((prev) =>
                  prev.map((item) =>
                    item.job_id === jobUpdate.job_id ? jobUpdate : item,
                  ),
                );
                if (
                  jobUpdate.status === "completed" ||
                  jobUpdate.status === "failed" ||
                  jobUpdate.status === "cancelled"
                ) {
                  void fetchConcurrency();
                  window.dispatchEvent(new Event("prismxp:credits-updated"));
                }
              } catch {
                // Ignore malformed keepalive frames
              }
            }
          }
        } catch {
          // Stream closed or aborted on tab change
        }
      })();
    }

    const intervalId = window.setInterval(() => {
      void fetchVideos(videosOffset, { silent: true });
      void fetchConcurrency();
    }, 3500);

    return () => {
      abortController.abort();
      window.clearInterval(intervalId);
    };
  }, [
    token,
    activeTab,
    hasActiveVideoJobs,
    primaryActiveVideoId,
    videosOffset,
    fetchVideos,
    fetchConcurrency,
  ]);

  // Format date helper
  function formatDate(isoString?: string | null) {
    if (!isoString) return "—";
    try {
      const date = new Date(isoString);
      return date.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return isoString;
    }
  }

  // Render auth loading state
  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#09090B] text-white">
        <div className="flex flex-col items-center gap-3">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-violet-500 border-t-transparent" />
          <p className="text-sm text-slate-400">Loading your dashboard...</p>
        </div>
      </div>
    );
  }

  // Render unauthenticated prompt
  if (!token) {
    return (
      <div className="flex min-h-screen flex-col bg-[#09090B] text-white">
        <header className="border-b border-white/10 px-6 py-4">
          <Link href="/" className="inline-block">
            <TrelonLogo className="h-6 sm:h-7 w-auto" />
          </Link>
        </header>
        <main className="flex flex-1 items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl border border-white/10 bg-[#121318] p-8 text-center shadow-2xl">
            <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-violet-600/20 text-2xl text-violet-400">
              ⚡
            </div>
            <h1 className="text-xl font-bold text-white">Customer Dashboard</h1>
            <p className="mt-2 text-sm text-slate-300">
              Sign in to view your video generation history, credit ledger, and plan subscriptions.
            </p>
            <div className="mt-6 flex flex-col gap-3">
              <Link
                href="/login?redirect=/dashboard"
                className="w-full rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 py-3 text-sm font-semibold text-white shadow-lg transition hover:brightness-110"
              >
                Sign in to your account
              </Link>
              <Link
                href="/register?redirect=/dashboard"
                className="w-full rounded-xl border border-slate-700 py-3 text-sm font-medium text-slate-300 hover:border-white hover:text-white"
              >
                Create a free account
              </Link>
              <Link
                href="/"
                className="mt-2 text-xs text-slate-400 hover:text-slate-200"
              >
                ← Return to Home
              </Link>
            </div>
          </div>
        </main>
      </div>
    );
  }

  const videoPagesCount = Math.ceil(videosTotal / PAGE_SIZE) || 1;
  const currentVideoPage = Math.floor(videosOffset / PAGE_SIZE) + 1;

  const ledgerPagesCount = Math.ceil(ledgerTotal / PAGE_SIZE) || 1;
  const currentLedgerPage = Math.floor(ledgerOffset / PAGE_SIZE) + 1;

  return (
    <div className="min-h-screen bg-[#09090B] text-white">
      {/* Top Navigation */}
      <header className="sticky top-0 z-40 border-b border-white/10 bg-[#09090B]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-6">
            <Link href="/" className="inline-block">
              <TrelonLogo className="h-6 sm:h-7 w-auto" />
            </Link>
            <Link
              href="/#try-generator"
              className="hidden text-xs font-medium text-slate-300 transition hover:text-violet-400 sm:inline-flex items-center gap-1.5"
            >
              <span>←</span>
              <span>Create Video</span>
            </Link>
          </div>

          <div className="flex items-center gap-3">
            {profile?.email && (
              <span className="hidden font-mono text-xs text-slate-400 md:inline">
                {profile.email}
              </span>
            )}
            {concurrency && (
              <div
                className="hidden items-center gap-1.5 rounded-xl border border-blue-500/30 bg-blue-600/10 px-3.5 py-2 text-xs font-semibold text-blue-300 shadow-sm sm:flex"
                title="Active video generations vs your plan limit"
              >
                <span className="text-blue-400">⚡</span>
                <span>Active: {concurrency.active_jobs} / {concurrency.concurrency_limit}</span>
              </div>
            )}
            <div
              className="flex items-center gap-1.5 rounded-xl border border-violet-500/30 bg-violet-600/10 px-3.5 py-2 text-xs font-semibold text-violet-300 shadow-sm"
              title="Your current available credits"
            >
              <button
                type="button"
                onClick={() => setActiveTab("credits")}
                className="flex items-center gap-1.5 text-left transition hover:text-white"
                title="Open Credit Ledger"
              >
                <span>⚡</span>
                <span>
                  {credits !== null ? (
                    <>
                      <strong className="text-white">{credits.toFixed(1)}</strong> credits
                    </>
                  ) : (
                    "Loading..."
                  )}
                </span>
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("plans")}
                className="ml-1 text-[11px] font-bold text-violet-400 underline hover:text-violet-300"
              >
                Upgrade
              </button>
            </div>
            <ThemeToggle />
            <button
              type="button"
              onClick={logout}
              className="rounded-xl border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-500 hover:text-white"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        {/* Page Title & Subtitle */}
        <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Customer Dashboard
            </h1>
            <p className="text-xs text-slate-400 sm:text-sm">
              Manage your video jobs, review credit usage history, and inspect subscription tiers.
            </p>
          </div>
          <Link
            href="/#try-generator"
            className="inline-flex w-fit items-center gap-2 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg transition hover:brightness-110"
          >
            <span>+</span>
            <span>New Video Generation</span>
          </Link>
        </div>

        {/* Global Error Banner */}
        {downloadError && (
          <div className="mb-6 rounded-xl border border-red-500/30 bg-red-950/40 p-4 text-xs text-red-300">
            {downloadError}
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="mb-6 border-b border-white/10">
          <nav className="-mb-px flex gap-6" aria-label="Tabs">
            <button
              type="button"
              onClick={() => setActiveTab("videos")}
              className={`border-b-2 pb-3 text-sm font-semibold transition ${
                activeTab === "videos"
                  ? "border-violet-500 text-violet-400"
                  : "border-transparent text-slate-400 hover:border-slate-600 hover:text-slate-200"
              }`}
            >
              Video Generations {videosTotal > 0 && `(${videosTotal})`}
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("credits")}
              className={`border-b-2 pb-3 text-sm font-semibold transition ${
                activeTab === "credits"
                  ? "border-violet-500 text-violet-400"
                  : "border-transparent text-slate-400 hover:border-slate-600 hover:text-slate-200"
              }`}
            >
              Credit Ledger {ledgerTotal > 0 && `(${ledgerTotal})`}
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("plans")}
              className={`border-b-2 pb-3 text-sm font-semibold transition ${
                activeTab === "plans"
                  ? "border-violet-500 text-violet-400"
                  : "border-transparent text-slate-400 hover:border-slate-600 hover:text-slate-200"
              }`}
            >
              Plans & Pricing
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("security")}
              className={`border-b-2 pb-3 text-sm font-semibold transition ${
                activeTab === "security"
                  ? "border-violet-500 text-violet-400"
                  : "border-transparent text-slate-400 hover:border-slate-600 hover:text-slate-200"
              }`}
            >
              Profile & Security
            </button>
          </nav>
        </div>

        {/* TAB 1: VIDEO GENERATION HISTORY */}
        {activeTab === "videos" && (
          <section aria-labelledby="videos-heading">
            <h2 id="videos-heading" className="sr-only">Video Generations</h2>

            {videosLoading && (
              <div className="flex h-64 items-center justify-center rounded-2xl border border-white/10 bg-[#121318]/40">
                <div className="flex flex-col items-center gap-3">
                  <div className="h-7 w-7 animate-spin rounded-full border-4 border-violet-500 border-t-transparent" />
                  <p className="text-xs text-slate-400">Loading your video generations...</p>
                </div>
              </div>
            )}

            {videosError && !videosLoading && (
              <div className="rounded-2xl border border-red-500/20 bg-red-950/20 p-6 text-center">
                <p className="text-sm text-red-300">{videosError}</p>
                <button
                  type="button"
                  onClick={() => fetchVideos(videosOffset)}
                  className="mt-3 rounded-xl border border-red-500/40 px-4 py-2 text-xs font-medium text-red-200 hover:bg-red-900/30"
                >
                  Retry
                </button>
              </div>
            )}

            {!videosLoading && !videosError && videos.length === 0 && (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-white/10 bg-[#121318]/40 p-12 text-center">
                <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-violet-600/10 text-2xl text-violet-400">
                  🎬
                </div>
                <h3 className="text-base font-semibold text-white">No video generations yet</h3>
                <p className="mt-1 max-w-sm text-xs text-slate-400">
                  Start creating high-definition AI videos using the generator and your generations will appear here.
                </p>
                <Link
                  href="/#try-generator"
                  className="mt-5 rounded-xl bg-violet-600 px-4 py-2.5 text-xs font-semibold text-white shadow-md transition hover:bg-violet-500"
                >
                  Generate Your First Video
                </Link>
              </div>
            )}

            {!videosLoading && !videosError && videos.length > 0 && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    {hasActiveVideoJobs ? (
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-500/30 bg-blue-500/10 px-2.5 py-0.5 text-[11px] font-medium text-blue-300">
                        <span className="h-1.5 w-1.5 animate-ping rounded-full bg-blue-400" />
                        Live progress stream active
                      </span>
                    ) : (
                      <span>All generations up to date</span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      void fetchVideos(videosOffset, { silent: true });
                      void fetchConcurrency();
                    }}
                    className="rounded-xl border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-white/10"
                  >
                    Refresh
                  </button>
                </div>

                {videoActionMessage && (
                  <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/30 px-4 py-3 text-xs text-emerald-200">
                    {videoActionMessage}
                  </div>
                )}

                <div className="overflow-hidden rounded-2xl border border-white/10 bg-[#121318]/70 shadow-sm backdrop-blur-sm">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-white/10 bg-white/5 text-slate-400">
                        <tr>
                          <th className="px-4 py-3 font-semibold">Video Prompt</th>
                          <th className="px-4 py-3 font-semibold">Model & Provider</th>
                          <th className="px-4 py-3 font-semibold">Status</th>
                          <th className="px-4 py-3 font-semibold">Created</th>
                          <th className="px-4 py-3 font-semibold text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/5 text-slate-200">
                        {videos.map((job) => (
                          <tr key={job.job_id} className="transition hover:bg-white/[0.02]">
                            <td className="max-w-xs px-4 py-3 sm:max-w-md">
                              <p className="line-clamp-2 text-xs font-medium text-white">
                                {job.prompt}
                              </p>
                              {job.error && (
                                <p className="mt-0.5 line-clamp-1 text-[11px] text-red-400">
                                  {job.error}
                                </p>
                              )}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-slate-300">
                              <span className="font-mono text-[11px]">{job.model}</span>
                              <span className="ml-1.5 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase text-slate-400">
                                {job.provider}
                              </span>
                            </td>
                            <td className="whitespace-nowrap px-4 py-3">
                              {job.status === "completed" && (
                                <span className="inline-flex items-center gap-1 rounded-md bg-emerald-500/10 px-2 py-0.5 font-medium text-emerald-400 text-[11px]">
                                  ● Completed
                                </span>
                              )}
                              {job.status === "processing" && (
                                <span className="inline-flex items-center gap-1 rounded-md bg-blue-500/10 px-2 py-0.5 font-medium text-blue-400 text-[11px]">
                                  <span className="h-1.5 w-1.5 animate-ping rounded-full bg-blue-400" />
                                  Processing
                                </span>
                              )}
                              {job.status === "queued" && (
                                <span className="inline-flex items-center gap-1 rounded-md bg-amber-500/10 px-2 py-0.5 font-medium text-amber-400 text-[11px]">
                                  ● Queued
                                </span>
                              )}
                              {job.status === "failed" && (
                                <span className="inline-flex items-center gap-1 rounded-md bg-red-500/10 px-2 py-0.5 font-medium text-red-400 text-[11px]">
                                  ● Failed
                                </span>
                              )}
                              {job.status === "cancelled" && (
                                <span className="inline-flex items-center gap-1 rounded-md bg-slate-500/10 px-2 py-0.5 font-medium text-slate-400 text-[11px]">
                                  ● Cancelled
                                </span>
                              )}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-slate-400">
                              {formatDate(job.created_at)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-right">
                              {job.status === "completed" ? (
                                <div className="flex items-center justify-end gap-2">
                                  <button
                                    type="button"
                                    onClick={() => handlePreview(job.job_id, job.prompt)}
                                    disabled={downloadingJobId === job.job_id}
                                    className="rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-slate-300 transition hover:border-violet-500 hover:text-white disabled:opacity-50"
                                  >
                                    Watch
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleDownload(job.job_id, job.prompt)}
                                    disabled={downloadingJobId === job.job_id}
                                    className="rounded-lg bg-violet-600/80 px-2.5 py-1 font-medium text-white transition hover:bg-violet-600 disabled:opacity-50"
                                  >
                                    Download
                                  </button>
                                </div>
                              ) : job.status === "queued" ||
                                job.status === "processing" ? (
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleCancelVideoJob(job.job_id)
                                  }
                                  disabled={
                                    cancellingVideoJobId === job.job_id
                                  }
                                  className="rounded-lg border border-rose-500/30 bg-rose-950/30 px-2.5 py-1 font-medium text-rose-200 transition hover:bg-rose-900/40 disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                  {cancellingVideoJobId === job.job_id
                                    ? "Cancelling..."
                                    : "Cancel"}
                                </button>
                              ) : (
                                <span className="text-slate-500">—</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Pagination Controls */}
                <div className="flex items-center justify-between text-xs text-slate-400">
                  <p>
                    Showing page <strong className="text-white">{currentVideoPage}</strong> of{" "}
                    <strong className="text-white">{videoPagesCount}</strong> ({videosTotal} total)
                  </p>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={videosOffset === 0 || videosLoading}
                      onClick={() => setVideosOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                      className="rounded-lg border border-white/10 px-3 py-1.5 font-medium text-slate-300 transition hover:border-white hover:text-white disabled:opacity-30"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={videosOffset + PAGE_SIZE >= videosTotal || videosLoading}
                      onClick={() => setVideosOffset((prev) => prev + PAGE_SIZE)}
                      className="rounded-lg border border-white/10 px-3 py-1.5 font-medium text-slate-300 transition hover:border-white hover:text-white disabled:opacity-30"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </div>
            )}
            <div className="mt-6">
              <StudioAssetsSection token={token} />
            </div>
          </section>
        )}

        {/* TAB 2: CREDIT LEDGER */}
        {activeTab === "credits" && (
          <section aria-labelledby="ledger-heading">
            <h2 id="ledger-heading" className="sr-only">Credit Ledger</h2>

            {ledgerLoading && (
              <div className="flex h-64 items-center justify-center rounded-2xl border border-white/10 bg-[#121318]/40">
                <div className="flex flex-col items-center gap-3">
                  <div className="h-7 w-7 animate-spin rounded-full border-4 border-violet-500 border-t-transparent" />
                  <p className="text-xs text-slate-400">Loading credit ledger entries...</p>
                </div>
              </div>
            )}

            {ledgerError && !ledgerLoading && (
              <div className="rounded-2xl border border-red-500/20 bg-red-950/20 p-6 text-center">
                <p className="text-sm text-red-300">{ledgerError}</p>
                <button
                  type="button"
                  onClick={() => fetchLedger(ledgerOffset)}
                  className="mt-3 rounded-xl border border-red-500/40 px-4 py-2 text-xs font-medium text-red-200 hover:bg-red-900/30"
                >
                  Retry
                </button>
              </div>
            )}

            {!ledgerLoading && !ledgerError && ledger.length === 0 && (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-white/10 bg-[#121318]/40 p-12 text-center">
                <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-violet-600/10 text-2xl text-violet-400">
                  💳
                </div>
                <h3 className="text-base font-semibold text-white">No transactions recorded yet</h3>
                <p className="mt-1 max-w-sm text-xs text-slate-400">
                  Transactions appear here whenever you receive welcome credits, purchase plans, or generate videos.
                </p>
              </div>
            )}

            {!ledgerLoading && !ledgerError && ledger.length > 0 && (
              <div className="space-y-4">
                <div className="overflow-hidden rounded-2xl border border-white/10 bg-[#121318]/70 shadow-sm backdrop-blur-sm">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-white/10 bg-white/5 text-slate-400">
                        <tr>
                          <th className="px-4 py-3 font-semibold">Date & Time</th>
                          <th className="px-4 py-3 font-semibold">Activity</th>
                          <th className="px-4 py-3 font-semibold">Type</th>
                          <th className="px-4 py-3 font-semibold text-right">Amount (Credits)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/5 text-slate-200">
                        {ledger.map((entry) => (
                          <tr key={entry.id} className="transition hover:bg-white/[0.02]">
                            <td className="whitespace-nowrap px-4 py-3 text-slate-400">
                              {formatDate(entry.created_at)}
                            </td>
                            <td className="px-4 py-3">
                              <p className="font-medium text-white">
                                {entry.description || "Video Generation Credit Charge"}
                              </p>
                              {entry.reference_id && (
                                <p className="font-mono text-[10px] text-slate-500">
                                  Ref: {entry.reference_id}
                                </p>
                              )}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3">
                              <span className="rounded-md border border-white/10 bg-slate-800/80 px-2 py-0.5 font-mono text-[11px] uppercase text-slate-300">
                                {entry.entry_type}
                              </span>
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-right">
                              {entry.amount_credits > 0 ? (
                                <span className="font-semibold text-emerald-400">
                                  +{entry.amount_credits.toFixed(1)}
                                </span>
                              ) : (
                                <span className="font-semibold text-slate-300">
                                  {entry.amount_credits.toFixed(1)}
                                </span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Pagination Controls */}
                <div className="flex items-center justify-between text-xs text-slate-400">
                  <p>
                    Showing page <strong className="text-white">{currentLedgerPage}</strong> of{" "}
                    <strong className="text-white">{ledgerPagesCount}</strong> ({ledgerTotal} total)
                  </p>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={ledgerOffset === 0 || ledgerLoading}
                      onClick={() => setLedgerOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                      className="rounded-lg border border-white/10 px-3 py-1.5 font-medium text-slate-300 transition hover:border-white hover:text-white disabled:opacity-30"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={ledgerOffset + PAGE_SIZE >= ledgerTotal || ledgerLoading}
                      onClick={() => setLedgerOffset((prev) => prev + PAGE_SIZE)}
                      className="rounded-lg border border-white/10 px-3 py-1.5 font-medium text-slate-300 transition hover:border-white hover:text-white disabled:opacity-30"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </div>
            )}
          </section>
        )}

        {/* TAB 3: PLANS & PRICING */}
        {activeTab === "plans" && (
          <section aria-labelledby="plans-heading">
            <h2 id="plans-heading" className="sr-only">Plans & Pricing</h2>

            {(() => {
              const displayedSub =
                billingSummary?.active_subscription ??
                billingSummary?.latest_subscription ??
                null;
              if (!displayedSub) return null;
              const isSubActive = displayedSub.status === "active";
              const isSubExpired = displayedSub.status === "expired";
              const renewInterval: BillingInterval =
                displayedSub.billing_interval === "annual"
                  ? "annual"
                  : "monthly";
              return (
                <div className="mb-6 flex flex-col justify-between gap-4 rounded-2xl border border-white/10 bg-[#121318]/80 p-5 shadow-sm sm:flex-row sm:items-center">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
                        Subscription Status
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          isSubActive
                            ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                            : isSubExpired
                              ? "bg-amber-500/15 text-amber-300 border border-amber-500/30"
                              : "bg-rose-500/15 text-rose-300 border border-rose-500/30"
                        }`}
                      >
                        {isSubActive
                          ? "Active"
                          : isSubExpired
                            ? "Expired — Renewal Available"
                            : "Cancelled"}
                      </span>
                      {displayedSub.billing_interval &&
                        displayedSub.billing_interval !== "free" && (
                          <span className="rounded-full border border-white/10 bg-white/5 px-2.5 py-0.5 text-[11px] font-medium capitalize text-slate-300">
                            {displayedSub.billing_interval}
                          </span>
                        )}
                    </div>
                    <p className="text-base font-bold text-white capitalize">
                      {displayedSub.plan_name} Plan{" "}
                      <span className="text-xs font-normal text-slate-400">
                        • {displayedSub.monthly_credits.toLocaleString()} credits / month •{" "}
                        {displayedSub.concurrency_limit} simultaneous active{" "}
                        {displayedSub.concurrency_limit === 1 ? "job" : "jobs"}
                      </span>
                    </p>
                    <p className="text-xs text-slate-400">
                      {isSubActive
                        ? `Current period ends ${formatDate(displayedSub.current_period_end)}`
                        : displayedSub.cancelled_at
                          ? `Cancelled ${formatDate(displayedSub.cancelled_at)} • Period end ${formatDate(displayedSub.current_period_end)}`
                          : `Ended ${formatDate(displayedSub.current_period_end)}`}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2.5">
                    {isSubActive ? (
                      <button
                        type="button"
                        disabled={cancellingSubscriptionId !== null}
                        onClick={() =>
                          handleCancelSubscription(
                            displayedSub.subscription_id,
                            displayedSub.plan_name,
                          )
                        }
                        className="rounded-xl border border-rose-500/30 bg-rose-950/30 px-4 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-900/40 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {cancellingSubscriptionId ===
                        displayedSub.subscription_id
                          ? "Cancelling..."
                          : "Cancel Subscription"}
                      </button>
                    ) : (
                      displayedSub.plan_id !== "free" && (
                        <button
                          type="button"
                          disabled={!token || checkoutPlanId !== null}
                          onClick={() =>
                            handlePlanCheckout(
                              displayedSub.plan_id,
                              displayedSub.plan_name,
                              renewInterval,
                            )
                          }
                          className="rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-semibold text-white shadow-md transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {checkoutPlanId === displayedSub.plan_id
                            ? "Opening Razorpay..."
                            : `Renew ${displayedSub.plan_name} (${renewInterval})`}
                        </button>
                      )
                    )}
                  </div>
                </div>
              );
            })()}

            <div className="mb-6 flex flex-col items-center gap-3">
              <div className="flex flex-wrap items-center justify-center gap-3">
                <div
                  aria-label="Billing interval"
                  className="inline-flex items-center rounded-xl border border-white/10 bg-[#121318]/70 p-1 text-xs"
                  role="group"
                >
                  {(["monthly", "annual"] as const).map((interval) => (
                    <button
                      key={interval}
                      type="button"
                      aria-pressed={billingInterval === interval}
                      onClick={() => setBillingInterval(interval)}
                      className={`rounded-lg px-4 py-2 font-semibold capitalize transition ${
                        billingInterval === interval
                          ? "bg-violet-600 text-white"
                          : "text-slate-400 hover:text-white"
                      }`}
                    >
                      {interval === "annual" ? "Annual" : "Monthly"}
                    </button>
                  ))}
                </div>

                <div
                  aria-label="Checkout currency"
                  className="inline-flex items-center rounded-xl border border-white/10 bg-[#121318]/70 p-1 text-xs"
                  role="group"
                >
                  <button
                    type="button"
                    aria-pressed={checkoutCurrency === "USD"}
                    onClick={() => setCheckoutCurrency("USD")}
                    className={`rounded-lg px-4 py-2 font-semibold transition ${
                      checkoutCurrency === "USD"
                        ? "bg-violet-600 text-white"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    USD (Cards)
                  </button>
                  <button
                    type="button"
                    aria-pressed={checkoutCurrency === "INR"}
                    onClick={() => setCheckoutCurrency("INR")}
                    className={`rounded-lg px-4 py-2 font-semibold transition ${
                      checkoutCurrency === "INR"
                        ? "bg-violet-600 text-white"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    INR (UPI &amp; Netbanking)
                  </button>
                </div>
              </div>
              {checkoutCurrency === "INR" && (
                <p className="text-center text-xs text-emerald-300">
                  INR checkout unlocks UPI (Google Pay, PhonePe, Paytm), Netbanking, Wallets, and Indian Cards.
                </p>
              )}
              {billingInterval === "annual" && (
                <p className="text-center text-xs text-slate-300">
                  Credits are released monthly – same amount as the monthly plan.
                </p>
              )}
            </div>

            {checkoutError && (
              <div className="mb-4 rounded-xl border border-red-500/30 bg-red-950/30 px-4 py-3 text-xs text-red-200">
                {checkoutError}
              </div>
            )}
            {checkoutSuccess && (
              <div className="mb-4 rounded-xl border border-emerald-500/30 bg-emerald-950/30 px-4 py-3 text-xs text-emerald-200">
                {checkoutSuccess}
              </div>
            )}

            {plansLoading && (
              <div className="flex h-64 items-center justify-center rounded-2xl border border-white/10 bg-[#121318]/40">
                <div className="flex flex-col items-center gap-3">
                  <div className="h-7 w-7 animate-spin rounded-full border-4 border-violet-500 border-t-transparent" />
                  <p className="text-xs text-slate-400">Loading subscription plans...</p>
                </div>
              </div>
            )}

            {plansError && !plansLoading && (
              <div className="rounded-2xl border border-red-500/20 bg-red-950/20 p-6 text-center">
                <p className="text-sm text-red-300">{plansError}</p>
                <button
                  type="button"
                  onClick={fetchPlans}
                  className="mt-3 rounded-xl border border-red-500/40 px-4 py-2 text-xs font-medium text-red-200 hover:bg-red-900/30"
                >
                  Retry
                </button>
              </div>
            )}

            {!plansLoading && !plansError && plans.length > 0 && (
              <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                {plans.map((plan) => {
                  const pricing = resolvePlanPricing(
                    plan,
                    billingInterval,
                  );
                  const convertedPrice =
                    !pricing.is_free && pricing.amount_cents !== null
                      ? convertPlanAmountForCurrency(
                          pricing.amount_cents,
                          pricing.currency,
                          checkoutCurrency,
                          usdToInrRate,
                        )
                      : null;
                  const activeSub = billingSummary?.active_subscription ?? null;
                  const latestSub = billingSummary?.latest_subscription ?? null;
                  const isCurrentPlanId = activeSub?.plan_id === plan.id;
                  const isCurrentExactInterval =
                    isCurrentPlanId &&
                    activeSub?.billing_interval === billingInterval;
                  const isRenewalTarget =
                    !activeSub && latestSub?.plan_id === plan.id;
                  const showNewYearDiscount =
                    isNewYearSaleActive() &&
                    !pricing.is_free &&
                    convertedPrice !== null;
                  const compareAtPrice = showNewYearDiscount
                    ? formatPlanPrice(
                        convertedPrice.amountSubunits * 2,
                        convertedPrice.currency,
                      )
                    : null;

                  return (
                      <div
                        key={plan.id}
                        className={`flex flex-col justify-between rounded-2xl border bg-[#121318]/70 p-6 shadow-md backdrop-blur-sm transition ${
                          isCurrentPlanId
                            ? "border-violet-500 ring-1 ring-violet-500/40"
                            : "border-white/10 hover:border-violet-500/50"
                        }`}
                      >
                        <div>
                          <div className="flex items-center justify-between gap-2">
                            <h3 className="text-lg font-bold text-white capitalize">{plan.name}</h3>
                            <div className="flex items-center gap-1.5">
                              {isCurrentPlanId && (
                                <span className="rounded-full bg-violet-500/20 px-2.5 py-0.5 text-[10px] font-semibold text-violet-300">
                                  Active
                                </span>
                              )}
                              {pricing.is_free ? (
                                <span className="rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-400">
                                  Introductory
                                </span>
                              ) : showNewYearDiscount ? (
                                <span className="rounded-full border border-amber-400/30 bg-amber-500/15 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-amber-300">
                                  50% OFF
                                </span>
                              ) : null}
                            </div>
                          </div>
                          {compareAtPrice && (
                            <div className="mt-3 flex items-center gap-2">
                              <span className="text-sm font-semibold text-slate-400 line-through decoration-rose-400/80 decoration-2">
                                {compareAtPrice}
                              </span>
                              <span className="text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                                New Year Sale
                              </span>
                            </div>
                          )}
                          <div className={`${compareAtPrice ? "mt-0.5" : "mt-4"} flex items-baseline gap-1`}>
                            {pricing.is_free ? (
                              <span className="text-3xl font-extrabold text-white">
                                Free
                              </span>
                            ) : convertedPrice !== null ? (
                              <span className="text-3xl font-extrabold text-white">
                                {formatPlanPrice(
                                  convertedPrice.amountSubunits,
                                  convertedPrice.currency,
                                )}
                              </span>
                            ) : (
                              <span className="text-lg font-bold text-slate-300">
                                Not available
                              </span>
                            )}
                            {!pricing.is_free && pricing.amount_cents !== null && (
                              <span className="text-xs text-slate-400">
                                / {pricing.billing_interval === "annual" ? "year" : "month"}
                              </span>
                            )}
                          </div>
                          <div className="mt-2 text-xs text-slate-300">
                            {pricing.is_free ? (
                              <p>
                                {pricing.introductory_credits !== null ? (
                                  <>
                                    Includes{" "}
                                    <strong className="text-violet-400">
                                      {pricing.introductory_credits.toLocaleString()}
                                    </strong>{" "}
                                    introductory credits. No recurring monthly
                                    allowance or annual paid option.
                                  </>
                                ) : (
                                  "Introductory credit information is unavailable."
                                )}
                              </p>
                            ) : billingInterval === "annual" &&
                              pricing.monthly_credit_release !== null &&
                              pricing.annual_credit_total !== null ? (
                              <div className="space-y-1">
                                <p className="text-sm font-bold text-violet-300">
                                  {pricing.annual_credit_total.toLocaleString()}{" "}
                                  credits / year
                                </p>
                                <p className="text-xs font-medium text-slate-200">
                                  {pricing.monthly_credit_release.toLocaleString()}{" "}
                                  credits released monthly
                                </p>
                                <p className="text-[11px] text-slate-400">
                                  Unused monthly credits do not roll over.
                                </p>
                              </div>
                            ) : pricing.monthly_credit_release !== null ? (
                              <p>
                                Includes{" "}
                                <strong className="text-violet-400">
                                  {pricing.monthly_credit_release.toLocaleString()}
                                </strong>{" "}
                                monthly credits for high-definition generation.
                              </p>
                            ) : (
                              <p>
                                {`${billingInterval === "annual" ? "Annual" : "Monthly"} pricing is not available for this plan.`}
                              </p>
                            )}
                          </div>

                          <ul className="mt-6 space-y-2.5 text-xs text-slate-300">
                            <li className="flex items-center gap-2">
                              <span className="text-emerald-400">✓</span>
                              <span>Full access to state-of-the-art video models</span>
                            </li>
                            <li className="flex items-center gap-2">
                              <span className="text-emerald-400">✓</span>
                              <span>
                                Concurrency Limit:{" "}
                                <strong className="text-white">
                                  {plan.concurrency_limit ?? (plan.name.toLowerCase().includes("pro") ? 3 : plan.name.toLowerCase().includes("creator") ? 2 : 1)} simultaneous active jobs
                                </strong>
                              </span>
                            </li>
                            <li className="flex items-center gap-2">
                              <span className="text-emerald-400">✓</span>
                              <span>Full resolution MP4 direct downloads</span>
                            </li>
                            <li className="flex items-center gap-2">
                              <span className="text-emerald-400">✓</span>
                              <span>Priority queue placement</span>
                            </li>
                          </ul>
                        </div>

                        <div className="mt-8">
                          {pricing.is_free ? (
                            <Link
                              href="/#try-generator"
                              className="flex w-full items-center justify-center rounded-xl border border-white/15 bg-white/5 py-2.5 text-xs font-semibold text-white transition hover:bg-white/10"
                            >
                              Start Free
                            </Link>
                          ) : (
                            <button
                              type="button"
                              disabled={
                                !token ||
                                pricing.amount_cents === null ||
                                checkoutPlanId !== null ||
                                isCurrentExactInterval
                              }
                              onClick={() =>
                                handlePlanCheckout(
                                  plan.id,
                                  plan.name,
                                  billingInterval,
                                )
                              }
                              className="flex w-full items-center justify-center rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 py-2.5 text-xs font-semibold text-white shadow-md transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              {checkoutPlanId === plan.id
                                ? "Opening Razorpay..."
                                : isCurrentExactInterval
                                  ? `Active (${billingInterval})`
                                  : isRenewalTarget
                                    ? `Renew ${plan.name}`
                                    : `Upgrade to ${plan.name}`}
                            </button>
                          )}
                        </div>
                      </div>
                  );
                })}
              </div>
            )}

            {/* Payment & Billing History */}
            <div className="mt-8 rounded-2xl border border-white/10 bg-[#121318]/70 p-6 shadow-sm">
              <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
                <div>
                  <h3 className="text-sm font-semibold text-white">
                    Payment & Billing History
                  </h3>
                  <p className="text-xs text-slate-400">
                    Verified Razorpay orders, subscription renewals, and refund statuses
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => fetchBillingOrders(billingOrdersOffset)}
                  disabled={billingOrdersLoading}
                  className="self-start rounded-xl border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-white/10 disabled:opacity-50 sm:self-auto"
                >
                  {billingOrdersLoading ? "Refreshing..." : "Refresh"}
                </button>
              </div>

              {billingOrdersError && (
                <div className="mt-4 rounded-xl border border-red-500/20 bg-red-950/30 p-3 text-xs text-red-300">
                  {billingOrdersError}
                </div>
              )}

              {!billingOrdersLoading &&
                !billingOrdersError &&
                billingOrders.length === 0 && (
                  <p className="mt-4 text-xs text-slate-400">
                    No payment transactions recorded yet.
                  </p>
                )}

              {billingOrders.length > 0 && (
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-white/10 text-[11px] uppercase tracking-wider text-slate-400">
                        <th className="py-2.5 pr-4">Date</th>
                        <th className="py-2.5 pr-4">Plan</th>
                        <th className="py-2.5 pr-4">Cycle</th>
                        <th className="py-2.5 pr-4">Amount</th>
                        <th className="py-2.5 pr-4">Reference</th>
                        <th className="py-2.5 text-right">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/5 text-slate-200">
                      {billingOrders.map((order) => (
                        <tr key={order.order_id}>
                          <td className="py-3 pr-4 whitespace-nowrap text-slate-300">
                            {formatDate(order.paid_at || order.created_at)}
                          </td>
                          <td className="py-3 pr-4 font-semibold text-white capitalize">
                            {order.plan_name}
                          </td>
                          <td className="py-3 pr-4 capitalize text-slate-300">
                            {order.billing_interval}
                          </td>
                          <td className="py-3 pr-4 font-mono text-white">
                            {formatPlanPrice(
                              order.amount_cents,
                              order.currency || "USD",
                            )}
                          </td>
                          <td className="py-3 pr-4 font-mono text-[11px] text-slate-400">
                            {order.razorpay_payment_id || order.razorpay_order_id}
                          </td>
                          <td className="py-3 text-right">
                            <span
                              className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${
                                order.status === "paid"
                                  ? "bg-emerald-500/15 text-emerald-300"
                                  : order.status === "refunded"
                                    ? "bg-amber-500/15 text-amber-300"
                                    : order.status === "failed"
                                      ? "bg-red-500/15 text-red-300"
                                      : "bg-slate-500/20 text-slate-300"
                              }`}
                            >
                              {order.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  {billingOrdersTotal > PAGE_SIZE && (
                    <div className="mt-4 flex items-center justify-between border-t border-white/10 pt-3 text-xs text-slate-400">
                      <span>
                        Showing {billingOrdersOffset + 1}–
                        {Math.min(
                          billingOrdersOffset + billingOrders.length,
                          billingOrdersTotal,
                        )}{" "}
                        of {billingOrdersTotal}
                      </span>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={billingOrdersOffset === 0}
                          onClick={() =>
                            setBillingOrdersOffset((prev) =>
                              Math.max(0, prev - PAGE_SIZE),
                            )
                          }
                          className="rounded-lg border border-white/10 px-3 py-1 text-slate-200 hover:bg-white/5 disabled:opacity-40"
                        >
                          Previous
                        </button>
                        <button
                          type="button"
                          disabled={
                            billingOrdersOffset + PAGE_SIZE >=
                            billingOrdersTotal
                          }
                          onClick={() =>
                            setBillingOrdersOffset((prev) => prev + PAGE_SIZE)
                          }
                          className="rounded-lg border border-white/10 px-3 py-1 text-slate-200 hover:bg-white/5 disabled:opacity-40"
                        >
                          Next
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </section>
        )}

        {/* TAB 4: PROFILE & SECURITY */}
        {activeTab === "security" && (
          <section aria-labelledby="security-heading">
            <h2 id="security-heading" className="sr-only">Profile & Account Security</h2>

            {profileLoading && (
              <div className="flex h-64 items-center justify-center rounded-2xl border border-white/10 bg-[#121318]/40">
                <div className="flex flex-col items-center gap-3">
                  <div className="h-7 w-7 animate-spin rounded-full border-4 border-violet-500 border-t-transparent" />
                  <p className="text-xs text-slate-400">Loading profile and security details...</p>
                </div>
              </div>
            )}

            {profileError && !profileLoading && (
              <div className="rounded-2xl border border-red-500/20 bg-red-950/20 p-6 text-center">
                <p className="text-sm text-red-300">{profileError}</p>
                <button
                  type="button"
                  onClick={fetchProfile}
                  className="mt-3 rounded-xl border border-red-500/40 px-4 py-2 text-xs font-medium text-red-200 hover:bg-red-900/30"
                >
                  Retry
                </button>
              </div>
            )}

            {!profileLoading && !profileError && (
              <div className="grid gap-6 lg:grid-cols-2">
                {/* Account Details Card */}
                <div className="rounded-2xl border border-white/10 bg-[#121318] p-6 shadow-sm">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-600/20 text-lg text-violet-400">
                      👤
                    </div>
                    <div>
                      <h2 className="text-base font-semibold text-white">Account Information</h2>
                      <p className="text-xs text-slate-400">Your profile and identity settings</p>
                    </div>
                  </div>

                  <div className="mt-6 divide-y divide-white/5 text-xs">
                    <div className="flex items-center justify-between py-3">
                      <span className="text-slate-400">Account Email</span>
                      <span className="font-mono text-slate-200">{profile?.email || "—"}</span>
                    </div>
                    <div className="flex items-center justify-between py-3">
                      <span className="text-slate-400">User ID</span>
                      <span className="font-mono text-slate-400 text-[11px]">{profile?.id || "—"}</span>
                    </div>
                    <div className="flex items-center justify-between py-3">
                      <span className="text-slate-400">Account Created</span>
                      <span className="text-slate-200">{formatDate(profile?.created_at)}</span>
                    </div>
                    <div className="flex items-center justify-between py-3">
                      <span className="text-slate-400">Authentication Method</span>
                      <span className="text-slate-200">
                        {profile?.has_password ? "Password Protected" : "External OAuth Only"}
                      </span>
                    </div>
                    <div className="flex items-start justify-between py-3">
                      <span className="text-slate-400">Linked Sign-in Providers</span>
                      <div className="flex flex-wrap gap-1.5 justify-end">
                        {profile?.oauth_providers && profile.oauth_providers.length > 0 ? (
                          profile.oauth_providers.map((p) => (
                            <span
                              key={p}
                              className="rounded-md border border-white/10 bg-slate-800 px-2 py-0.5 font-medium capitalize text-slate-300 text-[11px]"
                            >
                              {p}
                            </span>
                          ))
                        ) : (
                          <span className="text-slate-500">None linked</span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Password & Security Card */}
                <div className="rounded-2xl border border-white/10 bg-[#121318] p-6 shadow-sm">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-600/20 text-lg text-violet-400">
                      🔒
                    </div>
                    <div>
                      <h2 className="text-base font-semibold text-white">Password & Credentials</h2>
                      <p className="text-xs text-slate-400">Update your account sign-in password</p>
                    </div>
                  </div>

                  {profile?.has_password ? (
                    <form onSubmit={handlePasswordChange} className="mt-6 space-y-4">
                      {passwordError && (
                        <div className="rounded-xl border border-red-500/20 bg-red-950/30 p-3 text-xs text-red-300">
                          {passwordError}
                        </div>
                      )}
                      {passwordSuccess && (
                        <div className="rounded-xl border border-emerald-500/20 bg-emerald-950/30 p-3 text-xs text-emerald-300">
                          {passwordSuccess}
                        </div>
                      )}

                      <div>
                        <label
                          htmlFor="current-password"
                          className="block text-xs font-medium text-slate-300"
                        >
                          Current Password
                        </label>
                        <input
                          id="current-password"
                          type="password"
                          autoComplete="current-password"
                          value={currentPassword}
                          onChange={(e) => setCurrentPassword(e.target.value)}
                          required
                          className="mt-1.5 w-full rounded-xl border border-white/10 bg-slate-900/60 px-3.5 py-2.5 text-xs text-white placeholder-slate-500 outline-none transition focus:border-violet-500"
                          placeholder="Enter your current password"
                        />
                      </div>

                      <div>
                        <label
                          htmlFor="new-password"
                          className="block text-xs font-medium text-slate-300"
                        >
                          New Password
                        </label>
                        <input
                          id="new-password"
                          type="password"
                          autoComplete="new-password"
                          value={newPassword}
                          onChange={(e) => setNewPassword(e.target.value)}
                          required
                          minLength={8}
                          className="mt-1.5 w-full rounded-xl border border-white/10 bg-slate-900/60 px-3.5 py-2.5 text-xs text-white placeholder-slate-500 outline-none transition focus:border-violet-500"
                          placeholder="Minimum 8 characters"
                        />
                      </div>

                      <div>
                        <label
                          htmlFor="confirm-password"
                          className="block text-xs font-medium text-slate-300"
                        >
                          Confirm New Password
                        </label>
                        <input
                          id="confirm-password"
                          type="password"
                          autoComplete="new-password"
                          value={confirmPassword}
                          onChange={(e) => setConfirmPassword(e.target.value)}
                          required
                          minLength={8}
                          className="mt-1.5 w-full rounded-xl border border-white/10 bg-slate-900/60 px-3.5 py-2.5 text-xs text-white placeholder-slate-500 outline-none transition focus:border-violet-500"
                          placeholder="Re-enter your new password"
                        />
                      </div>

                      <div className="pt-2">
                        <button
                          type="submit"
                          disabled={passwordLoading}
                          className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 py-2.5 text-xs font-semibold text-white shadow-md transition hover:brightness-110 disabled:opacity-50"
                        >
                          {passwordLoading ? (
                            <>
                              <span className="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent" />
                              <span>Updating password...</span>
                            </>
                          ) : (
                            <span>Update Password</span>
                          )}
                        </button>
                      </div>
                    </form>
                  ) : (
                    <div className="mt-6 rounded-xl border border-blue-500/20 bg-blue-950/20 p-4 text-xs text-slate-300 space-y-2">
                      <div className="font-semibold text-blue-300">
                        External Authentication Account
                      </div>
                      <p className="text-slate-400">
                        This account was registered through an external identity provider (such as Google or Apple). Sign-in is handled securely through your external account.
                      </p>
                      <p className="text-slate-400">
                        Password authentication is disabled for this account. To manage your credentials, please update your account settings directly with your identity provider.
                      </p>
                    </div>
                  )}
                </div>

                {/* Session Security Information */}
                <div className="rounded-2xl border border-white/5 bg-slate-900/40 p-5 text-xs text-slate-400 lg:col-span-2 space-y-1">
                  <span className="font-semibold text-slate-300">Security Architecture & Sessions:</span>
                  <p>
                    Your authentication tokens are cryptographically signed with HMAC-SHA256 and expire automatically. If you ever suspect unauthorized access, changing your password immediately protects your account.
                  </p>
                </div>

                {/* Danger Zone: Account Deletion */}
                <div className="rounded-2xl border border-red-500/20 bg-red-950/20 p-6 lg:col-span-2 shadow-sm">
                  <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="text-base text-red-400">⚠️</span>
                        <h2 className="text-base font-semibold text-white">Danger Zone: Permanent Account Deletion</h2>
                      </div>
                      <p className="text-xs text-slate-300">
                        Permanently delete your account, generated videos, uploaded images, and personal identifying data.
                      </p>
                      <p className="text-[11px] text-slate-400">
                        Subscriptions will be cancelled immediately. Financial ledger and compliance audit records are retained according to statutory regulations.
                      </p>
                    </div>
                    <div>
                      <button
                        type="button"
                        onClick={() => {
                          setDeleteError("");
                          setDeletePassword("");
                          setDeleteConfirmationPhrase("");
                          setShowDeleteModal(true);
                        }}
                        className="whitespace-nowrap rounded-xl border border-red-500/40 bg-red-600/20 px-4 py-2.5 text-xs font-semibold text-red-300 transition hover:bg-red-600 hover:text-white shadow-sm"
                      >
                        Delete Account
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </section>
        )}
      </main>

      {/* Account Deletion Confirmation Modal */}
      {showDeleteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
          <div className="relative w-full max-w-lg rounded-2xl border border-red-500/30 bg-[#121318] p-6 shadow-2xl">
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-2 text-red-400">
                <span className="text-xl">⚠️</span>
                <h3 className="text-base font-bold text-white">Permanently Delete Account</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowDeleteModal(false)}
                disabled={deleteLoading}
                className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white"
              >
                ✕
              </button>
            </div>

            <div className="space-y-3 text-xs text-slate-300">
              <p className="font-semibold text-red-300">
                Are you absolutely sure? This action is irreversible.
              </p>
              <ul className="list-disc space-y-1 pl-4 text-slate-400">
                <li>All your uploaded images and generated video files will be permanently deleted.</li>
                <li>Your account email and credentials will be purged and deactivated immediately.</li>
                <li>Active subscriptions will be cancelled and any remaining credits forfeit.</li>
                <li>Historical billing & credit ledger transactions are retained for compliance audit purposes.</li>
              </ul>
            </div>

            {deleteError && (
              <div className="mt-4 rounded-xl border border-red-500/20 bg-red-950/40 p-3 text-xs text-red-300">
                {deleteError}
              </div>
            )}

            <form onSubmit={handleDeleteAccount} className="mt-5 space-y-4">
              {profile?.has_password ? (
                <div>
                  <label
                    htmlFor="delete-password"
                    className="block text-xs font-medium text-slate-300"
                  >
                    Confirm by entering your current password:
                  </label>
                  <input
                    id="delete-password"
                    type="password"
                    required
                    value={deletePassword}
                    onChange={(e) => setDeletePassword(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-red-500/30 bg-slate-900/80 px-3.5 py-2.5 text-xs text-white placeholder-slate-500 outline-none transition focus:border-red-500"
                    placeholder="Enter your current password"
                  />
                </div>
              ) : (
                <div>
                  <label
                    htmlFor="delete-confirmation-phrase"
                    className="block text-xs font-medium text-slate-300"
                  >
                    Confirm by typing <span className="font-mono font-bold text-white">DELETE MY ACCOUNT</span>:
                  </label>
                  <input
                    id="delete-confirmation-phrase"
                    type="text"
                    required
                    value={deleteConfirmationPhrase}
                    onChange={(e) => setDeleteConfirmationPhrase(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-red-500/30 bg-slate-900/80 px-3.5 py-2.5 text-xs text-white placeholder-slate-500 outline-none transition focus:border-red-500"
                    placeholder="DELETE MY ACCOUNT"
                  />
                </div>
              )}

              <div className="mt-6 flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  disabled={deleteLoading}
                  onClick={() => setShowDeleteModal(false)}
                  className="rounded-xl border border-slate-700 px-4 py-2.5 text-xs font-medium text-slate-300 hover:border-white hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={
                    deleteLoading ||
                    (profile?.has_password ? !deletePassword : deleteConfirmationPhrase.trim().toUpperCase() !== "DELETE MY ACCOUNT")
                  }
                  className="flex items-center justify-center gap-2 rounded-xl bg-red-600 px-4 py-2.5 text-xs font-semibold text-white shadow-md transition hover:bg-red-500 disabled:opacity-50"
                >
                  {deleteLoading ? (
                    <>
                      <span className="h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent" />
                      <span>Deleting Account...</span>
                    </>
                  ) : (
                    <span>Permanently Delete</span>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Video Preview Modal */}
      {previewVideoUrl && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
          <div className="relative w-full max-w-2xl rounded-2xl border border-white/10 bg-[#121318] p-5 shadow-2xl">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white line-clamp-1">
                {previewPrompt || "Video Preview"}
              </h3>
              <button
                type="button"
                onClick={() => setPreviewVideoUrl(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white"
              >
                ✕
              </button>
            </div>
            <div className="overflow-hidden rounded-xl bg-black">
              <video
                src={previewVideoUrl}
                controls
                autoPlay
                className="w-full max-h-[70vh] object-contain"
              />
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <a
                href={previewVideoUrl}
                download="prismxp_video.mp4"
                className="rounded-xl bg-violet-600 px-4 py-2 text-xs font-semibold text-white hover:bg-violet-500"
              >
                Save to Device
              </a>
              <button
                type="button"
                onClick={() => setPreviewVideoUrl(null)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-medium text-slate-300 hover:border-white hover:text-white"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
