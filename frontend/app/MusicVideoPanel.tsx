"use client";

import {
  type ChangeEvent,
  type FormEvent,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  AudioLines,
  Clock,
  Crop,
  Download,
  Film,
  Image as ImageIcon,
  Music,
  SlidersHorizontal,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { AUTH_TOKEN_KEY, dispatchAuthChange } from "./useAuthSession";

type VideoModelOption = {
  provider: string;
  model: string;
  name: string;
  mode: "text-to-video" | "image-to-video";
  durations_seconds: number[];
  estimated_credits_by_duration?: Record<string, number | string>;
  supported_resolutions?: string[];
  supported_aspect_ratios?: string[];
  within_job_budget?: boolean;
};

type MusicVideoMode = "ai-cinema" | "cover-visualizer";

const VISUAL_PRESETS: Array<{
  id: string;
  label: string;
  aspectRatio: "9:16" | "16:9" | "1:1";
  prompt: string;
}> = [
  {
    id: "neon-drive",
    label: "Neon Night Drive",
    aspectRatio: "9:16",
    prompt:
      "Cinematic midnight drive through rain-soaked neon city streets, glowing golden and cyan bokeh reflections on wet glass, smooth forward dolly camera motion, atmospheric music video aesthetic",
  },
  {
    id: "festive-india",
    label: "Indian Festive Lights",
    aspectRatio: "9:16",
    prompt:
      "Vibrant Indian festive evening celebration, warm golden diyas, floating paper lanterns and sparkling fireworks over a palace courtyard, dreamy shallow depth of field, cinematic slow-motion",
  },
  {
    id: "lofi-window",
    label: "Lo-Fi Rainy Window",
    aspectRatio: "16:9",
    prompt:
      "Cozy aesthetic bedroom window at twilight with raindrops streaming down glass, warm amber desk lamp glow, blurred city skyline lights outside, tranquil lo-fi music video vibe",
  },
  {
    id: "concert-stage",
    label: "Stage Concert Lights",
    aspectRatio: "16:9",
    prompt:
      "Dramatic live concert stage beams slicing through atmospheric haze, rhythmic indigo and magenta spotlights sweeping across silhouettes, high-energy cinema music video visual",
  },
];

const INR_PER_CREDIT = 0.86;
const MAX_AUDIO_BYTES = 25 * 1024 * 1024;
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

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

function getNumericEstimate(
  estimates: Record<string, number | string> | undefined,
  durationSeconds: number,
): number | undefined {
  const raw = estimates?.[String(durationSeconds)];
  if (typeof raw === "number" && Number.isFinite(raw)) return raw;
  if (typeof raw === "string") {
    const parsed = Number(raw);
    if (Number.isFinite(parsed)) return parsed;
  }
  return undefined;
}

type MusicVideoPanelProps = {
  token: string;
  sessionCredits: number | null;
  initialAudioFile?: File | null;
  onRequireAuth: (pendingSubmit: (accessToken: string) => Promise<void>) => void;
  onOpenUpgrade: () => void;
  onSessionExpired: () => void;
};

export default function MusicVideoPanel({
  token,
  sessionCredits,
  initialAudioFile,
  onRequireAuth,
  onOpenUpgrade,
  onSessionExpired,
}: MusicVideoPanelProps) {
  const [mvMode, setMvMode] = useState<MusicVideoMode>("ai-cinema");
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [audioPreviewUrl, setAudioPreviewUrl] = useState("");
  const [coverFile, setCoverFile] = useState<File | null>(null);
  const [coverPreviewUrl, setCoverPreviewUrl] = useState("");

  const [prompt, setPrompt] = useState("");
  const [aspectRatio, setAspectRatio] = useState<"9:16" | "16:9" | "1:1">("9:16");
  const [startSec, setStartSec] = useState<number>(0);
  const [durationSec] = useState<number>(5);
  const [outputDuration, setOutputDuration] = useState<number>(120);
  const [showWaveform, setShowWaveform] = useState<boolean>(true);

  const [videoModels, setVideoModels] = useState<VideoModelOption[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [modelsLoading, setModelsLoading] = useState<boolean>(true);

  const [loading, setLoading] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string>("");
  const [error, setError] = useState<string>("");
  const [resultVideoUrl, setResultVideoUrl] = useState<string>("");

  const audioInputRef = useRef<HTMLInputElement>(null);
  const coverInputRef = useRef<HTMLInputElement>(null);
  const audioPreviewRef = useRef<string>("");
  const coverPreviewRef = useRef<string>("");
  const resultVideoRef = useRef<string>("");

  useEffect(() => {
    return () => {
      if (audioPreviewRef.current) URL.revokeObjectURL(audioPreviewRef.current);
      if (coverPreviewRef.current) URL.revokeObjectURL(coverPreviewRef.current);
      if (resultVideoRef.current) URL.revokeObjectURL(resultVideoRef.current);
    };
  }, []);

  // Accept audio handed off directly from Audio Studio
  useEffect(() => {
    if (!initialAudioFile) return;
    const timer = window.setTimeout(() => {
      if (audioPreviewRef.current) URL.revokeObjectURL(audioPreviewRef.current);
      const url = URL.createObjectURL(initialAudioFile);
      audioPreviewRef.current = url;
      setAudioFile(initialAudioFile);
      setAudioPreviewUrl(url);
      setError("");
    }, 0);
    return () => window.clearTimeout(timer);
  }, [initialAudioFile]);

  // Load available text-to-video models for AI Cinematic Music Video mode
  useEffect(() => {
    let active = true;
    async function loadModels() {
      setModelsLoading(true);
      try {
        const params = new URLSearchParams({
          generation_mode: "text-to-video",
          duration_seconds: String(durationSec),
          aspect_ratio: aspectRatio,
        });
        const res = await fetch(`/api/v1/videos/options?${params.toString()}`, {
          cache: "no-store",
        });
        if (!res.ok) return;
        const data = (await res.json()) as { models?: VideoModelOption[] };
        if (!active) return;
        const t2v = (data.models ?? []).filter(
          (m) =>
            m.mode === "text-to-video" &&
            !m.model.toLowerCase().includes("heygen") &&
            m.within_job_budget !== false,
        );
        setVideoModels(t2v);
        setSelectedModel((prev) => {
          if (t2v.some((m) => m.model === prev)) return prev;
          return t2v[0]?.model ?? "";
        });
      } finally {
        if (active) setModelsLoading(false);
      }
    }
    void loadModels();
    return () => {
      active = false;
    };
  }, [aspectRatio, durationSec]);

  const selectedOption =
    videoModels.find((m) => m.model === selectedModel) ?? videoModels[0] ?? null;

  const effectiveAiDuration =
    selectedOption && selectedOption.durations_seconds.includes(durationSec)
      ? durationSec
      : selectedOption?.durations_seconds[0] ?? 5;

  const estimatedCredits =
    mvMode === "cover-visualizer"
      ? 0
      : getNumericEstimate(
          selectedOption?.estimated_credits_by_duration,
          effectiveAiDuration,
        );

  const hasInsufficientCredits =
    mvMode === "ai-cinema" &&
    Boolean(token) &&
    sessionCredits !== null &&
    estimatedCredits !== undefined &&
    sessionCredits < estimatedCredits;

  function handleSelectAudio(file: File | undefined) {
    if (!file) return;
    if (file.size > MAX_AUDIO_BYTES) {
      setError("Audio file must be 25 MB or smaller.");
      return;
    }
    setError("");
    if (audioPreviewRef.current) URL.revokeObjectURL(audioPreviewRef.current);
    const url = URL.createObjectURL(file);
    audioPreviewRef.current = url;
    setAudioFile(file);
    setAudioPreviewUrl(url);
  }

  function handleSelectCover(file: File | undefined) {
    if (!file) return;
    if (file.size > MAX_IMAGE_BYTES) {
      setError("Cover image must be 10 MB or smaller.");
      return;
    }
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setError("Upload a JPEG, PNG, or WebP cover image.");
      return;
    }
    setError("");
    if (coverPreviewRef.current) URL.revokeObjectURL(coverPreviewRef.current);
    const url = URL.createObjectURL(file);
    coverPreviewRef.current = url;
    setCoverFile(file);
    setCoverPreviewUrl(url);
  }

  function replaceResultVideo(nextUrl: string) {
    if (resultVideoRef.current) URL.revokeObjectURL(resultVideoRef.current);
    resultVideoRef.current = nextUrl;
    setResultVideoUrl(nextUrl);
  }

  async function submitMusicVideo(accessToken: string) {
    if (!audioFile) {
      setError("Upload a music track (MP3, WAV, M4A, OGG, or FLAC) first.");
      return;
    }
    if (mvMode === "ai-cinema") {
      if (!selectedOption) {
        setError("No AI video models are currently available.");
        return;
      }
      if (!prompt.trim()) {
        setError("Describe the visual scene you want for your music video.");
        return;
      }
    }

    setLoading(true);
    setError("");
    replaceResultVideo("");

    try {
      let aiClipFile: File | null = null;

      if (mvMode === "ai-cinema" && selectedOption) {
        setStatusMessage("Step 1/2: Generating AI cinematic video scene...");
        const createRes = await fetch("/api/v1/videos", {
          method: "POST",
          headers: {
            Authorization: `Bearer ${accessToken}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            prompt: prompt.trim(),
            provider: selectedOption.provider,
            model: selectedOption.model,
            duration_seconds: effectiveAiDuration,
            ...(selectedOption.supported_resolutions?.[0]
              ? { resolution: selectedOption.supported_resolutions[0] }
              : {}),
            ...(selectedOption.supported_aspect_ratios?.includes(aspectRatio)
              ? { aspect_ratio: aspectRatio }
              : {}),
          }),
        });

        if (!createRes.ok) {
          if (createRes.status === 401) {
            window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
            onSessionExpired();
          }
          const errText = await readErrorMessage(createRes);
          if (
            errText.toLowerCase().includes("insufficient credit") ||
            (createRes.status === 400 && errText.toLowerCase().includes("credit"))
          ) {
            onOpenUpgrade();
          }
          throw new Error(errText);
        }

        const created = (await createRes.json()) as {
          job_id: string;
          status: string;
        };
        dispatchAuthChange();

        // Poll until video job completes
        let status = created.status;
        for (let attempt = 0; attempt < 120; attempt += 1) {
          if (status === "completed") break;
          if (status === "failed" || status === "cancelled") {
            throw new Error(
              "AI video rendering failed. Your video credits have been refunded.",
            );
          }
          await new Promise((resolve) => window.setTimeout(resolve, 3000));
          const pollRes = await fetch(`/api/v1/videos/${created.job_id}`, {
            headers: { Authorization: `Bearer ${accessToken}` },
          });
          if (!pollRes.ok) continue;
          const polled = (await pollRes.json()) as {
            status: string;
            error?: string | null;
          };
          status = polled.status;
          if (status === "failed") {
            throw new Error(
              polled.error ||
                "AI video rendering failed. Your credits have been refunded.",
            );
          }
        }

        if (status !== "completed") {
          throw new Error("Video rendering timed out. Check My Creations shortly.");
        }

        setStatusMessage("Step 2/2: Syncing your music track & beat waveform...");
        const dlRes = await fetch(`/api/v1/videos/${created.job_id}/download`, {
          headers: { Authorization: `Bearer ${accessToken}` },
        });
        if (!dlRes.ok) {
          throw new Error("Could not retrieve the generated AI video clip.");
        }
        const clipBlob = await dlRes.blob();
        aiClipFile = new File([clipBlob], "ai-scene.mp4", { type: "video/mp4" });
      } else {
        setStatusMessage("Composing synced Music Video with beat waveform...");
      }

      // Mux music + visual via backend ffmpeg composer (supports up to 4-min full songs)
      const form = new FormData();
      form.set("audio", audioFile);
      form.set("aspect_ratio", aspectRatio);
      form.set("start_sec", String(Math.max(0, startSec)));
      form.set("duration_sec", String(outputDuration));
      form.set("visualizer", String(showWaveform));
      if (aiClipFile) {
        form.set("video_clip", aiClipFile);
      } else if (coverFile) {
        form.set("cover_image", coverFile);
      }

      const composeRes = await fetch("/api/v1/tools/music-video/compose", {
        method: "POST",
        headers: { Authorization: `Bearer ${accessToken}` },
        body: form,
      });

      if (!composeRes.ok) {
        if (composeRes.status === 401) {
          window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
          onSessionExpired();
        }
        throw new Error(await readErrorMessage(composeRes));
      }

      const videoBlob = await composeRes.blob();
      replaceResultVideo(URL.createObjectURL(videoBlob));
      setStatusMessage("");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Music video creation failed.",
      );
      setStatusMessage("");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!audioFile) {
      setError("Upload a music track (MP3, WAV, M4A, OGG, or FLAC) first.");
      return;
    }
    if (mvMode === "ai-cinema" && !prompt.trim()) {
      setError("Describe the visual scene for your AI music video.");
      return;
    }
    if (!token) {
      onRequireAuth(submitMusicVideo);
      return;
    }
    if (hasInsufficientCredits) {
      onOpenUpgrade();
      return;
    }
    await submitMusicVideo(token);
  }

  return (
    <div className="space-y-4">
      {/* Mode Switch: AI Cinematic Music Video vs Instant Cover Art Visualizer */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 py-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Music Video Mode
        </span>
        <div className="inline-flex items-center rounded-full border border-white/10 bg-[#070b16] p-0.5">
          <button
            type="button"
            onClick={() => setMvMode("ai-cinema")}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
              mvMode === "ai-cinema"
                ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-sm"
                : "text-slate-300 hover:text-white"
            }`}
          >
            <Film className="h-3 w-3 shrink-0" />
            <span>AI Cinematic Video</span>
          </button>
          <button
            type="button"
            onClick={() => setMvMode("cover-visualizer")}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
              mvMode === "cover-visualizer"
                ? "bg-white text-zinc-950 shadow-sm"
                : "text-slate-300 hover:text-white"
            }`}
          >
            <AudioLines className="h-3 w-3 shrink-0" />
            <span>Cover Art &amp; Visualizer (Free)</span>
          </button>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        {/* Step 1: Upload Music Track */}
        <div className="rounded-2xl border border-dashed border-white/15 bg-[#070b16] p-3.5 transition hover:border-violet-500/50">
          <input
            ref={audioInputRef}
            type="file"
            accept="audio/*,.mp3,.wav,.m4a,.ogg,.flac,.aac"
            className="hidden"
            onChange={(e: ChangeEvent<HTMLInputElement>) =>
              handleSelectAudio(e.target.files?.[0])
            }
          />
          {audioFile ? (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-violet-500/20 text-violet-300">
                    <Music className="h-4 w-4" />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-xs sm:text-sm font-semibold text-white">
                      {audioFile.name}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      {(audioFile.size / (1024 * 1024)).toFixed(2)} MB · Ready to sync
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => audioInputRef.current?.click()}
                    className="rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 text-[11px] font-semibold text-slate-200 hover:bg-white/10"
                  >
                    Replace
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAudioFile(null);
                      setAudioPreviewUrl("");
                    }}
                    aria-label="Remove music file"
                    className="rounded-lg p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>
              {audioPreviewUrl && (
                <audio controls src={audioPreviewUrl} className="w-full h-9 rounded-lg" />
              )}
            </div>
          ) : (
            <button
              type="button"
              onClick={() => audioInputRef.current?.click()}
              className="flex w-full flex-col items-center justify-center py-4 text-center"
            >
              <Upload className="h-6 w-6 text-violet-400 mb-1.5" />
              <span className="text-sm font-semibold text-white">
                Upload Your Music Track
              </span>
              <span className="mt-0.5 text-xs text-slate-400">
                MP3, WAV, M4A, OGG, FLAC (up to 25 MB) — or send directly from Audio Studio
              </span>
            </button>
          )}
        </div>

        {/* Step 2: Visual Prompt (AI Cinema) OR Cover Image Upload (Visualizer) */}
        {mvMode === "ai-cinema" ? (
          <div className="space-y-2.5">
            <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 no-scrollbar">
              <span className="shrink-0 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                Visual Themes:
              </span>
              {VISUAL_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => {
                    setPrompt(preset.prompt);
                    setAspectRatio(preset.aspectRatio);
                  }}
                  className="shrink-0 rounded-full border border-white/10 bg-[#070b16] px-2.5 py-1 text-[11px] font-semibold text-slate-300 transition hover:border-violet-500/40 hover:text-white"
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <div className="rounded-2xl border border-white/10 bg-[#070b16] p-3 transition focus-within:border-violet-500/70">
              <div className="flex items-center justify-between mb-1.5">
                <label
                  htmlFor="mv-prompt"
                  className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400"
                >
                  <Film className="h-3.5 w-3.5 text-violet-400" />
                  <span>Music Video Visual Scene</span>
                </label>
                <span className="text-[11px] text-slate-500">{prompt.length}/1500</span>
              </div>
              <textarea
                id="mv-prompt"
                rows={3}
                maxLength={1500}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Describe the music video visuals — mood, lighting, scenery, camera movement..."
                className="w-full resize-none bg-transparent text-sm text-white placeholder-slate-400 outline-none leading-relaxed"
              />
            </div>
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-white/15 bg-[#070b16] p-3.5">
            <input
              ref={coverInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e: ChangeEvent<HTMLInputElement>) =>
                handleSelectCover(e.target.files?.[0])
              }
            />
            {coverPreviewUrl ? (
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={coverPreviewUrl}
                    alt="Album cover preview"
                    className="h-16 w-16 rounded-xl object-cover border border-white/15"
                  />
                  <div>
                    <p className="text-xs sm:text-sm font-semibold text-white">
                      {coverFile?.name}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      Smooth Ken Burns cinema zoom will be applied
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setCoverFile(null);
                    setCoverPreviewUrl("");
                  }}
                  aria-label="Remove cover art"
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => coverInputRef.current?.click()}
                className="flex w-full items-center justify-center gap-2.5 py-2.5 text-center"
              >
                <ImageIcon className="h-5 w-5 text-violet-400" />
                <span className="text-xs sm:text-sm font-semibold text-slate-200">
                  Add Album Cover / Photo (Optional — defaults to sleek dark waveform canvas)
                </span>
              </button>
            )}
          </div>
        )}

        {/* Controls Grid */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
          {mvMode === "ai-cinema" && (
            <div className="col-span-2 lg:col-span-1 rounded-xl border border-white/10 bg-[#070b16] p-2.5">
              <label
                htmlFor="mv-model"
                className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400"
              >
                <SlidersHorizontal className="h-3 w-3 text-violet-400" />
                <span>Video Model</span>
              </label>
              <select
                id="mv-model"
                value={selectedOption?.model ?? ""}
                onChange={(e) => setSelectedModel(e.target.value)}
                disabled={modelsLoading || videoModels.length === 0}
                className="w-full bg-transparent text-xs sm:text-sm font-semibold text-white outline-none"
              >
                {videoModels.map((m) => (
                  <option key={m.model} value={m.model} className="bg-[#0c1527] text-white">
                    {m.name}
                  </option>
                ))}
                {!selectedOption && (
                  <option value="" className="bg-[#0c1527]">
                    {modelsLoading ? "Loading..." : "Unavailable"}
                  </option>
                )}
              </select>
            </div>
          )}

          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
            <div className="flex items-center gap-1.5 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <Crop className="h-3 w-3 text-violet-400" />
              <span>Aspect Ratio</span>
            </div>
            <div className="flex items-center gap-1">
              {(["9:16", "1:1", "16:9"] as const).map((ratio) => (
                <button
                  key={ratio}
                  type="button"
                  onClick={() => setAspectRatio(ratio)}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-semibold transition ${
                    aspectRatio === ratio
                      ? "bg-violet-600 text-white"
                      : "bg-white/5 text-slate-400 hover:text-white"
                  }`}
                >
                  {ratio}
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
            <label
              htmlFor="mv-start"
              className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400"
            >
              <Clock className="h-3 w-3 text-violet-400" />
              <span>Music Start (sec)</span>
            </label>
            <input
              id="mv-start"
              type="number"
              min={0}
              max={600}
              step={1}
              value={startSec}
              onChange={(e) => setStartSec(Math.max(0, Number(e.target.value) || 0))}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none"
            />
          </div>

          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5">
            <label
              htmlFor="mv-duration"
              className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400"
            >
              <Clock className="h-3 w-3 text-violet-400" />
              <span>Song Video Length</span>
            </label>
            <select
              id="mv-duration"
              value={outputDuration}
              onChange={(e) => setOutputDuration(Number(e.target.value))}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none"
            >
              <option value={0} className="bg-[#0c1527] text-white">
                Full Song (up to 4 min)
              </option>
              <option value={120} className="bg-[#0c1527] text-white">
                2 minutes (120s)
              </option>
              <option value={180} className="bg-[#0c1527] text-white">
                3 minutes (180s)
              </option>
              <option value={90} className="bg-[#0c1527] text-white">
                1.5 minutes (90s)
              </option>
              <option value={60} className="bg-[#0c1527] text-white">
                1 minute (60s)
              </option>
              <option value={30} className="bg-[#0c1527] text-white">
                30 seconds (Reel)
              </option>
              <option value={15} className="bg-[#0c1527] text-white">
                15 seconds (Short)
              </option>
            </select>
          </div>
        </div>

        {/* Waveform Overlay Toggle */}
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-300">
          <input
            type="checkbox"
            checked={showWaveform}
            onChange={(e) => setShowWaveform(e.target.checked)}
            className="rounded border-white/20 bg-[#070b16] text-violet-600 focus:ring-violet-500"
          />
          <span>Overlay live glowing audio beat waveform bar</span>
        </label>

        {/* Submit CTA */}
        <div className="flex justify-center">
          <button
            type="submit"
            disabled={loading || !audioFile}
            className="w-full max-w-md flex items-center justify-center gap-2 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] py-3.5 px-8 text-sm sm:text-base font-bold text-white shadow-xl transition hover:brightness-110 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? (
              <>
                <div className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                <span>{statusMessage || "Creating Music Video..."}</span>
              </>
            ) : hasInsufficientCredits ? (
              <span>✦ Insufficient Credits — Upgrade Plan</span>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                <span>
                  {mvMode === "ai-cinema"
                    ? "Generate AI Music Video"
                    : "Create Music Video (Free)"}
                </span>
              </>
            )}
          </button>
        </div>

        {/* Cost Footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.08] pt-3 text-xs text-slate-300">
          <div className="flex items-center gap-1.5">
            <span className="text-slate-400">Estimated cost:</span>
            <strong className="font-semibold text-violet-400">
              {mvMode === "cover-visualizer"
                ? "Free (0 Credits)"
                : estimatedCredits === undefined
                  ? "Unavailable"
                  : `${estimatedCredits} ${estimatedCredits === 1 ? "Credit" : "Credits"}`}
            </strong>
            {mvMode === "ai-cinema" && estimatedCredits !== undefined && (
              <span className="text-[11px] font-medium text-emerald-300/90">
                (~₹{Math.max(1, Math.round(estimatedCredits * INR_PER_CREDIT))})
              </span>
            )}
          </div>
          <span className="text-[11px] text-slate-400">
            Synced MP4 · Smooth audio fade-in &amp; fade-out
          </span>
        </div>

        {error && (
          <p role="alert" className="text-xs text-red-300">
            {error}
          </p>
        )}
      </form>

      {/* Finished Music Video Preview & Download */}
      {resultVideoUrl && (
        <div className="rounded-2xl border border-white/10 bg-[#070e1c] p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-300">
              <Film className="h-3.5 w-3.5" />
              <span>Music Video Ready</span>
            </span>
            <a
              href={resultVideoUrl}
              download="trelon-music-video.mp4"
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-semibold text-white shadow transition hover:brightness-110"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download MP4</span>
            </a>
          </div>
          <video
            controls
            playsInline
            src={resultVideoUrl}
            className="mx-auto max-h-[460px] w-full rounded-xl bg-black object-contain"
          />
        </div>
      )}
    </div>
  );
}
