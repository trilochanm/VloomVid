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
  Clock,
  Download,
  Globe,
  Mic,
  Paperclip,
  SlidersHorizontal,
  Sparkles,
  Upload,
  UserRound,
  Video,
  X,
} from "lucide-react";
import type {
  AudioLanguageOption,
  AudioModelOption,
} from "./AudioGeneratorPanel";
import type { NewYearTemplatePayload } from "./NewYear2026Banner";
import { SubFeatureSlider } from "../components/SubFeatureSlider";
import { AUTH_TOKEN_KEY, dispatchAuthChange } from "./useAuthSession";

export type AvatarModelOption = {
  provider: string;
  model: string;
  name: string;
  tier_badge: string;
  description: string;
  supported_resolutions: string[];
  durations_seconds: number[];
  estimated_credits_by_duration: Record<string, number>;
  within_job_budget: boolean;
};

type AvatarOptionsResponse = {
  models: AvatarModelOption[];
  voice_models: AudioModelOption[];
  unavailable_models?: string[];
};

export type AvatarJobResponse = {
  job_id: string;
  status: "queued" | "processing" | "completed" | "failed";
  provider: string;
  model: string;
  input_mode: "script" | "audio";
  resolution?: string | null;
  duration_seconds: number;
  charged_credits: number;
  video_url?: string | null;
  latency_ms?: number | null;
  error?: string | null;
  created_at: string;
};

type ScriptPreset = {
  id: string;
  label: string;
  language: string;
  ttsModel: string;
  script: string;
};

const AVATAR_SCRIPT_PRESETS: ScriptPreset[] = [
  {
    id: "odia-host",
    label: "Odia Spokesperson (ଓଡ଼ିଆ)",
    language: "or",
    ttsModel: "elevenlabs-v3-indic",
    script:
      "ନମସ୍କାର! ଆମ ବ୍ରାଣ୍ଡକୁ ସ୍ୱାଗତ। ଆଜି ଆମେ ଆପଣଙ୍କ ପାଇଁ ଆଣିଛୁ ଏକ ନୂଆ ଏବଂ ସ୍ମାର୍ଟ ପ୍ରଡକ୍ଟ।",
  },
  {
    id: "hindi-presenter",
    label: "Hindi Product Host",
    language: "hi",
    ttsModel: "kokoro-hindi",
    script:
      "नमस्ते दोस्तों! आज मैं आपको दिखाऊंगी कि कैसे आप सिर्फ 30 सेकंड में प्रोफेशनल वीडियो बना सकते हैं।",
  },
  {
    id: "english-founder",
    label: "English Founder Pitch",
    language: "en",
    ttsModel: "elevenlabs-indian-tts",
    script:
      "Hi everyone! Welcome to our studio. Today we are launching a faster, more affordable way to create studio-grade videos.",
  },
];

const INR_PER_CREDIT = 0.86;
const MAX_PORTRAIT_BYTES = 10 * 1024 * 1024;
const MAX_AUDIO_BYTES = 20 * 1024 * 1024;

function collectAvatarVoiceLanguages(models: AudioModelOption[]): AudioLanguageOption[] {
  const seen = new Map<string, AudioLanguageOption>();
  for (const m of models) {
    for (const lang of m.supported_languages) {
      if (!seen.has(lang.code)) {
        seen.set(lang.code, lang);
      }
    }
  }
  return Array.from(seen.values());
}

function pickBestAvatarVoiceModel(
  models: AudioModelOption[],
  langCode: string,
): AudioModelOption | null {
  const compatible = models.filter(
    (m) =>
      m.supported_languages.length === 0 ||
      m.supported_languages.some((l) => l.code === langCode),
  );
  if (compatible.length === 0) return models[0] ?? null;

  const preferredOrder =
    langCode === "or"
      ? ["sarvam-bulbul", "elevenlabs-v3-indic"]
      : langCode === "hi"
        ? ["kokoro-hindi", "sarvam-bulbul", "elevenlabs-indian-tts", "elevenlabs-v3-indic"]
        : ["sarvam-bulbul", "elevenlabs-indian-tts", "elevenlabs-v3-indic", "kokoro-hindi"];
  for (const id of preferredOrder) {
    const hit = compatible.find((m) => m.model === id);
    if (hit) return hit;
  }
  return compatible[0];
}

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

type AvatarGeneratorPanelProps = {
  token: string;
  sessionCredits: number | null;
  externalTemplate?: NewYearTemplatePayload | null;
  onRequireAuth: (pendingSubmit: (accessToken: string) => Promise<void>) => void;
  onOpenUpgrade: () => void;
  onSessionExpired: () => void;
};

export default function AvatarGeneratorPanel({
  token,
  sessionCredits,
  externalTemplate,
  onRequireAuth,
  onOpenUpgrade,
  onSessionExpired,
}: AvatarGeneratorPanelProps) {
  const [options, setOptions] = useState<AvatarModelOption[]>([]);
  const [voiceModels, setVoiceModels] = useState<AudioModelOption[]>([]);
  const [optionsError, setOptionsError] = useState("");
  const [optionsLoading, setOptionsLoading] = useState(true);

  const [inputMode, setInputMode] = useState<"script" | "audio">("script");
  const [portraitFile, setPortraitFile] = useState<File | null>(null);
  const [portraitPreview, setPortraitPreview] = useState("");
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);

  const [script, setScript] = useState("");
  const [selectedModel, setSelectedModel] = useState("kling-avatar-standard");
  const [resolution, setResolution] = useState("480p");
  const [duration, setDuration] = useState<number>(5);

  const [selectedTtsModel, setSelectedTtsModel] = useState("elevenlabs-v3-indic");
  const [language, setLanguage] = useState("hi");
  const [voice, setVoice] = useState("");

  const [loading, setLoading] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [error, setError] = useState("");
  const [voiceAutoNotice, setVoiceAutoNotice] = useState("");
  const [job, setJob] = useState<AvatarJobResponse | null>(null);
  const [videoBlobUrl, setVideoBlobUrl] = useState("");
  const videoUrlRef = useRef("");
  const portraitPreviewRef = useRef("");
  const portraitInputRef = useRef<HTMLInputElement>(null);
  const audioInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!externalTemplate || externalTemplate.tab !== "avatar-video") return;
    const timer = window.setTimeout(() => {
      setInputMode("script");
      const nextScript = externalTemplate.script || externalTemplate.prompt;
      if (nextScript) setScript(nextScript);
      if (externalTemplate.language) {
        setLanguage(externalTemplate.language);
        if (voiceModels.length > 0) {
          const bestVoice = pickBestAvatarVoiceModel(
            voiceModels,
            externalTemplate.language,
          );
          if (bestVoice) {
            setSelectedTtsModel(bestVoice.model);
            if (bestVoice.default_voice) setVoice(bestVoice.default_voice);
          }
        }
      }
      setVoiceAutoNotice("");
    }, 0);
    return () => window.clearTimeout(timer);
  }, [externalTemplate, voiceModels]);

  useEffect(() => {
    return () => {
      if (videoUrlRef.current) URL.revokeObjectURL(videoUrlRef.current);
      if (portraitPreviewRef.current) URL.revokeObjectURL(portraitPreviewRef.current);
    };
  }, []);

  function replaceVideoUrl(nextUrl: string) {
    if (videoUrlRef.current) URL.revokeObjectURL(videoUrlRef.current);
    videoUrlRef.current = nextUrl;
    setVideoBlobUrl(nextUrl);
  }

  function handleSelectPortrait(file: File | undefined) {
    if (!file) return;
    if (file.size > MAX_PORTRAIT_BYTES) {
      setError("Portrait image must be 10 MB or smaller.");
      return;
    }
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setError("Upload a JPEG, PNG, or WebP portrait image.");
      return;
    }
    setError("");
    if (portraitPreviewRef.current) URL.revokeObjectURL(portraitPreviewRef.current);
    const preview = URL.createObjectURL(file);
    portraitPreviewRef.current = preview;
    setPortraitFile(file);
    setPortraitPreview(preview);
  }

  function handleSelectAudio(file: File | undefined) {
    if (!file) return;
    if (file.size > MAX_AUDIO_BYTES) {
      setError("Audio file must be 20 MB or smaller.");
      return;
    }
    setError("");
    setAudioFile(file);
  }

  useEffect(() => {
    let active = true;
    async function loadOptions() {
      setOptionsLoading(true);
      setOptionsError("");
      try {
        const params = new URLSearchParams();
        if (resolution) params.set("resolution", resolution);
        const res = await fetch(`/api/v1/avatars/options?${params.toString()}`);
        if (!res.ok) throw new Error(await readErrorMessage(res));
        const data = (await res.json()) as AvatarOptionsResponse;
        if (!active) return;
        const models = data.models ?? [];
        const voices = data.voice_models ?? [];
        setOptions(models);
        setVoiceModels(voices);
        if (models.length > 0 && !models.some((m) => m.model === selectedModel)) {
          setSelectedModel(models[0].model);
        }
        if (voices.length > 0 && !voices.some((v) => v.model === selectedTtsModel)) {
          setSelectedTtsModel(voices[0].model);
        }
      } catch (err) {
        if (!active) return;
        setOptionsError(
          err instanceof Error ? err.message : "Could not load avatar models.",
        );
      } finally {
        if (active) setOptionsLoading(false);
      }
    }
    void loadOptions();
    return () => {
      active = false;
    };
  }, [resolution]); // eslint-disable-line react-hooks/exhaustive-deps

  // Live elapsed timer while submitting / queued / processing
  useEffect(() => {
    const active =
      loading || job?.status === "queued" || job?.status === "processing";
    if (!active) {
      return;
    }
    const started = Date.now();
    const id = window.setInterval(() => {
      setElapsedSec(Math.floor((Date.now() - started) / 1000));
    }, 1000);
    return () => window.clearInterval(id);
  }, [loading, job?.status]);

  // Poll queued/processing avatar jobs
  useEffect(() => {
    if (!job || !token) return;
    if (job.status !== "queued" && job.status !== "processing") return;

    let consecutiveErrors = 0;
    const timer = window.setInterval(async () => {
      try {
        const res = await fetch(`/api/v1/avatars/${job.job_id}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!res.ok) {
          consecutiveErrors += 1;
          if (consecutiveErrors >= 4) {
            setError(
              `Could not check avatar job status (${res.status}). Check My Creations or retry.`,
            );
            setJob((prev) => (prev ? { ...prev, status: "failed" } : null));
          }
          return;
        }
        consecutiveErrors = 0;
        const updated = (await res.json()) as AvatarJobResponse;
        setJob(updated);

        if (updated.status === "completed" && updated.video_url) {
          const fileRes = await fetch(updated.video_url, {
            headers: { Authorization: `Bearer ${token}` },
          });
          if (fileRes.ok) {
            const blob = await fileRes.blob();
            replaceVideoUrl(URL.createObjectURL(blob));
          }
          dispatchAuthChange();
        } else if (updated.status === "failed") {
          setError(
            updated.error ||
              "Avatar video generation failed. Your credits have been refunded.",
          );
          dispatchAuthChange();
        }
      } catch {
        consecutiveErrors += 1;
        if (consecutiveErrors >= 5) {
          setError("Lost connection while checking avatar status. Please refresh and check My Creations.");
          setJob((prev) => (prev ? { ...prev, status: "failed" } : null));
        }
      }
    }, 3000);

    return () => window.clearInterval(timer);
  }, [job, token]);

  const selectedOption =
    options.find((opt) => opt.model === selectedModel) ?? options[0] ?? null;

  const selectedVoiceModel =
    voiceModels.find((v) => v.model === selectedTtsModel) ?? voiceModels[0] ?? null;

  const allVoiceLanguages = collectAvatarVoiceLanguages(voiceModels);

  const effectiveLanguage =
    allVoiceLanguages.some((l) => l.code === language)
      ? language
      : selectedVoiceModel?.supported_languages[0]?.code ??
        allVoiceLanguages[0]?.code ??
        "hi";

  const effectiveVoice =
    selectedVoiceModel && selectedVoiceModel.voices.some((v) => v.id === voice)
      ? voice
      : selectedVoiceModel?.default_voice ?? selectedVoiceModel?.voices[0]?.id ?? "";

  function handleAvatarLanguageChange(nextLang: string) {
    setLanguage(nextLang);
    setVoiceAutoNotice("");
    const currentSupports =
      selectedVoiceModel?.supported_languages.some((l) => l.code === nextLang) ??
      false;
    if (!currentSupports) {
      const best = pickBestAvatarVoiceModel(voiceModels, nextLang);
      if (best && best.model !== selectedVoiceModel?.model) {
        setSelectedTtsModel(best.model);
        if (best.default_voice) setVoice(best.default_voice);
        const langLabel =
          allVoiceLanguages.find((l) => l.code === nextLang)?.label ??
          nextLang.toUpperCase();
        setVoiceAutoNotice(
          `Switched Voice Engine to ${best.name} for ${langLabel}.`,
        );
      }
    }
  }

  const baseCredits =
    selectedOption?.estimated_credits_by_duration?.[String(duration)];

  const ttsExtraCredits =
    inputMode === "script" &&
    selectedVoiceModel?.estimated_credits_per_1k_chars &&
    script.trim().length > 0
      ? Math.max(
          1,
          Math.ceil(
            (script.trim().length / 1000) *
              selectedVoiceModel.estimated_credits_per_1k_chars,
          ),
        )
      : 0;

  const estimatedCredits =
    baseCredits !== undefined ? baseCredits + ttsExtraCredits : undefined;

  const hasInsufficientCredits =
    Boolean(token) &&
    sessionCredits !== null &&
    estimatedCredits !== undefined &&
    sessionCredits < estimatedCredits;

  const creditShortfall =
    hasInsufficientCredits && sessionCredits !== null && estimatedCredits !== undefined
      ? estimatedCredits - sessionCredits
      : 0;

  function applyScriptPreset(preset: ScriptPreset) {
    setInputMode("script");
    setScript(preset.script);
    setLanguage(preset.language);
    if (
      preset.id === "odia-host" &&
      voiceModels.some((v) => v.model === "sarvam-bulbul")
    ) {
      setSelectedTtsModel("sarvam-bulbul");
    } else if (voiceModels.some((v) => v.model === preset.ttsModel)) {
      setSelectedTtsModel(preset.ttsModel);
    }
  }

  async function submitAvatarJob(accessToken: string) {
    if (!selectedOption) {
      setError("No avatar models are currently available.");
      return;
    }
    if (!portraitFile) {
      setError("Upload a clear portrait photo of your avatar first.");
      return;
    }
    if (inputMode === "script" && !script.trim()) {
      setError("Enter a script for your avatar to speak.");
      return;
    }
    if (inputMode === "audio" && !audioFile) {
      setError("Upload a voice audio file (MP3/WAV) to drive lip-sync.");
      return;
    }

    setLoading(true);
    setElapsedSec(0);
    setError("");
    replaceVideoUrl("");

    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 45_000);

    try {
      const idempotencyKey =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `avt-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

      const body = new FormData();
      body.set("image", portraitFile);
      body.set("model", selectedOption.model);
      body.set("input_mode", inputMode);
      body.set("duration_seconds", String(duration));
      if (selectedOption.supported_resolutions.length > 0 && resolution) {
        body.set("resolution", resolution);
      }
      if (inputMode === "script") {
        body.set("script", script.trim());
        if (selectedVoiceModel) {
          body.set("tts_model", selectedVoiceModel.model);
          body.set("language", effectiveLanguage);
          if (effectiveVoice) body.set("voice", effectiveVoice);
        }
      } else if (audioFile) {
        body.set("audio", audioFile);
      }

      const response = await fetch("/api/v1/avatars", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "Idempotency-Key": idempotencyKey,
        },
        body,
        signal: controller.signal,
      });

      if (!response.ok) {
        if (response.status === 401) {
          window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
          onSessionExpired();
        }
        const errText = await readErrorMessage(response);
        if (
          errText.toLowerCase().includes("insufficient credit") ||
          (response.status === 400 && errText.toLowerCase().includes("credit"))
        ) {
          onOpenUpgrade();
        }
        throw new Error(errText);
      }

      const createdJob = (await response.json()) as AvatarJobResponse;
      setJob(createdJob);
      dispatchAuthChange();

      if (createdJob.status === "completed" && createdJob.video_url) {
        const fileRes = await fetch(createdJob.video_url, {
          headers: { Authorization: `Bearer ${accessToken}` },
        });
        if (fileRes.ok) {
          const blob = await fileRes.blob();
          replaceVideoUrl(URL.createObjectURL(blob));
        }
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setError(
          "Avatar upload timed out after 45 seconds. Please check your connection and try again.",
        );
      } else {
        setError(
          err instanceof Error ? err.message : "Avatar video generation failed.",
        );
      }
    } finally {
      window.clearTimeout(timeoutId);
      setLoading(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!portraitFile) {
      setError("Upload a clear portrait photo of your avatar first.");
      return;
    }
    if (inputMode === "script" && !script.trim()) {
      setError("Enter a script for your avatar to speak.");
      return;
    }
    if (inputMode === "audio" && !audioFile) {
      setError("Upload a voice audio file (MP3/WAV) to drive lip-sync.");
      return;
    }
    if (!token) {
      onRequireAuth(submitAvatarJob);
      return;
    }
    if (hasInsufficientCredits) {
      onOpenUpgrade();
      return;
    }
    await submitAvatarJob(token);
  }

  const isRunning =
    loading || job?.status === "queued" || job?.status === "processing";

  return (
    <div className="space-y-4">
      {/* Mode Switch (desktop slider, hidden on mobile) + Quick Script Presets */}
      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
        <SubFeatureSlider ariaLabel="Avatar input mode">
          <button
            type="button"
            role="tab"
            aria-selected={inputMode === "script"}
            onClick={() => setInputMode("script")}
            className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
              inputMode === "script"
                ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-sm"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Mic className="h-3 w-3 shrink-0" />
            <span>Type Script (Auto Voice)</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={inputMode === "audio"}
            onClick={() => setInputMode("audio")}
            className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
              inputMode === "audio"
                ? "bg-gradient-to-r from-[#7028F5] to-[#F02DAD] text-white shadow-sm"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Upload className="h-3 w-3 shrink-0" />
            <span>Upload Audio</span>
          </button>
        </SubFeatureSlider>

        <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 no-scrollbar">
          <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Quick Scripts:
          </span>
          {AVATAR_SCRIPT_PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              onClick={() => applyScriptPreset(preset)}
              className="shrink-0 rounded-full border border-white/10 bg-[#070b16] px-2.5 py-1 text-[11px] font-semibold text-slate-300 transition hover:border-violet-500/40 hover:text-white"
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        {/* Step 1: Portrait Photo Upload + Script / Audio Input */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          {/* Portrait Dropzone */}
          <div className="md:col-span-4">
            <div
              onDragOver={(e: DragEvent<HTMLDivElement>) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e: DragEvent<HTMLDivElement>) => {
                e.preventDefault();
                setDragging(false);
                handleSelectPortrait(e.dataTransfer.files[0]);
              }}
              onClick={() => portraitInputRef.current?.click()}
              className={`relative flex h-full min-h-[140px] cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed p-3 text-center transition ${
                dragging
                  ? "border-violet-400 bg-violet-950/30"
                  : "border-white/15 bg-[#070b16] hover:border-violet-500/50"
              }`}
            >
              <input
                ref={portraitInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e: ChangeEvent<HTMLInputElement>) =>
                  handleSelectPortrait(e.target.files?.[0])
                }
              />
              {portraitPreview ? (
                <div className="relative w-full">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={portraitPreview}
                    alt="Avatar portrait preview"
                    className="mx-auto max-h-36 rounded-xl object-contain"
                  />
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setPortraitFile(null);
                      setPortraitPreview("");
                    }}
                    aria-label="Remove portrait"
                    className="absolute top-1 right-1 rounded-full bg-black/80 p-1 text-slate-300 hover:text-white"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                  <p className="mt-1.5 truncate text-[11px] text-emerald-300">
                    {portraitFile?.name}
                  </p>
                </div>
              ) : (
                <>
                  <UserRound className="h-7 w-7 text-violet-400 mb-1.5" />
                  <p className="text-xs font-semibold text-white">
                    Upload Avatar Portrait
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Front-facing photo · JPG, PNG, WebP
                  </p>
                </>
              )}
            </div>
          </div>

          {/* Script OR Audio Upload */}
          <div className="md:col-span-8">
            {inputMode === "script" ? (
              <div className="flex h-full flex-col rounded-2xl border border-white/10 bg-[#070b16] p-3 transition focus-within:border-violet-500/70">
                <div className="flex items-center justify-between mb-1.5">
                  <label
                    htmlFor="avatar-script"
                    className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400"
                  >
                    <Mic className="h-3.5 w-3.5 text-violet-400" />
                    <span>Speech Script (Odia, Hindi, Indian Languages & English)</span>
                  </label>
                  <span className="text-[11px] text-slate-500">
                    {script.length}/1500
                  </span>
                </div>
                <textarea
                  id="avatar-script"
                  rows={4}
                  maxLength={1500}
                  value={script}
                  onChange={(e) => setScript(e.target.value)}
                  placeholder="Write what you want your avatar to speak — supports Odia (ଓଡ଼ିଆ), Hindi, Tamil, Telugu, Bengali, Marathi, English & more..."
                  className="w-full flex-1 resize-none bg-transparent text-base sm:text-sm text-white placeholder-slate-400 outline-none leading-relaxed"
                />
              </div>
            ) : (
              <div
                onClick={() => audioInputRef.current?.click()}
                className="flex h-full min-h-[140px] cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed border-white/15 bg-[#070b16] p-4 text-center transition hover:border-violet-500/50"
              >
                <input
                  ref={audioInputRef}
                  type="file"
                  accept="audio/wav,audio/mpeg,audio/mp4,audio/ogg,audio/flac,.mp3,.wav,.m4a"
                  className="hidden"
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    handleSelectAudio(e.target.files?.[0])
                  }
                />
                <Paperclip className="h-7 w-7 text-violet-400 mb-1.5" />
                {audioFile ? (
                  <div className="space-y-1">
                    <p className="text-sm font-semibold text-emerald-300">
                      {audioFile.name}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      {(audioFile.size / (1024 * 1024)).toFixed(2)} MB · Click to replace
                    </p>
                  </div>
                ) : (
                  <>
                    <p className="text-xs font-semibold text-white">
                      Upload Driving Voice Audio
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-400">
                      MP3, WAV, M4A, FLAC, OGG (up to 20 MB) — or export from Audio Studio
                    </p>
                  </>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Voice Controls (only in Script mode) */}
        {inputMode === "script" && voiceModels.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
              <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <Mic className="h-3 w-3 text-violet-400" />
                <span>Voice Engine</span>
              </div>
              <select
                id="avatar-tts-model"
                value={selectedVoiceModel?.model ?? ""}
                onChange={(e) => setSelectedTtsModel(e.target.value)}
                className="w-full bg-transparent text-sm font-semibold text-white outline-none"
              >
                {voiceModels.map((v) => (
                  <option
                    key={v.model}
                    value={v.model}
                    className="bg-[#0c1527] text-white"
                  >
                    {v.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
              <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <Globe className="h-3 w-3 text-violet-400" />
                <span>Language</span>
              </div>
              <select
                id="avatar-language"
                value={effectiveLanguage}
                onChange={(e) => handleAvatarLanguageChange(e.target.value)}
                disabled={allVoiceLanguages.length <= 1}
                className="w-full bg-transparent text-sm font-semibold text-white outline-none disabled:opacity-75"
              >
                {allVoiceLanguages.map((lang) => (
                  <option
                    key={lang.code}
                    value={lang.code}
                    className="bg-[#0c1527] text-white"
                  >
                    {lang.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
              <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <UserRound className="h-3 w-3 text-violet-400" />
                <span>Speaker Voice</span>
              </div>
              <select
                id="avatar-voice"
                value={effectiveVoice}
                onChange={(e) => setVoice(e.target.value)}
                className="w-full bg-transparent text-sm font-semibold text-white outline-none"
              >
                {(selectedVoiceModel?.voices ?? []).map((v) => (
                  <option
                    key={v.id}
                    value={v.id}
                    className="bg-[#0c1527] text-white"
                  >
                    {v.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
        )}

        {/* Voice Engine auto-switch notice */}
        {voiceAutoNotice && (
          <p className="rounded-xl border border-sky-400/30 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-300">
            {voiceAutoNotice}
          </p>
        )}

        {/* Avatar Model, Resolution & Duration Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
            <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <SlidersHorizontal className="h-3 w-3 text-violet-400" />
              <span>Avatar Model</span>
            </div>
            <select
              id="avatar-model"
              value={selectedOption?.model ?? ""}
              onChange={(e) => setSelectedModel(e.target.value)}
              disabled={optionsLoading || options.length === 0}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none"
            >
              {options.map((opt) => {
                const cr5 = opt.estimated_credits_by_duration["5"];
                return (
                  <option
                    key={opt.model}
                    value={opt.model}
                    className="bg-[#0c1527] text-white"
                  >
                    {opt.name} ({opt.tier_badge}) — from {cr5} cr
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

          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
            <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <Clock className="h-3 w-3 text-violet-400" />
              <span>Target Length</span>
            </div>
            <select
              id="avatar-duration"
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value))}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none"
            >
              {(selectedOption?.durations_seconds ?? [5, 10, 15, 30]).map((sec) => {
                const cr = selectedOption?.estimated_credits_by_duration[String(sec)];
                return (
                  <option
                    key={sec}
                    value={sec}
                    className="bg-[#0c1527] text-white"
                  >
                    {sec} seconds {cr !== undefined ? `— ${cr} cr` : ""}
                  </option>
                );
              })}
            </select>
          </div>

          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
            <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <Video className="h-3 w-3 text-violet-400" />
              <span>Resolution</span>
            </div>
            <select
              id="avatar-resolution"
              value={
                selectedOption?.supported_resolutions.includes(resolution)
                  ? resolution
                  : selectedOption?.supported_resolutions[0] ?? "auto"
              }
              onChange={(e) => setResolution(e.target.value)}
              disabled={(selectedOption?.supported_resolutions.length ?? 0) === 0}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none disabled:opacity-70"
            >
              {(selectedOption?.supported_resolutions.length ?? 0) > 0 ? (
                selectedOption!.supported_resolutions.map((resOpt) => (
                  <option
                    key={resOpt}
                    value={resOpt}
                    className="bg-[#0c1527] text-white"
                  >
                    {resOpt.toUpperCase()}
                  </option>
                ))
              ) : (
                <option value="auto" className="bg-[#0c1527] text-white">
                  Native Studio HD
                </option>
              )}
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
              isRunning ||
              !selectedOption ||
              estimatedCredits === undefined ||
              !selectedOption.within_job_budget
            }
            className="w-full max-w-md flex items-center justify-center gap-2.5 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] py-3.5 px-8 text-sm sm:text-base font-bold text-white shadow-xl shadow-purple-900/60 transition hover:brightness-110 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isRunning ? (
              <>
                <div className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                <span>
                  {loading
                    ? `Submitting Avatar Job... (${elapsedSec}s)`
                    : job?.status === "processing"
                      ? `Animating Talking Avatar... (${elapsedSec}s)`
                      : `Queued — Starting Voice & Avatar... (${elapsedSec}s)`}
                </span>
              </>
            ) : hasInsufficientCredits ? (
              <span>✦ Insufficient Credits (+{creditShortfall} needed)</span>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                <span>Generate Talking Avatar</span>
              </>
            )}
          </button>
        </div>

        {/* Footer Cost Strip */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.08] pt-3 text-xs text-slate-300">
          <div className="flex items-center gap-1.5">
            <span className="text-slate-400">Estimated cost:</span>
            <strong className="font-semibold text-violet-400">
              ~{" "}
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
            Lip-synced MP4 · Auto-refund on failure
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

      {/* Avatar Job Status & Video Player */}
      {job && (
        <div className="rounded-2xl border border-white/10 bg-[#070e1c] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
              Talking Avatar Result
            </span>
            <span className="rounded-full border border-violet-500/30 bg-violet-600/10 px-2.5 py-0.5 text-[11px] font-medium text-violet-300">
              {job.status} · {job.charged_credits} credits
            </span>
          </div>

          {videoBlobUrl ? (
            <div className="space-y-3">
              <video
                src={videoBlobUrl}
                controls
                playsInline
                className="max-h-[420px] w-full rounded-2xl border border-white/10 bg-black object-contain shadow-2xl"
              />
              <a
                href={videoBlobUrl}
                download={`trelon-avatar-${job.job_id}.mp4`}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-semibold text-white shadow transition hover:brightness-110"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Download Avatar Video (MP4)</span>
              </a>
            </div>
          ) : job.status === "queued" || job.status === "processing" ? (
            <div className="flex flex-col items-center justify-center rounded-2xl border border-white/10 bg-black/30 p-6 text-center">
              <div className="h-8 w-8 animate-spin rounded-full border-4 border-violet-500/30 border-t-violet-400" />
              <p className="mt-3 text-xs sm:text-sm font-semibold text-white">
                {job.status === "processing"
                  ? "Synthesizing voice & animating talking avatar..."
                  : "Queued for avatar rendering..."}
              </p>
              <p className="mt-1 text-[11px] text-slate-400">
                This usually takes 1–3 minutes (voice synthesis + lip-sync rendering). Preview will appear automatically.
              </p>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
