"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  Crop,
  Download,
  Image as ImageIcon,
  ImagePlay,
  Layers,
  LayoutTemplate,
  Package,
  PenTool,
  SlidersHorizontal,
  Sparkles,
  Zap,
} from "lucide-react";
import type { NewYearTemplatePayload } from "./NewYear2026Banner";
import { SubFeatureSlider } from "../components/SubFeatureSlider";
import { AUTH_TOKEN_KEY, dispatchAuthChange } from "./useAuthSession";

export type ImageModelOption = {
  provider: string;
  model: string;
  name: string;
  tier_badge: string;
  description: string;
  supported_aspect_ratios: string[];
  supported_quality_tiers: string[];
  max_num_images: number;
  estimated_credits_by_tier: Record<string, number>;
  within_job_budget: boolean;
};

type ImageOptionsResponse = {
  models: ImageModelOption[];
  unavailable_models?: string[];
};

export type ImageJobResponse = {
  job_id: string;
  status: string;
  provider: string;
  model: string;
  prompt: string;
  aspect_ratio: string;
  quality_tier: string;
  num_images: number;
  width?: number | null;
  height?: number | null;
  charged_credits: number;
  image_urls: string[];
  latency_ms?: number | null;
  error?: string | null;
  created_at: string;
};

type ImagePreset = {
  id: string;
  label: string;
  model: string;
  aspectRatio: string;
  prompt: string;
};

const IMAGE_PRESETS: ImagePreset[] = [
  {
    id: "d2c-product-shot",
    label: "D2C Product Shot",
    model: "z-image-turbo",
    aspectRatio: "1:1",
    prompt:
      "Studio product photography of a matte amber glass serum bottle on dark travertine stone, warm golden rim lighting, crisp water droplets, ultra-clean commercial composition",
  },
  {
    id: "yt-thumbnail",
    label: "YouTube Thumbnail",
    model: "flux-schnell",
    aspectRatio: "16:9",
    prompt:
      "High-contrast cinematic sci-fi futuristic workspace with glowing violet holographic displays, dramatic depth of field, vibrant neon rim light, crisp 8k editorial photography",
  },
  {
    id: "brand-poster",
    label: "Brand Poster & Text",
    model: "recraft-v3",
    aspectRatio: "3:4",
    prompt:
      "Minimalist luxury coffee roastery poster with bold clean typography reading 'MIDNIGHT ROAST', matte obsidian background, gold foil accents, modern graphic design",
  },
  {
    id: "video-keyframe",
    label: "Cinematic Keyframe",
    model: "flux-dev",
    aspectRatio: "9:16",
    prompt:
      "Anamorphic film still of a lone traveler standing on a rain-soaked Tokyo neon rooftop at midnight, mist in the air, teal and magenta reflections, 35mm cinema lens",
  },
];

type ImageSubMode = "standard" | "product" | "logo" | "poster";

const IMAGE_SUB_MODES: Array<{
  id: ImageSubMode;
  label: string;
  icon: typeof ImageIcon;
  defaultRatio: string;
  styleHint: string;
  placeholder: string;
}> = [
  {
    id: "standard",
    label: "Text to Image",
    icon: ImageIcon,
    defaultRatio: "16:9",
    styleHint: "",
    placeholder: "Describe any scene, portrait, or concept in detail...",
  },
  {
    id: "product",
    label: "Product Shots",
    icon: Package,
    defaultRatio: "1:1",
    styleHint:
      "commercial studio product photography, clean podium lighting, sharp focus, ultra-crisp 8k advertising packshot",
    placeholder: "Describe your product, surface material, and lighting mood...",
  },
  {
    id: "logo",
    label: "Logo & Brand",
    icon: PenTool,
    defaultRatio: "1:1",
    styleHint:
      "minimalist vector brand logo design, clean geometric shapes, balanced negative space, crisp flat presentation",
    placeholder: "Describe your brand name, symbol idea, and color palette...",
  },
  {
    id: "poster",
    label: "Posters & Thumbnails",
    icon: LayoutTemplate,
    defaultRatio: "16:9",
    styleHint:
      "high-contrast viral thumbnail & editorial poster composition, bold focal subject, dramatic rim lighting, clean layout",
    placeholder: "Describe your YouTube thumbnail, event flyer, or campaign poster...",
  },
];

const INR_PER_CREDIT = 0.86;

async function readErrorMessage(response: Response): Promise<string> {
  const payload: unknown = await response.json().catch(() => null);
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim() !== "") {
      return detail;
    }
  }
  return `Request failed (${response.status}).`;
}

type ImageGeneratorPanelProps = {
  token: string;
  sessionCredits: number | null;
  externalTemplate?: NewYearTemplatePayload | null;
  onRequireAuth: (pendingSubmit: (accessToken: string) => Promise<void>) => void;
  onOpenUpgrade: () => void;
  onSessionExpired: () => void;
  onAnimateImage: (file: File, promptText: string) => void;
};

export default function ImageGeneratorPanel({
  token,
  sessionCredits,
  externalTemplate,
  onRequireAuth,
  onOpenUpgrade,
  onSessionExpired,
  onAnimateImage,
}: ImageGeneratorPanelProps) {
  const [options, setOptions] = useState<ImageModelOption[]>([]);
  const [optionsError, setOptionsError] = useState("");
  const [optionsLoading, setOptionsLoading] = useState(true);

  const [prompt, setPrompt] = useState("");
  const [selectedModel, setSelectedModel] = useState("flux-schnell");
  const [aspectRatio, setAspectRatio] = useState("1:1");
  const [qualityTier, setQualityTier] = useState<"standard" | "hd">("standard");
  const [numImages, setNumImages] = useState<number>(1);
  const [activePreset, setActivePreset] = useState<string | null>(null);
  const [imageSubMode, setImageSubMode] = useState<ImageSubMode>("standard");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [job, setJob] = useState<ImageJobResponse | null>(null);
  const [previewBlobs, setPreviewBlobs] = useState<
    Array<{ url: string; blob: Blob; filename: string }>
  >([]);
  const blobUrlsRef = useRef<string[]>([]);

  useEffect(() => {
    if (!externalTemplate || externalTemplate.tab !== "image-gen") return;
    const timer = window.setTimeout(() => {
      if (externalTemplate.prompt) setPrompt(externalTemplate.prompt);
      if (externalTemplate.model) setSelectedModel(externalTemplate.model);
      if (externalTemplate.aspectRatio) setAspectRatio(externalTemplate.aspectRatio);
      setActivePreset(null);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [externalTemplate]);

  useEffect(() => {
    return () => {
      for (const url of blobUrlsRef.current) {
        URL.revokeObjectURL(url);
      }
    };
  }, []);

  function replacePreviewBlobs(
    next: Array<{ url: string; blob: Blob; filename: string }>,
  ) {
    for (const url of blobUrlsRef.current) {
      URL.revokeObjectURL(url);
    }
    blobUrlsRef.current = next.map((item) => item.url);
    setPreviewBlobs(next);
  }

  useEffect(() => {
    let active = true;
    async function loadOptions() {
      setOptionsLoading(true);
      setOptionsError("");
      try {
        const params = new URLSearchParams({
          aspect_ratio: aspectRatio,
          num_images: String(numImages),
        });
        const response = await fetch(`/api/v1/images/options?${params.toString()}`);
        if (!response.ok) {
          throw new Error(await readErrorMessage(response));
        }
        const data = (await response.json()) as ImageOptionsResponse;
        if (!active) return;
        const models = data.models ?? [];
        setOptions(models);
        if (models.length > 0 && !models.some((m) => m.model === selectedModel)) {
          setSelectedModel(models[0].model);
        }
      } catch (err) {
        if (!active) return;
        setOptionsError(
          err instanceof Error
            ? err.message
            : "Could not load image generation models.",
        );
      } finally {
        if (active) setOptionsLoading(false);
      }
    }
    void loadOptions();
    return () => {
      active = false;
    };
  }, [aspectRatio, numImages, selectedModel]);

  const selectedOption =
    options.find((opt) => opt.model === selectedModel) ?? options[0] ?? null;

  const effectiveTier =
    selectedOption &&
    selectedOption.supported_quality_tiers.includes(qualityTier)
      ? qualityTier
      : selectedOption?.supported_quality_tiers[0] ?? "standard";

  const estimatedCredits =
    selectedOption?.estimated_credits_by_tier?.[effectiveTier];

  const hasInsufficientCredits =
    Boolean(token) &&
    sessionCredits !== null &&
    estimatedCredits !== undefined &&
    sessionCredits < estimatedCredits;

  const creditShortfall =
    hasInsufficientCredits && sessionCredits !== null && estimatedCredits !== undefined
      ? estimatedCredits - sessionCredits
      : 0;

  function applyPreset(preset: ImagePreset) {
    setActivePreset(preset.id);
    setPrompt(preset.prompt);
    setAspectRatio(preset.aspectRatio);
    if (options.some((opt) => opt.model === preset.model)) {
      setSelectedModel(preset.model);
    }
  }

  async function submitImageGeneration(accessToken: string) {
    if (!selectedOption) {
      setError("No image generation models are currently available.");
      return;
    }
    if (!prompt.trim()) {
      setError("Enter a prompt describing the image you want to create.");
      return;
    }

    setLoading(true);
    setError("");
    replacePreviewBlobs([]);

    try {
      const idempotencyKey =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `img-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

      const activeModeMeta = IMAGE_SUB_MODES.find((m) => m.id === imageSubMode);
      const effectivePrompt =
        activeModeMeta && activeModeMeta.styleHint
          ? `${prompt.trim()}, ${activeModeMeta.styleHint}`
          : prompt.trim();

      const response = await fetch("/api/v1/images", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify({
          prompt: effectivePrompt,
          model: selectedOption.model,
          aspect_ratio: aspectRatio,
          quality_tier: effectiveTier,
          num_images: numImages,
        }),
      });

      if (!response.ok) {
        if (response.status === 401) {
          window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
          onSessionExpired();
        }
        const errorText = await readErrorMessage(response);
        if (
          errorText.toLowerCase().includes("insufficient credit") ||
          (response.status === 400 && errorText.toLowerCase().includes("credit"))
        ) {
          onOpenUpgrade();
        }
        throw new Error(errorText);
      }

      const createdJob = (await response.json()) as ImageJobResponse;
      setJob(createdJob);
      dispatchAuthChange();

      // Fetch authenticated image files as object URLs for preview, download & I2V handoff
      const fetched: Array<{ url: string; blob: Blob; filename: string }> = [];
      for (let i = 0; i < createdJob.image_urls.length; i += 1) {
        const fileRes = await fetch(createdJob.image_urls[i], {
          headers: { Authorization: `Bearer ${accessToken}` },
        });
        if (fileRes.ok) {
          const blob = await fileRes.blob();
          const url = URL.createObjectURL(blob);
          const ext = blob.type.includes("jpeg")
            ? "jpg"
            : blob.type.includes("webp")
              ? "webp"
              : "png";
          fetched.push({
            url,
            blob,
            filename: `trelon-image-${createdJob.job_id}-${i + 1}.${ext}`,
          });
        }
      }
      replacePreviewBlobs(fetched);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Image generation failed.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!prompt.trim()) {
      setError("Enter a prompt describing the image you want to create.");
      return;
    }
    if (!token) {
      onRequireAuth(submitImageGeneration);
      return;
    }
    if (hasInsufficientCredits) {
      onOpenUpgrade();
      return;
    }
    await submitImageGeneration(token);
  }

  return (
    <div className="space-y-4">
      {/* Image Sub-Modes (desktop slider, hidden on mobile) + Quick Presets */}
      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
        <SubFeatureSlider ariaLabel="Image generation mode">
          {IMAGE_SUB_MODES.map(({ id, label, icon: Icon, defaultRatio }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={imageSubMode === id}
              onClick={() => {
                setImageSubMode(id);
                const preferredModel =
                  id === "logo" || id === "poster"
                    ? "recraft-v3"
                    : id === "product"
                      ? "z-image-turbo"
                      : "flux-schnell";
                const nextModelOpt =
                  options.find((opt) => opt.model === preferredModel) ??
                  selectedOption;
                if (nextModelOpt && nextModelOpt.model !== selectedModel) {
                  setSelectedModel(nextModelOpt.model);
                }
                if (
                  nextModelOpt?.supported_aspect_ratios.includes(defaultRatio)
                ) {
                  setAspectRatio(defaultRatio);
                }
              }}
              className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                imageSubMode === id
                  ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Icon className="h-3 w-3 shrink-0" />
              <span>{label}</span>
            </button>
          ))}
        </SubFeatureSlider>

        <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 no-scrollbar">
          <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Quick Picks:
          </span>
          {IMAGE_PRESETS.map((preset) => {
            const isSelected = activePreset === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => applyPreset(preset)}
                className={`shrink-0 whitespace-nowrap rounded-full border px-3 py-1 text-[11px] font-semibold transition ${
                  isSelected
                    ? "border-violet-400/70 bg-violet-600/25 text-white shadow-sm shadow-violet-950/50"
                    : "border-white/10 bg-[#070b16] text-slate-300 hover:border-violet-500/40 hover:text-white"
                }`}
              >
                {preset.label}
              </button>
            );
          })}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        {/* Prompt Input */}
        <div className="rounded-2xl border border-white/10 bg-[#070b16] p-3 transition focus-within:border-violet-500/70">
          <div className="flex items-center justify-between mb-1.5">
            <label
              htmlFor="image-prompt"
              className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400"
            >
              <ImageIcon className="h-3.5 w-3.5 text-violet-400" />
              <span>Image Prompt</span>
            </label>
            <span className="text-[11px] text-slate-500">
              {prompt.length}/2000
            </span>
          </div>
          <textarea
            id="image-prompt"
            rows={3}
            maxLength={2000}
            value={prompt}
            onChange={(event) => {
              setPrompt(event.target.value);
              setActivePreset(null);
            }}
            placeholder="Describe the image you want to create — subject, lighting, camera angle, style, or text on poster..."
            className="w-full resize-none bg-transparent text-base sm:text-sm text-white placeholder-slate-400 outline-none leading-relaxed"
          />
        </div>

        {/* Controls Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {/* Model Selector */}
          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
            <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <SlidersHorizontal className="h-3 w-3 text-violet-400" />
              <span>Model</span>
            </div>
            <select
              id="image-model"
              value={selectedOption?.model ?? ""}
              onChange={(event) => setSelectedModel(event.target.value)}
              disabled={optionsLoading || options.length === 0}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none"
            >
              {options.map((opt) => {
                const tier = opt.supported_quality_tiers.includes(qualityTier)
                  ? qualityTier
                  : opt.supported_quality_tiers[0];
                const cr = opt.estimated_credits_by_tier[tier];
                return (
                  <option
                    key={opt.model}
                    value={opt.model}
                    className="bg-[#0c1527] text-white"
                  >
                    {opt.name} ({opt.tier_badge}) — {cr} cr
                  </option>
                );
              })}
              {!selectedOption && (
                <option value="" className="bg-[#0c1527]">
                  {optionsLoading ? "Loading models..." : "Unavailable"}
                </option>
              )}
            </select>
          </div>

          {/* Aspect Ratio */}
          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
            <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <Crop className="h-3 w-3 text-violet-400" />
              <span>Aspect Ratio</span>
            </div>
            <select
              id="image-aspect"
              value={aspectRatio}
              onChange={(event) => setAspectRatio(event.target.value)}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none"
            >
              {(selectedOption?.supported_aspect_ratios ?? [
                "1:1",
                "16:9",
                "9:16",
                "4:3",
                "3:4",
              ]).map((ratio) => (
                <option
                  key={ratio}
                  value={ratio}
                  className="bg-[#0c1527] text-white"
                >
                  {ratio}
                </option>
              ))}
            </select>
          </div>

          {/* Quality Tier */}
          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
            <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <Zap className="h-3 w-3 text-amber-400" />
              <span>Resolution Tier</span>
            </div>
            <select
              id="image-quality"
              value={effectiveTier}
              onChange={(event) =>
                setQualityTier(event.target.value as "standard" | "hd")
              }
              disabled={(selectedOption?.supported_quality_tiers.length ?? 0) <= 1}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none disabled:opacity-70"
            >
              {(selectedOption?.supported_quality_tiers ?? ["standard"]).map(
                (tier) => (
                  <option
                    key={tier}
                    value={tier}
                    className="bg-[#0c1527] text-white"
                  >
                    {tier === "hd" ? "HD (2 MP)" : "Standard (1 MP)"}
                  </option>
                ),
              )}
            </select>
          </div>

          {/* Image Count */}
          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
            <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <Layers className="h-3 w-3 text-violet-400" />
              <span>Outputs</span>
            </div>
            <select
              id="image-count"
              value={numImages}
              onChange={(event) => setNumImages(Number(event.target.value))}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none"
            >
              {[1, 2, 4].map((count) => (
                <option
                  key={count}
                  value={count}
                  className="bg-[#0c1527] text-white"
                >
                  {count} {count === 1 ? "Image" : "Images"}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Selected Model Description */}
        {selectedOption && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-slate-300">
            <span>
              <strong className="text-violet-300">{selectedOption.name}:</strong>{" "}
              {selectedOption.description}
            </span>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-300">
              {selectedOption.tier_badge}
            </span>
          </div>
        )}

        {/* Generate CTA */}
        <div className="flex justify-center">
          <button
            type="submit"
            disabled={
              loading ||
              !selectedOption ||
              estimatedCredits === undefined ||
              !selectedOption.within_job_budget
            }
            className="w-full max-w-md flex items-center justify-center gap-2.5 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] py-3.5 px-8 text-sm sm:text-base font-bold text-white shadow-xl shadow-purple-900/60 transition hover:brightness-110 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? (
              <>
                <div className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                <span>Generating Image{numImages > 1 ? "s" : ""}...</span>
              </>
            ) : hasInsufficientCredits ? (
              <span>✦ Insufficient Credits (+{creditShortfall} needed)</span>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                <span>
                  Generate {numImages > 1 ? `${numImages} Images` : "Image"}
                </span>
              </>
            )}
          </button>
        </div>

        {/* Footer Cost Strip */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.08] pt-3 text-xs text-slate-300">
          <div className="flex items-center gap-1.5">
            <span className="text-slate-400">Estimated cost:</span>
            <strong className="font-semibold text-violet-400">
              {estimatedCredits === undefined
                ? "Unavailable"
                : `${estimatedCredits} ${estimatedCredits === 1 ? "Credit" : "Credits"}`}
            </strong>
            {estimatedCredits !== undefined && (
              <span className="text-[11px] font-medium text-emerald-300/90">
                (~₹{Math.max(1, Math.round(estimatedCredits * INR_PER_CREDIT))})
              </span>
            )}
          </div>
          <span className="text-[11px] text-slate-400">
            Instant generation · Auto-refund on failure
          </span>
        </div>

        {optionsError && (
          <p role="alert" className="text-xs text-red-300">
            {optionsError}
          </p>
        )}
        {error && (
          <p role="alert" className="text-xs text-red-300">
            {error}
          </p>
        )}
      </form>

      {/* Generated Image Results */}
      {previewBlobs.length > 0 && job && (
        <div className="rounded-2xl border border-white/10 bg-[#070e1c] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
              Generated {previewBlobs.length > 1 ? `Images (${previewBlobs.length})` : "Image"}
            </span>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
              {job.charged_credits} {job.charged_credits === 1 ? "credit" : "credits"} ·{" "}
              {job.width && job.height ? `${job.width}×${job.height}` : job.aspect_ratio}
              {job.latency_ms ? ` · ${(job.latency_ms / 1000).toFixed(1)}s` : ""}
            </span>
          </div>

          <div
            className={`grid gap-3 ${
              previewBlobs.length === 1
                ? "grid-cols-1"
                : "grid-cols-1 sm:grid-cols-2"
            }`}
          >
            {previewBlobs.map((item, idx) => (
              <div
                key={item.filename}
                className="overflow-hidden rounded-2xl border border-white/10 bg-black/40"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={item.url}
                  alt={`Generated image ${idx + 1} for ${job.prompt}`}
                  className="max-h-[420px] w-full object-contain bg-black"
                />
                <div className="flex flex-wrap items-center gap-2 p-2.5 border-t border-white/[0.08]">
                  <a
                    href={item.url}
                    download={item.filename}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow transition hover:brightness-110"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Download</span>
                  </a>
                  <button
                    type="button"
                    onClick={() => {
                      const file = new File([item.blob], item.filename, {
                        type: item.blob.type || "image/png",
                      });
                      onAnimateImage(file, job.prompt);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-violet-500/40 bg-violet-600/20 px-3.5 py-2 text-xs font-semibold text-violet-200 transition hover:bg-violet-600 hover:text-white"
                  >
                    <ImagePlay className="h-3.5 w-3.5" />
                    <span>Animate in Image-to-Video →</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
