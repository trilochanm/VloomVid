export type BillingInterval = "monthly" | "annual";
export type CheckoutCurrency = "USD" | "INR";

export interface PlanPriceOption {
  billing_interval: BillingInterval;
  amount_cents: number;
  currency: string;
  monthly_credit_release: number;
  is_active?: boolean;
}

export interface PlanItem {
  id: string;
  name: string;
  monthly_credits: number;
  price_cents: number;
  price_usd: number;
  concurrency_limit?: number;
  prices?: PlanPriceOption[];
}

export interface PlanPricingDisplay {
  amount_cents: number | null;
  currency: string;
  monthly_credit_release: number | null;
  annual_credit_total: number | null;
  introductory_credits: number | null;
  billing_interval: BillingInterval;
  is_free: boolean;
}

function isPlanPriceOption(value: unknown): value is PlanPriceOption {
  if (!value || typeof value !== "object") return false;
  const price = value as Record<string, unknown>;
  return (
    (price.billing_interval === "monthly" ||
      price.billing_interval === "annual") &&
    Number.isInteger(price.amount_cents) &&
    typeof price.currency === "string" &&
    typeof price.monthly_credit_release === "number" &&
    Number.isInteger(price.monthly_credit_release) &&
    (price.is_active === undefined || typeof price.is_active === "boolean")
  );
}

function isPlanItem(value: unknown): value is PlanItem {
  if (!value || typeof value !== "object") return false;
  const plan = value as Record<string, unknown>;
  return (
    typeof plan.id === "string" &&
    typeof plan.name === "string" &&
    typeof plan.monthly_credits === "number" &&
    Number.isInteger(plan.monthly_credits) &&
    typeof plan.price_cents === "number" &&
    Number.isInteger(plan.price_cents) &&
    typeof plan.price_usd === "number" &&
    Number.isFinite(plan.price_usd) &&
    (plan.concurrency_limit === undefined ||
      (typeof plan.concurrency_limit === "number" &&
        Number.isInteger(plan.concurrency_limit))) &&
    (plan.prices === undefined ||
      (Array.isArray(plan.prices) && plan.prices.every(isPlanPriceOption)))
  );
}

export function parsePlanCatalog(value: unknown): PlanItem[] {
  if (!Array.isArray(value) || !value.every(isPlanItem)) {
    throw new Error("The plan catalog response is invalid.");
  }
  return value;
}

export async function fetchPlanCatalog(
  fetcher: typeof fetch,
  signal?: AbortSignal,
): Promise<PlanItem[]> {
  const response = await fetcher("/api/v1/plans", {
    cache: "no-store",
    signal,
  });
  if (!response.ok) {
    throw new Error("Failed to load available plans.");
  }
  return parsePlanCatalog(await response.json());
}

export function resolvePlanPricing(
  plan: PlanItem,
  interval: BillingInterval,
): PlanPricingDisplay {
  if (plan.price_cents === 0) {
    return {
      amount_cents: 0,
      currency: "USD",
      monthly_credit_release: null,
      annual_credit_total: null,
      introductory_credits: plan.monthly_credits,
      billing_interval: "monthly",
      is_free: true,
    };
  }

  const prices = Array.isArray(plan.prices) ? plan.prices : [];
  const intervalPrice = prices.find(
    (price) =>
      price.billing_interval === interval &&
      price.is_active !== false &&
      Number.isInteger(price.amount_cents) &&
      price.amount_cents > 0 &&
      Number.isInteger(price.monthly_credit_release) &&
      price.monthly_credit_release >= 0 &&
      typeof price.currency === "string" &&
      price.currency.length === 3,
  );

  if (intervalPrice) {
    return {
      amount_cents: intervalPrice.amount_cents,
      currency: intervalPrice.currency,
      monthly_credit_release: intervalPrice.monthly_credit_release,
      annual_credit_total:
        interval === "annual"
          ? intervalPrice.monthly_credit_release * 12
          : null,
      introductory_credits: null,
      billing_interval: interval,
      is_free: false,
    };
  }

  if (
    interval === "monthly" &&
    plan.prices === undefined &&
    Number.isInteger(plan.price_cents) &&
    plan.price_cents > 0 &&
    Number.isInteger(plan.monthly_credits) &&
    plan.monthly_credits >= 0
  ) {
    return {
      amount_cents: plan.price_cents,
      currency: "USD",
      monthly_credit_release: plan.monthly_credits,
      annual_credit_total: null,
      introductory_credits: null,
      billing_interval: "monthly",
      is_free: false,
    };
  }

  return {
    amount_cents: null,
    currency: "USD",
    monthly_credit_release: null,
    annual_credit_total: null,
    introductory_credits: null,
    billing_interval: "annual",
    is_free: false,
  };
}

export function formatPlanPrice(
  amountCents: number,
  currency: string,
): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
  }).format(amountCents / 100);
}

export function convertPlanAmountForCurrency(
  amountCents: number,
  sourceCurrency: string,
  targetCurrency: CheckoutCurrency,
  usdToInrRate = 86,
): { amountSubunits: number; currency: string } {
  const src = (sourceCurrency || "USD").toUpperCase();
  const dst = (targetCurrency || "USD").toUpperCase();
  if (src === dst || amountCents <= 0) {
    return { amountSubunits: amountCents, currency: src };
  }
  if (src === "USD" && dst === "INR") {
    const rate = Number.isFinite(usdToInrRate) && usdToInrRate > 0 ? usdToInrRate : 86;
    const wholeRupees = Math.floor((amountCents / 100) * rate + 0.5);
    return {
      amountSubunits: Math.max(100, wholeRupees * 100),
      currency: "INR",
    };
  }
  return { amountSubunits: amountCents, currency: src };
}
