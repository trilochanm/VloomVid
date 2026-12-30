/**
 * TRELON — Administrative API Client
 *
 * Interacts with /api/v1/admin/* endpoints using the session JWT.
 * Security Note: Frontend checks are for usability; backend enforces RBAC.
 * Secrets (API tokens, private keys) are NEVER exposed or accepted.
 */

export class AdminApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "AdminApiError";
    this.status = status;
  }
}

export interface AdminFailedJobSummary {
  id: string;
  user_id: string;
  provider: string;
  model: string;
  error?: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  latency_ms?: number | null;
}

export interface AdminStudioTelemetryItem {
  total_jobs: number;
  completed_jobs: number;
  failed_jobs: number;
  provider_cost_usd: number;
  charged_credits: number;
}

export interface AdminLaunchReadiness {
  fal_configured: boolean;
  sarvam_configured: boolean;
  razorpay_mode: "live" | "test" | "unconfigured" | string;
  mail_configured: boolean;
  google_oauth_configured: boolean;
  welcome_credits: number;
}

export interface AdminMediaJobSummary {
  id: string;
  media_type: "image" | "audio" | "avatar" | string;
  user_id: string;
  provider: string;
  model: string;
  status: string;
  detail_label: string;
  charged_credits: number;
  provider_cost_usd: number;
  latency_ms?: number | null;
  error?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface AdminMediaJobListResponse {
  items: AdminMediaJobSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminGrantCreditsResponse {
  user_id: string;
  granted_credits: number;
  new_balance_credits: number;
  audit_log_id: string;
  message: string;
}

export interface AdminOverviewResponse {
  total_users: number;
  active_users: number;
  suspended_users: number;
  deactivated_users: number;
  deleted_users: number;
  total_customers: number;
  total_admins: number;
  total_superadmins: number;
  pending_deletion_requests: number;
  total_audit_logs: number;
  new_registrations_7d: number;
  new_registrations_30d: number;
  total_video_jobs: number;
  video_jobs_by_status: Record<string, number>;
  recent_failed_jobs: AdminFailedJobSummary[];
  studio_telemetry?: Record<string, AdminStudioTelemetryItem>;
  launch_readiness?: AdminLaunchReadiness;
}

export interface AdminUserSummary {
  id: string;
  email: string;
  role: "customer" | "admin" | "superadmin" | string;
  account_status: "active" | "suspended" | "deactivated" | "deleted" | string;
  is_active: boolean;
  suspension_reason?: string | null;
  created_at: string;
  updated_at: string;
  has_password: boolean;
  oauth_providers: string[];
}

export interface AdminUserListResponse {
  items: AdminUserSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminAuditLogEntry {
  id: string;
  admin_user_id: string;
  target_user_id?: string | null;
  action: string;
  reason: string;
  outcome: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AdminAuditLogListResponse {
  items: AdminAuditLogEntry[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminVideoJobSummary {
  id: string;
  user_id: string;
  provider: string;
  model: string;
  status: "queued" | "processing" | "completed" | "failed" | "cancelled" | string;
  duration_seconds: number;
  error?: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  latency_ms?: number | null;
  cost_status: string;
}

export interface AdminVideoJobListResponse {
  items: AdminVideoJobSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminVideoJobDetail {
  id: string;
  user_id: string;
  provider: string;
  model: string;
  status: "queued" | "processing" | "completed" | "failed" | "cancelled" | string;
  duration_seconds: number;
  error?: string | null;
  cost_status: string;
  estimated_cost_usd_micros?: number | null;
  actual_cost_usd_micros?: number | null;
  latency_ms?: number | null;
  provider_request_id?: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

// -----------------------------------------------------------------------------
// Provider & Model Management Interfaces
// -----------------------------------------------------------------------------

export interface ProviderSummary {
  id: string;
  name: string;
  status: "ready" | "unconfigured" | "degraded" | string;
  has_credential: boolean;
  supported_tasks: string[];
  description?: string | null;
  is_preferred?: boolean;
  models_count: number;
  managed_models_count?: number;
  baseline_models_count?: number;
  last_validated_at?: string | null;
}

export interface ProviderListResponse {
  providers: ProviderSummary[];
}

export interface ProviderValidationResponse {
  provider_id: string;
  valid: boolean;
  status: string;
  message: string;
  details?: Record<string, unknown>;
}

export interface ManagedModelSummary {
  id: string;
  provider_id: string;
  external_model_id: string;
  external_image_model_id?: string | null;
  display_name: string;
  description?: string | null;
  generation_modes: string[];
  supported_durations: number[];
  supported_resolutions: string[];
  supported_aspect_ratios: string[];
  supports_audio: boolean;
  supports_dialogue: boolean;
  supports_reference_images: boolean;
  pricing_type: string;
  price_unit: string;
  base_price_usd_micros: number;
  promotional_price_usd_micros?: number | null;
  promo_expires_at?: string | null;
  is_enabled: boolean;
  is_archived: boolean;
  validation_status: "verified" | "unverified" | "failed" | string;
  validation_message?: string | null;
  replaced_by_model_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ManagedModelDetail extends ManagedModelSummary {
  input_types: string[];
  billing_quantity: number;
  rates_by_resolution: Record<string, number>;
  rates_by_audio: Record<string, number>;
  adapter_config: Record<string, unknown>;
  historical_jobs_count: number;
}

export interface ManagedModelListResponse {
  items: ManagedModelSummary[];
  total: number;
  limit: number;
  offset: number;
  warning?: string | null;
}

export interface CreateModelPayload {
  id: string;
  provider_id: string;
  external_model_id: string;
  external_image_model_id?: string | null;
  display_name: string;
  description?: string | null;
  generation_modes: string[];
  input_types?: string[];
  supported_durations: number[];
  supported_resolutions?: string[];
  supported_aspect_ratios?: string[];
  supports_audio?: boolean;
  supports_dialogue?: boolean;
  supports_reference_images?: boolean;
  adapter_config?: Record<string, unknown>;
  pricing_type?: string;
  price_unit?: string;
  billing_quantity?: number;
  base_price_usd_micros: number;
  rates_by_resolution?: Record<string, number>;
  rates_by_audio?: Record<string, number>;
  promotional_price_usd_micros?: number | null;
  promo_expires_at?: string | null;
  is_enabled?: boolean;
}

export interface UpdateModelPayload {
  display_name?: string;
  description?: string | null;
  external_model_id?: string;
  external_image_model_id?: string | null;
  generation_modes?: string[];
  input_types?: string[];
  supported_durations?: number[];
  supported_resolutions?: string[];
  supported_aspect_ratios?: string[];
  supports_audio?: boolean;
  supports_dialogue?: boolean;
  supports_reference_images?: boolean;
  adapter_config?: Record<string, unknown>;
  pricing_type?: string;
  price_unit?: string;
  billing_quantity?: number;
  base_price_usd_micros?: number;
  rates_by_resolution?: Record<string, number>;
  rates_by_audio?: Record<string, number>;
  promotional_price_usd_micros?: number | null;
  promo_expires_at?: string | null;
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (res.ok) {
    if (res.status === 204) {
      return null as T;
    }
    return (await res.json()) as T;
  }

  let errorDetail = "An unexpected error occurred.";
  try {
    const errorBody = (await res.json()) as { detail?: string };
    if (errorBody && errorBody.detail) {
      errorDetail = errorBody.detail;
    }
  } catch {
    errorDetail = res.statusText || errorDetail;
  }

  throw new AdminApiError(res.status, errorDetail);
}

export async function fetchAdminOverview(token: string): Promise<AdminOverviewResponse> {
  const res = await fetch("/api/v1/admin/overview", {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminOverviewResponse>(res);
}

export async function fetchAdminUsers(
  token: string,
  params: {
    limit?: number;
    offset?: number;
    role?: string;
    account_status?: string;
    search?: string;
  } = {}
): Promise<AdminUserListResponse> {
  const query = new URLSearchParams();
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));
  if (params.role) query.set("role", params.role);
  if (params.account_status) query.set("account_status", params.account_status);
  if (params.search) query.set("search", params.search);

  const qs = query.toString();
  const url = `/api/v1/admin/users${qs ? `?${qs}` : ""}`;

  const res = await fetch(url, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminUserListResponse>(res);
}

export async function fetchAdminUserById(token: string, userId: string): Promise<AdminUserSummary> {
  const res = await fetch(`/api/v1/admin/users/${encodeURIComponent(userId)}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminUserSummary>(res);
}

export async function fetchAdminVideoJobs(
  token: string,
  params: {
    limit?: number;
    offset?: number;
    status?: string;
    provider?: string;
    model?: string;
    user_id?: string;
  } = {}
): Promise<AdminVideoJobListResponse> {
  const query = new URLSearchParams();
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));
  if (params.status) query.set("status", params.status);
  if (params.provider) query.set("provider", params.provider);
  if (params.model) query.set("model", params.model);
  if (params.user_id) query.set("user_id", params.user_id);

  const qs = query.toString();
  const url = `/api/v1/admin/video-jobs${qs ? `?${qs}` : ""}`;

  const res = await fetch(url, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminVideoJobListResponse>(res);
}

export async function fetchAdminVideoJobById(
  token: string,
  jobId: string
): Promise<AdminVideoJobDetail> {
  const res = await fetch(`/api/v1/admin/video-jobs/${encodeURIComponent(jobId)}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminVideoJobDetail>(res);
}

export async function fetchAdminAuditLogs(
  token: string,
  params: {
    limit?: number;
    offset?: number;
    action?: string;
    admin_user_id?: string;
    target_user_id?: string;
  } = {}
): Promise<AdminAuditLogListResponse> {
  const query = new URLSearchParams();
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));
  if (params.action) query.set("action", params.action);
  if (params.admin_user_id) query.set("admin_user_id", params.admin_user_id);
  if (params.target_user_id) query.set("target_user_id", params.target_user_id);

  const qs = query.toString();
  const url = `/api/v1/admin/audit-logs${qs ? `?${qs}` : ""}`;

  const res = await fetch(url, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminAuditLogListResponse>(res);
}

export async function suspendAdminUser(
  token: string,
  userId: string,
  reason: string
): Promise<AdminUserSummary> {
  const res = await fetch(`/api/v1/admin/users/${encodeURIComponent(userId)}/suspend`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ reason }),
    cache: "no-store",
  });
  return handleResponse<AdminUserSummary>(res);
}

export async function reactivateAdminUser(
  token: string,
  userId: string,
  reason?: string
): Promise<AdminUserSummary> {
  const res = await fetch(`/api/v1/admin/users/${encodeURIComponent(userId)}/reactivate`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ reason: reason || null }),
    cache: "no-store",
  });
  return handleResponse<AdminUserSummary>(res);
}

// -----------------------------------------------------------------------------
// Provider & Model Management API Functions
// -----------------------------------------------------------------------------

export async function fetchAdminProviders(token: string): Promise<ProviderListResponse> {
  const res = await fetch("/api/v1/admin/providers", {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<ProviderListResponse>(res);
}

export async function validateAdminProvider(
  token: string,
  providerId: string
): Promise<ProviderValidationResponse> {
  const res = await fetch(`/api/v1/admin/providers/${encodeURIComponent(providerId)}/validate`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<ProviderValidationResponse>(res);
}

export async function fetchAdminModels(
  token: string,
  params: {
    limit?: number;
    offset?: number;
    search?: string;
    provider?: string;
    status?: string;
    mode?: string;
  } = {}
): Promise<ManagedModelListResponse> {
  const query = new URLSearchParams();
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));
  if (params.search) query.set("search", params.search);
  if (params.provider) query.set("provider", params.provider);
  if (params.status) query.set("status", params.status);
  if (params.mode) query.set("mode", params.mode);

  const qs = query.toString();
  const url = `/api/v1/admin/models${qs ? `?${qs}` : ""}`;

  const res = await fetch(url, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<ManagedModelListResponse>(res);
}

export async function fetchAdminModelDetail(
  token: string,
  modelId: string
): Promise<ManagedModelDetail> {
  const res = await fetch(`/api/v1/admin/models/${encodeURIComponent(modelId)}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<ManagedModelDetail>(res);
}

export async function createAdminModel(
  token: string,
  payload: CreateModelPayload
): Promise<ManagedModelDetail> {
  const res = await fetch("/api/v1/admin/models", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  return handleResponse<ManagedModelDetail>(res);
}

export async function updateAdminModel(
  token: string,
  modelId: string,
  payload: UpdateModelPayload
): Promise<ManagedModelDetail> {
  const res = await fetch(`/api/v1/admin/models/${encodeURIComponent(modelId)}`, {
    method: "PUT",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  return handleResponse<ManagedModelDetail>(res);
}

export async function toggleAdminModelStatus(
  token: string,
  modelId: string,
  isEnabled: boolean,
  reason: string
): Promise<ManagedModelSummary> {
  const res = await fetch(`/api/v1/admin/models/${encodeURIComponent(modelId)}/status`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ is_enabled: isEnabled, reason }),
    cache: "no-store",
  });
  return handleResponse<ManagedModelSummary>(res);
}

export async function archiveAdminModel(
  token: string,
  modelId: string,
  reason: string
): Promise<ManagedModelSummary> {
  const res = await fetch(`/api/v1/admin/models/${encodeURIComponent(modelId)}/archive`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ reason }),
    cache: "no-store",
  });
  return handleResponse<ManagedModelSummary>(res);
}

export async function replaceAdminModel(
  token: string,
  modelId: string,
  replacementModelId: string,
  reason: string
): Promise<ManagedModelSummary> {
  const res = await fetch(`/api/v1/admin/models/${encodeURIComponent(modelId)}/replace`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ replacement_model_id: replacementModelId, reason }),
    cache: "no-store",
  });
  return handleResponse<ManagedModelSummary>(res);
}

export async function deleteAdminModel(
  token: string,
  modelId: string
): Promise<void> {
  const res = await fetch(`/api/v1/admin/models/${encodeURIComponent(modelId)}`, {
    method: "DELETE",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<void>(res);
}

// -----------------------------------------------------------------------------
// Administrative Billing, Revenue & Plan Catalog Interfaces & Functions
// -----------------------------------------------------------------------------

export interface AdminBillingOverviewResponse {
  currency: string;
  razorpay_key_configured: boolean;
  razorpay_webhook_configured: boolean;
  paid_orders_count: number;
  paid_revenue_cents: number;
  refunded_orders_count: number;
  refunded_cents: number;
  gross_collected_cents: number;
  net_revenue_cents: number;
  paid_revenue_30d_cents: number;
  failed_orders_count: number;
  pending_orders_count: number;
  active_subscriptions: number;
  expired_subscriptions: number;
  cancelled_subscriptions: number;
  active_subscriptions_by_plan: Record<string, number>;
  total_webhook_events: number;
  processed_webhook_events: number;
  ignored_webhook_events: number;
}

export interface AdminBillingOrderItem {
  order_id: string;
  user_id: string;
  user_email?: string | null;
  plan_id: string;
  plan_name: string;
  plan_price_id?: string | null;
  billing_interval: string;
  provider: string;
  razorpay_order_id: string;
  razorpay_payment_id?: string | null;
  subscription_id?: string | null;
  amount_cents: number;
  currency: string;
  status: string;
  created_at: string;
  paid_at?: string | null;
  updated_at?: string | null;
}

export interface AdminBillingOrderListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminBillingOrderItem[];
}

export interface AdminSubscriptionItem {
  subscription_id: string;
  user_id: string;
  user_email?: string | null;
  plan_id: string;
  plan_name: string;
  billing_interval: string;
  status: string;
  started_at: string;
  current_period_start: string;
  current_period_end: string;
  cancelled_at?: string | null;
  created_at: string;
}

export interface AdminSubscriptionListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminSubscriptionItem[];
}

export interface AdminWebhookEventItem {
  id: string;
  provider: string;
  event_id: string;
  event_type: string;
  provider_order_id?: string | null;
  provider_payment_id?: string | null;
  status: string;
  received_at: string;
}

export interface AdminWebhookEventListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminWebhookEventItem[];
}

export interface AdminPlanPriceVersion {
  id: string;
  billing_interval: "monthly" | "annual" | string;
  amount_cents: number;
  currency: string;
  monthly_credit_release: number;
  version: number;
  is_active: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface AdminPlanCatalogItem {
  id: string;
  name: string;
  monthly_credits: number;
  effective_monthly_credit_release: number;
  price_cents: number;
  is_active: boolean;
  concurrency_limit: number;
  active_subscriber_count: number;
  created_at: string;
  active_prices: AdminPlanPriceVersion[];
  price_history: AdminPlanPriceVersion[];
}

export interface AdminCreatePlanPayload {
  id: string;
  name: string;
  monthly_credit_release: number;
  monthly_amount_cents: number;
  annual_amount_cents?: number | null;
  currency?: string;
  is_active?: boolean;
  reason: string;
}

export interface AdminUpdatePlanPayload {
  name?: string;
  is_active?: boolean;
  monthly_credit_release?: number;
  monthly_amount_cents?: number;
  annual_amount_cents?: number | null;
  disable_annual?: boolean;
  currency?: string;
  reason: string;
}

export async function fetchAdminBillingOverview(
  token: string
): Promise<AdminBillingOverviewResponse> {
  const res = await fetch("/api/v1/admin/billing/overview", {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminBillingOverviewResponse>(res);
}

export async function fetchAdminBillingOrders(
  token: string,
  params: {
    limit?: number;
    offset?: number;
    status?: string;
    plan_id?: string;
    billing_interval?: string;
    search?: string;
  } = {}
): Promise<AdminBillingOrderListResponse> {
  const query = new URLSearchParams();
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));
  if (params.status) query.set("status", params.status);
  if (params.plan_id) query.set("plan_id", params.plan_id);
  if (params.billing_interval) query.set("billing_interval", params.billing_interval);
  if (params.search) query.set("search", params.search);
  const qs = query.toString();
  const res = await fetch(`/api/v1/admin/billing/orders${qs ? `?${qs}` : ""}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminBillingOrderListResponse>(res);
}

export async function fetchAdminBillingSubscriptions(
  token: string,
  params: {
    limit?: number;
    offset?: number;
    status?: string;
    plan_id?: string;
    search?: string;
  } = {}
): Promise<AdminSubscriptionListResponse> {
  const query = new URLSearchParams();
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));
  if (params.status) query.set("status", params.status);
  if (params.plan_id) query.set("plan_id", params.plan_id);
  if (params.search) query.set("search", params.search);
  const qs = query.toString();
  const res = await fetch(`/api/v1/admin/billing/subscriptions${qs ? `?${qs}` : ""}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminSubscriptionListResponse>(res);
}

export async function fetchAdminBillingWebhooks(
  token: string,
  params: {
    limit?: number;
    offset?: number;
    status?: string;
    event_type?: string;
  } = {}
): Promise<AdminWebhookEventListResponse> {
  const query = new URLSearchParams();
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));
  if (params.status) query.set("status", params.status);
  if (params.event_type) query.set("event_type", params.event_type);
  const qs = query.toString();
  const res = await fetch(`/api/v1/admin/billing/webhooks${qs ? `?${qs}` : ""}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminWebhookEventListResponse>(res);
}

export async function triggerAdminSubscriptionSweep(
  token: string,
  reason: string,
  batchSize = 100
): Promise<{ processed: number; expired: number; released: number; errors: number }> {
  const res = await fetch("/api/v1/admin/billing/sweep-subscriptions", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ reason, batch_size: batchSize }),
    cache: "no-store",
  });
  return handleResponse(res);
}

export async function fetchAdminPlans(
  token: string
): Promise<{ plans: AdminPlanCatalogItem[] }> {
  const res = await fetch("/api/v1/admin/billing/plans", {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<{ plans: AdminPlanCatalogItem[] }>(res);
}

export async function createAdminPlan(
  token: string,
  payload: AdminCreatePlanPayload
): Promise<AdminPlanCatalogItem> {
  const res = await fetch("/api/v1/admin/billing/plans", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  return handleResponse<AdminPlanCatalogItem>(res);
}

export async function updateAdminPlan(
  token: string,
  planId: string,
  payload: AdminUpdatePlanPayload
): Promise<AdminPlanCatalogItem> {
  const res = await fetch(`/api/v1/admin/billing/plans/${encodeURIComponent(planId)}`, {
    method: "PUT",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  return handleResponse<AdminPlanCatalogItem>(res);
}

export async function fetchAdminMediaJobs(
  token: string,
  params: {
    media_type: "image" | "audio" | "avatar";
    status?: string;
    limit?: number;
    offset?: number;
  }
): Promise<AdminMediaJobListResponse> {
  const qs = new URLSearchParams();
  qs.set("media_type", params.media_type);
  if (params.status) qs.set("status", params.status);
  if (params.limit != null) qs.set("limit", String(params.limit));
  if (params.offset != null) qs.set("offset", String(params.offset));

  const res = await fetch(`/api/v1/admin/media-jobs?${qs.toString()}`, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  return handleResponse<AdminMediaJobListResponse>(res);
}

export async function adminGrantUserCredits(
  token: string,
  userId: string,
  payload: { credits: number; reason: string }
): Promise<AdminGrantCreditsResponse> {
  const res = await fetch(
    `/api/v1/admin/users/${encodeURIComponent(userId)}/grant-credits`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(payload),
      cache: "no-store",
    }
  );
  return handleResponse<AdminGrantCreditsResponse>(res);
}
