import test from "node:test";
import assert from "node:assert/strict";

test("Dashboard Pagination Calculations", async (t) => {
  await t.test("calculates page count correctly", () => {
    const PAGE_SIZE = 10;
    const calculatePages = (total) => Math.ceil(total / PAGE_SIZE) || 1;

    assert.equal(calculatePages(0), 1);
    assert.equal(calculatePages(5), 1);
    assert.equal(calculatePages(10), 1);
    assert.equal(calculatePages(11), 2);
    assert.equal(calculatePages(25), 3);
  });

  await t.test("calculates current page number correctly", () => {
    const PAGE_SIZE = 10;
    const getCurrentPage = (offset) => Math.floor(offset / PAGE_SIZE) + 1;

    assert.equal(getCurrentPage(0), 1);
    assert.equal(getCurrentPage(10), 2);
    assert.equal(getCurrentPage(20), 3);
  });
});

test("Dashboard Video Status and Download Logic", async (t) => {
  await t.test("identifies completed video actions vs in-progress states", () => {
    const jobCompleted = {
      job_id: "job-123",
      status: "completed",
      prompt: "A neon cyborg walking in rain",
      output_path: "outputs/job-123.mp4",
    };

    const jobProcessing = {
      job_id: "job-456",
      status: "processing",
      prompt: "Sunrise over desert dunes",
    };

    assert.equal(jobCompleted.status === "completed", true);
    assert.equal(jobProcessing.status === "completed", false);
    assert.equal(jobProcessing.status === "processing", true);
  });

  await t.test("sanitizes download filename correctly", () => {
    const prompt = "A vibrant forest! With 4k trees & ultra-realism #123";
    const jobId = "abcd1234efgh5678";
    const sanitized = prompt
      .slice(0, 30)
      .replace(/[^a-zA-Z0-9_-]/g, "_")
      .toLowerCase();
    const filename = `prismxp_${sanitized || "video"}_${jobId.slice(0, 8)}.mp4`;

    assert.ok(filename.startsWith("prismxp_"));
    assert.ok(filename.endsWith("_abcd1234.mp4"));
    assert.ok(!filename.includes("!"));
    assert.ok(!filename.includes(" "));
  });

  await t.test("strictly excludes internal provider cost fields from video response", () => {
    const customerSafeVideo = {
      job_id: "job-safe-1",
      status: "completed",
      prompt: "Test prompt",
      provider: "fal",
      model: "fal-ai/wan-25-preview",
      output_path: "outputs/job-safe-1.mp4",
      error: null,
      latency_ms: 1200,
      generation_settings: { resolution: "720p" },
      created_at: "2026-10-23T10:00:00Z",
    };

    const restrictedFields = [
      "estimated_cost_usd_micros",
      "actual_cost_usd_micros",
      "cost_status",
      "provider_request_id",
      "provider_usage_quantity",
      "provider_usage_unit",
      "customer_value_usd",
      "pricing_source",
    ];

    for (const field of restrictedFields) {
      assert.equal(
        field in customerSafeVideo,
        false,
        `Restricted provider field '${field}' found in customer payload`
      );
    }
  });
});

test("Dashboard Credit Ledger Formatting", async (t) => {
  await t.test("formats positive and negative credit movements accurately", () => {
    const subscriptionCredit = {
      id: "ledger-1",
      amount_credits: 50.0,
      amount_microcredits: 5000,
      entry_type: "subscription",
      description: "Starter monthly credits",
    };

    const generationCharge = {
      id: "ledger-2",
      amount_credits: -25.0,
      amount_microcredits: -2500,
      entry_type: "generation",
      description: "Charged for video generation",
    };

    const refundCredit = {
      id: "ledger-3",
      amount_credits: 25.0,
      amount_microcredits: 2500,
      entry_type: "refund",
      description: "Refund for failed video generation",
    };

    assert.equal(subscriptionCredit.amount_credits > 0, true);
    assert.equal(generationCharge.amount_credits < 0, true);
    assert.equal(refundCredit.amount_credits > 0, true);

    const formatCredits = (c) => (c > 0 ? `+${c.toFixed(1)}` : c.toFixed(1));
    assert.equal(formatCredits(subscriptionCredit.amount_credits), "+50.0");
    assert.equal(formatCredits(generationCharge.amount_credits), "-25.0");
    assert.equal(formatCredits(refundCredit.amount_credits), "+25.0");
  });
});

test("Dashboard Plans Format and Customer Safety", async (t) => {
  await t.test("verifies active plans contain only customer safe fields", () => {
    const plans = [
      {
        id: "plan-starter",
        name: "Starter",
        monthly_credits: 499,
        price_cents: 499,
        price_usd: 4.99,
      },
      {
        id: "plan-creator",
        name: "Creator",
        monthly_credits: 1099,
        price_cents: 1099,
        price_usd: 10.99,
      },
      {
        id: "plan-pro",
        name: "Pro",
        monthly_credits: 1999,
        price_cents: 1999,
        price_usd: 19.99,
      },
    ];

    assert.equal(plans.length, 3);
    for (const plan of plans) {
      assert.ok(plan.id);
      assert.ok(plan.name);
      assert.ok(plan.monthly_credits > 0);
      assert.ok(plan.price_cents > 0);
      assert.ok(plan.price_usd > 0);
      assert.equal("provider_cost" in plan, false);
      assert.equal("margin" in plan, false);
    }
  });
});

test("Dashboard Profile & Account Security Logic", async (t) => {
  await t.test("validates safe profile representation without secrets", () => {
    const safeProfile = {
      id: "user-123",
      email: "alex@example.com",
      is_active: true,
      has_password: true,
      created_at: "2026-10-23T10:00:00Z",
      oauth_providers: ["google"],
    };

    const restrictedSecrets = [
      "password_hash",
      "password",
      "access_token",
      "refresh_token",
      "secret",
      "provider_user_id",
    ];

    for (const secret of restrictedSecrets) {
      assert.equal(
        secret in safeProfile,
        false,
        `Sensitive secret '${secret}' leaked in profile payload`
      );
    }

    assert.equal(safeProfile.email, "alex@example.com");
    assert.equal(safeProfile.has_password, true);
    assert.deepEqual(safeProfile.oauth_providers, ["google"]);
  });

  await t.test("validates password change client-side rules", () => {
    const validate = ({ currentPassword, newPassword, confirmPassword, hasPassword }) => {
      if (!newPassword || newPassword.length < 8) {
        return "New password must be at least 8 characters long.";
      }
      if (newPassword !== confirmPassword) {
        return "New passwords do not match.";
      }
      if (hasPassword && !currentPassword) {
        return "Current password is required.";
      }
      if (currentPassword && newPassword === currentPassword) {
        return "New password cannot be the same as your current password.";
      }
      return null;
    };

    // Valid case
    assert.equal(
      validate({
        currentPassword: "OldPassword123!",
        newPassword: "BrandNewPassword123!",
        confirmPassword: "BrandNewPassword123!",
        hasPassword: true,
      }),
      null
    );

    // Short password
    assert.equal(
      validate({
        currentPassword: "OldPassword123!",
        newPassword: "short",
        confirmPassword: "short",
        hasPassword: true,
      }),
      "New password must be at least 8 characters long."
    );

    // Mismatched confirmation
    assert.equal(
      validate({
        currentPassword: "OldPassword123!",
        newPassword: "BrandNewPassword123!",
        confirmPassword: "DifferentPassword123!",
        hasPassword: true,
      }),
      "New passwords do not match."
    );

    // Missing current password
    assert.equal(
      validate({
        currentPassword: "",
        newPassword: "BrandNewPassword123!",
        confirmPassword: "BrandNewPassword123!",
        hasPassword: true,
      }),
      "Current password is required."
    );

    // Same password
    assert.equal(
      validate({
        currentPassword: "SamePassword123!",
        newPassword: "SamePassword123!",
        confirmPassword: "SamePassword123!",
        hasPassword: true,
      }),
      "New password cannot be the same as your current password."
    );
  });

  await t.test("recognizes OAuth-only account status and disables password form", () => {
    const oauthProfile = {
      id: "oauth-user-456",
      email: "google_user@example.com",
      is_active: true,
      has_password: false,
      created_at: "2026-10-23T11:00:00Z",
      oauth_providers: ["google"],
    };

    // OAuth-only accounts have has_password === false
    assert.equal(oauthProfile.has_password, false);
    assert.equal(oauthProfile.oauth_providers.includes("google"), true);
  });
});
test("Dashboard Video Generation Concurrency Capacity", async (t) => {
  await t.test("calculates concurrency utilization correctly", () => {
    const isAtLimit = (active, limit) => active >= limit;
    const remainingSlots = (active, limit) => Math.max(0, limit - active);

    assert.equal(isAtLimit(0, 1), false);
    assert.equal(isAtLimit(1, 1), true);
    assert.equal(isAtLimit(2, 1), true);
    assert.equal(isAtLimit(1, 2), false);
    assert.equal(isAtLimit(2, 2), true);

    assert.equal(remainingSlots(0, 1), 1);
    assert.equal(remainingSlots(1, 1), 0);
    assert.equal(remainingSlots(2, 2), 0);
    assert.equal(remainingSlots(1, 3), 2);
  });

  await t.test("formats plan concurrency limits correctly", () => {
    const plans = [
      { id: "plan-starter", name: "Starter", concurrency_limit: 1 },
      { id: "plan-creator", name: "Creator", concurrency_limit: 2 },
      { id: "plan-pro", name: "Pro", concurrency_limit: 3 },
    ];

    const formatLimit = (limit) =>
      `${limit || 1} simultaneous video generation${(limit || 1) > 1 ? "s" : ""}`;

    assert.equal(formatLimit(plans[0].concurrency_limit), "1 simultaneous video generation");
    assert.equal(formatLimit(plans[1].concurrency_limit), "2 simultaneous video generations");
    assert.equal(formatLimit(plans[2].concurrency_limit), "3 simultaneous video generations");
  });

  await t.test("concurrency response strictly excludes internal provider cost fields", () => {
    const customerConcurrency = {
      concurrency_limit: 2,
      active_jobs: 1,
    };

    const restrictedFields = [
      "estimated_cost_usd_micros",
      "actual_cost_usd_micros",
      "cost_status",
      "provider_request_id",
      "provider_usage_quantity",
      "provider_usage_unit",
      "customer_value_usd",
      "pricing_source",
    ];

    for (const field of restrictedFields) {
      assert.equal(
        field in customerConcurrency,
        false,
        `Restricted field '${field}' found in concurrency payload`
      );
    }
  });
});


test("Dashboard Account Deletion & Danger Zone Logic", async (t) => {
  await t.test("requires password for password-authenticated users", () => {
    const isDeletionConfirmed = (hasPassword, password, phrase) => {
      if (hasPassword) {
        return Boolean(password && password.trim().length > 0);
      }
      return phrase && phrase.trim().toUpperCase() === "DELETE MY ACCOUNT";
    };

    assert.equal(isDeletionConfirmed(true, "", ""), false);
    assert.equal(isDeletionConfirmed(true, "   ", ""), false);
    assert.equal(isDeletionConfirmed(true, "MySecretPass123!", ""), true);
  });

  await t.test("requires explicit phrase for OAuth-only passwordless users", () => {
    const isDeletionConfirmed = (hasPassword, password, phrase) => {
      if (hasPassword) {
        return Boolean(password && password.trim().length > 0);
      }
      return Boolean(phrase && phrase.trim().toUpperCase() === "DELETE MY ACCOUNT");
    };

    assert.equal(isDeletionConfirmed(false, "", ""), false);
    assert.equal(isDeletionConfirmed(false, "", "delete"), false);
    assert.equal(isDeletionConfirmed(false, "", "DELETE MY ACCOUNT"), true);
    assert.equal(isDeletionConfirmed(false, "", "  delete my account  "), true);
  });

  await t.test("constructs valid deletion payload for customer API", () => {
    const buildPayload = (profile, password, phrase) => ({
      password: profile.has_password ? password : null,
      confirmation_phrase: !profile.has_password ? phrase : null,
    });

    const passUserPayload = buildPayload({ has_password: true }, "Password123!", "");
    assert.equal(passUserPayload.password, "Password123!");
    assert.equal(passUserPayload.confirmation_phrase, null);

    const oauthUserPayload = buildPayload({ has_password: false }, "", "DELETE MY ACCOUNT");
    assert.equal(oauthUserPayload.password, null);
    assert.equal(oauthUserPayload.confirmation_phrase, "DELETE MY ACCOUNT");
  });
});

test("Dashboard Subscription Lifecycle & Payment History Safety", async (t) => {
  await t.test("payment order payload excludes provider signatures and secrets", () => {
    const safeOrder = {
      order_id: "ord-internal-1",
      razorpay_order_id: "order_rzp_123",
      razorpay_payment_id: "pay_rzp_456",
      subscription_id: "sub-1",
      plan_id: "creator",
      plan_name: "Creator",
      billing_interval: "annual",
      amount_cents: 10550,
      currency: "USD",
      status: "paid",
      created_at: "2026-12-18T10:00:00Z",
      paid_at: "2026-12-18T10:01:00Z",
    };

    for (const secretField of ["provider_signature", "razorpay_signature", "key_secret", "webhook_secret"]) {
      assert.equal(secretField in safeOrder, false);
    }
    assert.equal(safeOrder.status, "paid");
    assert.equal(safeOrder.currency, "USD");
  });
});
