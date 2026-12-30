"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Camera,
  Check,
  Download,
  Film,
  Loader2,
  Maximize2,
  MessageSquareQuote,
  Pipette,
  Plus,
  RefreshCcw,
  Scissors,
  Sparkles,
  Trash2,
  Upload,
  Volume2,
  VolumeX,
  Wand2,
} from "lucide-react";

export type ToolId =
  | "video-editor"
  | "subtitles"
  | "bg-remove"
  | "upscale"
  | "frame-extractor"
  | "convert";

export type CreativeToolMeta = {
  id: ToolId;
  name: string;
  badge: string;
  engine: "Server FFmpeg" | "Instant Browser";
  description: string;
  icon: typeof Scissors;
};

export const CREATIVE_TOOL_LIST: CreativeToolMeta[] = [
  {
    id: "video-editor",
    name: "Video Editor",
    badge: "Essential",
    engine: "Server FFmpeg",
    icon: Scissors,
    description: "Trim, crop aspect ratio, adjust playback speed, mute audio, and export H.264 MP4.",
  },
  {
    id: "subtitles",
    name: "Subtitles",
    badge: "Auto AI",
    engine: "Server FFmpeg",
    icon: MessageSquareQuote,
    description: "Auto-split scripts into timed captions, preview live, export SRT/VTT, or burn into MP4.",
  },
  {
    id: "bg-remove",
    name: "Background Removal",
    badge: "Instant",
    engine: "Instant Browser",
    icon: Wand2,
    description: "Remove backgrounds with smart edge-flood or eyedropper color key & transparent PNG export.",
  },
  {
    id: "upscale",
    name: "Image Upscale",
    badge: "4K Clarity",
    engine: "Instant Browser",
    icon: Maximize2,
    description: "Progressive 2×–4× upscaling (up to 4K) with unsharp-mask clarity sharpening.",
  },
  {
    id: "frame-extractor",
    name: "Frame Extractor",
    badge: "Precision",
    engine: "Instant Browser",
    icon: Film,
    description: "Scrub frame-by-frame or auto-extract 6 keyframes at full native resolution.",
  },
  {
    id: "convert",
    name: "Format Convert",
    badge: "Universal",
    engine: "Server FFmpeg",
    icon: RefreshCcw,
    description: "Convert video clips between MP4, MOV, WebM, and high-quality Animated GIF.",
  },
];

interface CreativeToolsWorkspaceProps {
  activeTool: ToolId | null;
  onSelectTool: (tool: ToolId | null) => void;
  token: string | null;
}

function formatTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return "0:00.0";
  const mins = Math.floor(sec / 60);
  const rem = sec % 60;
  return `${mins}:${rem.toFixed(1).padStart(4, "0")}`;
}

function formatSrtTimestamp(sec: number): string {
  const safe = Math.max(0, sec);
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = Math.floor(safe % 60);
  const ms = Math.round((safe - Math.floor(safe)) * 1000);
  const pad2 = (n: number) => String(n).padStart(2, "0");
  const pad3 = (n: number) => String(n).padStart(3, "0");
  return `${pad2(hrs)}:${pad2(mins)}:${pad2(secs)},${pad3(ms)}`;
}

function triggerDownloadUrl(url: string, filename: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

/* ============================================================================
 * 1. VIDEO EDITOR (Trim, Crop, Speed, Mute -> FFmpeg MP4)
 * ============================================================================ */
function VideoEditorTool({ token }: { token: string | null }) {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [duration, setDuration] = useState<number>(10);
  const [startSec, setStartSec] = useState<number>(0);
  const [endSec, setEndSec] = useState<number>(10);
  const [aspectRatio, setAspectRatio] = useState<string>("original");
  const [speed, setSpeed] = useState<number>(1);
  const [mute, setMute] = useState<boolean>(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultUrl, setResultUrl] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      if (resultUrl) URL.revokeObjectURL(resultUrl);
    };
  }, [previewUrl, resultUrl]);

  const handleFile = (f: File | null) => {
    if (!f) return;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    if (resultUrl) URL.revokeObjectURL(resultUrl);
    setResultUrl(null);
    setError(null);
    setFile(f);
    setPreviewUrl(URL.createObjectURL(f));
  };

  const handleLoadedMetadata = () => {
    const v = videoRef.current;
    if (!v || !Number.isFinite(v.duration)) return;
    const dur = Math.max(0.5, Number(v.duration.toFixed(1)));
    setDuration(dur);
    setStartSec(0);
    setEndSec(dur);
  };

  const handleExport = async () => {
    if (!file) return;
    if (!token) {
      setError("Please sign in to render and export edited videos.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("video", file);
      form.append("start_sec", String(startSec));
      form.append("end_sec", String(endSec));
      form.append("aspect_ratio", aspectRatio);
      form.append("speed", String(speed));
      form.append("mute", String(mute));

      const res = await fetch("/api/v1/tools/video-edit", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `Export failed (${res.status})`);
      }

      const blob = await res.blob();
      if (resultUrl) URL.revokeObjectURL(resultUrl);
      const url = URL.createObjectURL(blob);
      setResultUrl(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not process video.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      {/* Left: Video Player & Dropzone */}
      <div className="lg:col-span-7 space-y-3">
        <div className="rounded-2xl border border-white/[0.08] bg-[#0B0C10] p-4">
          {!previewUrl ? (
            <label className="flex min-h-[280px] cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-white/15 bg-white/[0.02] p-6 text-center transition hover:border-sky-400/50 hover:bg-white/[0.04]">
              <Upload className="h-8 w-8 text-sky-400" />
              <div>
                <p className="text-sm font-semibold text-white">Upload a video clip to edit</p>
                <p className="mt-1 text-xs text-zinc-400">MP4, MOV, WebM, MKV up to 100 MB</p>
              </div>
              <input
                type="file"
                accept="video/*"
                className="hidden"
                onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
              />
            </label>
          ) : (
            <div className="space-y-3">
              <div className="relative overflow-hidden rounded-xl bg-black">
                <video
                  ref={videoRef}
                  src={resultUrl ?? previewUrl}
                  controls
                  muted={mute}
                  onLoadedMetadata={handleLoadedMetadata}
                  className="max-h-[360px] w-full object-contain"
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-400">
                <span className="truncate font-medium text-zinc-200">
                  {resultUrl ? "Edited Output Ready" : file?.name}
                </span>
                <label className="cursor-pointer rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-white/10">
                  Change Video
                  <input
                    type="file"
                    accept="video/*"
                    className="hidden"
                    onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
                  />
                </label>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Right: Edit Controls */}
      <div className="lg:col-span-5 space-y-4 rounded-2xl border border-white/[0.08] bg-[#121318] p-5">
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Trim Range
            </span>
            <span className="font-mono text-xs text-sky-300">
              {formatTime(startSec)} → {formatTime(endSec)} ({Math.max(0, endSec - startSec).toFixed(1)}s)
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] text-zinc-400">Start (sec)</label>
              <input
                type="number"
                min={0}
                max={Math.max(0, endSec - 0.2)}
                step={0.1}
                value={startSec}
                onChange={(e) => setStartSec(Math.max(0, Math.min(Number(e.target.value), endSec - 0.2)))}
                className="studio-input mt-1 w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="text-[11px] text-zinc-400">End (sec)</label>
              <input
                type="number"
                min={startSec + 0.2}
                max={duration}
                step={0.1}
                value={endSec}
                onChange={(e) => setEndSec(Math.min(duration, Math.max(Number(e.target.value), startSec + 0.2)))}
                className="studio-input mt-1 w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <input
              type="range"
              min={0}
              max={duration}
              step={0.1}
              value={startSec}
              onChange={(e) => {
                const v = Number(e.target.value);
                if (v < endSec - 0.2) {
                  setStartSec(v);
                  if (videoRef.current) videoRef.current.currentTime = v;
                }
              }}
              className="w-full accent-sky-400"
            />
            <input
              type="range"
              min={0}
              max={duration}
              step={0.1}
              value={endSec}
              onChange={(e) => {
                const v = Number(e.target.value);
                if (v > startSec + 0.2) setEndSec(v);
              }}
              className="w-full accent-indigo-400"
            />
          </div>
        </div>

        {/* Aspect Ratio Crop */}
        <div className="space-y-2 border-t border-white/[0.08] pt-4">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Crop Aspect Ratio
          </span>
          <div className="grid grid-cols-5 gap-1.5">
            {["original", "9:16", "1:1", "16:9", "4:5"].map((ratio) => (
              <button
                key={ratio}
                type="button"
                onClick={() => setAspectRatio(ratio)}
                className={`rounded-lg py-1.5 text-xs font-semibold transition ${
                  aspectRatio === ratio
                    ? "bg-white text-zinc-950"
                    : "border border-white/10 bg-[#0B0C10] text-zinc-300 hover:text-white"
                }`}
              >
                {ratio === "original" ? "Orig" : ratio}
              </button>
            ))}
          </div>
        </div>

        {/* Speed & Audio */}
        <div className="space-y-2 border-t border-white/[0.08] pt-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Speed
            </span>
            <span className="font-mono text-xs text-zinc-200">{speed.toFixed(2)}×</span>
          </div>
          <div className="grid grid-cols-6 gap-1.5">
            {[0.5, 0.75, 1, 1.25, 1.5, 2].map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setSpeed(s)}
                className={`rounded-lg py-1.5 font-mono text-[11px] font-semibold transition ${
                  speed === s
                    ? "bg-white text-zinc-950"
                    : "border border-white/10 bg-[#0B0C10] text-zinc-300 hover:text-white"
                }`}
              >
                {s}×
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setMute((m) => !m)}
            className={`mt-2 flex w-full items-center justify-between rounded-xl border px-3 py-2 text-xs font-medium transition ${
              mute
                ? "border-amber-400/40 bg-amber-400/10 text-amber-200"
                : "border-white/10 bg-[#0B0C10] text-zinc-300 hover:text-white"
            }`}
          >
            <span className="flex items-center gap-2">
              {mute ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
              {mute ? "Audio Muted (Silent Output)" : "Keep Original Audio"}
            </span>
            <span className="font-mono text-[10px] uppercase">{mute ? "OFF" : "ON"}</span>
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 p-3 text-xs text-rose-200">
            {error}{" "}
            {!token && (
              <Link href="/login" className="underline font-semibold text-white">
                Sign in →
              </Link>
            )}
          </div>
        )}

        <div className="flex flex-col gap-2 pt-2">
          <button
            type="button"
            disabled={!file || busy}
            onClick={handleExport}
            className="flex w-full items-center justify-center gap-2 rounded-full bg-white py-2.5 text-xs font-semibold text-zinc-950 transition hover:bg-zinc-200 disabled:opacity-45"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Scissors className="h-4 w-4" />}
            <span>{busy ? "Rendering with FFmpeg..." : "Render Edited MP4"}</span>
          </button>

          {resultUrl && (
            <button
              type="button"
              onClick={() => triggerDownloadUrl(resultUrl, "trelon-edited.mp4")}
              className="flex w-full items-center justify-center gap-2 rounded-full border border-emerald-400/40 bg-emerald-500/15 py-2.5 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/25"
            >
              <Download className="h-4 w-4" />
              <span>Download Edited MP4</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

/* ============================================================================
 * 2. SUBTITLES (Auto-Split Script + Live Overlay + SRT/VTT + FFmpeg Burn-in)
 * ============================================================================ */
type SubtitleCue = {
  id: string;
  start: number;
  end: number;
  text: string;
};

function SubtitlesTool({ token }: { token: string | null }) {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [duration, setDuration] = useState<number>(10);
  const [currentTime, setCurrentTime] = useState<number>(0);
  const [scriptInput, setScriptInput] = useState("");
  const [cues, setCues] = useState<SubtitleCue[]>([
    { id: "c1", start: 0.2, end: 3.0, text: "Welcome to TRELON AI Studio" },
    { id: "c2", start: 3.1, end: 6.2, text: "Create cinema-grade videos in seconds" },
  ]);
  const [style, setStyle] = useState<"classic" | "yellow" | "box">("classic");
  const [position, setPosition] = useState<"bottom" | "center" | "top">("bottom");
  const [fontSize, setFontSize] = useState<number>(24);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultUrl, setResultUrl] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      if (resultUrl) URL.revokeObjectURL(resultUrl);
    };
  }, [previewUrl, resultUrl]);

  const handleFile = (f: File | null) => {
    if (!f) return;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    if (resultUrl) URL.revokeObjectURL(resultUrl);
    setResultUrl(null);
    setError(null);
    setFile(f);
    setPreviewUrl(URL.createObjectURL(f));
  };

  const buildSrt = () =>
    cues
      .filter((c) => c.text.trim())
      .map(
        (c, idx) =>
          `${idx + 1}\n${formatSrtTimestamp(c.start)} --> ${formatSrtTimestamp(c.end)}\n${c.text.trim()}\n`,
      )
      .join("\n");

  const buildVtt = () =>
    "WEBVTT\n\n" +
    cues
      .filter((c) => c.text.trim())
      .map(
        (c) =>
          `${formatSrtTimestamp(c.start).replace(",", ".")} --> ${formatSrtTimestamp(c.end).replace(",", ".")}\n${c.text.trim()}\n`,
      )
      .join("\n");

  const handleAutoSplit = () => {
    const words = scriptInput.trim().split(/\s+/).filter(Boolean);
    if (words.length === 0) return;
    const chunkSize = 6;
    const chunks: string[] = [];
    for (let i = 0; i < words.length; i += chunkSize) {
      chunks.push(words.slice(i, i + chunkSize).join(" "));
    }
    const segLen = Math.max(1.2, duration / chunks.length);
    const nextCues: SubtitleCue[] = chunks.map((text, idx) => ({
      id: `auto-${Date.now()}-${idx}`,
      start: Number((idx * segLen).toFixed(1)),
      end: Number(Math.min(duration, (idx + 1) * segLen - 0.1).toFixed(1)),
      text,
    }));
    setCues(nextCues);
  };

  const handleDownloadText = (content: string, filename: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    triggerDownloadUrl(url, filename);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const handleBurnVideo = async () => {
    if (!file) return;
    if (!token) {
      setError("Please sign in to burn subtitles directly into MP4 (SRT/VTT download is free without login).");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("video", file);
      form.append("srt_content", buildSrt());
      form.append("font_size", String(fontSize));
      form.append("position", position);
      form.append("style", style);

      const res = await fetch("/api/v1/tools/subtitles", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `Subtitle burn-in failed (${res.status})`);
      }

      const blob = await res.blob();
      if (resultUrl) URL.revokeObjectURL(resultUrl);
      setResultUrl(URL.createObjectURL(blob));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not burn subtitles.");
    } finally {
      setBusy(false);
    }
  };

  const activeCue = cues.find((c) => currentTime >= c.start && currentTime <= c.end);

  const posClass =
    position === "top"
      ? "top-5"
      : position === "center"
        ? "top-1/2 -translate-y-1/2"
        : "bottom-12";

  const styleClass =
    style === "yellow"
      ? "text-amber-300 drop-shadow-[0_2px_6px_rgba(0,0,0,0.95)] font-extrabold"
      : style === "box"
        ? "bg-black/80 text-white px-3 py-1 rounded-lg font-bold"
        : "text-white drop-shadow-[0_2px_6px_rgba(0,0,0,0.95)] font-bold";

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div className="lg:col-span-6 space-y-3">
        <div className="rounded-2xl border border-white/[0.08] bg-[#0B0C10] p-4">
          {!previewUrl ? (
            <label className="flex min-h-[260px] cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-white/15 bg-white/[0.02] p-6 text-center transition hover:border-sky-400/50">
              <MessageSquareQuote className="h-8 w-8 text-sky-400" />
              <div>
                <p className="text-sm font-semibold text-white">Upload video for captions</p>
                <p className="mt-1 text-xs text-zinc-400">Preview live animated captions & burn into MP4</p>
              </div>
              <input
                type="file"
                accept="video/*"
                className="hidden"
                onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
              />
            </label>
          ) : (
            <div className="space-y-3">
              <div className="relative overflow-hidden rounded-xl bg-black">
                <video
                  ref={videoRef}
                  src={resultUrl ?? previewUrl}
                  controls
                  onLoadedMetadata={() => {
                    const v = videoRef.current;
                    if (v && Number.isFinite(v.duration)) {
                      setDuration(Math.max(1, Number(v.duration.toFixed(1))));
                    }
                  }}
                  onTimeUpdate={() => {
                    if (videoRef.current) setCurrentTime(videoRef.current.currentTime);
                  }}
                  className="max-h-[340px] w-full object-contain"
                />
                {!resultUrl && activeCue && (
                  <div
                    className={`pointer-events-none absolute inset-x-4 text-center ${posClass}`}
                  >
                    <span
                      style={{ fontSize: `${Math.min(28, Math.max(13, fontSize * 0.72))}px` }}
                      className={`inline-block leading-snug ${styleClass}`}
                    >
                      {activeCue.text}
                    </span>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-400">
                <span>
                  {resultUrl ? "Subtitled MP4 Ready" : `${file?.name} (${duration}s)`}
                </span>
                <label className="cursor-pointer rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-zinc-200 hover:bg-white/10">
                  Change Video
                  <input
                    type="file"
                    accept="video/*"
                    className="hidden"
                    onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
                  />
                </label>
              </div>
            </div>
          )}
        </div>

        {/* Auto-Split Script Box */}
        <div className="rounded-2xl border border-white/[0.08] bg-[#121318] p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-white">Auto-Time Script into Captions</span>
            <span className="text-[11px] text-zinc-400">Synced to {duration}s</span>
          </div>
          <textarea
            rows={2}
            value={scriptInput}
            onChange={(e) => setScriptInput(e.target.value)}
            placeholder="Paste your voiceover or ad script here to auto-generate timed subtitle cues..."
            className="studio-input w-full rounded-xl p-2.5 text-xs"
          />
          <button
            type="button"
            disabled={!scriptInput.trim()}
            onClick={handleAutoSplit}
            className="inline-flex items-center gap-1.5 rounded-lg border border-sky-400/35 bg-sky-500/15 px-3 py-1.5 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 disabled:opacity-40"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>Auto-Generate Timed Cues</span>
          </button>
        </div>
      </div>

      {/* Right: Caption Cues & Style Controls */}
      <div className="lg:col-span-6 space-y-4 rounded-2xl border border-white/[0.08] bg-[#121318] p-5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Caption Timeline ({cues.length})
          </span>
          <button
            type="button"
            onClick={() => {
              const lastEnd = cues.length > 0 ? cues[cues.length - 1].end : 0;
              setCues((prev) => [
                ...prev,
                {
                  id: `cue-${Date.now()}`,
                  start: Number((lastEnd + 0.1).toFixed(1)),
                  end: Number(Math.min(duration, lastEnd + 2.5).toFixed(1)),
                  text: "New caption line",
                },
              ]);
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-white/10"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Cue
          </button>
        </div>

        <div className="max-h-52 space-y-2 overflow-y-auto pr-1">
          {cues.map((cue) => (
            <div
              key={cue.id}
              className="rounded-xl border border-white/[0.08] bg-[#0B0C10] p-2.5 space-y-2"
            >
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  step={0.1}
                  min={0}
                  value={cue.start}
                  onChange={(e) =>
                    setCues((prev) =>
                      prev.map((c) => (c.id === cue.id ? { ...c, start: Number(e.target.value) } : c)),
                    )
                  }
                  className="studio-input w-20 rounded-lg px-2 py-1 font-mono text-[11px]"
                />
                <span className="text-[11px] text-zinc-500">→</span>
                <input
                  type="number"
                  step={0.1}
                  min={0}
                  value={cue.end}
                  onChange={(e) =>
                    setCues((prev) =>
                      prev.map((c) => (c.id === cue.id ? { ...c, end: Number(e.target.value) } : c)),
                    )
                  }
                  className="studio-input w-20 rounded-lg px-2 py-1 font-mono text-[11px]"
                />
                <button
                  type="button"
                  aria-label="Remove cue"
                  onClick={() => setCues((prev) => prev.filter((c) => c.id !== cue.id))}
                  className="ml-auto rounded-lg p-1 text-zinc-500 hover:bg-white/5 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <input
                type="text"
                value={cue.text}
                onChange={(e) =>
                  setCues((prev) =>
                    prev.map((c) => (c.id === cue.id ? { ...c, text: e.target.value } : c)),
                  )
                }
                className="studio-input w-full rounded-lg px-2.5 py-1.5 text-xs"
              />
            </div>
          ))}
        </div>

        {/* Style & Position */}
        <div className="grid grid-cols-2 gap-3 border-t border-white/[0.08] pt-3">
          <div>
            <span className="text-[11px] text-zinc-400">Style</span>
            <div className="mt-1 grid grid-cols-3 gap-1">
              {(["classic", "yellow", "box"] as const).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setStyle(s)}
                  className={`rounded-lg py-1.5 text-[11px] font-semibold capitalize ${
                    style === s ? "bg-white text-zinc-950" : "border border-white/10 bg-[#0B0C10] text-zinc-300"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
          <div>
            <span className="text-[11px] text-zinc-400">Position</span>
            <div className="mt-1 grid grid-cols-3 gap-1">
              {(["bottom", "center", "top"] as const).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPosition(p)}
                  className={`rounded-lg py-1.5 text-[11px] font-semibold capitalize ${
                    position === p ? "bg-white text-zinc-950" : "border border-white/10 bg-[#0B0C10] text-zinc-300"
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between gap-3">
          <span className="text-xs text-zinc-400">Font Size ({fontSize}px)</span>
          <input
            type="range"
            min={16}
            max={40}
            value={fontSize}
            onChange={(e) => setFontSize(Number(e.target.value))}
            className="w-40 accent-sky-400"
          />
        </div>

        {error && (
          <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 p-3 text-xs text-rose-200">
            {error}{" "}
            {!token && (
              <Link href="/login" className="underline font-semibold text-white">
                Sign in →
              </Link>
            )}
          </div>
        )}

        <div className="grid grid-cols-2 gap-2 pt-1">
          <button
            type="button"
            onClick={() => handleDownloadText(buildSrt(), "trelon-captions.srt", "text/plain")}
            className="rounded-xl border border-white/10 bg-[#0B0C10] py-2 text-xs font-semibold text-zinc-200 hover:bg-white/10"
          >
            Download .SRT
          </button>
          <button
            type="button"
            onClick={() => handleDownloadText(buildVtt(), "trelon-captions.vtt", "text/vtt")}
            className="rounded-xl border border-white/10 bg-[#0B0C10] py-2 text-xs font-semibold text-zinc-200 hover:bg-white/10"
          >
            Download .VTT
          </button>
        </div>

        <button
          type="button"
          disabled={!file || busy || cues.length === 0}
          onClick={handleBurnVideo}
          className="flex w-full items-center justify-center gap-2 rounded-full bg-white py-2.5 text-xs font-semibold text-zinc-950 transition hover:bg-zinc-200 disabled:opacity-45"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <MessageSquareQuote className="h-4 w-4" />}
          <span>{busy ? "Burning Subtitles into MP4..." : "Burn Subtitles into MP4"}</span>
        </button>

        {resultUrl && (
          <button
            type="button"
            onClick={() => triggerDownloadUrl(resultUrl, "trelon-subtitled.mp4")}
            className="flex w-full items-center justify-center gap-2 rounded-full border border-emerald-400/40 bg-emerald-500/15 py-2.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25"
          >
            <Download className="h-4 w-4" />
            <span>Download Subtitled MP4</span>
          </button>
        )}
      </div>
    </div>
  );
}

/* ============================================================================
 * 3. BACKGROUND REMOVAL (Client-side Edge Flood + Color Key -> Transparent PNG)
 * ============================================================================ */
function BackgroundRemovalTool() {
  const [sourceUrl, setSourceUrl] = useState<string | null>(null);
  const [outputUrl, setOutputUrl] = useState<string | null>(null);
  const [mode, setMode] = useState<"edge-flood" | "global-key">("edge-flood");
  const [tolerance, setTolerance] = useState<number>(36);
  const [softness, setSoftness] = useState<number>(12);
  const [targetColor, setTargetColor] = useState<[number, number, number] | null>(null);
  const [dims, setDims] = useState<{ w: number; h: number } | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    return () => {
      if (sourceUrl) URL.revokeObjectURL(sourceUrl);
    };
  }, [sourceUrl]);

  const processCutout = useCallback(() => {
    const img = imgRef.current;
    if (!img || !img.naturalWidth) return;

    const w = img.naturalWidth;
    const h = img.naturalHeight;
    setDims({ w, h });

    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.drawImage(img, 0, 0, w, h);
    const imgData = ctx.getImageData(0, 0, w, h);
    const data = imgData.data;

    // Sample average of 4 corners if no explicit targetColor picked
    const samplePixel = (x: number, y: number): [number, number, number] => {
      const i = (y * w + x) * 4;
      return [data[i], data[i + 1], data[i + 2]];
    };

    const refColor: [number, number, number] =
      targetColor ??
      (() => {
        const c1 = samplePixel(0, 0);
        const c2 = samplePixel(w - 1, 0);
        const c3 = samplePixel(0, h - 1);
        const c4 = samplePixel(w - 1, h - 1);
        return [
          Math.round((c1[0] + c2[0] + c3[0] + c4[0]) / 4),
          Math.round((c1[1] + c2[1] + c3[1] + c4[1]) / 4),
          Math.round((c1[2] + c2[2] + c3[2] + c4[2]) / 4),
        ];
      })();

    const colorDist = (idx: number) => {
      const dr = data[idx] - refColor[0];
      const dg = data[idx + 1] - refColor[1];
      const db = data[idx + 2] - refColor[2];
      return Math.sqrt(dr * dr + dg * dg + db * db);
    };

    const hardThresh = tolerance * 1.65;
    const softThresh = hardThresh + softness * 2.2;

    if (mode === "global-key") {
      for (let i = 0; i < data.length; i += 4) {
        const d = colorDist(i);
        if (d <= hardThresh) {
          data[i + 3] = 0;
        } else if (d < softThresh) {
          const ratio = (d - hardThresh) / Math.max(1, softThresh - hardThresh);
          data[i + 3] = Math.round(data[i + 3] * ratio);
        }
      }
    } else {
      // Edge-connected BFS flood fill from all 4 image borders preserves interior subject highlights
      const visited = new Uint8Array(w * h);
      const queue = new Int32Array(w * h);
      let head = 0;
      let tail = 0;

      const pushIfBg = (x: number, y: number) => {
        const p = y * w + x;
        if (visited[p]) return;
        const d = colorDist(p * 4);
        if (d <= softThresh) {
          visited[p] = 1;
          queue[tail++] = p;
        }
      };

      for (let x = 0; x < w; x++) {
        pushIfBg(x, 0);
        pushIfBg(x, h - 1);
      }
      for (let y = 0; y < h; y++) {
        pushIfBg(0, y);
        pushIfBg(w - 1, y);
      }

      while (head < tail) {
        const p = queue[head++];
        const x = p % w;
        const y = (p - x) / w;
        const idx = p * 4;
        const d = colorDist(idx);

        if (d <= hardThresh) {
          data[idx + 3] = 0;
        } else {
          const ratio = (d - hardThresh) / Math.max(1, softThresh - hardThresh);
          data[idx + 3] = Math.round(data[idx + 3] * ratio);
        }

        if (x > 0) pushIfBg(x - 1, y);
        if (x < w - 1) pushIfBg(x + 1, y);
        if (y > 0) pushIfBg(x, y - 1);
        if (y < h - 1) pushIfBg(x, y + 1);
      }
    }

    ctx.putImageData(imgData, 0, 0);
    setOutputUrl(canvas.toDataURL("image/png"));
  }, [mode, tolerance, softness, targetColor]);

  useEffect(() => {
    if (sourceUrl) processCutout();
  }, [sourceUrl, processCutout]);

  const handleImageClick = (e: React.MouseEvent<HTMLImageElement>) => {
    const img = imgRef.current;
    if (!img || !img.naturalWidth) return;
    const rect = img.getBoundingClientRect();
    const rx = Math.floor(((e.clientX - rect.left) / rect.width) * img.naturalWidth);
    const ry = Math.floor(((e.clientY - rect.top) / rect.height) * img.naturalHeight);

    const canvas = document.createElement("canvas");
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(img, 0, 0);
    const px = ctx.getImageData(
      Math.max(0, Math.min(img.naturalWidth - 1, rx)),
      Math.max(0, Math.min(img.naturalHeight - 1, ry)),
      1,
      1,
    ).data;
    setTargetColor([px[0], px[1], px[2]]);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div className="lg:col-span-8 space-y-3">
        {!sourceUrl ? (
          <label className="flex min-h-[300px] cursor-pointer flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-white/15 bg-[#0B0C10] p-6 text-center transition hover:border-sky-400/50">
            <Wand2 className="h-8 w-8 text-sky-400" />
            <div>
              <p className="text-sm font-semibold text-white">Upload product photo, logo, or portrait</p>
              <p className="mt-1 text-xs text-zinc-400">Instant transparent PNG cutout directly in your browser</p>
            </div>
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                if (sourceUrl) URL.revokeObjectURL(sourceUrl);
                setTargetColor(null);
                setSourceUrl(URL.createObjectURL(f));
              }}
            />
          </label>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="rounded-2xl border border-white/[0.08] bg-[#0B0C10] p-3 space-y-2">
              <div className="flex items-center justify-between text-[11px] text-zinc-400">
                <span className="font-semibold text-zinc-200">Original (Click to pick BG color)</span>
                <Pipette className="h-3.5 w-3.5 text-sky-400" />
              </div>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                ref={imgRef}
                src={sourceUrl}
                alt="Original"
                onLoad={processCutout}
                onClick={handleImageClick}
                className="max-h-72 w-full cursor-crosshair rounded-xl object-contain bg-zinc-950"
              />
            </div>

            <div className="rounded-2xl border border-white/[0.08] bg-[#0B0C10] p-3 space-y-2">
              <div className="flex items-center justify-between text-[11px] text-zinc-400">
                <span className="font-semibold text-emerald-300">Transparent Alpha Matte</span>
                {dims && (
                  <span className="font-mono">
                    {dims.w}×{dims.h}
                  </span>
                )}
              </div>
              <div
                className="flex min-h-[200px] items-center justify-center rounded-xl p-2"
                style={{
                  backgroundImage:
                    "linear-gradient(45deg, #1b1d24 25%, transparent 25%), linear-gradient(-45deg, #1b1d24 25%, transparent 25%), linear-gradient(45deg, transparent 75%, #1b1d24 75%), linear-gradient(-45deg, transparent 75%, #1b1d24 75%)",
                  backgroundSize: "16px 16px",
                  backgroundPosition: "0 0, 0 8px, 8px -8px, -8px 0px",
                  backgroundColor: "#111318",
                }}
              >
                {outputUrl && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={outputUrl}
                    alt="Transparent cutout"
                    className="max-h-72 w-full object-contain"
                  />
                )}
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="lg:col-span-4 space-y-4 rounded-2xl border border-white/[0.08] bg-[#121318] p-5">
        <div className="space-y-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Removal Mode
          </span>
          <div className="grid grid-cols-2 gap-1.5">
            <button
              type="button"
              onClick={() => setMode("edge-flood")}
              className={`rounded-xl py-2 text-xs font-semibold transition ${
                mode === "edge-flood"
                  ? "bg-white text-zinc-950"
                  : "border border-white/10 bg-[#0B0C10] text-zinc-300"
              }`}
            >
              Smart Edge
            </button>
            <button
              type="button"
              onClick={() => setMode("global-key")}
              className={`rounded-xl py-2 text-xs font-semibold transition ${
                mode === "global-key"
                  ? "bg-white text-zinc-950"
                  : "border border-white/10 bg-[#0B0C10] text-zinc-300"
              }`}
            >
              Color Key
            </button>
          </div>
        </div>

        <div className="space-y-3 border-t border-white/[0.08] pt-4">
          <div>
            <div className="flex justify-between text-xs">
              <span className="text-zinc-300">Tolerance</span>
              <span className="font-mono text-sky-300">{tolerance}</span>
            </div>
            <input
              type="range"
              min={5}
              max={110}
              value={tolerance}
              onChange={(e) => setTolerance(Number(e.target.value))}
              className="mt-1.5 w-full accent-sky-400"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs">
              <span className="text-zinc-300">Edge Feather Softness</span>
              <span className="font-mono text-sky-300">{softness}</span>
            </div>
            <input
              type="range"
              min={0}
              max={40}
              value={softness}
              onChange={(e) => setSoftness(Number(e.target.value))}
              className="mt-1.5 w-full accent-indigo-400"
            />
          </div>

          <div className="flex items-center justify-between rounded-xl border border-white/10 bg-[#0B0C10] px-3 py-2 text-xs">
            <span className="text-zinc-400">Sampled BG Color</span>
            <div className="flex items-center gap-2">
              <span
                className="h-4 w-4 rounded-full border border-white/30"
                style={{
                  backgroundColor: targetColor
                    ? `rgb(${targetColor[0]}, ${targetColor[1]}, ${targetColor[2]})`
                    : "transparent",
                }}
              />
              <span className="font-mono text-[11px] text-zinc-200">
                {targetColor ? `rgb(${targetColor.join(",")})` : "Auto corners"}
              </span>
            </div>
          </div>
        </div>

        <div className="space-y-2 pt-2">
          <button
            type="button"
            disabled={!outputUrl}
            onClick={() => outputUrl && triggerDownloadUrl(outputUrl, "trelon-cutout.png")}
            className="flex w-full items-center justify-center gap-2 rounded-full bg-white py-2.5 text-xs font-semibold text-zinc-950 transition hover:bg-zinc-200 disabled:opacity-40"
          >
            <Download className="h-4 w-4" />
            <span>Download Transparent PNG</span>
          </button>

          {sourceUrl && (
            <label className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-full border border-white/10 bg-white/5 py-2 text-xs font-medium text-zinc-200 hover:bg-white/10">
              <Upload className="h-3.5 w-3.5" />
              <span>Upload Another Image</span>
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  if (sourceUrl) URL.revokeObjectURL(sourceUrl);
                  setTargetColor(null);
                  setSourceUrl(URL.createObjectURL(f));
                }}
              />
            </label>
          )}
        </div>
      </div>
    </div>
  );
}

/* ============================================================================
 * 4. IMAGE UPSCALE (Progressive 2x/3x/4x up to 4K + Unsharp Clarity Filter)
 * ============================================================================ */
function ImageUpscaleTool() {
  const [sourceUrl, setSourceUrl] = useState<string | null>(null);
  const [outputUrl, setOutputUrl] = useState<string | null>(null);
  const [scale, setScale] = useState<2 | 3 | 4>(2);
  const [sharpen, setSharpen] = useState<number>(45);
  const [format, setFormat] = useState<"png" | "jpeg">("png");
  const [origDims, setOrigDims] = useState<{ w: number; h: number } | null>(null);
  const [outDims, setOutDims] = useState<{ w: number; h: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const imgRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    return () => {
      if (sourceUrl) URL.revokeObjectURL(sourceUrl);
    };
  }, [sourceUrl]);

  const runUpscale = useCallback(() => {
    const img = imgRef.current;
    if (!img || !img.naturalWidth) return;
    setBusy(true);

    const ow = img.naturalWidth;
    const oh = img.naturalHeight;
    setOrigDims({ w: ow, h: oh });

    // Cap longest edge to 3840px (4K UHD) to keep browser memory safe
    const maxEdge = 3840;
    let tw = Math.round(ow * scale);
    let th = Math.round(oh * scale);
    if (Math.max(tw, th) > maxEdge) {
      const ratio = maxEdge / Math.max(tw, th);
      tw = Math.round(tw * ratio);
      th = Math.round(th * ratio);
    }
    setOutDims({ w: tw, h: th });

    const canvas = document.createElement("canvas");
    canvas.width = tw;
    canvas.height = th;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      setBusy(false);
      return;
    }

    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, 0, 0, tw, th);

    // Apply 3x3 unsharp-mask clarity filter when sharpen > 0
    if (sharpen > 0) {
      const amount = (sharpen / 100) * 0.75;
      const src = ctx.getImageData(0, 0, tw, th);
      const dst = ctx.createImageData(tw, th);
      const sd = src.data;
      const dd = dst.data;
      const stride = tw * 4;

      for (let y = 1; y < th - 1; y++) {
        for (let x = 1; x < tw - 1; x++) {
          const i = y * stride + x * 4;
          for (let c = 0; c < 3; c++) {
            const center = sd[i + c];
            const blur =
              (sd[i - stride + c] +
                sd[i + stride + c] +
                sd[i - 4 + c] +
                sd[i + 4 + c]) *
              0.25;
            const val = center + (center - blur) * amount;
            dd[i + c] = val < 0 ? 0 : val > 255 ? 255 : val;
          }
          dd[i + 3] = sd[i + 3];
        }
      }
      ctx.putImageData(dst, 0, 0);
    }

    const mime = format === "jpeg" ? "image/jpeg" : "image/png";
    setOutputUrl(canvas.toDataURL(mime, 0.94));
    setBusy(false);
  }, [scale, sharpen, format]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div className="lg:col-span-8 rounded-2xl border border-white/[0.08] bg-[#0B0C10] p-4">
        {!sourceUrl ? (
          <label className="flex min-h-[300px] cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-white/15 bg-white/[0.02] p-6 text-center transition hover:border-sky-400/50">
            <Maximize2 className="h-8 w-8 text-sky-400" />
            <div>
              <p className="text-sm font-semibold text-white">Upload keyframe or image to upscale</p>
              <p className="mt-1 text-xs text-zinc-400">Enhance up to 4K UHD (3840px) with crisp clarity sharpening</p>
            </div>
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                if (sourceUrl) URL.revokeObjectURL(sourceUrl);
                setOutputUrl(null);
                setSourceUrl(URL.createObjectURL(f));
              }}
            />
          </label>
        ) : (
          <div className="space-y-3">
            {/* Hidden source img for natural dimensions */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              ref={imgRef}
              src={sourceUrl}
              alt="Source"
              onLoad={runUpscale}
              className="hidden"
            />
            <div className="relative overflow-hidden rounded-xl bg-black">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={outputUrl ?? sourceUrl}
                alt="Upscaled preview"
                className="max-h-[380px] w-full object-contain"
              />
              {outDims && (
                <span className="absolute top-3 right-3 rounded-full border border-emerald-400/40 bg-black/75 px-3 py-1 font-mono text-[11px] font-semibold text-emerald-300 backdrop-blur-md">
                  {outDims.w} × {outDims.h}px
                </span>
              )}
            </div>
            <div className="flex items-center justify-between text-xs text-zinc-400">
              <span>
                Original: {origDims ? `${origDims.w} × ${origDims.h}px` : "..."} → Upscaled:{" "}
                <strong className="text-white">
                  {outDims ? `${outDims.w} × ${outDims.h}px` : "..."}
                </strong>
              </span>
              <label className="cursor-pointer rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-zinc-200 hover:bg-white/10">
                Change Image
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (!f) return;
                    if (sourceUrl) URL.revokeObjectURL(sourceUrl);
                    setOutputUrl(null);
                    setSourceUrl(URL.createObjectURL(f));
                  }}
                />
              </label>
            </div>
          </div>
        )}
      </div>

      <div className="lg:col-span-4 space-y-4 rounded-2xl border border-white/[0.08] bg-[#121318] p-5">
        <div className="space-y-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Upscale Factor
          </span>
          <div className="grid grid-cols-3 gap-2">
            {([2, 3, 4] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setScale(s)}
                className={`rounded-xl py-2 text-xs font-semibold transition ${
                  scale === s
                    ? "bg-white text-zinc-950"
                    : "border border-white/10 bg-[#0B0C10] text-zinc-300 hover:text-white"
                }`}
              >
                {s}× {s === 4 ? "(4K)" : ""}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2 border-t border-white/[0.08] pt-4">
          <div className="flex justify-between text-xs">
            <span className="text-zinc-300">Clarity Sharpen</span>
            <span className="font-mono text-sky-300">{sharpen}%</span>
          </div>
          <input
            type="range"
            min={0}
            max={100}
            value={sharpen}
            onChange={(e) => setSharpen(Number(e.target.value))}
            className="w-full accent-sky-400"
          />
        </div>

        <div className="space-y-2 border-t border-white/[0.08] pt-4">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Export Format
          </span>
          <div className="grid grid-cols-2 gap-2">
            {(["png", "jpeg"] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFormat(f)}
                className={`rounded-xl py-2 text-xs font-semibold uppercase ${
                  format === f
                    ? "bg-white text-zinc-950"
                    : "border border-white/10 bg-[#0B0C10] text-zinc-300"
                }`}
              >
                {f}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2 pt-2">
          <button
            type="button"
            disabled={!sourceUrl || busy}
            onClick={runUpscale}
            className="flex w-full items-center justify-center gap-2 rounded-full border border-sky-400/40 bg-sky-500/15 py-2 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 disabled:opacity-40"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            <span>Apply {scale}× Enhancement</span>
          </button>

          <button
            type="button"
            disabled={!outputUrl}
            onClick={() =>
              outputUrl &&
              triggerDownloadUrl(outputUrl, `trelon-upscaled-${scale}x.${format}`)
            }
            className="flex w-full items-center justify-center gap-2 rounded-full bg-white py-2.5 text-xs font-semibold text-zinc-950 hover:bg-zinc-200 disabled:opacity-40"
          >
            <Download className="h-4 w-4" />
            <span>Download {outDims ? `${outDims.w}×${outDims.h}` : "Upscaled"} {format.toUpperCase()}</span>
          </button>
        </div>
      </div>
    </div>
  );
}

/* ============================================================================
 * 5. FRAME EXTRACTOR (Precision Frame Scrubber + Auto 6-Keyframe Strip)
 * ============================================================================ */
type CapturedFrame = {
  id: string;
  time: number;
  dataUrl: string;
  width: number;
  height: number;
};

function FrameExtractorTool() {
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [duration, setDuration] = useState<number>(0);
  const [currentTime, setCurrentTime] = useState<number>(0);
  const [frames, setFrames] = useState<CapturedFrame[]>([]);
  const [extractingBatch, setExtractingBatch] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    return () => {
      if (videoUrl) URL.revokeObjectURL(videoUrl);
    };
  }, [videoUrl]);

  const captureCurrentFrame = () => {
    const v = videoRef.current;
    if (!v || !v.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(v, 0, 0, v.videoWidth, v.videoHeight);
    const dataUrl = canvas.toDataURL("image/png");
    setFrames((prev) => [
      {
        id: `fr-${Date.now()}-${Math.random()}`,
        time: v.currentTime,
        dataUrl,
        width: v.videoWidth,
        height: v.videoHeight,
      },
      ...prev,
    ]);
  };

  const extractSixKeyframes = async () => {
    const v = videoRef.current;
    if (!v || !v.videoWidth || !Number.isFinite(v.duration) || v.duration <= 0) return;
    setExtractingBatch(true);
    v.pause();
    const total = 6;
    const step = v.duration / (total + 1);
    const batch: CapturedFrame[] = [];

    for (let i = 1; i <= total; i++) {
      const target = Number((step * i).toFixed(2));
      await new Promise<void>((resolve) => {
        const onSeeked = () => {
          v.removeEventListener("seeked", onSeeked);
          resolve();
        };
        v.addEventListener("seeked", onSeeked);
        v.currentTime = target;
      });

      const canvas = document.createElement("canvas");
      canvas.width = v.videoWidth;
      canvas.height = v.videoHeight;
      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.drawImage(v, 0, 0, v.videoWidth, v.videoHeight);
        batch.push({
          id: `batch-${Date.now()}-${i}`,
          time: target,
          dataUrl: canvas.toDataURL("image/png"),
          width: v.videoWidth,
          height: v.videoHeight,
        });
      }
    }

    setFrames((prev) => [...batch, ...prev]);
    setExtractingBatch(false);
  };

  const stepTime = (delta: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.pause();
    const next = Math.max(0, Math.min(duration, v.currentTime + delta));
    v.currentTime = next;
    setCurrentTime(next);
  };

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-white/[0.08] bg-[#0B0C10] p-4">
        {!videoUrl ? (
          <label className="flex min-h-[260px] cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-white/15 bg-white/[0.02] p-6 text-center transition hover:border-sky-400/50">
            <Film className="h-8 w-8 text-sky-400" />
            <div>
              <p className="text-sm font-semibold text-white">Upload a video to extract high-res frames</p>
              <p className="mt-1 text-xs text-zinc-400">Capture exact native-resolution PNG frames instantaneously</p>
            </div>
            <input
              type="file"
              accept="video/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                if (videoUrl) URL.revokeObjectURL(videoUrl);
                setFrames([]);
                setVideoUrl(URL.createObjectURL(f));
              }}
            />
          </label>
        ) : (
          <div className="space-y-4">
            <video
              ref={videoRef}
              src={videoUrl}
              controls
              onLoadedMetadata={() => {
                const v = videoRef.current;
                if (v && Number.isFinite(v.duration)) setDuration(v.duration);
              }}
              onTimeUpdate={() => {
                if (videoRef.current) setCurrentTime(videoRef.current.currentTime);
              }}
              className="max-h-[340px] w-full rounded-xl bg-black object-contain"
            />

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                {[-1, -0.1, 0.1, 1].map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => stepTime(d)}
                    className="rounded-lg border border-white/10 bg-[#121318] px-2.5 py-1.5 font-mono text-xs text-zinc-200 hover:bg-white/10"
                  >
                    {d > 0 ? `+${d}s` : `${d}s`}
                  </button>
                ))}
                <span className="ml-2 font-mono text-xs text-sky-300">
                  {formatTime(currentTime)} / {formatTime(duration)}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={captureCurrentFrame}
                  className="inline-flex items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-semibold text-zinc-950 hover:bg-zinc-200"
                >
                  <Camera className="h-3.5 w-3.5" />
                  <span>Capture Frame</span>
                </button>
                <button
                  type="button"
                  disabled={extractingBatch}
                  onClick={extractSixKeyframes}
                  className="inline-flex items-center gap-1.5 rounded-full border border-sky-400/40 bg-sky-500/15 px-4 py-2 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 disabled:opacity-45"
                >
                  {extractingBatch ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )}
                  <span>Auto-Extract 6 Keyframes</span>
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {frames.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Captured Frames ({frames.length})
            </h4>
            <button
              type="button"
              onClick={() => setFrames([])}
              className="text-xs text-zinc-400 hover:text-rose-400"
            >
              Clear All
            </button>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {frames.map((fr) => (
              <div
                key={fr.id}
                className="overflow-hidden rounded-xl border border-white/10 bg-[#121318]"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={fr.dataUrl}
                  alt={`Frame at ${formatTime(fr.time)}`}
                  className="aspect-video w-full object-cover bg-black"
                />
                <div className="flex items-center justify-between px-2.5 py-2">
                  <span className="font-mono text-[10px] text-zinc-300">
                    {formatTime(fr.time)}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      triggerDownloadUrl(
                        fr.dataUrl,
                        `trelon-frame-${fr.time.toFixed(1)}s.png`,
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-md bg-white/10 px-2 py-0.5 text-[10px] font-semibold text-white hover:bg-white/20"
                  >
                    <Download className="h-3 w-3" />
                    PNG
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

/* ============================================================================
 * 6. FORMAT CONVERT (MP4 / MOV / WebM / Animated GIF via FFmpeg)
 * ============================================================================ */
function FormatConvertTool({ token }: { token: string | null }) {
  const [file, setFile] = useState<File | null>(null);
  const [targetFormat, setTargetFormat] = useState<"mp4" | "mov" | "webm" | "gif">("mp4");
  const [quality, setQuality] = useState<"high" | "medium" | "compact">("high");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultUrl, setResultUrl] = useState<string | null>(null);
  const [resultSize, setResultSize] = useState<number | null>(null);
  const [resultFormat, setResultFormat] = useState<string>("mp4");

  useEffect(() => {
    return () => {
      if (resultUrl) URL.revokeObjectURL(resultUrl);
    };
  }, [resultUrl]);

  const handleConvert = async () => {
    if (!file) return;
    if (!token) {
      setError("Please sign in to convert video files.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("video", file);
      form.append("target_format", targetFormat);
      form.append("quality", quality);

      const res = await fetch("/api/v1/tools/convert", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `Conversion failed (${res.status})`);
      }

      const blob = await res.blob();
      if (resultUrl) URL.revokeObjectURL(resultUrl);
      setResultUrl(URL.createObjectURL(blob));
      setResultSize(blob.size);
      setResultFormat(targetFormat);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not convert video.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div className="lg:col-span-7 space-y-3">
        <div className="rounded-2xl border border-white/[0.08] bg-[#0B0C10] p-5">
          <label className="flex min-h-[220px] cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-white/15 bg-white/[0.02] p-6 text-center transition hover:border-sky-400/50">
            <RefreshCcw className="h-8 w-8 text-sky-400" />
            {file ? (
              <div>
                <p className="text-sm font-semibold text-white">{file.name}</p>
                <p className="mt-1 font-mono text-xs text-zinc-400">{formatBytes(file.size)}</p>
              </div>
            ) : (
              <div>
                <p className="text-sm font-semibold text-white">Drop a video file to convert</p>
                <p className="mt-1 text-xs text-zinc-400">MP4, MOV, WebM, MKV, AVI up to 100 MB</p>
              </div>
            )}
            <input
              type="file"
              accept="video/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                setFile(f);
                setError(null);
                if (resultUrl) URL.revokeObjectURL(resultUrl);
                setResultUrl(null);
              }}
            />
          </label>

          {resultUrl && (
            <div className="mt-4 space-y-2 rounded-xl border border-emerald-400/30 bg-emerald-500/[0.06] p-3">
              <div className="flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-semibold text-emerald-300">
                  <Check className="h-4 w-4" />
                  Converted to {resultFormat.toUpperCase()}
                </span>
                {resultSize !== null && (
                  <span className="font-mono text-zinc-300">{formatBytes(resultSize)}</span>
                )}
              </div>
              {resultFormat === "gif" ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={resultUrl}
                  alt="Converted GIF"
                  className="max-h-60 w-full rounded-lg object-contain bg-black"
                />
              ) : (
                <video
                  src={resultUrl}
                  controls
                  className="max-h-60 w-full rounded-lg bg-black"
                />
              )}
            </div>
          )}
        </div>
      </div>

      <div className="lg:col-span-5 space-y-4 rounded-2xl border border-white/[0.08] bg-[#121318] p-5">
        <div className="space-y-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Target Format
          </span>
          <div className="grid grid-cols-2 gap-2">
            {(
              [
                { id: "mp4", label: "MP4 (H.264)", desc: "Universal web & Reels" },
                { id: "mov", label: "MOV (QuickTime)", desc: "Apple & Premiere" },
                { id: "webm", label: "WebM (VP8)", desc: "Lightweight web" },
                { id: "gif", label: "Animated GIF", desc: "Looping social clip" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setTargetFormat(opt.id)}
                className={`rounded-xl border p-3 text-left transition ${
                  targetFormat === opt.id
                    ? "border-white bg-white text-zinc-950"
                    : "border-white/10 bg-[#0B0C10] text-zinc-200 hover:border-white/25"
                }`}
              >
                <p className="text-xs font-bold">{opt.label}</p>
                <p
                  className={`mt-0.5 text-[10px] ${
                    targetFormat === opt.id ? "text-zinc-700" : "text-zinc-400"
                  }`}
                >
                  {opt.desc}
                </p>
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2 border-t border-white/[0.08] pt-4">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Output Quality
          </span>
          <div className="grid grid-cols-3 gap-2">
            {(["high", "medium", "compact"] as const).map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => setQuality(q)}
                className={`rounded-xl py-2 text-xs font-semibold capitalize ${
                  quality === q
                    ? "bg-white text-zinc-950"
                    : "border border-white/10 bg-[#0B0C10] text-zinc-300"
                }`}
              >
                {q}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 p-3 text-xs text-rose-200">
            {error}{" "}
            {!token && (
              <Link href="/login" className="underline font-semibold text-white">
                Sign in →
              </Link>
            )}
          </div>
        )}

        <div className="space-y-2 pt-2">
          <button
            type="button"
            disabled={!file || busy}
            onClick={handleConvert}
            className="flex w-full items-center justify-center gap-2 rounded-full bg-white py-2.5 text-xs font-semibold text-zinc-950 hover:bg-zinc-200 disabled:opacity-45"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCcw className="h-4 w-4" />}
            <span>{busy ? `Converting to ${targetFormat.toUpperCase()}...` : `Convert to ${targetFormat.toUpperCase()}`}</span>
          </button>

          {resultUrl && (
            <button
              type="button"
              onClick={() => triggerDownloadUrl(resultUrl, `trelon-converted.${resultFormat}`)}
              className="flex w-full items-center justify-center gap-2 rounded-full border border-emerald-400/40 bg-emerald-500/15 py-2.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25"
            >
              <Download className="h-4 w-4" />
              <span>Download .{resultFormat.toUpperCase()}</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

/* ============================================================================
 * MAIN CREATIVE TOOLS WORKSPACE SHELL
 * ============================================================================ */
export function CreativeToolsWorkspace({
  activeTool,
  onSelectTool,
  token,
}: CreativeToolsWorkspaceProps) {
  const currentMeta = CREATIVE_TOOL_LIST.find((t) => t.id === activeTool) ?? null;

  if (!activeTool || !currentMeta) {
    return (
      <section id="tools" className="space-y-5">
        <div>
          <p className="section-eyebrow mb-1">TRELON CREATIVE SUITE</p>
          <h2 className="font-display text-xl sm:text-2xl font-bold text-white">
            Creative Tools
          </h2>
          <p className="mt-1 text-xs sm:text-sm text-zinc-400">
            Edit, caption, upscale, extract frames, remove backgrounds, and convert media directly inside your studio.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {CREATIVE_TOOL_LIST.map((tool) => (
            <div
              key={tool.id}
              className="group rounded-2xl border border-white/[0.08] bg-[#121318] p-5 shadow-lg flex flex-col justify-between transition hover:-translate-y-0.5 hover:border-sky-400/40"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-[#0B0C10] text-sky-400 group-hover:border-sky-400/35">
                    <tool.icon className="h-5 w-5" />
                  </span>
                  <div className="flex items-center gap-1.5">
                    <span className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-0.5 font-mono text-[10px] text-zinc-400">
                      {tool.engine === "Instant Browser" ? "Instant" : "FFmpeg"}
                    </span>
                    <span className="rounded-full bg-sky-500/15 border border-sky-400/25 px-2.5 py-0.5 text-[10px] font-semibold text-sky-300">
                      {tool.badge}
                    </span>
                  </div>
                </div>
                <h3 className="mt-3.5 font-display text-sm font-bold text-white">
                  {tool.name}
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-zinc-400">
                  {tool.description}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onSelectTool(tool.id)}
                className="mt-4 flex w-full items-center justify-center gap-1.5 rounded-xl bg-white py-2 text-xs font-semibold text-zinc-950 transition hover:bg-zinc-200"
              >
                <span>Launch {tool.name}</span>
                <span aria-hidden="true">→</span>
              </button>
            </div>
          ))}
        </div>
      </section>
    );
  }

  return (
    <section id="tools" className="space-y-5">
      {/* Top Workbench Bar */}
      <div className="flex flex-col gap-3 border-b border-white/[0.08] pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => onSelectTool(null)}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-[#121318] px-3 py-1.5 text-xs font-medium text-zinc-300 hover:border-white/25 hover:text-white"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>All Tools</span>
            </button>
            <div>
              <h2 className="font-display text-lg sm:text-xl font-bold text-white flex items-center gap-2">
                <currentMeta.icon className="h-5 w-5 text-sky-400" />
                <span>{currentMeta.name}</span>
              </h2>
            </div>
          </div>

          <span className="rounded-full border border-sky-400/25 bg-sky-500/10 px-2.5 py-1 font-mono text-[10px] font-semibold text-sky-300">
            {currentMeta.engine}
          </span>
        </div>

        {/* Quick Tool Switcher Pills */}
        <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-0.5">
          {CREATIVE_TOOL_LIST.map((tool) => (
            <button
              key={tool.id}
              type="button"
              onClick={() => onSelectTool(tool.id)}
              className={`shrink-0 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                activeTool === tool.id
                  ? "bg-white text-zinc-950"
                  : "border border-white/10 bg-[#121318] text-zinc-400 hover:text-white"
              }`}
            >
              <tool.icon className="h-3.5 w-3.5" />
              <span>{tool.name}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Active Tool Workbench */}
      {activeTool === "video-editor" && <VideoEditorTool token={token} />}
      {activeTool === "subtitles" && <SubtitlesTool token={token} />}
      {activeTool === "bg-remove" && <BackgroundRemovalTool />}
      {activeTool === "upscale" && <ImageUpscaleTool />}
      {activeTool === "frame-extractor" && <FrameExtractorTool />}
      {activeTool === "convert" && <FormatConvertTool token={token} />}
    </section>
  );
}
