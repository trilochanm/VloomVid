"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { clearAuthToken, useAuthSession } from "../../useAuthSession";
import {
  AdminApiError,
  archiveAdminModel,
  createAdminModel,
  CreateModelPayload,
  deleteAdminModel,
  fetchAdminModelDetail,
  fetchAdminModels,
  fetchAdminProviders,
  ManagedModelDetail,
  ManagedModelSummary,
  ProviderSummary,
  replaceAdminModel,
  toggleAdminModelStatus,
  updateAdminModel,
  UpdateModelPayload,
  validateAdminProvider,
} from "../adminApi";

const PAGE_SIZE = 20;

export default function AdminModelsPage() {
  const router = useRouter();
  const { token, loading: authLoading } = useAuthSession();

  // State
  const [providers, setProviders] = useState<ProviderSummary[]>([]);
  const [models, setModels] = useState<ManagedModelSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [tableWarning, setTableWarning] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [providerFilter, setProviderFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [modeFilter, setModeFilter] = useState("");

  // Modals state
  const [showAddModal, setShowAddModal] = useState(false);
  const [editingModel, setEditingModel] = useState<ManagedModelDetail | null>(null);
  const [replacingModel, setReplacingModel] = useState<ManagedModelSummary | null>(null);
  const [statusActionModel, setStatusActionModel] = useState<{ model: ManagedModelSummary; isEnabled: boolean } | null>(null);
  const [archiveActionModel, setArchiveActionModel] = useState<ManagedModelSummary | null>(null);
  const [deleteActionModel, setDeleteActionModel] = useState<{ model: ManagedModelSummary; jobsCount: number } | null>(null);
  const [statusReason, setStatusReason] = useState("");
  const [modalLoading, setModalLoading] = useState(false);
  const [modalError, setModalError] = useState("");

  // Form State for Add / Edit
  const [formId, setFormId] = useState("");
  const [formProvider, setFormProvider] = useState("fal");
  const [formExternalId, setFormExternalId] = useState("");
  const [formExternalImageId, setFormExternalImageId] = useState("");
  const [formDisplayName, setFormDisplayName] = useState("");
  const [formDescription, setFormDescription] = useState("");
  const [formModes, setFormModes] = useState<string[]>(["text-to-video"]);
  const [formDurations, setFormDurations] = useState("5, 10");
  const [formResolutions, setFormResolutions] = useState<string[]>(["720p", "1080p"]);
  const [formAspectRatios, setFormAspectRatios] = useState<string[]>(["16:9", "9:16"]);
  const [formAudio, setFormAudio] = useState(false);
  const [formPriceDollars, setFormPriceDollars] = useState("0.05");
  const [formPriceUnit, setFormPriceUnit] = useState("second");
  const [formPricingType, setFormPricingType] = useState("per_second");
  const [formHfProvider, setFormHfProvider] = useState("fal-ai");

  // Replacement Form State
  const [replacementTargetId, setReplacementTargetId] = useState("");
  const [replacementReason, setReplacementReason] = useState("");

  // Provider test feedback
  const [providerValidationMsg, setProviderValidationMsg] = useState<Record<string, string>>({});

  // ---------------------------------------------------------------------------
  // Load Providers and Models
  // ---------------------------------------------------------------------------
  const loadData = useCallback(
    async (jwt: string, currentOffset: number, s: string, p: string, st: string, m: string) => {
      setLoading(true);
      setErrorMessage("");

      try {
        const [provData, modelData] = await Promise.all([
          fetchAdminProviders(jwt),
          fetchAdminModels(jwt, {
            limit: PAGE_SIZE,
            offset: currentOffset,
            search: s.trim() || undefined,
            provider: p || undefined,
            status: st || undefined,
            mode: m || undefined,
          }),
        ]);

        setProviders(provData.providers);
        setModels(modelData.items);
        setTotal(modelData.total);
        setTableWarning(modelData.warning || null);
      } catch (err: unknown) {
        const apiErr = err as { status?: number; message?: string };
        if (apiErr.status === 401) {
          clearAuthToken();
          router.push("/admin/login");
          return;
        }
        setErrorMessage(apiErr.message || "Failed to load provider and model directory.");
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
      void loadData(token, offset, appliedSearch, providerFilter, statusFilter, modeFilter);
    });
  }, [token, authLoading, router, offset, appliedSearch, providerFilter, statusFilter, modeFilter, loadData]);

  // ---------------------------------------------------------------------------
  // Provider Validation Action
  // ---------------------------------------------------------------------------
  const handleValidateProvider = async (providerId: string) => {
    if (!token) return;
    setProviderValidationMsg((prev) => ({ ...prev, [providerId]: "Testing connectivity..." }));
    try {
      const res = await validateAdminProvider(token, providerId);
      setProviderValidationMsg((prev) => ({
        ...prev,
        [providerId]: res.valid ? `✅ ${res.message}` : `❌ ${res.message}`,
      }));
    } catch (err: unknown) {
      const apiErr = err as { message?: string };
      setProviderValidationMsg((prev) => ({
        ...prev,
        [providerId]: `❌ ${apiErr.message || "Validation failed."}`,
      }));
    }
  };

  // ---------------------------------------------------------------------------
  // Form Resets & Edit Handlers
  // ---------------------------------------------------------------------------
  const openAddModal = () => {
    setFormId("");
    setFormProvider("fal");
    setFormExternalId("");
    setFormExternalImageId("");
    setFormDisplayName("");
    setFormDescription("");
    setFormModes(["text-to-video"]);
    setFormDurations("5, 10");
    setFormResolutions(["720p", "1080p"]);
    setFormAspectRatios(["16:9", "9:16"]);
    setFormAudio(false);
    setFormPriceDollars("0.05");
    setFormPriceUnit("second");
    setFormPricingType("per_second");
    setFormHfProvider("fal-ai");
    setEditingModel(null);
    setModalError("");
    setShowAddModal(true);
  };

  const openEditModal = async (model: ManagedModelSummary) => {
    if (!token) return;
    setModalLoading(true);
    setModalError("");
    try {
      const detail = await fetchAdminModelDetail(token, model.id);
      setEditingModel(detail);
      setFormId(detail.id);
      setFormProvider(detail.provider_id);
      setFormExternalId(detail.external_model_id);
      setFormExternalImageId(detail.external_image_model_id || "");
      setFormDisplayName(detail.display_name);
      setFormDescription(detail.description || "");
      setFormModes(detail.generation_modes);
      setFormDurations(detail.supported_durations.join(", "));
      setFormResolutions(detail.supported_resolutions);
      setFormAspectRatios(detail.supported_aspect_ratios);
      setFormAudio(detail.supports_audio);
      setFormPriceDollars((detail.base_price_usd_micros / 1000000).toFixed(4));
      setFormPriceUnit(detail.price_unit);
      setFormPricingType(detail.pricing_type);
      setFormHfProvider((detail.adapter_config?.hf_provider as string) || "fal-ai");
      setShowAddModal(true);
    } catch (err: unknown) {
      const apiErr = err as { message?: string };
      setErrorMessage(apiErr.message || "Could not fetch model detail.");
    } finally {
      setModalLoading(false);
    }
  };

  const handleSaveModel = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setModalLoading(true);
    setModalError("");

    const cleanId = formId.trim().toLowerCase();
    if (!editingModel) {
      if (!cleanId) {
        setModalError("Internal Model ID is required.");
        setModalLoading(false);
        return;
      }
      if (!/^[a-z0-9_\-\.]+$/.test(cleanId)) {
        setModalError("Internal Model ID may only contain alphanumeric characters, hyphens, dots, and underscores.");
        setModalLoading(false);
        return;
      }
    }

    if (!formExternalId.trim()) {
      setModalError("External Model / Endpoint ID is required.");
      setModalLoading(false);
      return;
    }

    if (!formDisplayName.trim()) {
      setModalError("Display Name is required.");
      setModalLoading(false);
      return;
    }

    const parsedDurations = formDurations
      .split(",")
      .map((d) => parseInt(d.trim(), 10))
      .filter((d) => !isNaN(d) && d > 0);

    if (parsedDurations.length === 0) {
      setModalError("At least one valid positive duration in seconds is required (e.g. 5, 10).");
      setModalLoading(false);
      return;
    }

    const priceMicros = Math.round(parseFloat(formPriceDollars || "0") * 1000000);
    if (isNaN(priceMicros) || priceMicros <= 0) {
      setModalError("Base price must be strictly greater than zero ($0.00). Free or zero-price models are prohibited by cost guard rules.");
      setModalLoading(false);
      return;
    }

    try {
      if (editingModel) {
        const updatePayload: UpdateModelPayload = {
          display_name: formDisplayName.trim(),
          description: formDescription.trim() || null,
          external_model_id: formExternalId.trim(),
          external_image_model_id: formExternalImageId.trim() || null,
          generation_modes: formModes,
          supported_durations: parsedDurations,
          supported_resolutions: formResolutions,
          supported_aspect_ratios: formAspectRatios,
          supports_audio: formAudio,
          pricing_type: formPricingType,
          price_unit: formPriceUnit,
          base_price_usd_micros: priceMicros,
          adapter_config: formProvider === "huggingface" ? { hf_provider: formHfProvider } : {},
        };
        await updateAdminModel(token, editingModel.id, updatePayload);
        setSuccessMessage(`Updated model "${editingModel.id}" successfully.`);
      } else {
        const createPayload: CreateModelPayload = {
          id: formId.trim().toLowerCase(),
          provider_id: formProvider,
          external_model_id: formExternalId.trim(),
          external_image_model_id: formExternalImageId.trim() || null,
          display_name: formDisplayName.trim(),
          description: formDescription.trim() || null,
          generation_modes: formModes,
          supported_durations: parsedDurations,
          supported_resolutions: formResolutions,
          supported_aspect_ratios: formAspectRatios,
          supports_audio: formAudio,
          pricing_type: formPricingType,
          price_unit: formPriceUnit,
          base_price_usd_micros: priceMicros,
          adapter_config: formProvider === "huggingface" ? { hf_provider: formHfProvider } : {},
          is_enabled: true,
        };
        await createAdminModel(token, createPayload);
        setSuccessMessage(`Created model "${createPayload.id}" successfully.`);
      }

      setShowAddModal(false);
      queueMicrotask(() => {
      void loadData(token, offset, appliedSearch, providerFilter, statusFilter, modeFilter);
    });
    } catch (err: unknown) {
      const apiErr = err as AdminApiError;
      setModalError(apiErr.message || "Failed to save model.");
    } finally {
      setModalLoading(false);
    }
  };

  // ---------------------------------------------------------------------------
  // Status, Archive, Replace, Delete Actions
  // ---------------------------------------------------------------------------
  const handleToggleStatus = async () => {
    if (!token || !statusActionModel || !statusReason.trim()) return;
    setModalLoading(true);
    setModalError("");
    try {
      await toggleAdminModelStatus(
        token,
        statusActionModel.model.id,
        statusActionModel.isEnabled,
        statusReason.trim()
      );
      setSuccessMessage(
        `Model "${statusActionModel.model.id}" ${statusActionModel.isEnabled ? "enabled" : "disabled"} successfully.`
      );
      setStatusActionModel(null);
      setStatusReason("");
      queueMicrotask(() => {
      void loadData(token, offset, appliedSearch, providerFilter, statusFilter, modeFilter);
    });
    } catch (err: unknown) {
      const apiErr = err as AdminApiError;
      setModalError(apiErr.message || "Status change failed.");
    } finally {
      setModalLoading(false);
    }
  };

  const handleArchive = async () => {
    if (!token || !archiveActionModel || !statusReason.trim()) return;
    setModalLoading(true);
    setModalError("");
    try {
      await archiveAdminModel(token, archiveActionModel.id, statusReason.trim());
      setSuccessMessage(`Model "${archiveActionModel.id}" archived successfully.`);
      setArchiveActionModel(null);
      setStatusReason("");
      queueMicrotask(() => {
      void loadData(token, offset, appliedSearch, providerFilter, statusFilter, modeFilter);
    });
    } catch (err: unknown) {
      const apiErr = err as AdminApiError;
      setModalError(apiErr.message || "Archive operation failed.");
    } finally {
      setModalLoading(false);
    }
  };

  const handleOpenDelete = async (model: ManagedModelSummary) => {
    if (!token) return;
    try {
      const detail = await fetchAdminModelDetail(token, model.id);
      setDeleteActionModel({ model, jobsCount: detail.historical_jobs_count });
      setModalError("");
    } catch (err: unknown) {
      const apiErr = err as AdminApiError;
      setErrorMessage(apiErr.message || "Could not check job dependencies.");
    }
  };

  const handleDelete = async () => {
    if (!token || !deleteActionModel) return;
    setModalLoading(true);
    setModalError("");
    try {
      await deleteAdminModel(token, deleteActionModel.model.id);
      setSuccessMessage(`Model "${deleteActionModel.model.id}" deleted successfully.`);
      setDeleteActionModel(null);
      queueMicrotask(() => {
      void loadData(token, offset, appliedSearch, providerFilter, statusFilter, modeFilter);
    });
    } catch (err: unknown) {
      const apiErr = err as AdminApiError;
      setModalError(apiErr.message || "Deletion failed.");
    } finally {
      setModalLoading(false);
    }
  };

  const handleReplace = async () => {
    if (!token || !replacingModel || !replacementTargetId || !replacementReason.trim()) return;
    setModalLoading(true);
    setModalError("");
    try {
      await replaceAdminModel(token, replacingModel.id, replacementTargetId, replacementReason.trim());
      setSuccessMessage(`Replaced "${replacingModel.id}" with "${replacementTargetId}" successfully.`);
      setReplacingModel(null);
      setReplacementTargetId("");
      setReplacementReason("");
      queueMicrotask(() => {
      void loadData(token, offset, appliedSearch, providerFilter, statusFilter, modeFilter);
    });
    } catch (err: unknown) {
      const apiErr = err as AdminApiError;
      setModalError(apiErr.message || "Replacement failed.");
    } finally {
      setModalLoading(false);
    }
  };

  const totalPages = Math.ceil(total / PAGE_SIZE) || 1;
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <div className="space-y-8">
      {/* Header & Title */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center gap-3">
            <span>Video Model Management</span>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-violet-950/80 text-violet-300 border border-violet-800">
              Multi-Provider Hub
            </span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Register, configure, test, and lifecycle-manage AI video providers and model endpoints.
          </p>
        </div>

        <button
          type="button"
          onClick={openAddModal}
          className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold text-white bg-violet-600 hover:bg-violet-500 shadow-md shadow-violet-600/20 transition"
        >
          <span>+ Register New Model</span>
        </button>
      </div>

      {/* Success / Error / Operational Alerts */}
      {tableWarning && (
        <div className="p-4 rounded-xl bg-amber-950/40 border border-amber-800/60 text-amber-200 text-xs flex items-start justify-between gap-3 shadow-lg">
          <div className="flex items-start gap-2.5">
            <span className="text-base leading-none">⚠️</span>
            <div>
              <div className="font-semibold text-amber-100">Database Migration Notice</div>
              <p className="mt-0.5 text-amber-300/90 leading-relaxed">
                {tableWarning} Baseline models (WAN 2.5, HeyGen, Kling, Seedance) remain active and fully operational for customer generation. Executing pending database migrations will enable persistent custom model overrides.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setTableWarning(null)}
            className="text-amber-400 hover:text-amber-200 text-sm font-semibold p-1"
            title="Dismiss notice"
          >
            ✕
          </button>
        </div>
      )}
      {successMessage && (
        <div className="p-4 rounded-xl bg-emerald-950/50 border border-emerald-800 text-emerald-300 text-sm flex items-center justify-between">
          <span>{successMessage}</span>
          <button type="button" onClick={() => setSuccessMessage("")} className="text-emerald-400 hover:text-emerald-200">
            Dismiss
          </button>
        </div>
      )}
      {errorMessage && (
        <div className="p-4 rounded-xl bg-rose-950/50 border border-rose-800 text-rose-300 text-sm flex items-center justify-between">
          <span>{errorMessage}</span>
          <button type="button" onClick={() => setErrorMessage("")} className="text-rose-400 hover:text-rose-200">
            Dismiss
          </button>
        </div>
      )}

      {/* 1. PROVIDER CONNECTIVITY STATUS BAR */}
      <div className="bg-slate-950 rounded-2xl border border-slate-800 p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Configured Video Providers
          </h2>
          <span className="text-xs text-slate-500">Credentials kept strictly server-side</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {providers.map((p) => (
            <div
              key={p.id}
              className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between gap-1">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className="font-semibold text-white text-sm truncate">{p.name}</span>
                    {p.is_preferred && (
                      <span className="px-1.5 py-0.5 rounded text-[10px] font-bold uppercase bg-violet-950/80 text-violet-300 border border-violet-700/60 shrink-0">
                        Preferred
                      </span>
                    )}
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-xs font-semibold border shrink-0 ${
                      p.has_credential
                        ? "bg-emerald-950/60 text-emerald-300 border-emerald-800/60"
                        : "bg-amber-950/60 text-amber-300 border-amber-800/60"
                    }`}
                  >
                    {p.has_credential ? "CONFIGURED" : "MISSING KEY"}
                  </span>
                </div>
                {p.description && (
                  <p className="text-[11px] text-slate-400 mt-1 line-clamp-2 leading-relaxed" title={p.description}>
                    {p.description}
                  </p>
                )}
                <div className="text-xs text-slate-400 mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span>
                    Models: <strong className="text-slate-200">{p.models_count}</strong>
                    <span className="text-[11px] text-slate-500 ml-1">
                      ({p.managed_models_count ?? 0} managed, {p.baseline_models_count ?? 0} baseline)
                    </span>
                  </span>
                  <span>ID: <code className="text-slate-300">{p.id}</code></span>
                </div>
              </div>

              <div>
                <button
                  type="button"
                  onClick={() => handleValidateProvider(p.id)}
                  className="w-full text-xs font-semibold py-1.5 px-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition text-center"
                >
                  Test Connectivity Ping
                </button>
                {providerValidationMsg[p.id] && (
                  <div className="text-[11px] mt-1 text-slate-300 truncate" title={providerValidationMsg[p.id]}>
                    {providerValidationMsg[p.id]}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 2. FILTERS & SEARCH BAR */}
      <div className="bg-slate-950 rounded-2xl border border-slate-800 p-4 shadow-sm flex flex-wrap items-center gap-4">
        {/* Search */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setOffset(0);
            setAppliedSearch(search);
          }}
          className="flex-1 min-w-[240px]"
        >
          <input
            type="text"
            placeholder="Search by ID, name, or endpoint..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full px-3.5 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-violet-500"
          />
        </form>

        {/* Provider Filter */}
        <select
          value={providerFilter}
          onChange={(e) => {
            setProviderFilter(e.target.value);
            setOffset(0);
          }}
          className="px-3.5 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200 focus:outline-none focus:ring-2 focus:ring-violet-500"
        >
          <option value="">All Providers</option>
          <option value="fal">Fal.ai (Preferred)</option>
          <option value="huggingface">Hugging Face</option>
          <option value="mock">Offline Mock</option>
          <option value="heygen">HeyGen (Legacy)</option>
        </select>

        {/* Status Filter */}
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setOffset(0);
          }}
          className="px-3.5 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200 focus:outline-none focus:ring-2 focus:ring-violet-500"
        >
          <option value="">All Statuses</option>
          <option value="active">Active & Enabled</option>
          <option value="disabled">Disabled</option>
          <option value="archived">Archived</option>
        </select>

        {/* Clear */}
        {(appliedSearch || providerFilter || statusFilter || modeFilter) && (
          <button
            type="button"
            onClick={() => {
              setSearch("");
              setAppliedSearch("");
              setProviderFilter("");
              setStatusFilter("");
              setModeFilter("");
              setOffset(0);
            }}
            className="text-xs text-slate-400 hover:text-slate-200 underline"
          >
            Clear Filters
          </button>
        )}
      </div>

      {/* 3. MODEL INVENTORY TABLE */}
      <div className="bg-slate-950 rounded-2xl border border-slate-800 shadow-md overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 border-b border-slate-800 text-xs font-semibold text-slate-400 uppercase tracking-wider">
              <tr>
                <th className="px-5 py-3.5">Model / Display Name</th>
                <th className="px-5 py-3.5">Provider & Endpoint</th>
                <th className="px-5 py-3.5">Modes & Caps</th>
                <th className="px-5 py-3.5">Base Rate (USD)</th>
                <th className="px-5 py-3.5">Lifecycle Status</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {loading && models.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-12 text-center text-slate-500">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <span className="h-6 w-6 border-2 border-violet-500/20 border-t-violet-500 rounded-full animate-spin" />
                      <span>Loading model registry...</span>
                    </div>
                  </td>
                </tr>
              ) : models.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-12 text-center text-slate-500">
                    <p className="font-semibold text-slate-400">No managed models found</p>
                    <p className="text-xs text-slate-500 mt-1">
                      {appliedSearch || providerFilter || statusFilter
                        ? "Try clearing your filters."
                        : "Use '+ Register New Model' above to configure your first provider endpoint. Baseline in-memory models remain active for customer generation."}
                    </p>
                  </td>
                </tr>
              ) : (
                models.map((m) => (
                  <tr key={m.id} className="hover:bg-slate-900/40 transition">
                    {/* Name & ID */}
                    <td className="px-5 py-4">
                      <div className="font-semibold text-white">{m.display_name}</div>
                      <div className="text-xs font-mono text-slate-400 mt-0.5">ID: {m.id}</div>
                      {m.replaced_by_model_id && (
                        <div className="text-xs text-amber-400 mt-0.5">
                          ↳ Replaced by: <strong>{m.replaced_by_model_id}</strong>
                        </div>
                      )}
                    </td>

                    {/* Provider & Endpoint */}
                    <td className="px-5 py-4">
                      <span className="inline-block px-2 py-0.5 rounded bg-slate-800 text-xs font-semibold text-slate-300 uppercase">
                        {m.provider_id}
                      </span>
                      <div className="text-xs font-mono text-slate-400 mt-1 truncate max-w-xs" title={m.external_model_id}>
                        {m.external_model_id}
                      </div>
                      {m.external_image_model_id && (
                        <div className="text-[11px] font-mono text-slate-500 truncate max-w-xs" title={m.external_image_model_id}>
                          I2V: {m.external_image_model_id}
                        </div>
                      )}
                    </td>

                    {/* Modes & Capabilities */}
                    <td className="px-5 py-4 text-xs">
                      <div className="flex flex-wrap gap-1 mb-1">
                        {m.generation_modes.map((mode) => (
                          <span key={mode} className="px-1.5 py-0.5 rounded bg-violet-950/60 text-violet-300 border border-violet-800/40">
                            {mode}
                          </span>
                        ))}
                      </div>
                      <div className="text-slate-400 text-[11px]">
                        <span>Durations: {m.supported_durations.join(", ")}s</span>
                        {m.supported_resolutions.length > 0 && (
                          <span className="ml-2">• {m.supported_resolutions.join("/")}</span>
                        )}
                        {m.supports_audio && <span className="ml-2 font-medium text-emerald-400">• Audio</span>}
                      </div>
                    </td>

                    {/* Pricing */}
                    <td className="px-5 py-4 text-xs font-mono">
                      <div className="font-semibold text-slate-200">
                        ${(m.base_price_usd_micros / 1000000).toFixed(4)} / {m.price_unit}
                      </div>
                      {m.promotional_price_usd_micros !== null && m.promotional_price_usd_micros !== undefined && (
                        <div className="text-[11px] text-amber-400">
                          Promo: ${(m.promotional_price_usd_micros / 1000000).toFixed(4)}
                        </div>
                      )}
                    </td>

                    {/* Status */}
                    <td className="px-5 py-4">
                      {m.is_archived ? (
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-red-950 text-red-300 border border-red-800">
                          ARCHIVED
                        </span>
                      ) : m.is_enabled ? (
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-950 text-emerald-300 border border-emerald-800">
                          ACTIVE
                        </span>
                      ) : (
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-800 text-slate-400 border border-slate-700">
                          DISABLED
                        </span>
                      )}
                    </td>

                    {/* Actions Menu */}
                    <td className="px-5 py-4 text-right whitespace-nowrap">
                      <div className="flex items-center justify-end gap-2 text-xs">
                        {/* Edit */}
                        <button
                          type="button"
                          onClick={() => void openEditModal(m)}
                          disabled={m.is_archived}
                          className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 transition disabled:opacity-40"
                        >
                          Edit
                        </button>

                        {/* Enable / Disable */}
                        {!m.is_archived && (
                          <button
                            type="button"
                            onClick={() => {
                              setStatusActionModel({ model: m, isEnabled: !m.is_enabled });
                              setStatusReason("");
                              setModalError("");
                            }}
                            className={`px-2.5 py-1 rounded transition font-medium ${
                              m.is_enabled
                                ? "bg-amber-950/60 hover:bg-amber-900/60 text-amber-300 border border-amber-800/50"
                                : "bg-emerald-950/60 hover:bg-emerald-900/60 text-emerald-300 border border-emerald-800/50"
                            }`}
                          >
                            {m.is_enabled ? "Disable" : "Enable"}
                          </button>
                        )}

                        {/* Replace */}
                        {!m.is_archived && (
                          <button
                            type="button"
                            onClick={() => {
                              setReplacingModel(m);
                              setReplacementTargetId("");
                              setReplacementReason("");
                              setModalError("");
                            }}
                            className="px-2.5 py-1 rounded bg-indigo-950/60 hover:bg-indigo-900/60 text-indigo-300 border border-indigo-800/50 transition font-medium"
                          >
                            Replace
                          </button>
                        )}

                        {/* Archive */}
                        {!m.is_archived && (
                          <button
                            type="button"
                            onClick={() => {
                              setArchiveActionModel(m);
                              setStatusReason("");
                              setModalError("");
                            }}
                            className="px-2.5 py-1 rounded bg-rose-950/60 hover:bg-rose-900/60 text-rose-300 border border-rose-800/50 transition font-medium"
                          >
                            Archive
                          </button>
                        )}

                        {/* Delete */}
                        <button
                          type="button"
                          onClick={() => void handleOpenDelete(m)}
                          className="px-2 py-1 rounded bg-red-950/40 hover:bg-red-900/50 text-red-400 border border-red-800/40 transition"
                          title="Delete unused model configuration"
                        >
                          Delete
                        </button>

                        {/* Audit Link */}
                        <Link
                          href={`/admin/audit-logs?target_user_id=${encodeURIComponent(m.id)}`}
                          className="text-slate-500 hover:text-slate-300 ml-1"
                          title="View Audit History"
                        >
                          Logs →
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="bg-slate-900/80 px-5 py-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
          <span>
            Showing {models.length > 0 ? offset + 1 : 0} to {Math.min(offset + PAGE_SIZE, total)} of {total} models
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={offset === 0 || loading}
              onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
              className="px-3 py-1 rounded bg-slate-800 text-slate-300 hover:bg-slate-700 disabled:opacity-40"
            >
              Previous
            </button>
            <span>
              Page {currentPage} of {totalPages}
            </span>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= total || loading}
              onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
              className="px-3 py-1 rounded bg-slate-800 text-slate-300 hover:bg-slate-700 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>

      {/* 4. ADD / EDIT MODEL MODAL */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4 overflow-y-auto">
          <div className="bg-slate-950 border border-slate-800 rounded-2xl max-w-2xl w-full p-6 space-y-6 shadow-xl my-8">
            <div className="flex items-center justify-between border-b border-slate-800 pb-4">
              <h3 className="text-lg font-bold text-white">
                {editingModel ? `Edit Model: ${editingModel.id}` : "Register New Video Model Endpoint"}
              </h3>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-200 text-sm"
              >
                ✕
              </button>
            </div>

            {modalError && (
              <div className="p-3.5 rounded-xl bg-rose-950/60 border border-rose-800 text-rose-300 text-xs">
                {modalError}
              </div>
            )}

            <form onSubmit={handleSaveModel} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* ID */}
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Internal Model ID *
                  </label>
                  <input
                    type="text"
                    disabled={!!editingModel}
                    placeholder="e.g. wan-2.5, heygen-v2"
                    value={formId}
                    onChange={(e) => setFormId(e.target.value)}
                    required
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200 disabled:opacity-50"
                  />
                </div>

                {/* Provider */}
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Provider *
                  </label>
                  <select
                    disabled={!!editingModel}
                    value={formProvider}
                    onChange={(e) => setFormProvider(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200 disabled:opacity-50"
                  >
                    <option value="fal">Fal.ai (Preferred: WAN, Kling, Seedance, HeyGen via Fal)</option>
                    <option value="huggingface">Hugging Face Inference</option>
                    <option value="mock">Offline Mock Engine</option>
                    {editingModel?.provider_id === "heygen" && (
                      <option value="heygen">HeyGen (Direct Legacy Adapter)</option>
                    )}
                  </select>
                </div>
              </div>

              {/* Endpoint ID */}
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  External Model / Endpoint ID *
                </label>
                <input
                  type="text"
                  placeholder="e.g. fal-ai/wan-25-preview/text-to-video or Wan-AI/Wan2.2-T2V-5B"
                  value={formExternalId}
                  onChange={(e) => setFormExternalId(e.target.value)}
                  required
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                />
              </div>

              {/* Optional Image Model ID */}
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  External Image-to-Video Model ID (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. fal-ai/kling-video/v2.5-turbo/pro/image-to-video"
                  value={formExternalImageId}
                  onChange={(e) => setFormExternalImageId(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                />
              </div>

              {/* Display Name & Description */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Display Name *
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. WAN 2.5 Workhorse"
                    value={formDisplayName}
                    onChange={(e) => setFormDisplayName(e.target.value)}
                    required
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Description
                  </label>
                  <input
                    type="text"
                    placeholder="Short description for customer selector"
                    value={formDescription}
                    onChange={(e) => setFormDescription(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                  />
                </div>
              </div>

              {/* Hugging Face Serving Provider */}
              {formProvider === "huggingface" && (
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Hugging Face Serving Provider
                  </label>
                  <select
                    value={formHfProvider}
                    onChange={(e) => setFormHfProvider(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                  >
                    <option value="fal-ai">fal-ai</option>
                    <option value="hf-inference">hf-inference (Serverless)</option>
                    <option value="replicate">replicate</option>
                  </select>
                </div>
              )}

              {/* Capabilities & Pricing */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Supported Durations (sec) *
                  </label>
                  <input
                    type="text"
                    placeholder="5, 10"
                    value={formDurations}
                    onChange={(e) => setFormDurations(e.target.value)}
                    required
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Base Rate ($ USD) *
                  </label>
                  <input
                    type="number"
                    step="0.001"
                    min="0.0001"
                    value={formPriceDollars}
                    onChange={(e) => setFormPriceDollars(e.target.value)}
                    required
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1">
                    Price Unit
                  </label>
                  <select
                    value={formPriceUnit}
                    onChange={(e) => setFormPriceUnit(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                  >
                    <option value="second">Per Second</option>
                    <option value="video">Per Video / Request</option>
                    <option value="token">Per 1,000 Tokens</option>
                  </select>
                </div>
              </div>

              {/* Feature checkboxes */}
              <div className="flex flex-wrap gap-4 pt-2 border-t border-slate-800/80">
                <label className="flex items-center gap-2 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={formAudio}
                    onChange={(e) => setFormAudio(e.target.checked)}
                    className="rounded bg-slate-800 border-slate-700 text-violet-500"
                  />
                  <span>Supports Native Audio</span>
                </label>
                <label className="flex items-center gap-2 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={formModes.includes("image-to-video")}
                    onChange={(e) => {
                      if (e.target.checked) {
                        setFormModes((prev) => [...prev, "image-to-video"]);
                      } else {
                        setFormModes((prev) => prev.filter((m) => m !== "image-to-video"));
                      }
                    }}
                    className="rounded bg-slate-800 border-slate-700 text-violet-500"
                  />
                  <span>Enable Image-to-Video Mode</span>
                </label>
              </div>

              <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-800 text-slate-300 hover:bg-slate-700 text-xs font-semibold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={modalLoading}
                  className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold disabled:opacity-50"
                >
                  {modalLoading ? "Saving..." : editingModel ? "Update Model" : "Save Model Configuration"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 5. REPLACE MODEL MODAL */}
      {replacingModel && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-slate-950 border border-slate-800 rounded-2xl max-w-lg w-full p-6 space-y-4 shadow-xl">
            <h3 className="text-base font-bold text-white">Guided Model Replacement</h3>
            <p className="text-xs text-slate-400">
              Replace <strong>{replacingModel.display_name}</strong> (<code>{replacingModel.id}</code>).
              New customer jobs will use the replacement model. Queued or running jobs will complete safely using their saved snapshot.
            </p>

            {modalError && (
              <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-800 text-rose-300 text-xs">
                {modalError}
              </div>
            )}

            <div className="space-y-3">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  Select Active Replacement Model *
                </label>
                <select
                  value={replacementTargetId}
                  onChange={(e) => setReplacementTargetId(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                >
                  <option value="">-- Choose Replacement --</option>
                  {models
                    .filter((m) => m.id !== replacingModel.id && m.is_enabled && !m.is_archived)
                    .map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.display_name} ({m.provider_id} - ${ (m.base_price_usd_micros / 1000000).toFixed(3) }/s)
                      </option>
                    ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  Administrative Reason for Replacement *
                </label>
                <input
                  type="text"
                  placeholder="e.g. Upgraded to newer upstream model version"
                  value={replacementReason}
                  onChange={(e) => setReplacementReason(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
                />
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-800">
              <button
                type="button"
                onClick={() => setReplacingModel(null)}
                className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={modalLoading || !replacementTargetId || !replacementReason.trim()}
                onClick={handleReplace}
                className="px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold disabled:opacity-50"
              >
                {modalLoading ? "Replacing..." : "Confirm Replacement"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 6. STATUS / ARCHIVE MODAL */}
      {(statusActionModel || archiveActionModel) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-slate-950 border border-slate-800 rounded-2xl max-w-md w-full p-6 space-y-4 shadow-xl">
            <h3 className="text-base font-bold text-white">
              {archiveActionModel
                ? `Archive Model: ${archiveActionModel.id}`
                : `${statusActionModel?.isEnabled ? "Enable" : "Disable"} Model: ${statusActionModel?.model.id}`}
            </h3>
            <p className="text-xs text-slate-400">
              {archiveActionModel
                ? "Archiving permanently retires this model from new requests while preserving all past billing and job history."
                : `Are you sure you want to ${statusActionModel?.isEnabled ? "enable" : "disable"} this model for customer generation?`}
            </p>

            {modalError && (
              <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-800 text-rose-300 text-xs">
                {modalError}
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">
                Audit Reason *
              </label>
              <input
                type="text"
                placeholder="Reason for audit log..."
                value={statusReason}
                onChange={(e) => setStatusReason(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-200"
              />
            </div>

            <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-800">
              <button
                type="button"
                onClick={() => {
                  setStatusActionModel(null);
                  setArchiveActionModel(null);
                }}
                className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={modalLoading || !statusReason.trim()}
                onClick={archiveActionModel ? handleArchive : handleToggleStatus}
                className="px-3.5 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold disabled:opacity-50"
              >
                {modalLoading ? "Processing..." : "Confirm Action"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 7. SAFE DELETE MODAL (BLOCKS IF REFERENCED) */}
      {deleteActionModel && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-slate-950 border border-slate-800 rounded-2xl max-w-md w-full p-6 space-y-4 shadow-xl">
            <h3 className="text-base font-bold text-white">Delete Model: {deleteActionModel.model.id}</h3>

            {deleteActionModel.jobsCount > 0 ? (
              <div className="p-4 rounded-xl bg-rose-950/40 border border-rose-800/60 space-y-2">
                <div className="flex items-center gap-2 text-rose-300 font-semibold text-sm">
                  <span>⚠️ Permanent Deletion Blocked</span>
                </div>
                <p className="text-xs text-rose-200/90 leading-relaxed">
                  This model is referenced by <strong>{deleteActionModel.jobsCount}</strong> historical video generation job(s).
                  Deleting it would orphan past records and break download authorization.
                </p>
                <p className="text-xs text-slate-300 pt-1">
                  <strong>Recommended Action:</strong> Click <strong>Archive</strong> instead to retire the model from future customer generation while preserving full audit and job integrity.
                </p>
              </div>
            ) : (
              <p className="text-xs text-slate-400">
                This model has <strong>zero</strong> historical jobs. Permanent deletion will remove its configuration and record an audit log.
              </p>
            )}

            {modalError && (
              <div className="p-3 rounded-lg bg-rose-950/60 border border-rose-800 text-rose-300 text-xs">
                {modalError}
              </div>
            )}

            <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-800">
              <button
                type="button"
                onClick={() => setDeleteActionModel(null)}
                className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs font-semibold"
              >
                Close
              </button>

              {deleteActionModel.jobsCount > 0 ? (
                <button
                  type="button"
                  onClick={() => {
                    const m = deleteActionModel.model;
                    setDeleteActionModel(null);
                    setArchiveActionModel(m);
                  }}
                  className="px-3.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold"
                >
                  Archive Instead
                </button>
              ) : (
                <button
                  type="button"
                  disabled={modalLoading}
                  onClick={handleDelete}
                  className="px-3.5 py-1.5 rounded-lg bg-red-600 hover:bg-red-500 text-white text-xs font-semibold disabled:opacity-50"
                >
                  {modalLoading ? "Deleting..." : "Permanently Delete"}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
