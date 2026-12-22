"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { clearAuthToken, useAuthSession } from "../../useAuthSession";
import {
  type AdminBillingOrderItem,
  type AdminBillingOverviewResponse,
  type AdminPlanCatalogItem,
  type AdminSubscriptionItem,
  type AdminWebhookEventItem,
  createAdminPlan,
  fetchAdminBillingOrders,
  fetchAdminBillingOverview,
  fetchAdminBillingSubscriptions,
  fetchAdminBillingWebhooks,
  fetchAdminPlans,
  triggerAdminSubscriptionSweep,
  updateAdminPlan,
} from "../adminApi";

const PAGE_SIZE = 15;

function formatUsd(cents: number, currency = "USD"): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: currency || "USD",
  }).format((cents || 0) / 100);
}

function formatDateTime(iso?: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export default function AdminBillingPage() {
  const router = useRouter();
  const { token, loading: authLoading } = useAuthSession();

  const [activeTab, setActiveTab] = useState<
    "orders" | "subscriptions" | "plans" | "webhooks"
  >("orders");

  // Overview telemetry
  const [overview, setOverview] = useState<AdminBillingOverviewResponse | null>(
    null,
  );
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [actionBanner, setActionBanner] = useState("");
  const [actionError, setActionError] = useState("");
  const [sweepLoading, setSweepLoading] = useState(false);

  // Orders directory state
  const [orders, setOrders] = useState<AdminBillingOrderItem[]>([]);
  const [ordersTotal, setOrdersTotal] = useState(0);
  const [ordersOffset, setOrdersOffset] = useState(0);
  const [ordersStatus, setOrdersStatus] = useState("");
  const [ordersInterval, setOrdersInterval] = useState("");
  const [ordersSearch, setOrdersSearch] = useState("");
  const [ordersLoading, setOrdersLoading] = useState(false);

  // Subscriptions directory state
  const [subscriptions, setSubscriptions] = useState<AdminSubscriptionItem[]>(
    [],
  );
  const [subsTotal, setSubsTotal] = useState(0);
  const [subsOffset, setSubsOffset] = useState(0);
  const [subsStatus, setSubsStatus] = useState("");
  const [subsSearch, setSubsSearch] = useState("");
  const [subsLoading, setSubsLoading] = useState(false);

  // Webhooks directory state
  const [webhooks, setWebhooks] = useState<AdminWebhookEventItem[]>([]);
  const [webhooksTotal, setWebhooksTotal] = useState(0);
  const [webhooksOffset, setWebhooksOffset] = useState(0);
  const [webhooksStatus, setWebhooksStatus] = useState("");
  const [webhooksLoading, setWebhooksLoading] = useState(false);

  // Plans catalog state
  const [plans, setPlans] = useState<AdminPlanCatalogItem[]>([]);
  const [plansLoading, setPlansLoading] = useState(false);

  // Create / Edit plan modal state
  const [planModalMode, setPlanModalMode] = useState<"create" | "edit" | null>(
    null,
  );
  const [editingPlan, setEditingPlan] = useState<AdminPlanCatalogItem | null>(
    null,
  );
  const [formPlanId, setFormPlanId] = useState("");
  const [formPlanName, setFormPlanName] = useState("");
  const [formMonthlyCredits, setFormMonthlyCredits] = useState("1000");
  const [formMonthlyPriceUsd, setFormMonthlyPriceUsd] = useState("9.99");
  const [formAnnualPriceUsd, setFormAnnualPriceUsd] = useState("95.90");
  const [formPlanActive, setFormPlanActive] = useState(true);
  const [formDisableAnnual, setFormDisableAnnual] = useState(false);
  const [formReason, setFormReason] = useState("");
  const [planSubmitting, setPlanSubmitting] = useState(false);
  const [planFormError, setPlanFormError] = useState("");

  const handleAuthError = useCallback(
    (err: unknown) => {
      const apiErr = err as { status?: number; message?: string };
      if (apiErr.status === 401) {
        clearAuthToken();
        router.push("/admin/login");
        return true;
      }
      if (apiErr.status === 403) {
        setErrorStatus(403);
        setErrorMessage(
          apiErr.message || "Administrator access is required for billing telemetry.",
        );
        return true;
      }
      return false;
    },
    [router],
  );

  const loadOverview = useCallback(
    async (jwt: string) => {
      setOverviewLoading(true);
      setErrorStatus(null);
      setErrorMessage("");
      try {
        const data = await fetchAdminBillingOverview(jwt);
        setOverview(data);
      } catch (err) {
        if (!handleAuthError(err)) {
          const apiErr = err as { status?: number; message?: string };
          setErrorStatus(apiErr.status ?? 500);
          setErrorMessage(apiErr.message || "Failed to load billing overview.");
        }
      } finally {
        setOverviewLoading(false);
      }
    },
    [handleAuthError],
  );

  const loadOrders = useCallback(
    async (jwt: string, offset: number) => {
      setOrdersLoading(true);
      try {
        const res = await fetchAdminBillingOrders(jwt, {
          limit: PAGE_SIZE,
          offset,
          status: ordersStatus || undefined,
          billing_interval: ordersInterval || undefined,
          search: ordersSearch.trim() || undefined,
        });
        setOrders(res.items);
        setOrdersTotal(res.total);
      } catch (err) {
        if (!handleAuthError(err)) {
          setActionError(
            err instanceof Error ? err.message : "Failed to load payment orders.",
          );
        }
      } finally {
        setOrdersLoading(false);
      }
    },
    [ordersStatus, ordersInterval, ordersSearch, handleAuthError],
  );

  const loadSubscriptions = useCallback(
    async (jwt: string, offset: number) => {
      setSubsLoading(true);
      try {
        const res = await fetchAdminBillingSubscriptions(jwt, {
          limit: PAGE_SIZE,
          offset,
          status: subsStatus || undefined,
          search: subsSearch.trim() || undefined,
        });
        setSubscriptions(res.items);
        setSubsTotal(res.total);
      } catch (err) {
        if (!handleAuthError(err)) {
          setActionError(
            err instanceof Error ? err.message : "Failed to load subscriptions.",
          );
        }
      } finally {
        setSubsLoading(false);
      }
    },
    [subsStatus, subsSearch, handleAuthError],
  );

  const loadWebhooks = useCallback(
    async (jwt: string, offset: number) => {
      setWebhooksLoading(true);
      try {
        const res = await fetchAdminBillingWebhooks(jwt, {
          limit: PAGE_SIZE,
          offset,
          status: webhooksStatus || undefined,
        });
        setWebhooks(res.items);
        setWebhooksTotal(res.total);
      } catch (err) {
        if (!handleAuthError(err)) {
          setActionError(
            err instanceof Error ? err.message : "Failed to load webhook events.",
          );
        }
      } finally {
        setWebhooksLoading(false);
      }
    },
    [webhooksStatus, handleAuthError],
  );

  const loadPlans = useCallback(
    async (jwt: string) => {
      setPlansLoading(true);
      try {
        const res = await fetchAdminPlans(jwt);
        setPlans(res.plans);
      } catch (err) {
        if (!handleAuthError(err)) {
          setActionError(
            err instanceof Error ? err.message : "Failed to load plan catalog.",
          );
        }
      } finally {
        setPlansLoading(false);
      }
    },
    [handleAuthError],
  );

  useEffect(() => {
    if (authLoading) return;
    if (!token) {
      router.push("/admin/login");
      return;
    }
    queueMicrotask(() => {
      void loadOverview(token);
      if (activeTab === "orders") {
        void loadOrders(token, ordersOffset);
      } else if (activeTab === "subscriptions") {
        void loadSubscriptions(token, subsOffset);
      } else if (activeTab === "plans") {
        void loadPlans(token);
      } else if (activeTab === "webhooks") {
        void loadWebhooks(token, webhooksOffset);
      }
    });
  }, [
    token,
    authLoading,
    router,
    activeTab,
    ordersOffset,
    subsOffset,
    webhooksOffset,
    loadOverview,
    loadOrders,
    loadSubscriptions,
    loadPlans,
    loadWebhooks,
  ]);

  async function handleRunSweep() {
    if (!token || sweepLoading) return;
    setActionBanner("");
    setActionError("");
    setSweepLoading(true);
    try {
      const res = await triggerAdminSubscriptionSweep(
        token,
        "Manual administrative subscription lifecycle sweep from /admin/billing",
      );
      setActionBanner(
        `Lifecycle sweep finished: ${res.processed} scanned, ${res.released} monthly releases, ${res.expired} expired (${res.errors} errors).`,
      );
      await loadOverview(token);
      if (activeTab === "subscriptions") {
        await loadSubscriptions(token, subsOffset);
      }
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Subscription sweep failed.",
      );
    } finally {
      setSweepLoading(false);
    }
  }

  function openCreatePlanModal() {
    setEditingPlan(null);
    setFormPlanId("");
    setFormPlanName("");
    setFormMonthlyCredits("1099");
    setFormMonthlyPriceUsd("10.99");
    setFormAnnualPriceUsd("105.50");
    setFormPlanActive(true);
    setFormDisableAnnual(false);
    setFormReason("");
    setPlanFormError("");
    setPlanModalMode("create");
  }

  function openEditPlanModal(plan: AdminPlanCatalogItem) {
    const monthly = plan.active_prices.find(
      (p) => p.billing_interval === "monthly",
    );
    const annual = plan.active_prices.find(
      (p) => p.billing_interval === "annual",
    );
    setEditingPlan(plan);
    setFormPlanId(plan.id);
    setFormPlanName(plan.name);
    setFormMonthlyCredits(String(plan.effective_monthly_credit_release));
    setFormMonthlyPriceUsd(
      ((monthly?.amount_cents ?? plan.price_cents) / 100).toFixed(2),
    );
    setFormAnnualPriceUsd(
      annual ? (annual.amount_cents / 100).toFixed(2) : "",
    );
    setFormPlanActive(plan.is_active);
    setFormDisableAnnual(!annual && plan.id !== "free");
    setFormReason("");
    setPlanFormError("");
    setPlanModalMode("edit");
  }

  async function handlePlanSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!token || planSubmitting) return;
    setPlanFormError("");

    if (formReason.trim().length < 5) {
      setPlanFormError("Enter an audit reason of at least 5 characters.");
      return;
    }

    const monthlyCreditsInt = parseInt(formMonthlyCredits, 10);
    if (!Number.isFinite(monthlyCreditsInt) || monthlyCreditsInt < 0) {
      setPlanFormError("Enter a valid monthly credit allowance.");
      return;
    }

    setPlanSubmitting(true);
    try {
      if (planModalMode === "create") {
        const monthlyCents = Math.round(parseFloat(formMonthlyPriceUsd) * 100);
        const annualCents = formAnnualPriceUsd.trim()
          ? Math.round(parseFloat(formAnnualPriceUsd) * 100)
          : null;
        if (!Number.isFinite(monthlyCents) || monthlyCents <= 0) {
          throw new Error("Monthly USD price must be greater than $0.00.");
        }
        if (annualCents !== null && (!Number.isFinite(annualCents) || annualCents <= 0)) {
          throw new Error("Annual USD price must be greater than $0.00 when specified.");
        }
        await createAdminPlan(token, {
          id: formPlanId.trim().toLowerCase(),
          name: formPlanName.trim(),
          monthly_credit_release: monthlyCreditsInt,
          monthly_amount_cents: monthlyCents,
          annual_amount_cents: annualCents,
          currency: "USD",
          is_active: formPlanActive,
          reason: formReason.trim(),
        });
        setActionBanner(`Plan '${formPlanName.trim()}' created and audited.`);
      } else if (planModalMode === "edit" && editingPlan) {
        if (editingPlan.id === "free") {
          await updateAdminPlan(token, editingPlan.id, {
            name: formPlanName.trim(),
            is_active: formPlanActive,
            monthly_credit_release: monthlyCreditsInt,
            reason: formReason.trim(),
          });
        } else {
          const monthlyCents = Math.round(
            parseFloat(formMonthlyPriceUsd) * 100,
          );
          if (!Number.isFinite(monthlyCents) || monthlyCents <= 0) {
            throw new Error("Monthly USD price must be greater than $0.00.");
          }
          const annualCents =
            !formDisableAnnual && formAnnualPriceUsd.trim()
              ? Math.round(parseFloat(formAnnualPriceUsd) * 100)
              : undefined;
          if (
            annualCents !== undefined &&
            (!Number.isFinite(annualCents) || annualCents <= 0)
          ) {
            throw new Error("Annual USD price must be greater than $0.00.");
          }
          await updateAdminPlan(token, editingPlan.id, {
            name: formPlanName.trim(),
            is_active: formPlanActive,
            monthly_credit_release: monthlyCreditsInt,
            monthly_amount_cents: monthlyCents,
            annual_amount_cents: annualCents,
            disable_annual: formDisableAnnual,
            currency: "USD",
            reason: formReason.trim(),
          });
        }
        setActionBanner(
          `Plan '${formPlanName.trim()}' updated with new versioned pricing and audited.`,
        );
      }

      setPlanModalMode(null);
      await Promise.all([loadPlans(token), loadOverview(token)]);
    } catch (err) {
      setPlanFormError(
        err instanceof Error ? err.message : "Could not save plan.",
      );
    } finally {
      setPlanSubmitting(false);
    }
  }

  if (errorStatus === 403) {
    return (
      <div className="max-w-xl mx-auto my-12 text-center p-8 bg-slate-950 rounded-2xl border border-rose-900/60 shadow-xl">
        <h1 className="text-xl font-bold text-white">
          Administrator Access Required
        </h1>
        <p className="mt-2 text-sm text-slate-300">{errorMessage}</p>
        <div className="mt-6 flex justify-center gap-3">
          <Link
            href="/dashboard"
            className="px-4 py-2 text-sm font-semibold text-white bg-slate-800 hover:bg-slate-700 rounded-xl transition"
          >
            Go to Customer Dashboard
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-white">
            Billing, Revenue & Plan Catalog
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Razorpay USD payment telemetry, subscription lifecycle sweeps, and audited plan pricing versions
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleRunSweep}
            disabled={sweepLoading || !token}
            className="rounded-xl border border-violet-500/40 bg-violet-950/50 px-4 py-2 text-xs font-semibold text-violet-200 transition hover:bg-violet-900/60 disabled:opacity-50"
          >
            {sweepLoading
              ? "Running Sweep..."
              : "Run Subscription Lifecycle Sweep"}
          </button>
          <button
            type="button"
            onClick={openCreatePlanModal}
            className="rounded-xl bg-violet-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-violet-500"
          >
            + New Paid Plan
          </button>
        </div>
      </div>

      {actionBanner && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/40 px-4 py-3 text-xs text-emerald-200">
          {actionBanner}
        </div>
      )}
      {(actionError || (errorMessage && errorStatus !== 403)) && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
          {actionError || errorMessage}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-950/80 p-5">
          <p className="text-xs font-medium text-slate-400">Net Paid Revenue</p>
          <p className="mt-2 text-2xl font-bold text-emerald-400">
            {overviewLoading || !overview
              ? "—"
              : formatUsd(overview.net_revenue_cents, overview.currency)}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            30d:{" "}
            {overview
              ? formatUsd(overview.paid_revenue_30d_cents, overview.currency)
              : "—"}{" "}
            • {overview?.paid_orders_count ?? 0} paid orders
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-950/80 p-5">
          <p className="text-xs font-medium text-slate-400">
            Refunds & Failed Checkouts
          </p>
          <p className="mt-2 text-2xl font-bold text-amber-300">
            {overviewLoading || !overview
              ? "—"
              : formatUsd(overview.refunded_cents, overview.currency)}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            {overview?.refunded_orders_count ?? 0} refunded •{" "}
            {overview?.failed_orders_count ?? 0} failed •{" "}
            {overview?.pending_orders_count ?? 0} created
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-950/80 p-5">
          <p className="text-xs font-medium text-slate-400">
            Active Subscriptions
          </p>
          <p className="mt-2 text-2xl font-bold text-white">
            {overviewLoading || !overview ? "—" : overview.active_subscriptions}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            {overview?.expired_subscriptions ?? 0} expired •{" "}
            {overview?.cancelled_subscriptions ?? 0} cancelled
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-950/80 p-5">
          <p className="text-xs font-medium text-slate-400">
            Razorpay Gateway Health
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                overview?.razorpay_key_configured
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-amber-500/15 text-amber-300"
              }`}
            >
              {overview?.razorpay_key_configured
                ? "Checkout Ready"
                : "Keys Unconfigured"}
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                overview?.razorpay_webhook_configured
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-amber-500/15 text-amber-300"
              }`}
            >
              {overview?.razorpay_webhook_configured
                ? "Webhooks Armed"
                : "Webhook Secret Missing"}
            </span>
          </div>
          <p className="mt-2 text-[11px] text-slate-500">
            {overview?.processed_webhook_events ?? 0} processed /{" "}
            {overview?.total_webhook_events ?? 0} webhook deliveries
          </p>
        </div>
      </div>

      {/* Sub-navigation Tabs */}
      <div className="border-b border-slate-800">
        <nav className="-mb-px flex flex-wrap gap-6 text-sm">
          {(
            [
              ["orders", "Payment Orders"],
              ["subscriptions", "Subscriptions"],
              ["plans", "Plan Catalog & Pricing"],
              ["webhooks", "Webhook Deliveries"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveTab(key)}
              className={`border-b-2 pb-3 font-semibold transition ${
                activeTab === key
                  ? "border-violet-500 text-violet-400"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
      </div>

      {/* TAB 1: PAYMENT ORDERS */}
      {activeTab === "orders" && (
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950/70 p-5">
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="search"
              value={ordersSearch}
              onChange={(e) => {
                setOrdersOffset(0);
                setOrdersSearch(e.target.value);
              }}
              placeholder="Search user email or Razorpay order/payment ID..."
              className="min-w-[240px] flex-1 rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-xs text-white placeholder-slate-500 outline-none focus:border-violet-500"
            />
            <select
              value={ordersStatus}
              onChange={(e) => {
                setOrdersOffset(0);
                setOrdersStatus(e.target.value);
              }}
              className="rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-200"
            >
              <option value="">All Statuses</option>
              <option value="paid">Paid</option>
              <option value="refunded">Refunded</option>
              <option value="failed">Failed</option>
              <option value="created">Created</option>
            </select>
            <select
              value={ordersInterval}
              onChange={(e) => {
                setOrdersOffset(0);
                setOrdersInterval(e.target.value);
              }}
              className="rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-200"
            >
              <option value="">All Intervals</option>
              <option value="monthly">Monthly</option>
              <option value="annual">Annual</option>
            </select>
            <button
              type="button"
              onClick={() => token && void loadOrders(token, ordersOffset)}
              className="rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Filter / Refresh
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2.5 pr-4">Date</th>
                  <th className="py-2.5 pr-4">Customer</th>
                  <th className="py-2.5 pr-4">Plan</th>
                  <th className="py-2.5 pr-4">Amount</th>
                  <th className="py-2.5 pr-4">Razorpay Order / Payment</th>
                  <th className="py-2.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                {!ordersLoading && orders.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-slate-500">
                      No payment orders match the current filters.
                    </td>
                  </tr>
                )}
                {orders.map((ord) => (
                  <tr key={ord.order_id}>
                    <td className="py-3 pr-4 whitespace-nowrap text-slate-400">
                      {formatDateTime(ord.paid_at || ord.created_at)}
                    </td>
                    <td className="py-3 pr-4 font-mono text-[11px] text-slate-200">
                      {ord.user_email || ord.user_id}
                    </td>
                    <td className="py-3 pr-4 capitalize">
                      <span className="font-semibold text-white">
                        {ord.plan_name}
                      </span>{" "}
                      <span className="text-slate-400">
                        ({ord.billing_interval})
                      </span>
                    </td>
                    <td className="py-3 pr-4 font-mono text-white">
                      {formatUsd(ord.amount_cents, ord.currency)}
                    </td>
                    <td className="py-3 pr-4 font-mono text-[11px] text-slate-400">
                      <div>{ord.razorpay_order_id}</div>
                      {ord.razorpay_payment_id && (
                        <div className="text-slate-500">
                          {ord.razorpay_payment_id}
                        </div>
                      )}
                    </td>
                    <td className="py-3 text-right">
                      <span
                        className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${
                          ord.status === "paid"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : ord.status === "refunded"
                              ? "bg-amber-500/15 text-amber-300"
                              : ord.status === "failed"
                                ? "bg-rose-500/15 text-rose-300"
                                : "bg-slate-700/50 text-slate-300"
                        }`}
                      >
                        {ord.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {ordersTotal > PAGE_SIZE && (
            <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
              <span>
                Showing {ordersOffset + 1}–
                {Math.min(ordersOffset + orders.length, ordersTotal)} of{" "}
                {ordersTotal}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={ordersOffset === 0}
                  onClick={() =>
                    setOrdersOffset((p) => Math.max(0, p - PAGE_SIZE))
                  }
                  className="rounded-lg border border-slate-800 px-3 py-1 text-slate-200 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={ordersOffset + PAGE_SIZE >= ordersTotal}
                  onClick={() => setOrdersOffset((p) => p + PAGE_SIZE)}
                  className="rounded-lg border border-slate-800 px-3 py-1 text-slate-200 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: SUBSCRIPTIONS */}
      {activeTab === "subscriptions" && (
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950/70 p-5">
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="search"
              value={subsSearch}
              onChange={(e) => {
                setSubsOffset(0);
                setSubsSearch(e.target.value);
              }}
              placeholder="Search customer email or subscription ID..."
              className="min-w-[240px] flex-1 rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-xs text-white placeholder-slate-500 outline-none focus:border-violet-500"
            />
            <select
              value={subsStatus}
              onChange={(e) => {
                setSubsOffset(0);
                setSubsStatus(e.target.value);
              }}
              className="rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-200"
            >
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="expired">Expired</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <button
              type="button"
              onClick={() => token && void loadSubscriptions(token, subsOffset)}
              className="rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Filter / Refresh
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2.5 pr-4">Customer</th>
                  <th className="py-2.5 pr-4">Plan & Cycle</th>
                  <th className="py-2.5 pr-4">Period Start</th>
                  <th className="py-2.5 pr-4">Period End</th>
                  <th className="py-2.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                {!subsLoading && subscriptions.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-slate-500">
                      No subscriptions match the current filters.
                    </td>
                  </tr>
                )}
                {subscriptions.map((sub) => (
                  <tr key={sub.subscription_id}>
                    <td className="py-3 pr-4 font-mono text-[11px] text-slate-200">
                      <div>{sub.user_email || sub.user_id}</div>
                      <div className="text-slate-500">{sub.subscription_id}</div>
                    </td>
                    <td className="py-3 pr-4 capitalize">
                      <span className="font-semibold text-white">
                        {sub.plan_name}
                      </span>{" "}
                      <span className="text-slate-400">
                        ({sub.billing_interval})
                      </span>
                    </td>
                    <td className="py-3 pr-4 text-slate-400">
                      {formatDateTime(sub.current_period_start)}
                    </td>
                    <td className="py-3 pr-4 text-slate-300">
                      {formatDateTime(sub.current_period_end)}
                    </td>
                    <td className="py-3 text-right">
                      <span
                        className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${
                          sub.status === "active"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : sub.status === "expired"
                              ? "bg-amber-500/15 text-amber-300"
                              : "bg-rose-500/15 text-rose-300"
                        }`}
                      >
                        {sub.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: PLAN CATALOG & PRICING */}
      {activeTab === "plans" && (
        <div className="grid gap-5 md:grid-cols-2">
          {plans.map((plan) => {
            const monthly = plan.active_prices.find(
              (p) => p.billing_interval === "monthly",
            );
            const annual = plan.active_prices.find(
              (p) => p.billing_interval === "annual",
            );
            return (
              <div
                key={plan.id}
                className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-950/80 p-5"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-base font-bold text-white">
                          {plan.name}
                        </h3>
                        <span className="font-mono text-[11px] text-slate-500">
                          ({plan.id})
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            plan.is_active
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-slate-700 text-slate-300"
                          }`}
                        >
                          {plan.is_active ? "Active" : "Inactive"}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        {plan.effective_monthly_credit_release.toLocaleString()}{" "}
                        credits / month • Concurrency: {plan.concurrency_limit}{" "}
                        • Active subscribers: {plan.active_subscriber_count}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => openEditPlanModal(plan)}
                      className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-violet-500 hover:text-white"
                    >
                      Edit Pricing
                    </button>
                  </div>

                  <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-3">
                      <p className="text-slate-400">Monthly Price</p>
                      <p className="mt-1 text-sm font-bold text-white">
                        {plan.id === "free"
                          ? "Free ($0.00)"
                          : monthly
                            ? `${formatUsd(monthly.amount_cents, monthly.currency)} (v${monthly.version})`
                            : formatUsd(plan.price_cents)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-3">
                      <p className="text-slate-400">Annual Price</p>
                      <p className="mt-1 text-sm font-bold text-white">
                        {annual
                          ? `${formatUsd(annual.amount_cents, annual.currency)} (v${annual.version})`
                          : "Not offered"}
                      </p>
                    </div>
                  </div>

                  {plan.price_history.length > 0 && (
                    <p className="mt-3 text-[11px] text-slate-500">
                      {plan.price_history.length} recorded price version
                      {plan.price_history.length === 1 ? "" : "s"} in immutable
                      catalog history
                    </p>
                  )}
                </div>
              </div>
            );
          })}
          {!plansLoading && plans.length === 0 && (
            <div className="col-span-2 rounded-2xl border border-slate-800 bg-slate-950/60 p-8 text-center text-xs text-slate-400">
              No subscription plans found in catalog.
            </div>
          )}
        </div>
      )}

      {/* TAB 4: WEBHOOK DELIVERIES */}
      {activeTab === "webhooks" && (
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-950/70 p-5">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={webhooksStatus}
              onChange={(e) => {
                setWebhooksOffset(0);
                setWebhooksStatus(e.target.value);
              }}
              className="rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-200"
            >
              <option value="">All Outcomes</option>
              <option value="processed">Processed</option>
              <option value="ignored">Ignored</option>
            </select>
            <button
              type="button"
              onClick={() => token && void loadWebhooks(token, webhooksOffset)}
              className="rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Refresh
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2.5 pr-4">Received</th>
                  <th className="py-2.5 pr-4">Event Type</th>
                  <th className="py-2.5 pr-4">Event ID</th>
                  <th className="py-2.5 pr-4">Order / Payment</th>
                  <th className="py-2.5 text-right">Outcome</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                {!webhooksLoading && webhooks.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-slate-500">
                      No Razorpay webhook events recorded yet.
                    </td>
                  </tr>
                )}
                {webhooks.map((wh) => (
                  <tr key={wh.id}>
                    <td className="py-3 pr-4 whitespace-nowrap text-slate-400">
                      {formatDateTime(wh.received_at)}
                    </td>
                    <td className="py-3 pr-4 font-mono text-white">
                      {wh.event_type}
                    </td>
                    <td className="py-3 pr-4 font-mono text-[11px] text-slate-400">
                      {wh.event_id}
                    </td>
                    <td className="py-3 pr-4 font-mono text-[11px] text-slate-400">
                      {wh.provider_payment_id || wh.provider_order_id || "—"}
                    </td>
                    <td className="py-3 text-right">
                      <span
                        className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${
                          wh.status === "processed"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-slate-700/50 text-slate-300"
                        }`}
                      >
                        {wh.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* CREATE / EDIT PLAN MODAL */}
      {planModalMode && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-950 p-6 shadow-2xl">
            <h2 className="text-lg font-bold text-white">
              {planModalMode === "create"
                ? "Create Paid Subscription Plan"
                : `Update Plan: ${editingPlan?.name}`}
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Billing v1.0: annual subscribers receive the same monthly credit
              allowance released one month at a time. All pricing updates create
              a new immutable version and record an audit log entry.
            </p>

            <form onSubmit={handlePlanSubmit} className="mt-5 space-y-4 text-xs">
              {planFormError && (
                <div className="rounded-xl border border-rose-500/30 bg-rose-950/40 p-3 text-rose-200">
                  {planFormError}
                </div>
              )}

              {planModalMode === "create" && (
                <div>
                  <label className="block font-medium text-slate-300">
                    Plan ID Slug
                  </label>
                  <input
                    type="text"
                    required
                    value={formPlanId}
                    onChange={(e) => setFormPlanId(e.target.value)}
                    placeholder="e.g. studio-pro"
                    className="mt-1 w-full rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-white outline-none focus:border-violet-500"
                  />
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-300">
                    Display Name
                  </label>
                  <input
                    type="text"
                    required
                    value={formPlanName}
                    onChange={(e) => setFormPlanName(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-white outline-none focus:border-violet-500"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-300">
                    Monthly Credit Release
                  </label>
                  <input
                    type="number"
                    required
                    min={editingPlan?.id === "free" ? 0 : 1}
                    value={formMonthlyCredits}
                    onChange={(e) => setFormMonthlyCredits(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-white outline-none focus:border-violet-500"
                  />
                </div>
              </div>

              {editingPlan?.id !== "free" && (
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block font-medium text-slate-300">
                      Monthly Price (USD $)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      min="0.01"
                      required
                      value={formMonthlyPriceUsd}
                      onChange={(e) => setFormMonthlyPriceUsd(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-white outline-none focus:border-violet-500"
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-slate-300">
                      Annual Price (USD $)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      min="0.01"
                      disabled={formDisableAnnual}
                      value={formAnnualPriceUsd}
                      onChange={(e) => setFormAnnualPriceUsd(e.target.value)}
                      placeholder="Optional"
                      className="mt-1 w-full rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-white outline-none focus:border-violet-500 disabled:opacity-40"
                    />
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-5 pt-1">
                <label className="inline-flex items-center gap-2 text-slate-300">
                  <input
                    type="checkbox"
                    checked={formPlanActive}
                    onChange={(e) => setFormPlanActive(e.target.checked)}
                  />
                  <span>Visible in public plan catalog</span>
                </label>
                {planModalMode === "edit" && editingPlan?.id !== "free" && (
                  <label className="inline-flex items-center gap-2 text-slate-300">
                    <input
                      type="checkbox"
                      checked={formDisableAnnual}
                      onChange={(e) => setFormDisableAnnual(e.target.checked)}
                    />
                    <span>Disable annual billing interval</span>
                  </label>
                )}
              </div>

              <div>
                <label className="block font-medium text-slate-300">
                  Audit Reason (Required)
                </label>
                <input
                  type="text"
                  required
                  minLength={5}
                  maxLength={500}
                  value={formReason}
                  onChange={(e) => setFormReason(e.target.value)}
                  placeholder="e.g. Q1 promotional annual pricing adjustment"
                  className="mt-1 w-full rounded-xl border border-slate-800 bg-slate-900 px-3.5 py-2 text-white outline-none focus:border-violet-500"
                />
              </div>

              <div className="flex justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  onClick={() => setPlanModalMode(null)}
                  className="rounded-xl border border-slate-700 px-4 py-2 font-medium text-slate-300 hover:bg-slate-900"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={planSubmitting}
                  className="rounded-xl bg-violet-600 px-4 py-2 font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
                >
                  {planSubmitting ? "Saving..." : "Save & Record Audit"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
