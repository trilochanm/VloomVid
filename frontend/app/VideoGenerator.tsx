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
} from "lucide-react";
import AuthCard from "./AuthCard";
import UpgradeModal from "./UpgradeModal";
import {
  AUTH_TOKEN_KEY,
  AUTH_CHANGE_EVENT,
  dispatchAuthChange,
  useAuthSession,
} from "./useAuthSession";

export type VideoMode = "text-to-video" | "image-to-video";
export type StudioTab = "text-to-video" | "image-to-video" | "image-gen" | "audio-gen" | "avatar-video";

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

export default function VideoGenerator() {
  const [mode, setMode] = useState<VideoMode>("text-to-video");
  const [activeTab, setActiveTab] = useState<
    "text-to-video" | "image-to-video" | "image-gen" | "audio-gen" | "avatar-video"
  >("text-to-video");
  const [options, setOptions] = useState<VideoOption[]>([]);
  const [selectedModel, setSelectedModel] = useState("");
  const [turboMode, setTurboMode] = useState(true);
  const [optionsError, setOptionsError] = useState("");
  const [prompt, setPrompt] = useState(
    "A cinematic video of a man riding a motorcycle on a mountain road at sunset, cinematic lighting, 4K, realistic",
  );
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
  const [resolution, setResolution] = useState("720p");
  const [aspectRatio, setAspectRatio] = useState("16:9");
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
      const custom = event as CustomEvent<{ prompt?: string; mode?: VideoMode }>;
      if (custom.detail?.prompt) {
        setPrompt(custom.detail.prompt);
      }
      if (custom.detail?.mode && (custom.detail.mode === "text-to-video" || custom.detail.mode === "image-to-video")) {
        setMode(custom.detail.mode);
        setActiveTab(custom.detail.mode);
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
          const nextModel = currentAvailable.some((option) => option.model === current)
            ? current
            : (currentAvailable[0]?.model ?? data.models[0]?.model ?? "");

          const currentOption =
            currentAvailable.find((option) => option.model === nextModel) ??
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
                  : currentOption.supported_resolutions![0],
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
                  : currentOption.supported_aspect_ratios![0],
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
  }, [duration, resolution, aspectRatio, generateAudio, mode]);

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

  function handleModeSelect(
    selectedTab: "text-to-video" | "image-to-video" | "image-gen" | "audio-gen" | "avatar-video",
  ) {
    setActiveTab(selectedTab);
    setError("");

    if (selectedTab === "text-to-video" || selectedTab === "image-to-video") {
      const nextMode = selectedTab;
      const nextOptions = options.filter((option) => option.mode === nextMode);
      const nextOption =
        nextOptions.find((option) => option.model === selectedModel) ?? nextOptions[0];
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
        setResolution(nextOption.supported_resolutions?.[0] ?? "");
        setAspectRatio(nextOption.supported_aspect_ratios?.[0] ?? "");
        setGenerateAudio(
          nextOption.supports_audio === true ? generateAudio : false,
        );
      }
      setJob(null);
      updateDownloadUrl("");
    } else if (selectedTab === "avatar-video") {
      // If an avatar model (like heygen) is available, switch to text-to-video with heygen
      const heygenOpt = options.find((opt) => opt.model.includes("heygen"));
      if (heygenOpt) {
        setMode(heygenOpt.mode);
        setSelectedModel(heygenOpt.model);
        if (heygenOpt.mode !== "image-to-video") {
          setImage(null);
          setPreviewUrl("");
        }
      }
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

      let response: Response;
      if (mode === "image-to-video" && image) {
        const body = new FormData();
        body.set("prompt", prompt);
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
            prompt,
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

    // If on a preview-only tab, notify clearly without failing silently
    if (activeTab === "image-gen") {
      setError("Image Generation studio is scheduled for Phase 4. Please switch to Text to Video or Image to Video.");
      return;
    }
    if (activeTab === "audio-gen") {
      setError("Audio Generation studio is scheduled for Phase 4. Use the 'Generate synchronized audio track' option in Text to Video.");
      return;
    }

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
      <div className="w-full max-w-full overflow-hidden rounded-3xl border-2 border-[#A42BFF] shadow-[0_0_35px_rgba(164,43,255,0.22)] bg-[#0C1226]/95 backdrop-blur-xl transition-all">
        {/* Mobile Mode Selector (4 buttons matching Mobile Mockup) */}
        <div className="grid grid-cols-4 gap-1.5 border-b border-white/[0.08] bg-[#070b16] p-2 sm:hidden">
          <button
            type="button"
            onClick={() => handleModeSelect("text-to-video")}
            className={`flex h-[50px] flex-col items-center justify-center gap-1 rounded-xl px-1 text-xs font-semibold transition ${
              activeTab === "text-to-video" || activeTab === "image-to-video"
                ? "border border-purple-500 bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-lg shadow-purple-950/50"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <Video className="h-[18px] w-[18px]" />
            <span>Video</span>
          </button>
          <button
            type="button"
            onClick={() => handleModeSelect("image-gen")}
            className={`flex h-[50px] flex-col items-center justify-center gap-1 rounded-xl px-1 text-xs font-semibold transition ${
              activeTab === "image-gen"
                ? "border border-purple-500 bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-lg shadow-purple-950/50"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <ImageIcon className="h-[18px] w-[18px]" />
            <span>Image</span>
          </button>
          <button
            type="button"
            onClick={() => handleModeSelect("audio-gen")}
            className={`flex h-[50px] flex-col items-center justify-center gap-1 rounded-xl px-1 text-xs font-semibold transition ${
              activeTab === "audio-gen"
                ? "border border-purple-500 bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-lg shadow-purple-950/50"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <AudioLines className="h-[18px] w-[18px]" />
            <span>Audio</span>
          </button>
          <button
            type="button"
            onClick={() => handleModeSelect("avatar-video")}
            className={`flex h-[50px] flex-col items-center justify-center gap-1 rounded-xl px-1 text-xs font-semibold transition ${
              activeTab === "avatar-video"
                ? "border border-purple-500 bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-lg shadow-purple-950/50"
                : "border border-white/5 bg-white/[0.02] text-slate-400 hover:text-white"
            }`}
          >
            <UserRound className="h-[18px] w-[18px]" />
            <span>Avatar</span>
          </button>
        </div>

        {/* Desktop Mode Selector (5 tabs matching locked design) */}
        <div className="hidden sm:flex items-center gap-2 overflow-x-auto no-scrollbar scroll-smooth whitespace-nowrap border-b border-white/[0.08] bg-[#070b16] p-3">
          <button
            type="button"
            onClick={() => handleModeSelect("text-to-video")}
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-bold transition sm:text-sm ${
              activeTab === "text-to-video"
                ? "bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] text-white shadow-lg shadow-purple-950/60"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <Video className="h-4 w-4 shrink-0" />
            <span>Text to Video</span>
          </button>

          <button
            type="button"
            onClick={() => handleModeSelect("image-to-video")}
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
              activeTab === "image-to-video"
                ? "bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] text-white shadow-lg shadow-purple-950/60 font-bold"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <ImagePlay className="h-4 w-4 shrink-0" />
            <span>Image to Video</span>
          </button>

          <button
            type="button"
            onClick={() => handleModeSelect("image-gen")}
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
              activeTab === "image-gen"
                ? "bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] text-white shadow-lg shadow-purple-950/60 font-bold"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <ImageIcon className="h-4 w-4 shrink-0" />
            <span>Image Generation</span>
          </button>

          <button
            type="button"
            onClick={() => handleModeSelect("audio-gen")}
            className={`shrink-0 inline-flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-semibold transition sm:text-sm ${
              activeTab === "audio-gen"
                ? "bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] text-white shadow-lg shadow-purple-950/60 font-bold"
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
                ? "bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] text-white shadow-lg shadow-purple-950/60 font-bold"
                : "text-slate-300 hover:bg-white/5 hover:text-white"
            }`}
          >
            <UserRound className="h-4 w-4 shrink-0" />
            <span>Avatar Video</span>
            <span className="rounded-full bg-gradient-to-r from-pink-500 to-rose-500 px-2 py-0.5 text-[9px] font-bold text-white uppercase tracking-wider">
              BETA
            </span>
          </button>
        </div>

        {/* Tab Preview Notice for non-video modes (Preserves design entry points honestly) */}
        {activeTab !== "text-to-video" && activeTab !== "image-to-video" && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-violet-500/20 bg-violet-950/40 px-3.5 py-2 text-xs text-violet-200 sm:px-5">
            <div>
              <span className="font-semibold text-amber-300">
                {activeTab === "image-gen" && "Image Generation Studio — Preview State"}
                {activeTab === "audio-gen" && "Audio Generation Studio — Preview State"}
                {activeTab === "avatar-video" && "Avatar Video Studio — Beta State"}
              </span>
              <p className="mt-0.5 text-[11px] text-slate-300">
                {activeTab === "image-gen" &&
                  "Concept keyframing and standalone image generation will be unlocked in Phase 4."}
                {activeTab === "audio-gen" &&
                  "Audio stem generation is scheduled for Phase 4. Use the synchronized audio option below."}
                {activeTab === "avatar-video" &&
                  "Select HeyGen Avatar model in the Model dropdown to animate talking portraits."}
              </p>
            </div>
            <button
              type="button"
              onClick={() => handleModeSelect("text-to-video")}
              className="rounded-lg bg-violet-600/30 px-2.5 py-1 text-[11px] font-semibold text-violet-200 transition hover:bg-violet-600 hover:text-white"
            >
              Back to Video Studio →
            </button>
          </div>
        )}

        {/* Main Console Body */}
        <div className="p-3 sm:p-5 lg:p-6">
          <form onSubmit={createVideo}>
            {/* Prompt Card with Integrated Image Thumbnail and Character Counter */}
            <div
              className={`relative rounded-2xl border bg-[#070e1c] p-3 transition sm:p-4 ${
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
                    placeholder={
                      mode === "image-to-video"
                        ? "Describe how the subject, camera, or scene should move in this image..."
                        : "Cinematic close-up of a lone astronaut exploring a bioluminescent crystal cave on an alien world, purple and cyan lighting, particles floating, 8k, hyperrealistic..."
                    }
                    className="w-full resize-none bg-transparent text-sm leading-relaxed text-white outline-none placeholder:text-slate-500"
                  />
                </div>
              </div>

              {/* Bottom Row inside Prompt Card: Controls hint & Character Counter */}
              <div className="mt-2 flex items-center justify-between border-t border-white/[0.06] pt-2 text-[11px] sm:text-xs text-slate-400">
                <div className="flex items-center gap-2">
                  {mode !== "image-to-video" && (
                    <button
                      type="button"
                      onClick={() => {
                        handleModeSelect("image-to-video");
                        fileInput.current?.click();
                      }}
                      className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-slate-400 transition hover:bg-white/5 hover:text-slate-200"
                    >
                      <Paperclip className="h-3.5 w-3.5" />
                      <span className="text-[11px]">Attach Reference</span>
                    </button>
                  )}
                  {mode === "image-to-video" && (
                    <button
                      type="button"
                      onClick={() => fileInput.current?.click()}
                      className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-violet-400 transition hover:bg-white/5 hover:text-violet-300"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      <span className="text-[11px]">{image ? "Replace Image" : "Upload File"}</span>
                    </button>
                  )}

                  {!brandLogoFile ? (
                    <button
                      type="button"
                      onClick={() => logoInput.current?.click()}
                      title="Overlay your PNG/JPG logo cleanly onto the finished video (works with any model, $0 extra cost)"
                      className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.03] px-2.5 py-1 text-slate-300 transition hover:border-violet-400/50 hover:bg-violet-500/10 hover:text-white"
                    >
                      <ImageIcon className="h-3.5 w-3.5 text-violet-400" />
                      <span className="text-[11px]">Add Brand Logo</span>
                    </button>
                  ) : (
                    <div className="inline-flex flex-wrap items-center gap-1.5 rounded-lg border border-violet-500/40 bg-violet-950/30 px-2 py-0.5 text-[11px] text-violet-200">
                      {brandLogoPreview && (
                        /* eslint-disable-next-line @next/next/no-img-element */
                        <img
                          src={brandLogoPreview}
                          alt="Brand logo"
                          className="h-4 max-w-[48px] rounded object-contain bg-black/40 px-0.5"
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
                        className="rounded bg-[#0b152a] px-1.5 py-0.5 text-[11px] text-white outline-none border border-white/10"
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

                <div className="font-mono text-[10px] text-slate-500 sm:text-[11px]">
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

            {/* Mobile Controls Strip (Matching Mobile Mockup) */}
            <div className="mt-3.5 flex flex-col gap-2 sm:hidden">
              {/* Row 1: Model Full Width */}
              <div className="rounded-xl border border-white/10 bg-[#070e1c] p-2.5">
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
                    <option key={option.model} value={option.model} className="bg-[#0c1527] text-white">
                      {option.name}
                    </option>
                  ))}
                  {!selectedOption && <option value="" className="bg-[#0c1527]">Unavailable</option>}
                </select>
              </div>

              {/* Row 2: Duration & Aspect Ratio side-by-side */}
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-xl border border-white/10 bg-[#070e1c] p-2.5">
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
                      <option key={seconds} value={seconds} className="bg-[#0c1527] text-white">
                        {seconds}s
                      </option>
                    ))}
                    {!selectedOption && <option value="" className="bg-[#0c1527]">Unavailable</option>}
                  </select>
                </div>

                <div className="rounded-xl border border-white/10 bg-[#070e1c] p-2.5">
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
                        <option key={value} value={value} className="bg-[#0c1527] text-white">
                          {value}
                        </option>
                      ))
                    ) : (
                      <option value="16:9" className="bg-[#0c1527]">16:9</option>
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
                  !withinJobBudget ||
                  activeTab === "image-gen" ||
                  activeTab === "audio-gen"
                }
                className="mt-2 flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] py-3 text-sm font-bold text-white shadow-lg shadow-purple-950/50 transition hover:brightness-110 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <div className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                    <span>Generating...</span>
                  </>
                ) : activeTab === "image-gen" || activeTab === "audio-gen" ? (
                  <span>Coming Soon ✦</span>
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
              <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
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
                    <option key={option.model} value={option.model} className="bg-[#0c1527] text-white">
                      {option.name}
                    </option>
                  ))}
                  {!selectedOption && <option value="" className="bg-[#0c1527]">Unavailable</option>}
                </select>
              </div>

              {/* Duration Dropdown */}
              <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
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
                    <option key={seconds} value={seconds} className="bg-[#0c1527] text-white">
                      {seconds}s
                    </option>
                  ))}
                  {!selectedOption && <option value="" className="bg-[#0c1527]">Unavailable</option>}
                </select>
              </div>

              {/* Aspect Ratio */}
              <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
                <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <Crop className="h-3 w-3 text-violet-400" />
                  <span>Aspect Ratio</span>
                </div>
                {supportedAspectRatios.length > 0 ? (
                  <select
                    id="video-aspect-ratio"
                    value={aspectRatio}
                    onChange={(event) => setAspectRatio(event.target.value)}
                    className="w-full truncate bg-transparent text-xs font-semibold text-white outline-none cursor-pointer"
                  >
                    {supportedAspectRatios.map((value) => (
                      <option key={value} value={value} className="bg-[#0c1527] text-white">
                        {value}
                      </option>
                    ))}
                  </select>
                ) : (
                  <div className="truncate text-xs font-semibold text-slate-500">
                    16:9 (Fixed)
                  </div>
                )}
              </div>

              {/* Quality / Resolution */}
              <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
                <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <Sparkles className="h-3 w-3 text-pink-400" />
                  <span>Quality</span>
                </div>
                {supportedResolutions.length > 0 ? (
                  <select
                    id="video-resolution"
                    value={resolution}
                    onChange={(event) => setResolution(event.target.value)}
                    className="w-full truncate bg-transparent text-xs font-semibold text-white outline-none cursor-pointer"
                  >
                    {supportedResolutions.map((value) => (
                      <option key={value} value={value} className="bg-[#0c1527] text-white">
                        {value}
                      </option>
                    ))}
                  </select>
                ) : (
                  <div className="truncate text-xs font-semibold text-slate-400">
                    4K (UHD)
                  </div>
                )}
              </div>

              {/* Sliders / Advanced Settings Button matching mockup */}
              <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition flex items-center justify-between cursor-pointer hover:border-violet-500/50"
                onClick={() => setTurboMode(!turboMode)}
              >
                <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  <SlidersHorizontal className="h-3 w-3 text-slate-400" />
                  <span>Settings</span>
                </div>
                <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${turboMode ? "bg-violet-600/30 text-violet-300" : "bg-white/5 text-slate-400"}`}>
                  {turboMode ? "Turbo" : "Std"}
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
                  !withinJobBudget ||
                  activeTab === "image-gen" ||
                  activeTab === "audio-gen"
                }
                className="w-full max-w-md flex items-center justify-center gap-2.5 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] py-3.5 px-8 text-sm sm:text-base font-bold text-white shadow-xl shadow-purple-900/60 transition hover:brightness-110 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                    <span>Generating...</span>
                  </>
                ) : activeTab === "image-gen" || activeTab === "audio-gen" ? (
                  <span>Coming Soon ✦</span>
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
                    className="rounded border-white/20 bg-[#070e1c] text-violet-600 focus:ring-violet-500"
                  />
                  <span>Generate synchronized audio track</span>
                </label>
              </div>
            )}

            {/* Footer Row: Estimated Cost + Turbo Mode Toggle (Wraps cleanly on narrow screens) */}
            <div className="mt-4 flex flex-col min-[480px]:flex-row min-[480px]:items-center min-[480px]:justify-between gap-2.5 border-t border-white/[0.08] pt-3 text-xs text-slate-300">
              <div className="flex items-center gap-2">
                <span className="text-slate-400">Estimated cost:</span>
                <strong className="font-semibold text-violet-400">
                  ~{" "}
                  {estimatedCredits === undefined
                    ? "Unavailable"
                    : `${estimatedCredits} ${
                        estimatedCredits === 1 ? "Credit" : "Credits"
                      }`}
                </strong>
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
                    Cost is calculated using active model duration rates.
                  </span>
                )}
              </div>

              {/* Turbo Mode Switch */}
              <div className="flex items-center justify-between min-[480px]:justify-end gap-2">
                <span className="inline-flex items-center gap-1 text-xs text-slate-300">
                  <Zap className="h-3.5 w-3.5 text-amber-400" />
                  <span>Turbo Mode</span>
                  <span className="text-slate-500">(Faster)</span>
                </span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={turboMode}
                  onClick={() => setTurboMode(!turboMode)}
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
        </div>

        {/* Video Job Status & Output Preview Drawer */}
        {(job || downloadUrl || (mode === "image-to-video" && previewUrl)) && (
          <div className="border-t border-white/[0.08] bg-[#070e1c] p-3 sm:p-5">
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
                  await submitVideo(accessToken);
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
