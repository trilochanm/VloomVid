"use client";

export interface RazorpayOrderResponse {
  order_id: string;
  razorpay_order_id: string;
  key_id: string;
  amount_cents: number;
  currency: string;
  plan_id: string;
  plan_name: string;
  billing_interval: "monthly" | "annual";
  user_email: string;
}

export interface RazorpayVerifyResponse {
  status: "paid";
  order_id: string;
  razorpay_order_id: string;
  razorpay_payment_id: string;
  subscription_id: string;
  plan_id: string;
  current_period_start: string;
  current_period_end: string;
  balance_microcredits: number;
  balance_credits: number;
}

interface RazorpayHandlerResponse {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

interface RazorpayInstance {
  open: () => void;
  on: (event: string, callback: (resp: unknown) => void) => void;
}

interface RazorpayConstructor {
  new (options: Record<string, unknown>): RazorpayInstance;
}

declare global {
  interface Window {
    Razorpay?: RazorpayConstructor;
  }
}

const RAZORPAY_CHECKOUT_SCRIPT_URL = "https://checkout.razorpay.com/v1/checkout.js";

export function loadRazorpayScript(): Promise<void> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Razorpay checkout requires a browser environment."));
  }
  if (window.Razorpay) {
    return Promise.resolve();
  }
  return new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(
      `script[src="${RAZORPAY_CHECKOUT_SCRIPT_URL}"]`,
    );
    if (existing) {
      existing.addEventListener("load", () => resolve(), { once: true });
      existing.addEventListener(
        "error",
        () => reject(new Error("Failed to load Razorpay Checkout script.")),
        { once: true },
      );
      return;
    }
    const script = document.createElement("script");
    script.src = RAZORPAY_CHECKOUT_SCRIPT_URL;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () =>
      reject(new Error("Failed to load Razorpay Checkout script."));
    document.body.appendChild(script);
  });
}

function extractApiError(data: unknown, fallback: string): string {
  if (data && typeof data === "object" && "detail" in data) {
    const detail = (data as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (
      detail &&
      typeof detail === "object" &&
      "message" in detail &&
      typeof (detail as { message: unknown }).message === "string"
    ) {
      return (detail as { message: string }).message;
    }
  }
  return fallback;
}

export async function startRazorpayCheckout(params: {
  token: string;
  planId: string;
  billingInterval: "monthly" | "annual";
  currency?: "USD" | "INR";
}): Promise<RazorpayVerifyResponse> {
  const { token, planId, billingInterval, currency = "USD" } = params;

  const orderRes = await fetch("/api/v1/billing/razorpay/orders", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      plan_id: planId,
      billing_interval: billingInterval,
      currency,
    }),
  });

  const orderData = await orderRes.json().catch(() => null);
  if (!orderRes.ok) {
    throw new Error(
      extractApiError(orderData, "Unable to initiate Razorpay checkout."),
    );
  }
  const order = orderData as RazorpayOrderResponse;

  await loadRazorpayScript();
  if (!window.Razorpay) {
    throw new Error("Razorpay Checkout SDK is unavailable.");
  }

  return new Promise<RazorpayVerifyResponse>((resolve, reject) => {
    const RazorpayCtor = window.Razorpay!;
    const rzp = new RazorpayCtor({
      key: order.key_id,
      amount: order.amount_cents,
      currency: order.currency,
      name: "TRELON",
      description: `${order.plan_name} Plan (${order.billing_interval})`,
      order_id: order.razorpay_order_id,
      prefill: {
        email: order.user_email,
      },
      theme: {
        color: "#7c3aed",
      },
      modal: {
        ondismiss: () => {
          reject(new Error("Checkout cancelled."));
        },
      },
      handler: async (paymentResp: RazorpayHandlerResponse) => {
        try {
          const verifyRes = await fetch("/api/v1/billing/razorpay/verify", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({
              razorpay_order_id: paymentResp.razorpay_order_id,
              razorpay_payment_id: paymentResp.razorpay_payment_id,
              razorpay_signature: paymentResp.razorpay_signature,
            }),
          });
          const verifyData = await verifyRes.json().catch(() => null);
          if (!verifyRes.ok) {
            reject(
              new Error(
                extractApiError(verifyData, "Payment verification failed."),
              ),
            );
            return;
          }
          resolve(verifyData as RazorpayVerifyResponse);
        } catch (err) {
          reject(
            err instanceof Error
              ? err
              : new Error("Payment verification failed."),
          );
        }
      },
    });

    rzp.on("payment.failed", () => {
      reject(new Error("Payment failed. Please try another payment method."));
    });
    rzp.open();
  });
}
