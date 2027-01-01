"use client";

import {
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  Video,
  ImagePlay,
  Image as ImageIcon,
  AudioLines,
  UserRound,
  Paperclip,
  RefreshCw,
  Sparkles,
  SlidersHorizontal,
  Camera,
  Zap,
  Download,
  X,
  Info,
  Clock,
  Crop,
  FileText,
  Package,
  Clapperboard,
} from "lucide-react";
import AuthCard from "./AuthCard";
import AudioGeneratorPanel from "./AudioGeneratorPanel";
import AvatarGeneratorPanel from "./AvatarGeneratorPanel";
import ImageGeneratorPanel from "./ImageGeneratorPanel";
import {
  DirectorControls,
  composeDirectedPrompt,
  type DirectorSelection,
} from "../components/DirectorControls";
import ScriptGeneratorPanel from "./ScriptGeneratorPanel";
import { SubFeatureSlider } from "../components/SubFeatureSlider";
import type { NewYearTemplatePayload } from "./NewYear2026Banner";
import UpgradeModal from "./UpgradeModal";
import {
  AUTH_TOKEN_KEY,
  AUTH_CHANGE_EVENT,
  dispatchAuthChange,
  useAuthSession,
} from "./useAuthSession";

export type VideoMode = "text-to-video" | "image-to-video";
export type VideoSubMode =
  | "text-to-video"
  | "image-to-video"
  | "product-ad"
  | "script-to-video";
export type StudioTab =
  | "text-to-video"
  | "image-to-video"
  | "image-gen"
  | "audio-gen"
  | "avatar-video"
  | "script-gen";

export type VideoOption = {
  mode: VideoMode;
  provider: string;
  model: string;
  name: string;
  durations_seconds: number[];
  estimated_credits_by_duration?: Record<string, number | string>;
  supported_resolutions?: string[];
  supported_aspect_ratios?: string[];
  supports_audio?: boolean;
  within_job_budget?: boolean;
};

export type VideoJob = {
  job_id: string;
  status: "queued" | "processing" | "completed" | "failed" | "cancelled";
  provider: string;
  model: string;
  charged_credits?: number;
  error?: string | null;
  latency_ms?: number | null;
};

type VideoOptionsResponse = {
  models: VideoOption[];
};

export const ACTIVE_JOB_ID_KEY = "prismxp_active_job_id";
const MAX_IMAGE_SIZE = 10 * 1024 * 1024;
const ACCEPTED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
const NO_AVAILABLE_MODELS_MESSAGE =
  "No models are available for this creation type right now. Please try another creation type.";
const OPTIONS_LOAD_ERROR_MESSAGE =
  "We couldn't load available models. Please try again in a moment.";

function getEstimate(
  estimates: Record<string, number | string> | undefined,
  durationSeconds: number,
): number | undefined {
  const estimate = estimates?.[String(durationSeconds)];
  if (typeof estimate === "number") {
    return Number.isFinite(estimate) && estimate >= 0 ? estimate : undefined;
  }
  if (typeof estimate === "string" && estimate.trim() !== "") {
    const parsed = Number(estimate);
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : undefined;
  }
  return undefined;
}

async function readError(response: Response): Promise<string> {
  const payload: unknown = await response.json().catch(() => null);
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim() !== "") {
      return detail;
    }
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item: unknown) => {
          if (typeof item === "string") return item;
          if (item && typeof item === "object") {
            const entry = item as Record<string, unknown>;
            if (typeof entry.msg === "string" && entry.msg.trim() !== "") {
              const loc = Array.isArray(entry.loc)
                ? entry.loc.filter((part) => part !== "body").join(".")
                : "";
              return loc ? `${loc}: ${entry.msg}` : entry.msg;
            }
          }
          return null;
        })
        .filter((msg): msg is string => Boolean(msg));
      if (messages.length > 0) {
        return messages.join("; ");
      }
    }
  }
  return `Request failed (${response.status}).`;
}

const INR_PER_CREDIT = 0.86;

type PersonaPreset = {
  id: string;
  label: string;
  mode: "text-to-video" | "image-to-video";
  aspectRatio: "9:16" | "1:1" | "16:9";
  qualityTier: "draft" | "hd";
  highlightBrandTools?: boolean;
  prompt: string;
};

const PERSONA_PRESETS: PersonaPreset[] = [
  {
    id: "d2c-product",
    label: "D2C Product Ad",
    mode: "image-to-video",
    aspectRatio: "9:16",
    qualityTier: "draft",
    highlightBrandTools: true,
    prompt:
      "Cinematic studio shot of a luxury skincare serum bottle on wet marble with golden morning sunlight, slow camera push-in, crisp droplets, clean space for brand logo",
  },
  {
    id: "reels-shorts",
    label: "Reels & YT Shorts",
    mode: "text-to-video",
    aspectRatio: "9:16",
    qualityTier: "draft",
    prompt:
      "High-energy vertical Reels hook: dynamic macro close-up of freshly roasted artisan coffee pouring into a glass with dramatic steam and warm cafe bokeh, fast rhythmic cut",
  },
  {
    id: "festive-promo",
    label: "Festive & Local Promo",
    mode: "text-to-video",
    aspectRatio: "9:16",
    qualityTier: "draft",
    prompt:
      "Vibrant Indian festive retail promo: glowing brass diyas, marigold petals falling in slow motion over a luxury gift hamper, warm golden bokeh lights, celebratory commercial aesthetic",
  },
  {
    id: "agency-draft",
    label: "Agency Batch Draft",
    mode: "text-to-video",
    aspectRatio: "9:16",
    qualityTier: "draft",
    prompt:
      "Clean commercial ad variation: modern electric scooter gliding smoothly through a sunlit urban avenue at dusk, sleek reflections, crisp tracking shot, ad-ready framing",
  },
];

function getMinOptionCredits(option: VideoOption): number {
  const values = Object.values(option.estimated_credits_by_duration ?? {}).filter(
    (v): v is number => typeof v === "number" && Number.isFinite(v),
  );
  return values.length > 0 ? Math.min(...values) : Number.POSITIVE_INFINITY;
}

function pickDefaultOptionForTab(
  tab: StudioTab,
  allOptions: VideoOption[],
): VideoOption | undefined {
  if (tab === "avatar-video") {
    return (
      allOptions.find((o) => o.model.toLowerCase().includes("heygen")) ??
      allOptions.find((o) => o.mode === "text-to-video") ??
      allOptions[0]
    );
  }
  const targetMode: VideoMode = tab === "image-to-video" ? "image-to-video" : "text-to-video";
  const modeOptions = allOptions.filter((o) => o.mode === targetMode);
  if (modeOptions.length === 0) return allOptions[0];

  // Exclude avatar-only models (e.g. heygen) from default T2V/I2V selection when fast/standard models exist.
  const nonAvatar = modeOptions.filter((o) => !o.model.toLowerCase().includes("heygen"));
  const pool = nonAvatar.length > 0 ? nonAvatar : modeOptions;

  return [...pool].sort((a, b) => getMinOptionCredits(a) - getMinOptionCredits(b))[0];
}

function pickPreferredAspectRatio(supported: string[] | undefined, preferred = "9:16"): string {
  if (!supported || supported.length === 0) return "";
  if (supported.includes(preferred)) return preferred;
  if (supported.includes("9:16")) return "9:16";
  return supported[0];
}

function pickResolutionForTier(
  supported: string[] | undefined,
  tier: "draft" | "hd",
): string {
  if (!supported || supported.length === 0) return "";
  if (tier === "draft") {
    return supported.find((r) => r.toLowerCase().includes("480")) ?? supported[0];
  }
  return (
    supported.find((r) => r.toLowerCase().includes("720")) ??
    supported.find((r) => r.toLowerCase().includes("1080")) ??
    supported[supported.length - 1]
  );
}

const T2V_RUNNING_PROMPTS = [
  "Cinematic studio shot of a luxury skincare serum bottle on wet marble with golden morning sunlight, slow camera push-in",
  "Midnight 2027 golden fireworks bursting over a glowing city skyline, floating lanterns, 9:16 cinema reel",
  "Slow-motion espresso pour into a crystal glass with rising steam on a warm sunlit cafe table",
  "Futuristic electric hypercar gliding down a neon-lit highway at dusk, low tracking camera shot",
] as const;

const I2V_RUNNING_PROMPTS = [
  "Slow cinematic camera push-in with subtle golden light particles drifting across the product",
  "Gentle parallax zoom with soft wind motion, warm studio rim lighting, and crisp depth of field",
  "Smooth 360-degree turntable reveal with shimmering highlights and floating bokeh",
] as const;

export default function VideoGenerator() {
  const [mode, setMode] = useState<VideoMode>("text-to-video");
  const [videoSubMode, setVideoSubMode] = useState<VideoSubMode>("text-to-video");
  const [cameraMotion, setCameraMotion] = useState<string>("Slow Push-In");
  const [lightingStyle, setLightingStyle] = useState<string>("Studio Softbox");
  const [activeTab, setActiveTab] = useState<StudioTab>("image-gen");
  const [options, setOptions] = useState<VideoOption[]>([]);
  const [selectedModel, setSelectedModel] = useState("");
  const [turboMode, setTurboMode] = useState(true);
  const [optionsError, setOptionsError] = useState("");
  const [prompt, setPrompt] = useState("");
  const [typedPlaceholder, setTypedPlaceholder] = useState("");
  const [runningPromptIdx, setRunningPromptIdx] = useState(0);
  const [directorSelection, setDirectorSelection] = useState<DirectorSelection>({
    cameraId: null,
    vfxId: null,
    lookId: null,
  });
  const [extendingScene, setExtendingScene] = useState(false);
  const [extendNotice, setExtendNotice] = useState("");
  const resultVideoRef = useRef<HTMLVideoElement | null>(null);
  const [image, setImage] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState(
    "https://images.unsplash.com/photo-1558981806-ec527fa84c39?auto=format&fit=crop&w=400&q=80",
  );
  const [brandLogoFile, setBrandLogoFile] = useState<File | null>(null);
  const [brandLogoPreview, setBrandLogoPreview] = useState("");
  const [brandLogoId, setBrandLogoId] = useState("");
  const [brandLogoPosition, setBrandLogoPosition] = useState<
    "top-right" | "top-left" | "bottom-right" | "bottom-left"
  >("top-right");
  const [duration, setDuration] = useState(5);
  const [resolution, setResolution] = useState("480p");
  const [qualityTier, setQualityTier] = useState<"draft" | "hd">("draft");
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [activePersona, setActivePersona] = useState<string>("");
  const [highlightBrandTools, setHighlightBrandTools] = useState(false);
  const [generateAudio, setGenerateAudio] = useState(false);
  const [token, setToken] = useState("");
  const [authDialogOpen, setAuthDialogOpen] = useState(false);
  const [authMessage, setAuthMessage] = useState("");
  const [upgradeModalOpen, setUpgradeModalOpen] = useState(false);
  const [lowBalanceDismissed, setLowBalanceDismissed] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [job, setJob] = useState<VideoJob | null>(null);
  const [downloadUrl, setDownloadUrl] = useState("");
  const [downloadLoading, setDownloadLoading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [infoTooltip, setInfoTooltip] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const logoInput = useRef<HTMLInputElement>(null);
  const chargedCredits = useRef<number | undefined>(undefined);
  const prepareDownloadRef = useRef<(targetJobId?: string) => Promise<void>>(async () => {});
  const pendingImageSubmitRef = useRef<((accessToken: string) => Promise<void>) | null>(null);
  const [externalTemplate, setExternalTemplate] = useState<NewYearTemplatePayload | null>(null);

  // Auto-completing running typewriter prompt placeholder when prompt input is empty
  useEffect(() => {
    if (prompt.length > 0) return;
    const pool = mode === "image-to-video" ? I2V_RUNNING_PROMPTS : T2V_RUNNING_PROMPTS;
    let promptIdx = 0;
    let charIdx = 0;
    let deleting = false;
    let timerId = 0;

    const step = () => {
      const fullText = pool[promptIdx];
      if (!deleting) {
        charIdx += 1;
        setTypedPlaceholder(fullText.slice(0, charIdx));
        if (charIdx >= fullText.length) {
          deleting = true;
          timerId = window.setTimeout(step, 2000);
          return;
        }
        timerId = window.setTimeout(step, 34);
      } else {
        charIdx -= 2;
        if (charIdx <= 0) {
          charIdx = 0;
          deleting = false;
          promptIdx = (promptIdx + 1) % pool.length;
          setRunningPromptIdx(promptIdx);
          setTypedPlaceholder("");
          timerId = window.setTimeout(step, 320);
          return;
        }
        setTypedPlaceholder(fullText.slice(0, charIdx));
        timerId = window.setTimeout(step, 16);
      }
    };

    timerId = window.setTimeout(step, 250);
    return () => window.clearTimeout(timerId);
  }, [prompt.length, mode]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    function onApplyTemplate(event: Event) {
      const custom = event as CustomEvent<NewYearTemplatePayload>;
      const payload = custom.detail;
      if (!payload || !payload.tab) return;
      setExternalTemplate({ ...payload });
      setActiveTab(payload.tab);
      setError("");
      if (payload.tab === "text-to-video" || payload.tab === "image-to-video") {
        setMode(payload.tab);
        if (payload.prompt) setPrompt(payload.prompt);
        if (payload.aspectRatio) setAspectRatio(payload.aspectRatio);
        if (payload.model) setSelectedModel(payload.model);
      }
    }
    window.addEventListener("prismxp:apply-template", onApplyTemplate);
    return () => {
      window.removeEventListener("prismxp:apply-template", onApplyTemplate);
    };
  }, []);

  function updateDownloadUrl(newUrl: string) {
    setDownloadUrl((previous) => {
      if (previous && previous !== newUrl) {
        URL.revokeObjectURL(previous);
      }
      return newUrl;
    });
  }

  const availableOptions = options.filter((option) => option.mode === mode);
  const selectedOption =
    availableOptions.find((option) => option.model === selectedModel) ??
    availableOptions[0];
  const estimatedCredits = getEstimate(
    selectedOption?.estimated_credits_by_duration,
    duration,
  );
  const supportedResolutions = selectedOption?.supported_resolutions ?? [];
  const supportedAspectRatios = selectedOption?.supported_aspect_ratios ?? [];
  const withinJobBudget = selectedOption?.within_job_budget === true;
  const jobId = job?.job_id;
  const jobStatus = job?.status;

  const {
    token: sessionToken,
    credits: sessionCredits,
    isValidated: isSessionValidated,
  } = useAuthSession();

  const hasInsufficientCredits = Boolean(
    sessionToken &&
      isSessionValidated &&
      sessionCredits !== null &&
      estimatedCredits !== undefined &&
      sessionCredits < estimatedCredits,
  );

  const creditShortfall =
    sessionCredits !== null &&
    estimatedCredits !== undefined &&
    sessionCredits < estimatedCredits
      ? estimatedCredits - sessionCredits
      : 0;

  const isLowBalance = Boolean(
    sessionToken &&
      isSessionValidated &&
      sessionCredits !== null &&
      sessionCredits > 0 &&
      sessionCredits <= 15 &&
      !hasInsufficientCredits &&
      !lowBalanceDismissed,
  );

  // Listen for custom set-prompt events from Quick Start or Templates
  const handleModeSelectRef = useRef(handleModeSelect);
  handleModeSelectRef.current = handleModeSelect;

  useEffect(() => {
    function onSetPrompt(event: Event) {
      const custom = event as CustomEvent<{
        prompt?: string;
        mode?: VideoMode;
        aspectRatio?: string;
      }>;
      if (custom.detail?.prompt) {
        setPrompt(custom.detail.prompt);
      }
      if (custom.detail?.mode && (custom.detail.mode === "text-to-video" || custom.detail.mode === "image-to-video")) {
        handleModeSelectRef.current(custom.detail.mode);
      }
      if (custom.detail?.aspectRatio) {
        setAspectRatio(custom.detail.aspectRatio);
      }
      const promptEl = document.getElementById("video-prompt");
      if (promptEl) {
        promptEl.focus();
      }
    }
    function onSetMode(event: Event) {
      const custom = event as CustomEvent<{ mode?: StudioTab }>;
      if (custom.detail?.mode) {
        handleModeSelectRef.current(custom.detail.mode);
      }
    }
    window.addEventListener("prismxp:set-prompt", onSetPrompt);
    window.addEventListener("prismxp:set-mode", onSetMode);
    return () => {
      window.removeEventListener("prismxp:set-prompt", onSetPrompt);
      window.removeEventListener("prismxp:set-mode", onSetMode);
    };
  }, []);

  useEffect(() => {
    function onAuthChange() {
      const currentToken = window.sessionStorage.getItem(AUTH_TOKEN_KEY) ?? "";
      setToken(currentToken);
      if (!currentToken) {
        setJob(null);
        updateDownloadUrl("");
        if (typeof window !== "undefined") {
          window.sessionStorage.removeItem(ACTIVE_JOB_ID_KEY);
        }
      }
    }
    window.addEventListener(AUTH_CHANGE_EVENT, onAuthChange);
    return () => {
      window.removeEventListener(AUTH_CHANGE_EVENT, onAuthChange);
    };
  }, []);

  useEffect(() => {
    if (!token || job) {
      return;
    }

    const savedJobId =
      typeof window !== "undefined"
        ? (window.sessionStorage.getItem(ACTIVE_JOB_ID_KEY) ||
           new URLSearchParams(window.location.search).get("job_id"))
        : null;

    if (!savedJobId) {
      return;
    }

    let cancelled = false;

    async function restoreJob() {
      try {
        const response = await fetch(`/api/v1/videos/${savedJobId}`, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
        });

        if (!response.ok) {
          if (response.status === 401) {
            window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
            setToken("");
          }
          if (typeof window !== "undefined") {
            window.sessionStorage.removeItem(ACTIVE_JOB_ID_KEY);
          }
          if (!cancelled) {
            setError(
              response.status === 404
                ? "Previous video job was not found."
                : await readError(response),
            );
          }
          return;
        }

        const restoredJob = (await response.json()) as VideoJob;
        if (!cancelled) {
          if (typeof window !== "undefined") {
            window.sessionStorage.setItem(ACTIVE_JOB_ID_KEY, restoredJob.job_id);
          }
          setJob(restoredJob);
          if (restoredJob.status === "completed") {
            void prepareDownloadRef.current(restoredJob.job_id);
          }
        }
      } catch (reason) {
        if (!cancelled) {
          if (typeof window !== "undefined") {
            window.sessionStorage.removeItem(ACTIVE_JOB_ID_KEY);
          }
          setError(
            reason instanceof Error
              ? reason.message
              : "Could not restore previous video job.",
          );
        }
      }
    }

    void restoreJob();

    return () => {
      cancelled = true;
    };
  }, [token, job]);

  useEffect(() => {
    queueMicrotask(() => {
      setToken(window.sessionStorage.getItem(AUTH_TOKEN_KEY) ?? "");
    });
    const query = new URLSearchParams({
      generation_mode: mode,
      duration_seconds: String(duration),
      resolution,
      aspect_ratio: aspectRatio,
      generate_audio: String(generateAudio),
    });
    void fetch(`/api/v1/videos/options?${query.toString()}`, { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(await readError(response));
        }
        return (await response.json()) as VideoOptionsResponse;
      })
      .then((data) => {
        setOptionsError("");
        setOptions(data.models);
        setSelectedModel((current) => {
          const currentAvailable = data.models.filter((option) => option.mode === mode);
          const preferredDefault = pickDefaultOptionForTab(activeTab, data.models);
          const nextModel = currentAvailable.some((option) => option.model === current)
            ? current
            : (preferredDefault?.model ?? currentAvailable[0]?.model ?? data.models[0]?.model ?? "");

          const currentOption =
            currentAvailable.find((option) => option.model === nextModel) ??
            preferredDefault ??
            currentAvailable[0];

          if (currentOption) {
            setDuration((prev) =>
              currentOption.durations_seconds.includes(prev)
                ? prev
                : currentOption.durations_seconds[0],
            );
            if (
              currentOption.supported_resolutions &&
              currentOption.supported_resolutions.length > 0
            ) {
              setResolution((prev) =>
                currentOption.supported_resolutions!.includes(prev)
                  ? prev
                  : pickResolutionForTier(currentOption.supported_resolutions, qualityTier),
              );
            } else {
              setResolution("");
            }
            if (
              currentOption.supported_aspect_ratios &&
              currentOption.supported_aspect_ratios.length > 0
            ) {
              setAspectRatio((prev) =>
                currentOption.supported_aspect_ratios!.includes(prev)
                  ? prev
                  : pickPreferredAspectRatio(currentOption.supported_aspect_ratios, "9:16"),
              );
            } else {
              setAspectRatio("");
            }
            if (currentOption.supports_audio !== true) {
              setGenerateAudio(false);
            }
          }
          return nextModel;
        });
      })
      .catch(() => {
        setOptionsError(OPTIONS_LOAD_ERROR_MESSAGE);
      });
  }, [duration, resolution, aspectRatio, generateAudio, mode, activeTab, qualityTier]);

  useEffect(() => {
    return () => {
      if (downloadUrl) URL.revokeObjectURL(downloadUrl);
    };
  }, [downloadUrl]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  useEffect(() => {
    if (
      !jobId ||
      !token ||
      jobStatus === "completed" ||
      jobStatus === "failed" ||
      jobStatus === "cancelled"
    ) {
      return;
    }

    let stopped = false;
    let timeout: number | undefined;
    const poll = async () => {
      try {
        const response = await fetch(`/api/v1/videos/${jobId}`, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
        });
        if (!response.ok) {
          if (response.status === 401) {
            window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
            setToken("");
          }
          throw new Error(await readError(response));
        }
        const nextJob = (await response.json()) as VideoJob;
        if (!stopped) {
          setJob({
            ...nextJob,
            charged_credits: chargedCredits.current,
          });
          if (nextJob.status === "queued" || nextJob.status === "processing") {
            timeout = window.setTimeout(() => void poll(), 2000);
          } else if (nextJob.status === "completed") {
            void prepareDownloadRef.current(nextJob.job_id);
          }
        }
      } catch (reason) {
        if (!stopped) {
          setError(
            reason instanceof Error
              ? reason.message
              : "Could not retrieve video job status.",
          );
        }
      }
    };

    void poll();
    return () => {
      stopped = true;
      if (timeout !== undefined) window.clearTimeout(timeout);
    };
  }, [jobId, jobStatus, token]);

  function chooseImage(file: File | undefined) {
    if (!file) return;
    if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
      setError("Choose a JPEG, PNG, or WebP image.");
      return;
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setError("Image must be 10 MB or smaller.");
      return;
    }
    setError("");
    if (mode !== "image-to-video") {
      const i2vOptions = options.filter((option) => option.mode === "image-to-video");
      if (i2vOptions.length === 0) {
        setError("No Image-to-Video models are currently available.");
        return;
      }
      handleModeSelect("image-to-video");
    }
    setPreviewUrl(URL.createObjectURL(file));
    setImage(file);
  }

  function onImageChange(event: ChangeEvent<HTMLInputElement>) {
    chooseImage(event.target.files?.[0]);
    event.target.value = "";
  }

  function onBrandLogoChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
      setError("Choose a JPEG, PNG, or WebP logo image.");
      return;
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setError("Brand logo must be 10 MB or smaller.");
      return;
    }
    setError("");
    if (brandLogoPreview) {
      URL.revokeObjectURL(brandLogoPreview);
    }
    setBrandLogoFile(file);
    setBrandLogoPreview(URL.createObjectURL(file));
    setBrandLogoId("");
  }

  function clearBrandLogo() {
    if (brandLogoPreview) {
      URL.revokeObjectURL(brandLogoPreview);
    }
    setBrandLogoFile(null);
    setBrandLogoPreview("");
    setBrandLogoId("");
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    chooseImage(event.dataTransfer.files[0]);
  }

  function handleModeSelect(selectedTab: StudioTab) {
    setActiveTab(selectedTab);
    setError("");
    if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent("prismxp:studio-tab-changed", {
          detail: { tab: selectedTab },
        }),
      );
    }

    if (selectedTab === "text-to-video" || selectedTab === "image-to-video") {
      const nextMode = selectedTab;
      const nextOption = pickDefaultOptionForTab(selectedTab, options);
      setMode(nextMode);
      if (nextMode !== "image-to-video") {
        setImage(null);
        setPreviewUrl("");
      }
      if (nextOption) {
        setSelectedModel(nextOption.model);
        setDuration(
          nextOption.durations_seconds.includes(duration)
            ? duration
            : nextOption.durations_seconds[0],
        );
        setResolution(
          pickResolutionForTier(nextOption.supported_resolutions, qualityTier),
        );
        setAspectRatio(
          pickPreferredAspectRatio(nextOption.supported_aspect_ratios, "9:16"),
        );
        setGenerateAudio(
          nextOption.supports_audio === true ? generateAudio : false,
        );
      }
      setJob(null);
      updateDownloadUrl("");
    } else if (selectedTab === "avatar-video") {
      const heygenOpt = pickDefaultOptionForTab("avatar-video", options);
      if (heygenOpt) {
        setMode(heygenOpt.mode);
        setSelectedModel(heygenOpt.model);
        setDuration(heygenOpt.durations_seconds[0] ?? 5);
        setResolution(
          pickResolutionForTier(heygenOpt.supported_resolutions, qualityTier),
        );
        setAspectRatio(
          pickPreferredAspectRatio(heygenOpt.supported_aspect_ratios, "9:16"),
        );
        if (heygenOpt.mode !== "image-to-video") {
          setImage(null);
          setPreviewUrl("");
        }
      }
    }
  }

  function handleQualityTierChange(nextTier: "draft" | "hd") {
    setQualityTier(nextTier);
    setTurboMode(nextTier === "draft");
    if (nextTier === "draft") {
      // Switch to lowest-cost resolution if supported, or lowest-cost budget model in this mode.
      const budgetOpt = pickDefaultOptionForTab(activeTab, options);
      if (selectedOption?.supported_resolutions && selectedOption.supported_resolutions.length > 1) {
        setResolution(pickResolutionForTier(selectedOption.supported_resolutions, "draft"));
      } else if (budgetOpt && budgetOpt.model !== selectedOption?.model) {
        setSelectedModel(budgetOpt.model);
        setDuration(budgetOpt.durations_seconds[0] ?? 5);
        setResolution(pickResolutionForTier(budgetOpt.supported_resolutions, "draft"));
        setAspectRatio(pickPreferredAspectRatio(budgetOpt.supported_aspect_ratios, "9:16"));
      } else if (selectedOption?.supported_resolutions && selectedOption.supported_resolutions.length > 0) {
        setResolution(pickResolutionForTier(selectedOption.supported_resolutions, "draft"));
      }
    } else {
      // HD mode: bump to 720p/1080p on the active model, or pick an HD-capable model in this mode.
      if (selectedOption?.supported_resolutions && selectedOption.supported_resolutions.length > 1) {
        setResolution(pickResolutionForTier(selectedOption.supported_resolutions, "hd"));
      } else {
        const hdCandidates = availableOptions.filter(
          (opt) =>
            !opt.model.toLowerCase().includes("heygen") &&
            (opt.supported_resolutions?.some((r) => /720|1080|4k/i.test(r)) ?? false),
        );
        const hdOpt = hdCandidates.find((opt) => opt.model !== selectedOption?.model) ?? hdCandidates[0];
        if (hdOpt) {
          setSelectedModel(hdOpt.model);
          setDuration(
            hdOpt.durations_seconds.includes(duration) ? duration : (hdOpt.durations_seconds[0] ?? 5),
          );
          setResolution(pickResolutionForTier(hdOpt.supported_resolutions, "hd"));
          setAspectRatio(pickPreferredAspectRatio(hdOpt.supported_aspect_ratios, aspectRatio || "9:16"));
        }
      }
    }
  }

  function handleSelectPersona(preset: PersonaPreset) {
    setActivePersona(preset.id);
    setPrompt(preset.prompt);
    setQualityTier(preset.qualityTier);
    setTurboMode(preset.qualityTier === "draft");
    setHighlightBrandTools(Boolean(preset.highlightBrandTools));
    handleModeSelect(preset.mode);
    setAspectRatio(preset.aspectRatio);
    const promptEl = document.getElementById("video-prompt");
    if (promptEl) {
      promptEl.focus();
    }
  }

  async function submitVideo(accessToken: string) {
    if (!selectedOption) {
      setError(NO_AVAILABLE_MODELS_MESSAGE);
      return;
    }
    if (!selectedOption.durations_seconds.includes(duration)) {
      setError("Choose a duration supported by the selected model.");
      return;
    }
    if (estimatedCredits === undefined) {
      setError(
        "A price estimate is unavailable for this model and duration. Choose a model with available pricing.",
      );
      return;
    }
    if (!withinJobBudget) {
      setError("This model is not confirmed to be within the configured job budget.");
      return;
    }
    if (mode === "image-to-video" && !image) {
      setError("Upload an image to use Image to Video.");
      return;
    }

    setLoading(true);
    try {
      let resolvedLogoId = brandLogoId;
      if (brandLogoFile && !resolvedLogoId) {
        const logoBody = new FormData();
        logoBody.set("logo", brandLogoFile);
        const logoResponse = await fetch("/api/v1/videos/logo", {
          method: "POST",
          headers: { Authorization: `Bearer ${accessToken}` },
          body: logoBody,
        });
        if (!logoResponse.ok) {
          const errorText = await readError(logoResponse);
          setError(errorText || "Could not upload brand logo.");
          return;
        }
        const logoData = (await logoResponse.json()) as { logo_id?: string };
        if (!logoData.logo_id) {
          setError("Brand logo upload returned an unexpected response.");
          return;
        }
        resolvedLogoId = logoData.logo_id;
        setBrandLogoId(resolvedLogoId);
      }

      const baseEffectivePrompt =
        videoSubMode === "product-ad"
          ? `${prompt.trim()}. Commercial product advertisement with ${cameraMotion} camera movement, ${lightingStyle} lighting, ultra-crisp 4K D2C studio polish.`
          : videoSubMode === "script-to-video"
            ? `${prompt.trim()}. Multi-beat narrative pacing with smooth cinematic transitions, expressive visual storytelling, synchronized sound design.`
            : prompt.trim();
      const effectivePrompt = composeDirectedPrompt(baseEffectivePrompt, directorSelection);

      let response: Response;
      if (mode === "image-to-video" && image) {
        const body = new FormData();
        body.set("prompt", effectivePrompt);
        body.set("provider", selectedOption.provider);
        body.set("model", selectedOption.model);
        body.set("duration_seconds", String(duration));
        if (supportedResolutions.length > 0 && resolution) {
          body.set("resolution", resolution);
        }
        if (supportedAspectRatios.length > 0 && aspectRatio) {
          body.set("aspect_ratio", aspectRatio);
        }
        if (selectedOption.supports_audio === true) {
          body.set("generate_audio", String(generateAudio));
        }
        if (resolvedLogoId) {
          body.set("brand_logo_id", resolvedLogoId);
          body.set("brand_logo_position", brandLogoPosition);
        }
        body.set("image", image);
        response = await fetch("/api/v1/videos/image-to-video", {
          method: "POST",
          headers: { Authorization: `Bearer ${accessToken}` },
          body,
        });
      } else {
        response = await fetch("/api/v1/videos", {
          method: "POST",
          headers: {
            Authorization: `Bearer ${accessToken}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            prompt: effectivePrompt,
            provider: selectedOption.provider,
            model: selectedOption.model,
            duration_seconds: duration,
            ...(supportedResolutions.length > 0 && resolution
              ? { resolution }
              : {}),
            ...(supportedAspectRatios.length > 0 && aspectRatio
              ? { aspect_ratio: aspectRatio }
              : {}),
            ...(selectedOption.supports_audio === true
              ? { generate_audio: generateAudio }
              : {}),
            ...(resolvedLogoId
              ? {
                  brand_logo_id: resolvedLogoId,
                  brand_logo_position: brandLogoPosition,
                }
              : {}),
          }),
        });
      }

      if (!response.ok) {
        if (response.status === 401) {
          window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
          setToken("");
        }
        const errorText = await readError(response);
        if (
          errorText.toLowerCase().includes("insufficient credit") ||
          (response.status === 400 && errorText.toLowerCase().includes("credit"))
        ) {
          setUpgradeModalOpen(true);
        }
        throw new Error(errorText);
      }
      const createdJob = await response.json() as VideoJob;
      chargedCredits.current = createdJob.charged_credits;
      setJob(createdJob);
      if (typeof window !== "undefined") {
        window.sessionStorage.setItem(ACTIVE_JOB_ID_KEY, createdJob.job_id);
      }
      dispatchAuthChange();
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Video generation failed.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function createVideo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    updateDownloadUrl("");

    if (!selectedOption) {
      setError(NO_AVAILABLE_MODELS_MESSAGE);
      return;
    }
    if (mode === "image-to-video" && !image) {
      setError("Upload an image to use Image to Video.");
      return;
    }
    if (!selectedOption.durations_seconds.includes(duration)) {
      setError("Choose a duration supported by the selected model.");
      return;
    }
    if (estimatedCredits === undefined) {
      setError(
        "A price estimate is unavailable for this model and duration. Choose a model with available pricing.",
      );
      return;
    }
    if (!withinJobBudget) {
      setError("This model is not confirmed to be within the configured job budget.");
      return;
    }
    setAuthMessage("");
    if (!token) {
      setAuthDialogOpen(true);
      return;
    }
    if (hasInsufficientCredits) {
      setUpgradeModalOpen(true);
      return;
    }
    await submitVideo(token);
  }

  async function prepareDownload(targetJobId?: string) {
    prepareDownloadRef.current = prepareDownload;
    const activeJobId = targetJobId ?? job?.job_id;
    if (!activeJobId || !token) return;
    setError("");
    setDownloadLoading(true);
    try {
      const response = await fetch(
        `/api/v1/videos/${activeJobId}/download`,
        { headers: { Authorization: `Bearer ${token}` } },
      );
      if (!response.ok) {
        if (response.status === 401) {
          window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
          setToken("");
        }
        throw new Error(await readError(response));
      }
      const objectUrl = URL.createObjectURL(await response.blob());
      updateDownloadUrl(objectUrl);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Video download failed.",
      );
    } finally {
      setDownloadLoading(false);
    }
  }
  prepareDownloadRef.current = prepareDownload;

  async function cancelVideo() {
    if (!job || !token) return;
    setError("");
    setCancelling(true);
    try {
      const response = await fetch(`/api/v1/videos/${job.job_id}/cancel`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        throw new Error(await readError(response));
      }
      const cancelledJob = (await response.json()) as VideoJob;
      setJob({
        ...cancelledJob,
        charged_credits: chargedCredits.current,
      });
      dispatchAuthChange();
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Could not cancel video generation.",
      );
    } finally {
      setCancelling(false);
    }
  }

  return (
    <>
      <div className="w-full max-w-full overflow-hidden rounded-3xl border border-white/[0.09] bg-[#121318] shadow-[0_24px_64px_-16px_rgba(0,0,0,0.85)] transition-all">
        {/* Mobile Mode Selector: 4 distinct icon + text tiles visible, swipe/slide for additional modes */}
        <div
          role="tablist"
          aria-label="Studio generation modes"
          className="flex items-center gap-1.5 overflow-x-auto snap-x snap-mandatory no-scrollbar scroll-smooth border-b border-white/[0.07] bg-[#0C0D10] p-2 sm:hidden"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "image-gen"}
            onClick={() => handleModeSelect("image-gen")}
            className={`flex h-[54px] w-[calc((100%-18px)/4)] shrink-0 snap-start flex-col items-center justify-center gap-1 rounded-xl px-1.5 text-xs font-semibold transition ${
              activeTab === "image-gen"
                ? "border border-white/20 bg-white text-zinc-950 shadow-sm"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <ImageIcon className="h-[18px] w-[18px] shrink-0" />
            <span className="truncate">Image</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={
              activeTab === "text-to-video" || activeTab === "image-to-video"
            }
            onClick={() => handleModeSelect("text-to-video")}
            className={`flex h-[54px] w-[calc((100%-18px)/4)] shrink-0 snap-start flex-col items-center justify-center gap-1 rounded-xl px-1.5 text-xs font-semibold transition ${
              activeTab === "text-to-video" || activeTab === "image-to-video"
                ? "border border-white/20 bg-white text-zinc-950 shadow-sm"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <Video className="h-[18px] w-[18px] shrink-0" />
            <span className="truncate">Video</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "audio-gen"}
            onClick={() => handleModeSelect("audio-gen")}
            className={`flex h-[54px] w-[calc((100%-18px)/4)] shrink-0 snap-start flex-col items-center justify-center gap-1 rounded-xl px-1.5 text-xs font-semibold transition ${
              activeTab === "audio-gen"
                ? "border border-white/20 bg-white text-zinc-950 shadow-sm"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <AudioLines className="h-[18px] w-[18px] shrink-0" />
            <span className="truncate">Audio</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "avatar-video"}
            onClick={() => handleModeSelect("avatar-video")}
            className={`flex h-[54px] w-[calc((100%-18px)/4)] shrink-0 snap-start flex-col items-center justify-center gap-1 rounded-xl px-1.5 text-xs font-semibold transition ${
              activeTab === "avatar-video"
                ? "border border-white/20 bg-white text-zinc-950 shadow-sm"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <UserRound className="h-[18px] w-[18px] shrink-0" />
            <span className="truncate">Avatar</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "script-gen"}
            onClick={() => handleModeSelect("script-gen")}
            className={`flex h-[54px] w-[calc((100%-18px)/4)] shrink-0 snap-start flex-col items-center justify-center gap-1 rounded-xl px-1.5 text-xs font-semibold transition ${
              activeTab === "script-gen"
                ? "border border-white/20 bg-white text-zinc-950 shadow-sm"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <FileText className="h-[18px] w-[18px] shrink-0" />
            <span className="truncate">Script</span>
          </button>
        </div>

        {/* Desktop Mode Selector (Image, Video, Audio, Avatar, Script & Storyboard) */}
        <div className="hidden sm:flex items-center gap-2 overflow-x-auto no-scrollbar scroll-smooth whitespace-nowrap border-b border-white/[0.08] bg-[#0B0C10] p-3">
          <button
            type="button"
            onClick={() => handleModeSelect("image-gen")}
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
              activeTab === "image-gen"
                ? "bg-white text-zinc-950 shadow-sm font-semibold"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <ImageIcon className="h-4 w-4 shrink-0" />
            <span>Image Generation</span>
          </button>

          <button
            type="button"
            onClick={() =>
              handleModeSelect(
                activeTab === "image-to-video" ? "image-to-video" : "text-to-video",
              )
            }
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
              activeTab === "text-to-video" || activeTab === "image-to-video"
                ? "bg-white text-zinc-950 shadow-sm font-semibold"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <Video className="h-4 w-4 shrink-0" />
            <span>Video Generation</span>
          </button>

          <button
            type="button"
            onClick={() => handleModeSelect("audio-gen")}
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
              activeTab === "audio-gen"
                ? "bg-white text-zinc-950 shadow-sm font-semibold"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <AudioLines className="h-4 w-4 shrink-0" />
            <span>Audio Generation</span>
          </button>

          <button
            type="button"
            onClick={() => handleModeSelect("avatar-video")}
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
              activeTab === "avatar-video"
                ? "bg-white text-zinc-950 shadow-sm font-semibold"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <UserRound className="h-4 w-4 shrink-0" />
            <span>Avatar Video</span>
            <span className="rounded-full bg-sky-400/15 border border-sky-400/25 px-2 py-0.5 text-[9px] font-semibold text-sky-300 uppercase tracking-wider">
              BETA
            </span>
          </button>

          <button
            type="button"
            onClick={() => handleModeSelect("script-gen")}
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
              activeTab === "script-gen"
                ? "bg-white text-zinc-950 shadow-sm font-semibold"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <FileText className="h-4 w-4 shrink-0" />
            <span>Script &amp; Storyboard</span>
            <span className="rounded-full bg-emerald-400/15 border border-emerald-400/25 px-2 py-0.5 text-[9px] font-semibold text-emerald-300 uppercase tracking-wider">
              FREE
            </span>
          </button>
        </div>

        {/* Main Console Body */}
        <div className="p-3 sm:p-5 lg:p-6">
          {activeTab === "image-gen" ? (
            <ImageGeneratorPanel
              token={token}
              sessionCredits={sessionCredits}
              externalTemplate={externalTemplate}
              onRequireAuth={(pendingSubmit) => {
                pendingImageSubmitRef.current = pendingSubmit;
                setAuthDialogOpen(true);
              }}
              onOpenUpgrade={() => setUpgradeModalOpen(true)}
              onSessionExpired={() => setToken("")}
              onAnimateImage={(file, promptText) => {
                setVideoSubMode("image-to-video");
                handleModeSelect("image-to-video");
                chooseImage(file);
                if (promptText) {
                  setPrompt(promptText);
                }
              }}
            />
          ) : activeTab === "audio-gen" ? (
            <AudioGeneratorPanel
              token={token}
              sessionCredits={sessionCredits}
              externalTemplate={externalTemplate}
              onRequireAuth={(pendingSubmit) => {
                pendingImageSubmitRef.current = pendingSubmit;
                setAuthDialogOpen(true);
              }}
              onOpenUpgrade={() => setUpgradeModalOpen(true)}
              onSessionExpired={() => setToken("")}
            />
          ) : activeTab === "avatar-video" ? (
            <AvatarGeneratorPanel
              token={token}
              sessionCredits={sessionCredits}
              externalTemplate={externalTemplate}
              onRequireAuth={(pendingSubmit) => {
                pendingImageSubmitRef.current = pendingSubmit;
                setAuthDialogOpen(true);
              }}
              onOpenUpgrade={() => setUpgradeModalOpen(true)}
              onSessionExpired={() => setToken("")}
            />
          ) : activeTab === "script-gen" ? (
            <ScriptGeneratorPanel
              onSendToVideo={(videoPrompt) => {
                setVideoSubMode("script-to-video");
                setGenerateAudio(true);
                handleModeSelect("text-to-video");
                setPrompt(videoPrompt);
              }}
              onSendToImage={(imagePrompt) => {
                setExternalTemplate({
                  tab: "image-gen",
                  prompt: imagePrompt,
                  aspectRatio: "16:9",
                });
                handleModeSelect("image-gen");
              }}
              onSendToAudio={(scriptText, scriptLang) => {
                setExternalTemplate({
                  tab: "audio-gen",
                  category: "voice",
                  language: scriptLang || "en",
                  prompt: scriptText,
                });
                handleModeSelect("audio-gen");
              }}
              onSendToAvatar={(scriptText, scriptLang) => {
                setExternalTemplate({
                  tab: "avatar-video",
                  script: scriptText,
                  language: scriptLang || "en",
                });
                handleModeSelect("avatar-video");
              }}
            />
          ) : (
            <>
          {/* Video Mode Sub-buttons: hidden on mobile, bounded slider on desktop */}
          {(activeTab === "text-to-video" || activeTab === "image-to-video") && (
            <div className="hidden sm:block mb-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-3">
                <SubFeatureSlider ariaLabel="Video generation mode">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={videoSubMode === "text-to-video"}
                    onClick={() => {
                      setVideoSubMode("text-to-video");
                      handleModeSelect("text-to-video");
                    }}
                    className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                      videoSubMode === "text-to-video"
                        ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-sm"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    <Video className="h-3 w-3 shrink-0" />
                    <span>Text to Video</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={videoSubMode === "image-to-video"}
                    onClick={() => {
                      setVideoSubMode("image-to-video");
                      handleModeSelect("image-to-video");
                    }}
                    className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                      videoSubMode === "image-to-video"
                        ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-sm"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    <ImagePlay className="h-3 w-3 shrink-0" />
                    <span>Image to Video</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={videoSubMode === "product-ad"}
                    onClick={() => {
                      setVideoSubMode("product-ad");
                      handleModeSelect(image ? "image-to-video" : "text-to-video");
                    }}
                    className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                      videoSubMode === "product-ad"
                        ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-sm"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    <Package className="h-3 w-3 shrink-0" />
                    <span>Product Ad</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={videoSubMode === "script-to-video"}
                    onClick={() => {
                      setVideoSubMode("script-to-video");
                      setGenerateAudio(true);
                      handleModeSelect("text-to-video");
                    }}
                    className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                      videoSubMode === "script-to-video"
                        ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-sm"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    <Clapperboard className="h-3 w-3 shrink-0" />
                    <span>Script to Video</span>
                  </button>
                </SubFeatureSlider>
                <span className="hidden md:inline truncate text-[11px] text-slate-400">
                  {videoSubMode === "image-to-video"
                    ? "Animate a product photo or start frame"
                    : videoSubMode === "product-ad"
                      ? "D2C commercial with camera & lighting"
                      : videoSubMode === "script-to-video"
                        ? "Narrative scene video with audio"
                        : "Generate fresh scenes from text"}
                </span>
              </div>

              {videoSubMode === "product-ad" && (
                <div className="flex flex-col gap-2 rounded-xl border border-white/10 bg-[#070b16] p-2.5 sm:px-3.5 sm:py-2.5 text-[11px] lg:flex-row lg:flex-wrap lg:items-center lg:gap-x-4 lg:gap-y-2">
                  <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
                    <span className="shrink-0 font-semibold uppercase tracking-wider text-slate-400">
                      Camera:
                    </span>
                    {(["Slow Push-In", "Orbit 360°", "Macro Reveal", "Dynamic Tracking"] as const).map(
                      (motion) => (
                        <button
                          key={motion}
                          type="button"
                          onClick={() => setCameraMotion(motion)}
                          className={`shrink-0 whitespace-nowrap rounded-full px-2.5 py-1 font-semibold transition ${
                            cameraMotion === motion
                              ? "bg-sky-500/20 border border-sky-400/50 text-sky-300"
                              : "border border-white/10 text-slate-400 hover:text-white"
                          }`}
                        >
                          {motion}
                        </button>
                      ),
                    )}
                  </div>
                  <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
                    <span className="shrink-0 font-semibold uppercase tracking-wider text-slate-400">
                      Lighting:
                    </span>
                    {(["Studio Softbox", "Golden Hour", "Dark Marble", "Neon Glow"] as const).map(
                      (light) => (
                        <button
                          key={light}
                          type="button"
                          onClick={() => setLightingStyle(light)}
                          className={`shrink-0 whitespace-nowrap rounded-full px-2.5 py-1 font-semibold transition ${
                            lightingStyle === light
                              ? "bg-violet-500/20 border border-violet-400/50 text-violet-300"
                              : "border border-white/10 text-slate-400 hover:text-white"
                          }`}
                        >
                          {light}
                        </button>
                      ),
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Commercial Persona Quick-Start Bar with right-edge padding & fade */}
          <div className="relative mb-3">
            <div className="flex items-center gap-1.5 overflow-x-auto pb-1 pr-8 no-scrollbar">
              <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wider text-slate-500 mr-1">
                Quick Picks:
              </span>
              {PERSONA_PRESETS.map((preset) => {
                const isSelected = activePersona === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => handleSelectPersona(preset)}
                    className={`shrink-0 rounded-full border px-3 py-1 text-[11px] font-semibold transition ${
                      isSelected
                        ? "border-violet-400/70 bg-violet-600/25 text-white shadow-sm shadow-violet-950/40"
                        : "border-white/10 bg-white/[0.03] text-slate-300 hover:border-violet-500/40 hover:bg-violet-500/10 hover:text-white"
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-[#121318] to-transparent"
            />
          </div>

          <form onSubmit={createVideo}>
            {/* Prompt Card with Integrated Image Thumbnail and Character Counter */}
            <div
              className={`relative rounded-2xl border bg-[#0B0C10] p-3 transition sm:p-4 ${
                dragging
                  ? "border-violet-500 bg-violet-950/40 ring-2 ring-violet-500/20"
                  : "border-white/10 hover:border-white/20 focus-within:border-violet-500/60 focus-within:ring-2 focus-within:ring-violet-500/20"
              }`}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <div className="flex flex-col gap-3 min-[480px]:flex-row min-[480px]:items-start">
                {/* Image-to-Video Thumbnail Slot (only active in image-to-video mode) */}
                {mode === "image-to-video" && (
                  <div className="relative shrink-0">
                    {previewUrl ? (
                      <div className="group relative h-20 w-28 overflow-hidden rounded-xl border border-white/15 bg-black/50 shadow-inner sm:h-24 sm:w-36">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={previewUrl}
                          alt="Input reference"
                          className="h-full w-full object-cover"
                        />
                        <button
                          type="button"
                          onClick={() => {
                            setImage(null);
                            setPreviewUrl("");
                          }}
                          aria-label="Remove image"
                          className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-black/80 text-[10px] font-bold text-white shadow-md transition hover:bg-rose-600"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    ) : (
                      <div
                        onClick={() => fileInput.current?.click()}
                        className="flex h-20 w-20 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-white/20 bg-white/[0.02] text-center p-1.5 transition hover:border-violet-400 hover:bg-violet-950/20 min-[480px]:h-28 min-[480px]:w-28"
                      >
                        <Camera className="h-5 w-5 text-slate-400 min-[480px]:h-6 min-[480px]:w-6" />
                        <span className="mt-0.5 text-[10px] font-medium text-slate-300 min-[480px]:text-[11px]">
                          Add Image
                        </span>
                        <span className="text-[8px] text-slate-500 min-[480px]:text-[9px]">JPG/PNG</span>
                      </div>
                    )}
                  </div>
                )}

                {/* Textarea */}
                <div className="min-w-0 flex-1">
                  <label htmlFor="video-prompt" className="sr-only">
                    Video prompt
                  </label>
                  <textarea
                    id="video-prompt"
                    rows={3}
                    maxLength={2000}
                    required
                    value={prompt}
                    onChange={(event) => setPrompt(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Tab" && !prompt.trim()) {
                        event.preventDefault();
                        const pool =
                          mode === "image-to-video"
                            ? I2V_RUNNING_PROMPTS
                            : T2V_RUNNING_PROMPTS;
                        setPrompt(pool[runningPromptIdx % pool.length]);
                      }
                    }}
                    placeholder={
                      typedPlaceholder
                        ? `${typedPlaceholder}|`
                        : mode === "image-to-video"
                          ? "Describe motion..."
                          : "Describe your scene..."
                    }
                    className="w-full resize-none bg-transparent text-sm leading-relaxed text-white outline-none placeholder:text-zinc-400"
                  />
                  {!prompt.trim() && (
                    <div className="mt-1 flex items-center justify-end">
                      <button
                        type="button"
                        onClick={() => {
                          const pool =
                            mode === "image-to-video"
                              ? I2V_RUNNING_PROMPTS
                              : T2V_RUNNING_PROMPTS;
                          setPrompt(pool[runningPromptIdx % pool.length]);
                        }}
                        className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-white/[0.04] px-2 py-0.5 font-mono text-[10px] text-zinc-400 transition hover:border-sky-400/40 hover:text-sky-300"
                      >
                        <span>Tab</span>
                        <span>↵</span>
                        <span>Auto-fill</span>
                      </button>
                    </div>
                  )}
                </div>
              </div>

              {/* Bottom Row inside Prompt Card: Responsive wrap so <400px mobile never clips */}
              <div className="mt-2 flex flex-wrap items-center justify-between gap-x-2 gap-y-2 border-t border-white/[0.06] pt-2 text-[11px] sm:text-xs text-slate-400">
                <div className="flex min-w-0 max-w-full flex-wrap items-center gap-1.5">
                  {mode !== "image-to-video" && (
                    <button
                      type="button"
                      onClick={() => {
                        handleModeSelect("image-to-video");
                        fileInput.current?.click();
                      }}
                      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                        highlightBrandTools
                          ? "border-violet-400/70 bg-violet-500/20 text-violet-100 ring-1 ring-violet-400/40"
                          : "border-white/10 bg-white/[0.03] text-slate-300 hover:border-white/20 hover:bg-white/10 hover:text-white"
                      }`}
                    >
                      <Paperclip className="h-3.5 w-3.5 shrink-0" />
                      <span>Attach Reference</span>
                    </button>
                  )}
                  {mode === "image-to-video" && (
                    <button
                      type="button"
                      onClick={() => fileInput.current?.click()}
                      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                        highlightBrandTools
                          ? "border-violet-400/80 bg-violet-500/25 text-white ring-1 ring-violet-400/50"
                          : "border-violet-500/30 bg-violet-500/10 text-violet-300 hover:bg-violet-500/20 hover:text-white"
                      }`}
                    >
                      <RefreshCw className="h-3.5 w-3.5 shrink-0" />
                      <span>{image ? "Replace Image" : "Upload File"}</span>
                    </button>
                  )}

                  {!brandLogoFile ? (
                    <button
                      type="button"
                      onClick={() => logoInput.current?.click()}
                      title="Overlay your PNG/JPG logo cleanly onto the finished video (works with any model, $0 extra cost)"
                      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                        highlightBrandTools
                          ? "border-pink-400/70 bg-pink-500/20 text-pink-100 ring-1 ring-pink-400/40"
                          : "border-white/10 bg-white/[0.03] text-slate-300 hover:border-violet-400/50 hover:bg-violet-500/10 hover:text-white"
                      }`}
                    >
                      <ImageIcon className="h-3.5 w-3.5 shrink-0 text-violet-400" />
                      <span>Add Brand Logo</span>
                    </button>
                  ) : (
                    <div className="inline-flex max-w-full flex-wrap items-center gap-1.5 rounded-full border border-violet-500/40 bg-violet-950/30 px-2.5 py-0.5 text-[11px] text-violet-200">
                      {brandLogoPreview && (
                        /* eslint-disable-next-line @next/next/no-img-element */
                        <img
                          src={brandLogoPreview}
                          alt="Brand logo"
                          className="h-4 max-w-[44px] rounded object-contain bg-black/40 px-0.5"
                        />
                      )}
                      <span className="font-medium">Logo:</span>
                      <select
                        aria-label="Brand logo corner position"
                        value={brandLogoPosition}
                        onChange={(e) =>
                          setBrandLogoPosition(
                            e.target.value as
                              | "top-right"
                              | "top-left"
                              | "bottom-right"
                              | "bottom-left",
                          )
                        }
                        className="rounded bg-[#15171E] px-1.5 py-0.5 text-[11px] text-white outline-none border border-white/10"
                      >
                        <option value="top-right">Top Right</option>
                        <option value="top-left">Top Left</option>
                        <option value="bottom-right">Bottom Right</option>
                        <option value="bottom-left">Bottom Left</option>
                      </select>
                      <button
                        type="button"
                        onClick={clearBrandLogo}
                        aria-label="Remove brand logo"
                        className="ml-0.5 rounded p-0.5 text-slate-400 transition hover:bg-rose-500/20 hover:text-rose-300"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  )}
                </div>

                <div className="ml-auto shrink-0 font-mono text-[10px] text-slate-500 sm:text-[11px]">
                  <span className={prompt.length > 1800 ? "text-amber-400" : ""}>
                    {prompt.length}
                  </span>{" "}
                  / 2000
                </div>
              </div>

              <input
                ref={fileInput}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={onImageChange}
                className="sr-only"
                aria-label="Upload an image"
              />
              <input
                ref={logoInput}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={onBrandLogoChange}
                className="sr-only"
                aria-label="Upload a brand logo"
              />
            </div>

            {extendNotice && (
              <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-emerald-400/35 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-300">
                <span>{extendNotice}</span>
                <button
                  type="button"
                  onClick={() => setExtendNotice("")}
                  className="text-[11px] font-semibold underline hover:text-white"
                >
                  Dismiss
                </button>
              </div>
            )}

            {/* Organized Collapsible Director Controls (Camera Motion · VFX · Look & Light) */}
            <DirectorControls
              value={directorSelection}
              onChange={setDirectorSelection}
            />

            {/* Mobile Controls Strip (Matching Mobile Mockup) */}
            <div className="mt-3.5 flex flex-col gap-2 sm:hidden">
              {/* Row 1: Model Full Width */}
              <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-2.5">
                <label
                  htmlFor="video-model-mobile"
                  className="block text-[11px] font-semibold text-slate-400"
                >
                  Model
                </label>
                <select
                  id="video-model-mobile"
                  value={selectedOption?.model ?? ""}
                  onChange={(event) => {
                    const nextOption = availableOptions.find(
                      (option) => option.model === event.target.value,
                    );
                    if (nextOption) {
                      setSelectedModel(nextOption.model);
                      setDuration((prev) =>
                        nextOption.durations_seconds.includes(prev)
                          ? prev
                          : nextOption.durations_seconds[0],
                      );
                      setResolution((prev) =>
                        nextOption.supported_resolutions &&
                        nextOption.supported_resolutions.length > 0
                          ? (nextOption.supported_resolutions.includes(prev)
                              ? prev
                              : nextOption.supported_resolutions[0])
                          : "",
                      );
                      setAspectRatio((prev) =>
                        nextOption.supported_aspect_ratios &&
                        nextOption.supported_aspect_ratios.length > 0
                          ? (nextOption.supported_aspect_ratios.includes(prev)
                              ? prev
                              : nextOption.supported_aspect_ratios[0])
                          : "",
                      );
                      setGenerateAudio((prev) =>
                        nextOption.supports_audio === true ? prev : false,
                      );
                    }
                  }}
                  disabled={!selectedOption}
                  className="mt-0.5 min-h-11 w-full bg-transparent text-sm font-semibold text-white outline-none"
                >
                  {availableOptions.map((option) => (
                    <option key={option.model} value={option.model} className="bg-[#15171E] text-white">
                      {option.name}
                    </option>
                  ))}
                  {!selectedOption && <option value="" className="bg-[#15171E]">Unavailable</option>}
                </select>
              </div>

              {/* Row 2: Duration & Aspect Ratio side-by-side */}
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-2.5">
                  <label
                    htmlFor="video-duration-mobile"
                    className="block text-[11px] font-semibold text-slate-400"
                  >
                    Duration
                  </label>
                  <select
                    id="video-duration-mobile"
                    value={duration}
                    onChange={(event) => setDuration(Number(event.target.value))}
                    disabled={!selectedOption}
                    className="mt-0.5 min-h-11 w-full bg-transparent text-sm font-semibold text-white outline-none"
                  >
                    {selectedOption?.durations_seconds.map((seconds) => (
                      <option key={seconds} value={seconds} className="bg-[#15171E] text-white">
                        {seconds}s
                      </option>
                    ))}
                    {!selectedOption && <option value="" className="bg-[#15171E]">Unavailable</option>}
                  </select>
                </div>

                <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-2.5">
                  <label
                    htmlFor="video-aspect-mobile"
                    className="block text-[11px] font-semibold text-slate-400"
                  >
                    Aspect Ratio
                  </label>
                  <select
                    id="video-aspect-mobile"
                    value={aspectRatio}
                    onChange={(event) => setAspectRatio(event.target.value)}
                    className="mt-0.5 min-h-11 w-full bg-transparent text-sm font-semibold text-white outline-none"
                  >
                    {supportedAspectRatios.length > 0 ? (
                      supportedAspectRatios.map((value) => (
                        <option key={value} value={value} className="bg-[#15171E] text-white">
                          {value}
                        </option>
                      ))
                    ) : (
                      <option value="16:9" className="bg-[#15171E]">16:9</option>
                    )}
                  </select>
                </div>
              </div>

              {/* Row 3: Full Width Mobile Generate Button */}
              <button
                type="submit"
                disabled={
                  loading ||
                  !selectedOption ||
                  estimatedCredits === undefined ||
                  !withinJobBudget
                }
                className="mt-2 flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-white py-3 text-sm font-semibold text-zinc-950 shadow-lg shadow-black/40 transition hover:bg-zinc-200 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <div className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-zinc-950/30 border-t-zinc-950" />
                    <span>Generating...</span>
                  </>
                ) : hasInsufficientCredits ? (
                  <span>✦ Shortfall</span>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    <span>Generate</span>
                  </>
                )}
              </button>
            </div>

            {/* Desktop Controls Strip (5 horizontal items matching locked design) */}
            <div className="mt-4 hidden sm:grid sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5 items-end gap-3">
              {/* Model Dropdown */}
              <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-2.5 transition focus-within:border-violet-500">
                <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <SlidersHorizontal className="h-3 w-3 text-violet-400" />
                  <span>Model</span>
                </div>
                <select
                  id="video-model"
                  value={selectedOption?.model ?? ""}
                  onChange={(event) => {
                    const nextOption = availableOptions.find(
                      (option) => option.model === event.target.value,
                    );
                    if (nextOption) {
                      setSelectedModel(nextOption.model);
                      setDuration((prev) =>
                        nextOption.durations_seconds.includes(prev)
                          ? prev
                          : nextOption.durations_seconds[0],
                      );
                      setResolution((prev) =>
                        nextOption.supported_resolutions &&
                        nextOption.supported_resolutions.length > 0
                          ? (nextOption.supported_resolutions.includes(prev)
                              ? prev
                              : nextOption.supported_resolutions[0])
                          : "",
                      );
                      setAspectRatio((prev) =>
                        nextOption.supported_aspect_ratios &&
                        nextOption.supported_aspect_ratios.length > 0
                          ? (nextOption.supported_aspect_ratios.includes(prev)
                              ? prev
                              : nextOption.supported_aspect_ratios[0])
                          : "",
                      );
                      setGenerateAudio((prev) =>
                        nextOption.supports_audio === true ? prev : false,
                      );
                    }
                  }}
                  disabled={!selectedOption}
                  className="w-full truncate bg-transparent text-xs font-semibold text-white outline-none disabled:opacity-50 cursor-pointer"
                >
                  {availableOptions.map((option) => (
                    <option key={option.model} value={option.model} className="bg-[#15171E] text-white">
                      {option.name}
                    </option>
                  ))}
                  {!selectedOption && <option value="" className="bg-[#15171E]">Unavailable</option>}
                </select>
              </div>

              {/* Duration Dropdown */}
              <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-2.5 transition focus-within:border-violet-500">
                <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <Clock className="h-3 w-3 text-violet-400" />
                  <span>Duration</span>
                </div>
                <select
                  id="video-duration"
                  value={duration}
                  onChange={(event) => setDuration(Number(event.target.value))}
                  disabled={!selectedOption}
                  className="w-full truncate bg-transparent text-xs font-semibold text-white outline-none disabled:opacity-50 cursor-pointer"
                >
                  {selectedOption?.durations_seconds.map((seconds) => (
                    <option key={seconds} value={seconds} className="bg-[#15171E] text-white">
                      {seconds}s
                    </option>
                  ))}
                  {!selectedOption && <option value="" className="bg-[#15171E]">Unavailable</option>}
                </select>
              </div>

              {/* Aspect Ratio Quick-Toggle Pills (default 9:16 for Reels/Shorts) */}
              <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-2.5 transition focus-within:border-violet-500">
                <div className="flex items-center gap-1.5 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <Crop className="h-3 w-3 text-violet-400" />
                  <span>Aspect Ratio</span>
                </div>
                {supportedAspectRatios.length > 0 ? (
                  <div className="flex flex-wrap items-center gap-1">
                    {(["9:16", "1:1", "16:9"] as string[])
                      .filter((ratio) => supportedAspectRatios.includes(ratio))
                      .concat(
                        supportedAspectRatios.filter(
                          (ratio) => !["9:16", "1:1", "16:9"].includes(ratio),
                        ),
                      )
                      .map((ratio) => {
                        const active = aspectRatio === ratio;
                        return (
                          <button
                            key={ratio}
                            type="button"
                            onClick={() => setAspectRatio(ratio)}
                            className={`rounded-md px-1.5 py-0.5 text-[11px] font-semibold transition ${
                              active
                                ? "bg-violet-600 text-white shadow-sm"
                                : "bg-white/5 text-slate-400 hover:bg-white/10 hover:text-white"
                            }`}
                          >
                            {ratio}
                          </button>
                        );
                      })}
                  </div>
                ) : (
                  <div className="truncate text-xs font-semibold text-slate-400">
                    Auto (Model Native)
                  </div>
                )}
              </div>

              {/* Interactive Draft vs. HD Quality Toggle */}
              <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-2.5 transition focus-within:border-violet-500">
                <div className="flex items-center justify-between gap-1 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <span className="inline-flex items-center gap-1.5">
                    <Sparkles className="h-3 w-3 text-pink-400" />
                    <span>Quality</span>
                  </span>
                  {resolution && (
                    <span className="font-mono text-[10px] text-violet-300">{resolution}</span>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-1">
                  <button
                    type="button"
                    onClick={() => handleQualityTierChange("draft")}
                    title="Fast / Low-Cost Draft"
                    className={`rounded-md px-2 py-0.5 text-[11px] font-semibold transition ${
                      qualityTier === "draft"
                        ? "bg-violet-600 text-white shadow-sm"
                        : "bg-white/5 text-slate-400 hover:bg-white/10 hover:text-white"
                    }`}
                  >
                    Draft
                  </button>
                  <button
                    type="button"
                    onClick={() => handleQualityTierChange("hd")}
                    title="High Definition (720p/1080p)"
                    className={`rounded-md px-2 py-0.5 text-[11px] font-semibold transition ${
                      qualityTier === "hd"
                        ? "bg-pink-600 text-white shadow-sm"
                        : "bg-white/5 text-slate-400 hover:bg-white/10 hover:text-white"
                    }`}
                  >
                    HD
                  </button>
                </div>
              </div>

              {/* Sliders / Advanced Settings Button matching mockup */}
              <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-2.5 transition flex items-center justify-between cursor-pointer hover:border-violet-500/50"
                onClick={() => handleQualityTierChange(turboMode ? "hd" : "draft")}
              >
                <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <SlidersHorizontal className="h-3 w-3 text-slate-400" />
                  <span>Mode</span>
                </div>
                <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${turboMode ? "bg-emerald-500/20 text-emerald-300" : "bg-pink-500/20 text-pink-300"}`}>
                  {turboMode ? "Draft" : "HD"}
                </span>
              </div>
            </div>

            {/* Desktop Centered Large Generate Button matching locked design */}
            <div className="mt-5 hidden sm:flex justify-center w-full">
              <button
                type="submit"
                disabled={
                  loading ||
                  !selectedOption ||
                  estimatedCredits === undefined ||
                  !withinJobBudget
                }
                className="w-full max-w-md flex items-center justify-center gap-2.5 rounded-full bg-white py-3.5 px-8 text-sm sm:text-base font-semibold text-zinc-950 shadow-xl shadow-black/50 transition hover:bg-zinc-200 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-950/30 border-t-zinc-950" />
                    <span>Generating...</span>
                  </>
                ) : hasInsufficientCredits ? (
                  <span>✦ Shortfall</span>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    <span>Generate</span>
                  </>
                )}
              </button>
            </div>

            {/* Audio Toggle (When supported by model) */}
            {selectedOption?.supports_audio === true && (
              <div className="mt-3 flex items-center gap-2">
                <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={generateAudio}
                    onChange={(event) => setGenerateAudio(event.target.checked)}
                    className="rounded border-white/20 bg-[#0B0C10] text-violet-600 focus:ring-violet-500"
                  />
                  <span>Generate synchronized audio track</span>
                </label>
              </div>
            )}

            {/* Footer Row: Estimated Cost + Turbo Mode Toggle (Wraps cleanly on narrow screens) */}
            <div className="mt-4 flex flex-col min-[480px]:flex-row min-[480px]:items-center min-[480px]:justify-between gap-2.5 border-t border-white/[0.08] pt-3 text-xs text-slate-300">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-slate-400">Estimated cost:</span>
                <strong className="font-semibold text-violet-400">
                  ~{" "}
                  {estimatedCredits === undefined
                    ? "Unavailable"
                    : `${estimatedCredits} ${
                        estimatedCredits === 1 ? "Credit" : "Credits"
                      }`}
                </strong>
                {estimatedCredits !== undefined && (
                  <span className="text-[11px] font-medium text-emerald-300/90">
                    (~₹{Math.max(1, Math.round(estimatedCredits * INR_PER_CREDIT))})
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => setInfoTooltip(!infoTooltip)}
                  aria-label="Cost information"
                  className="text-slate-400 hover:text-white"
                >
                  <Info className="h-3 w-3" />
                </button>
                {infoTooltip && (
                  <span className="rounded-lg bg-black/90 px-2 py-1 text-[11px] text-slate-300 shadow-md">
                    Cost is calculated from active model, duration & quality tier (1 Credit ≈ ₹0.86).
                  </span>
                )}
              </div>

              {/* Turbo Mode (Draft) Switch — actively switches between Draft & HD pricing */}
              <div className="flex items-center justify-between min-[480px]:justify-end gap-2">
                <span className="inline-flex items-center gap-1 text-xs text-slate-300">
                  <Zap className="h-3.5 w-3.5 text-amber-400" />
                  <span>Turbo Mode</span>
                  <span className={turboMode ? "text-emerald-300 font-medium" : "text-slate-500"}>
                    {turboMode ? "(Draft • Low Cost)" : "(HD Quality)"}
                  </span>
                </span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={turboMode}
                  onClick={() => handleQualityTierChange(turboMode ? "hd" : "draft")}
                  className={`relative inline-flex h-5 w-9 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none ${
                    turboMode ? "bg-violet-600" : "bg-slate-700"
                  }`}
                >
                  <span
                    className={`pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                      turboMode ? "translate-x-4" : "translate-x-0"
                    }`}
                  />
                </button>
              </div>
            </div>

            {/* Alerts & Feedback Area */}
            {isLowBalance && (
              <div
                role="status"
                className="mt-3 flex items-center justify-between rounded-xl border border-amber-500/40 bg-amber-950/40 px-3 py-2 text-xs text-amber-200 shadow-sm"
              >
                <span className="inline-flex items-center gap-1.5">
                  <Zap className="h-3.5 w-3.5 text-amber-400 shrink-0" />
                  <span>
                    <strong>Low balance:</strong> You have {sessionCredits}{" "}
                    {sessionCredits === 1 ? "credit" : "credits"} remaining.
                  </span>
                </span>
                <div className="flex items-center gap-3">
                  <a href="#billing" className="font-semibold underline hover:text-white">
                    View Plans
                  </a>
                  <button
                    type="button"
                    onClick={() => setLowBalanceDismissed(true)}
                    aria-label="Dismiss low balance reminder"
                    className="rounded p-1 text-amber-300 hover:bg-amber-900/60 hover:text-white"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            )}

            {hasInsufficientCredits && (
              <div
                role="alert"
                className="mt-3 rounded-xl border border-amber-500/40 bg-amber-950/40 p-3 text-xs text-amber-200 shadow-sm"
              >
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <strong className="block font-semibold text-amber-300">
                      {sessionCredits === 0
                        ? "You're out of credits"
                        : "Not enough credits for this video"}
                    </strong>
                    <p className="mt-0.5 text-slate-300">
                      Balance: <span className="font-medium">{sessionCredits}</span> credits. Required:{" "}
                      <span className="font-medium">{estimatedCredits}</span> credits. Shortfall:{" "}
                      <span className="font-semibold text-amber-300">+{creditShortfall}</span> credits.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setUpgradeModalOpen(true)}
                    className="inline-flex shrink-0 items-center justify-center rounded-lg bg-amber-600 px-3 py-1.5 font-semibold text-white shadow-sm hover:bg-amber-500"
                  >
                    View Plans & Upgrade →
                  </button>
                </div>
              </div>
            )}

            {estimatedCredits === undefined && (
              <p role="alert" className="mt-2 text-xs text-amber-300">
                Pricing is unavailable for this model and duration. Generation is disabled until an estimate is loaded.
              </p>
            )}
            {selectedOption && !withinJobBudget && (
              <p role="alert" className="mt-2 text-xs text-red-300">
                This estimate exceeds the configured per-job testing budget.
              </p>
            )}
            {!selectedOption && !optionsError && (
              <p role="status" className="mt-2 text-xs text-amber-300">
                {NO_AVAILABLE_MODELS_MESSAGE}
              </p>
            )}
            {optionsError && (
              <p role="alert" className="mt-2 text-xs text-red-300">{optionsError}</p>
            )}
            {error && (
              <p role="alert" className="mt-2 text-xs text-red-300">{error}</p>
            )}
            {authMessage && (
              <p role="status" className="mt-2 text-xs text-emerald-400">
                {authMessage}
              </p>
            )}
          </form>
            </>
          )}
        </div>

        {/* Video Job Status & Output Preview Drawer */}
        {(job || downloadUrl || (mode === "image-to-video" && previewUrl)) && (
          <div className="border-t border-white/[0.08] bg-[#0B0C10] p-3 sm:p-5">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Generation Result
              </span>
              <span className="rounded-full border border-violet-500/30 bg-violet-600/10 px-2.5 py-0.5 text-xs font-medium text-violet-300">
                {job ? job.status : "Input Ready"}
              </span>
            </div>

            {downloadLoading ? (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-white/10 bg-black/40 p-6 text-center">
                <div className="h-8 w-8 animate-spin rounded-full border-4 border-violet-500/30 border-t-violet-400" />
                <p className="mt-4 text-xs sm:text-sm font-semibold text-white">Preparing video preview...</p>
              </div>
            ) : downloadUrl ? (
              <div className="space-y-3">
                <video
                  ref={resultVideoRef}
                  src={downloadUrl}
                  controls
                  playsInline
                  className="max-h-[380px] w-full rounded-2xl border border-white/10 bg-black object-contain shadow-2xl"
                />
                <div className="flex flex-wrap gap-2">
                  <a
                    href={downloadUrl}
                    download={`prismxp-video-${job?.job_id ?? "download"}.mp4`}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-violet-950/40 transition hover:brightness-110"
                  >
                    <Download className="h-4 w-4" />
                    <span>Save Generated Video</span>
                  </a>
                  <button
                    type="button"
                    disabled={extendingScene}
                    onClick={async () => {
                      const vid = resultVideoRef.current;
                      if (!vid || !vid.videoWidth) return;
                      setExtendingScene(true);
                      setError("");
                      try {
                        vid.pause();
                        const targetTime =
                          Number.isFinite(vid.duration) && vid.duration > 0.15
                            ? Math.max(0, vid.duration - 0.08)
                            : vid.currentTime;
                        await new Promise<void>((resolve) => {
                          if (Math.abs(vid.currentTime - targetTime) < 0.05) {
                            resolve();
                            return;
                          }
                          const onSeeked = () => {
                            vid.removeEventListener("seeked", onSeeked);
                            resolve();
                          };
                          vid.addEventListener("seeked", onSeeked);
                          vid.currentTime = targetTime;
                        });

                        const canvas = document.createElement("canvas");
                        canvas.width = vid.videoWidth;
                        canvas.height = vid.videoHeight;
                        const ctx = canvas.getContext("2d");
                        if (!ctx) throw new Error("Canvas unavailable");
                        ctx.drawImage(vid, 0, 0, vid.videoWidth, vid.videoHeight);

                        const blob = await new Promise<Blob | null>((resolve) =>
                          canvas.toBlob(resolve, "image/png"),
                        );
                        if (!blob) throw new Error("Could not extract last frame");

                        const frameFile = new File(
                          [blob],
                          `extend-frame-${Date.now()}.png`,
                          { type: "image/png" },
                        );
                        const frameUrl = URL.createObjectURL(blob);
                        setImage(frameFile);
                        setPreviewUrl(frameUrl);
                        handleModeSelect("image-to-video");
                        setExtendNotice(
                          "Final frame loaded into Image-to-Video! Describe what happens next to continue your scene.",
                        );
                        document
                          .getElementById("studio-console")
                          ?.scrollIntoView({ behavior: "smooth", block: "start" });
                      } catch {
                        setError("Could not capture the final frame. Try playing the video first.");
                      } finally {
                        setExtendingScene(false);
                      }
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white px-4 py-2.5 text-xs font-semibold text-zinc-950 transition hover:bg-zinc-200 disabled:opacity-50"
                  >
                    <Sparkles className="h-4 w-4" />
                    <span>{extendingScene ? "Capturing Frame..." : "Extend Scene →"}</span>
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-white/10 bg-black/30 p-5 text-center">
                <p className="font-semibold text-white text-xs sm:text-sm">
                  {job?.status === "completed"
                    ? "Video completed!"
                    : job?.status === "processing"
                      ? "Rendering video with AI..."
                      : job?.status === "queued"
                        ? "Job in queue..."
                        : "Ready to generate"}
                </p>
                <p className="mt-1 text-[11px] text-slate-400">
                  {job
                    ? `Status: ${job.status}${
                        job.charged_credits !== undefined
                          ? ` · ${job.charged_credits} credits charged`
                          : ""
                      }`
                    : "Configure settings above and click Generate."}
                </p>
                {job?.status === "completed" && !downloadUrl && (
                  <button
                    type="button"
                    onClick={() => void prepareDownload()}
                    className="mt-3 rounded-xl border border-white/20 bg-white/10 px-4 py-2 text-xs font-semibold text-white transition hover:bg-white/20"
                  >
                    Download video
                  </button>
                )}
                {(job?.status === "queued" || job?.status === "processing") && (
                  <button
                    type="button"
                    onClick={() => void cancelVideo()}
                    disabled={cancelling}
                    className="mt-3 rounded-xl border border-red-500/30 bg-red-950/30 px-3 py-1.5 text-xs font-semibold text-red-300 transition hover:bg-red-900/40"
                  >
                    {cancelling ? "Cancelling..." : "Cancel Generation"}
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Auth Modal */}
      {authDialogOpen && (
        <div
          className="fixed inset-0 z-[200] overflow-y-auto bg-slate-950/70 p-4 sm:p-6 backdrop-blur-md"
          onClick={() => setAuthDialogOpen(false)}
          onKeyDown={(event) => {
            if (event.key === "Escape") setAuthDialogOpen(false);
          }}
        >
          <div className="flex min-h-full items-center justify-center py-4 sm:py-6">
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby="auth-card-title"
              onClick={(event) => event.stopPropagation()}
              className="w-full max-w-md my-auto"
            >
              <AuthCard
                isModal={true}
                initialMode="signin"
                onClose={() => setAuthDialogOpen(false)}
                onSuccess={async (accessToken) => {
                  setToken(accessToken);
                  setAuthDialogOpen(false);
                  setAuthMessage("Signed in. Your prompt and settings are preserved.");
                  const pendingImg = pendingImageSubmitRef.current;
                  if (pendingImg) {
                    pendingImageSubmitRef.current = null;
                    await pendingImg(accessToken);
                  } else {
                    await submitVideo(accessToken);
                  }
                }}
                subtitle="Your prompt and settings will be kept while you sign in."
              />
            </div>
          </div>
        </div>
      )}

      {/* Upgrade Modal */}
      <UpgradeModal
        isOpen={upgradeModalOpen}
        balance={sessionCredits ?? 0}
        requiredCredits={estimatedCredits ?? 0}
        onClose={() => setUpgradeModalOpen(false)}
        onViewPlans={() => {
          if (typeof window !== "undefined") {
            const pricingEl = document.getElementById("billing");
            if (pricingEl) {
              pricingEl.scrollIntoView({ behavior: "smooth" });
            } else {
              window.location.hash = "#billing";
            }
          }
        }}
      />
    </>
  );
}
