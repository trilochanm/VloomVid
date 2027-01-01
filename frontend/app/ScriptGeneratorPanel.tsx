"use client";

import { type FormEvent, useState } from "react";
import {
  AudioLines,
  Clapperboard,
  Copy,
  Check,
  FileText,
  Film,
  Image as ImageIcon,
  Loader2,
  Rocket,
  Sparkles,
  UserRound,
  Video,
} from "lucide-react";
import { SubFeatureSlider } from "../components/SubFeatureSlider";

type ScriptFormat = "reel-ad" | "product-launch" | "youtube-hook" | "festival-greeting";
type ScriptTone = "cinematic" | "energetic" | "luxury" | "conversational";
type ScriptLanguage = "en" | "hi" | "or";

type StoryboardScene = {
  scene_number: number;
  timing: string;
  visual_prompt: string;
  voiceover: string;
  on_screen_text: string;
};

type ScriptStoryboardResponse = {
  title: string;
  hook: string;
  voiceover_script: string;
  video_prompt: string;
  image_prompt: string;
  scenes: StoryboardScene[];
  engine: string;
};

const FORMAT_TABS: Array<{
  id: ScriptFormat;
  label: string;
  icon: typeof Clapperboard;
  placeholder: string;
}> = [
  {
    id: "reel-ad",
    label: "Reels & Ads",
    icon: Clapperboard,
    placeholder: "e.g., Ayurvedic vitamin C glow serum for busy professionals in India...",
  },
  {
    id: "product-launch",
    label: "Product Launch",
    icon: Rocket,
    placeholder: "e.g., Ultra-slim titanium smartwatch with 14-day battery life...",
  },
  {
    id: "youtube-hook",
    label: "YouTube Hook",
    icon: Film,
    placeholder: "e.g., 5 AI workflows that save creators 10 hours every week...",
  },
  {
    id: "festival-greeting",
    label: "Festival Greeting",
    icon: Sparkles,
    placeholder: "e.g., Warm New Year 2027 client appreciation video from Acme Tech...",
  },
];

const QUICK_TOPICS: Array<{ label: string; format: ScriptFormat; topic: string }> = [
  {
    label: "D2C Skincare Ad",
    format: "reel-ad",
    topic: "Botanical saffron glow serum that brightens skin in 7 days",
  },
  {
    label: "Tech Launch Teaser",
    format: "product-launch",
    topic: "Next-gen noise-cancelling studio earbuds with spatial audio",
  },
  {
    label: "Creator Viral Hook",
    format: "youtube-hook",
    topic: "How one solo founder scaled a D2C brand using AI video ads",
  },
  {
    label: "Corporate 2027 Wish",
    format: "festival-greeting",
    topic: "Happy New Year 2027 gratitude greeting to valued clients and partners",
  },
];

interface ScriptGeneratorPanelProps {
  onSendToVideo: (prompt: string) => void;
  onSendToImage: (prompt: string) => void;
  onSendToAudio: (script: string, language?: string) => void;
  onSendToAvatar: (script: string, language?: string) => void;
}

export default function ScriptGeneratorPanel({
  onSendToVideo,
  onSendToImage,
  onSendToAudio,
  onSendToAvatar,
}: ScriptGeneratorPanelProps) {
  const [format, setFormat] = useState<ScriptFormat>("reel-ad");
  const [tone, setTone] = useState<ScriptTone>("cinematic");
  const [language, setLanguage] = useState<ScriptLanguage>("en");
  const [durationSeconds, setDurationSeconds] = useState<number>(15);
  const [topic, setTopic] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<ScriptStoryboardResponse | null>(null);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  const activeFormatMeta =
    FORMAT_TABS.find((item) => item.id === format) ?? FORMAT_TABS[0];

  async function handleGenerate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (topic.trim().length < 3) {
      setError("Enter a product, topic, or campaign idea (at least 3 characters).");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch("/api/v1/tools/script-storyboard", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic: topic.trim(),
          format,
          tone,
          language,
          duration_seconds: durationSeconds,
        }),
      });

      if (!response.ok) {
        const data: unknown = await response.json().catch(() => null);
        const detail =
          data && typeof data === "object" && "detail" in data
            ? String((data as { detail: unknown }).detail)
            : "Could not generate script right now.";
        throw new Error(detail);
      }

      const payload = (await response.json()) as ScriptStoryboardResponse;
      setResult(payload);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to generate script & storyboard.",
      );
    } finally {
      setLoading(false);
    }
  }

  function handleCopy(key: string, text: string) {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(text).catch(() => {});
      setCopiedField(key);
      window.setTimeout(() => setCopiedField(null), 1800);
    }
  }

  return (
    <div className="space-y-4">
      {/* Sub-buttons (desktop slider, hidden on mobile) + Quick Picks */}
      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
        <SubFeatureSlider ariaLabel="Script format">
          {FORMAT_TABS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={format === id}
              onClick={() => setFormat(id)}
              className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                format === id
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
          {QUICK_TOPICS.map((item) => (
            <button
              key={item.label}
              type="button"
              onClick={() => {
                setFormat(item.format);
                setTopic(item.topic);
              }}
              className="shrink-0 whitespace-nowrap rounded-full border border-white/10 bg-[#070b16] px-3 py-1 text-[11px] font-semibold text-slate-300 transition hover:border-violet-500/40 hover:text-white"
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleGenerate} className="space-y-3.5">
        <div className="rounded-2xl border border-white/10 bg-[#070b16] p-3.5 transition focus-within:border-violet-500/70">
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <label
              htmlFor="script-topic"
              className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400"
            >
              <FileText className="h-3.5 w-3.5 text-violet-400 shrink-0" />
              <span>Campaign Idea / Product Brief</span>
            </label>
            <span className="shrink-0 text-[11px] text-slate-500">{topic.length}/600</span>
          </div>
          <textarea
            id="script-topic"
            rows={3}
            maxLength={600}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder={activeFormatMeta.placeholder}
            className="w-full resize-none bg-transparent text-sm leading-relaxed text-white placeholder-slate-500 outline-none"
          />
        </div>

        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="grid grid-cols-1 gap-2 min-[420px]:grid-cols-3 sm:flex sm:flex-wrap sm:items-center">
            <select
              aria-label="Visual tone"
              value={tone}
              onChange={(e) => setTone(e.target.value as ScriptTone)}
              className="min-h-10 w-full rounded-xl border border-white/10 bg-[#070b16] px-3 py-2 text-xs font-medium text-slate-200 outline-none focus:border-violet-500/60 sm:w-auto"
            >
              <option value="cinematic">Tone: Cinematic</option>
              <option value="energetic">Tone: Energetic / Viral</option>
              <option value="luxury">Tone: Luxury Brand</option>
              <option value="conversational">Tone: Conversational</option>
            </select>

            <select
              aria-label="Script language"
              value={language}
              onChange={(e) => setLanguage(e.target.value as ScriptLanguage)}
              className="min-h-10 w-full rounded-xl border border-white/10 bg-[#070b16] px-3 py-2 text-xs font-medium text-slate-200 outline-none focus:border-violet-500/60 sm:w-auto"
            >
              <option value="en">Language: English</option>
              <option value="hi">Language: Hindi (हिन्दी)</option>
              <option value="or">Language: Odia (ଓଡ଼ିଆ)</option>
            </select>

            <select
              aria-label="Target duration"
              value={durationSeconds}
              onChange={(e) => setDurationSeconds(Number(e.target.value))}
              className="min-h-10 w-full rounded-xl border border-white/10 bg-[#070b16] px-3 py-2 text-xs font-medium text-slate-200 outline-none focus:border-violet-500/60 sm:w-auto"
            >
              <option value={10}>Duration: 10s</option>
              <option value={15}>Duration: 15s</option>
              <option value={30}>Duration: 30s</option>
            </select>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] px-5 py-2.5 text-xs font-bold text-white shadow-lg shadow-violet-950/40 transition hover:brightness-110 active:scale-[0.98] disabled:opacity-60 sm:text-sm lg:w-auto"
          >
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                <span>Writing Storyboard...</span>
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                <span>Generate Script &amp; Storyboard (Free)</span>
              </>
            )}
          </button>
        </div>
      </form>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-950/30 px-3.5 py-2.5 text-xs text-rose-200"
        >
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-4 rounded-2xl border border-white/10 bg-[#070b16] p-3.5 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
            <div className="min-w-0">
              <h3 className="font-display text-sm font-bold text-white sm:text-base">
                {result.title}
              </h3>
              <p className="mt-0.5 text-xs text-amber-300">
                Hook: &ldquo;{result.hook}&rdquo;
              </p>
            </div>
            <span className="shrink-0 rounded-full border border-sky-400/30 bg-sky-500/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-sky-300">
              {result.engine}
            </span>
          </div>

          {/* 1-Click Handoff into Video / Image / Voice / Avatar */}
          <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap sm:items-center">
            <button
              type="button"
              onClick={() => onSendToVideo(result.video_prompt)}
              className="inline-flex min-h-9 items-center justify-center gap-1.5 rounded-xl bg-white px-3.5 py-2 text-xs font-bold text-zinc-950 transition hover:bg-zinc-200"
            >
              <Video className="h-3.5 w-3.5 shrink-0" />
              <span>Send to Video →</span>
            </button>
            <button
              type="button"
              onClick={() => onSendToAvatar(result.voiceover_script, language)}
              className="inline-flex min-h-9 items-center justify-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.04] px-3 py-2 text-xs font-semibold text-slate-200 transition hover:border-violet-400/60 hover:text-white"
            >
              <UserRound className="h-3.5 w-3.5 shrink-0" />
              <span>Send to Avatar</span>
            </button>
            <button
              type="button"
              onClick={() => onSendToAudio(result.voiceover_script, language)}
              className="inline-flex min-h-9 items-center justify-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.04] px-3 py-2 text-xs font-semibold text-slate-200 transition hover:border-violet-400/60 hover:text-white"
            >
              <AudioLines className="h-3.5 w-3.5 shrink-0" />
              <span>Send to Voiceover</span>
            </button>
            <button
              type="button"
              onClick={() => onSendToImage(result.image_prompt)}
              className="inline-flex min-h-9 items-center justify-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.04] px-3 py-2 text-xs font-semibold text-slate-200 transition hover:border-violet-400/60 hover:text-white"
            >
              <ImageIcon className="h-3.5 w-3.5 shrink-0" />
              <span>Send to Image</span>
            </button>
          </div>

          {/* Voiceover Script */}
          <div className="rounded-xl border border-white/10 bg-[#0B0C10] p-3">
            <div className="mb-1 flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Full Voiceover Script
              </span>
              <button
                type="button"
                onClick={() => handleCopy("vo", result.voiceover_script)}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-sky-400 hover:text-sky-300"
              >
                {copiedField === "vo" ? (
                  <>
                    <Check className="h-3 w-3" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3 w-3" />
                    <span>Copy</span>
                  </>
                )}
              </button>
            </div>
            <p className="text-xs leading-relaxed text-slate-200">
              {result.voiceover_script}
            </p>
          </div>

          {/* 3-Scene Shot List */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {result.scenes.map((scene) => (
              <div
                key={scene.scene_number}
                className="flex flex-col justify-between rounded-xl border border-white/10 bg-[#0B0C10] p-3"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-white">
                      Scene {scene.scene_number}
                    </span>
                    <span className="font-mono text-sky-300">{scene.timing}</span>
                  </div>
                  <p className="text-[11px] font-semibold text-amber-300">
                    Caption: {scene.on_screen_text}
                  </p>
                  <p className="text-xs leading-relaxed text-slate-300">
                    {scene.visual_prompt}
                  </p>
                  <p className="border-t border-white/10 pt-1.5 text-[11px] italic text-slate-400">
                    &ldquo;{scene.voiceover}&rdquo;
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onSendToVideo(scene.visual_prompt)}
                  className="mt-2.5 text-left text-[11px] font-semibold text-sky-400 hover:text-sky-300"
                >
                  Generate Scene {scene.scene_number} →
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
