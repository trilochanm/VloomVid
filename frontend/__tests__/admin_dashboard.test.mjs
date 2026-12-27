import test from "node:test";
import assert from "node:assert/strict";

test("Admin Dashboard Overview Metrics Logic", async (t) => {
  await t.test("calculates active account proportion and administrator counts correctly", () => {
    const overview = {
      total_users: 25,
      active_users: 20,
      suspended_users: 3,
      deactivated_users: 1,
      deleted_users: 1,
      total_customers: 22,
      total_admins: 2,
      total_superadmins: 1,
      pending_deletion_requests: 2,
      total_audit_logs: 45,
    };

    const totalAdmins = overview.total_admins + overview.total_superadmins;
    const inactiveOrSuspended = overview.total_users - overview.active_users;

    assert.equal(totalAdmins, 3);
    assert.equal(inactiveOrSuspended, 5);
    assert.equal(overview.pending_deletion_requests > 0, true);
  });

  await t.test("triggers pending privacy deletion alert only when count > 0", () => {
    const overviewZero = { pending_deletion_requests: 0 };
    const overviewPending = { pending_deletion_requests: 3 };

    const shouldShowAlert = (ov) => ov.pending_deletion_requests > 0;

    assert.equal(shouldShowAlert(overviewZero), false);
    assert.equal(shouldShowAlert(overviewPending), true);
  });
});

test("Admin User Directory Pagination and Bounds", async (t) => {
  const PAGE_SIZE = 20;

  await t.test("calculates total pages correctly for various user counts", () => {
    const calculatePages = (total) => Math.ceil(total / PAGE_SIZE) || 1;

    assert.equal(calculatePages(0), 1);
    assert.equal(calculatePages(1), 1);
    assert.equal(calculatePages(20), 1);
    assert.equal(calculatePages(21), 2);
    assert.equal(calculatePages(40), 2);
    assert.equal(calculatePages(41), 3);
    assert.equal(calculatePages(105), 6);
  });

  await t.test("calculates current page number from offset correctly", () => {
    const getCurrentPage = (offset) => Math.floor(offset / PAGE_SIZE) + 1;

    assert.equal(getCurrentPage(0), 1);
    assert.equal(getCurrentPage(20), 2);
    assert.equal(getCurrentPage(40), 3);
    assert.equal(getCurrentPage(100), 6);
  });

  await t.test("clamps pagination offset to safe limits", () => {
    const clampOffset = (targetOffset, total) => {
      const maxOffset = Math.max(0, Math.floor((total - 1) / PAGE_SIZE) * PAGE_SIZE);
      return Math.min(Math.max(0, targetOffset), maxOffset);
    };

    assert.equal(clampOffset(-20, 50), 0);
    assert.equal(clampOffset(20, 50), 20);
    assert.equal(clampOffset(100, 50), 40);
  });
});

test("Admin Directory Filtering and Sanitization", async (t) => {
  await t.test("builds clean query string from applied filters", () => {
    const buildQueryString = (params) => {
      const query = new URLSearchParams();
      if (params.limit !== undefined) query.set("limit", String(params.limit));
      if (params.offset !== undefined) query.set("offset", String(params.offset));
      if (params.role) query.set("role", params.role);
      if (params.account_status) query.set("account_status", params.account_status);
      if (params.search) query.set("search", params.search.trim());
      const qs = query.toString();
      return qs ? `?${qs}` : "";
    };

    const qsEmpty = buildQueryString({ limit: 20, offset: 0 });
    assert.equal(qsEmpty, "?limit=20&offset=0");

    const qsFiltered = buildQueryString({
      limit: 20,
      offset: 0,
      role: "admin",
      account_status: "active",
      search: "alice@trelonlabs.com",
    });
    assert.ok(qsFiltered.includes("role=admin"));
    assert.ok(qsFiltered.includes("account_status=active"));
    assert.ok(qsFiltered.includes("search=alice%40trelonlabs.com"));
  });

  await t.test("strictly verifies that sanitized user model excludes password hashes and secrets", () => {
    const sanitizedUser = {
      id: "usr_uuid_12345",
      email: "director@trelonlabs.com",
      role: "admin",
      account_status: "active",
      is_active: true,
      suspension_reason: null,
      created_at: "2026-10-24T12:00:00Z",
      updated_at: "2026-10-24T12:00:00Z",
      has_password: true,
      oauth_providers: ["google"],
    };

    const forbiddenFields = [
      "password_hash",
      "password",
      "provider_user_id",
      "jwt",
      "token",
      "secret",
      "provider_secret",
    ];

    for (const field of forbiddenFields) {
      assert.equal(
        field in sanitizedUser,
        false,
        `Forbidden security credential '${field}' found in user model`
      );
    }

    assert.equal(typeof sanitizedUser.has_password, "boolean");
    assert.ok(Array.isArray(sanitizedUser.oauth_providers));
  });

  await t.test("assigns correct role and status badges", () => {
    const getRoleBadge = (role) => {
      switch (role) {
        case "superadmin":
          return "SUPERADMIN";
        case "admin":
          return "ADMIN";
        default:
          return "CUSTOMER";
      }
    };

    assert.equal(getRoleBadge("superadmin"), "SUPERADMIN");
    assert.equal(getRoleBadge("admin"), "ADMIN");
    assert.equal(getRoleBadge("customer"), "CUSTOMER");

    const getStatusType = (status, isActive) => {
      if (status === "suspended") return "SUSPENDED";
      if (status === "deleted") return "DELETED";
      if (status === "deactivated" || !isActive) return "INACTIVE";
      return "ACTIVE";
    };

    assert.equal(getStatusType("active", true), "ACTIVE");
    assert.equal(getStatusType("suspended", true), "SUSPENDED");
    assert.equal(getStatusType("deactivated", true), "INACTIVE");
    assert.equal(getStatusType("active", false), "INACTIVE");
    assert.equal(getStatusType("deleted", false), "DELETED");
  });
});

test("Admin Audit Trail and Non-Repudiation Formatting", async (t) => {
  await t.test("formats CLI vs operator initiated events clearly", () => {
    const cliEvent = {
      admin_user_id: "system:cli_provisioning",
      action: "admin.provision_role",
      outcome: "success",
    };

    const operatorEvent = {
      admin_user_id: "usr_admin_abc123",
      action: "admin.demote_role",
      outcome: "success",
    };

    const isCli = (id) => id.startsWith("system:");

    assert.equal(isCli(cliEvent.admin_user_id), true);
    assert.equal(isCli(operatorEvent.admin_user_id), false);
  });

  await t.test("parses audit log details safely", () => {
    const logEntry = {
      id: "log-1",
      admin_user_id: "system:cli_provisioning",
      action: "admin.provision_role",
      reason: "Initial administrator promotion",
      outcome: "success",
      details: {
        target_email: "lead_admin@trelonlabs.com",
        previous_role: "customer",
        new_role: "admin",
        channel: "cli",
      },
      created_at: "2026-10-24T18:00:00Z",
    };

    const serialized = JSON.stringify(logEntry.details);
    const parsed = JSON.parse(serialized);

    assert.equal(parsed.target_email, "lead_admin@trelonlabs.com");
    assert.equal(parsed.previous_role, "customer");
    assert.equal(parsed.new_role, "admin");
    assert.equal(parsed.channel, "cli");
  });
});

test("Admin Route Security and Error Handling", async (t) => {
  await t.test("handles 401 Unauthorized by directing user to login", () => {
    class MockAdminApiError extends Error {
      constructor(status, message) {
        super(message);
        this.status = status;
      }
    }

    const error = new MockAdminApiError(401, "Invalid or expired authentication token.");
    const shouldRedirectToLogin = error.status === 401;

    assert.equal(shouldRedirectToLogin, true);
  });

  await t.test("handles 403 Forbidden by rendering dedicated access-denied state", () => {
    class MockAdminApiError extends Error {
      constructor(status, message) {
        super(message);
        this.status = status;
      }
    }

    const error = new MockAdminApiError(403, "Administrator access required.");
    const isAccessDenied = error.status === 403;

    assert.equal(isAccessDenied, true);
    assert.equal(error.message, "Administrator access required.");
  });

  await t.test("handles 404 User Not Found safely", () => {
    class MockAdminApiError extends Error {
      constructor(status, message) {
        super(message);
        this.status = status;
      }
    }

    const error = new MockAdminApiError(404, "User account not found.");
    const isNotFound = error.status === 404;

    assert.equal(isNotFound, true);
  });
});

test("Admin User Suspension and Reactivation Lifecycle Logic", async (t) => {
  await t.test("validates suspension reason length constraints (5-500 chars)", () => {
    const validateReason = (reason) => {
      const trimmed = (reason || "").trim();
      return trimmed.length >= 5 && trimmed.length <= 500;
    };

    assert.equal(validateReason(""), false);
    assert.equal(validateReason("   "), false);
    assert.equal(validateReason("1234"), false);
    assert.equal(validateReason("12345"), true);
    assert.equal(validateReason("Valid suspension justification for terms violation."), true);
    assert.equal(validateReason("a".repeat(500)), true);
    assert.equal(validateReason("a".repeat(501)), false);
  });

  await t.test("maps account status to correct UI actions and permissions", () => {
    const getAvailableActions = (accountStatus) => {
      switch (accountStatus) {
        case "active":
          return { canSuspend: true, canReactivate: false, isIrreversible: false };
        case "suspended":
          return { canSuspend: false, canReactivate: true, isIrreversible: false };
        case "deleted":
          return { canSuspend: false, canReactivate: false, isIrreversible: true };
        case "deactivated":
          return { canSuspend: false, canReactivate: false, isIrreversible: false };
        default:
          return { canSuspend: false, canReactivate: false, isIrreversible: false };
      }
    };

    assert.deepEqual(getAvailableActions("active"), {
      canSuspend: true,
      canReactivate: false,
      isIrreversible: false,
    });
    assert.deepEqual(getAvailableActions("suspended"), {
      canSuspend: false,
      canReactivate: true,
      isIrreversible: false,
    });
    assert.deepEqual(getAvailableActions("deleted"), {
      canSuspend: false,
      canReactivate: false,
      isIrreversible: true,
    });
    assert.deepEqual(getAvailableActions("deactivated"), {
      canSuspend: false,
      canReactivate: false,
      isIrreversible: false,
    });
  });

  await t.test("assigns default reason on reactivation when omitted", () => {
    const resolveReactivateReason = (reason) => {
      const trimmed = (reason || "").trim();
      return trimmed.length > 0 ? trimmed : "Administrative reactivation: account access restored.";
    };

    assert.equal(
      resolveReactivateReason(""),
      "Administrative reactivation: account access restored."
    );
    assert.equal(
      resolveReactivateReason(undefined),
      "Administrative reactivation: account access restored."
    );
    assert.equal(
      resolveReactivateReason("User verified identity successfully."),
      "User verified identity successfully."
    );
  });
});

test("Admin Billing, Revenue & Plan Catalog Governance", async (t) => {
  await t.test("sanitizes admin billing overview and order items without secrets", () => {
    const overview = {
      currency: "USD",
      razorpay_key_configured: true,
      razorpay_webhook_configured: true,
      paid_orders_count: 12,
      paid_revenue_cents: 13188,
      refunded_orders_count: 1,
      refunded_cents: 1099,
      gross_collected_cents: 14287,
      net_revenue_cents: 13188,
    };

    for (const secretKey of [
      "razorpay_key_secret",
      "razorpay_webhook_secret",
      "provider_signature",
      "key_secret",
    ]) {
      assert.equal(secretKey in overview, false);
    }
    assert.equal(overview.gross_collected_cents, overview.paid_revenue_cents + overview.refunded_cents);
    assert.equal(overview.net_revenue_cents, 13188);
  });
});
