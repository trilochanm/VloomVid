"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  AudioLines,
  Clock,
  Download,
  Globe,
  Mic,
  Music,
  SlidersHorizontal,
  Sparkles,
  Volume2,
} from "lucide-react";
import type { NewYearTemplatePayload } from "./NewYear2026Banner";
import { SubFeatureSlider } from "../components/SubFeatureSlider";
import { AUTH_TOKEN_KEY, dispatchAuthChange } from "./useAuthSession";

export type AudioLanguageOption = {
  code: string;
  label: string;
};

export type AudioVoiceOption = {
  id: string;
  label: string;
};

export type AudioModelOption = {
  provider: string;
  model: string;
  name: string;
  category: "music" | "voice" | "sfx";
  billing_unit: "second" | "track" | "1k_chars";
  tier_badge: string;
  description: string;
  durations_seconds: number[];
  estimated_credits_by_duration: Record<string, number>;
  estimated_credits_per_1k_chars?: number | null;
  supports_instrumental: boolean;
  supports_lyrics: boolean;
  requires_lyrics: boolean;
  supports_loop: boolean;
  supported_languages: AudioLanguageOption[];
  voices: AudioVoiceOption[];
  default_voice?: string | null;
  within_job_budget: boolean;
};

type AudioOptionsResponse = {
  models: AudioModelOption[];
  unavailable_models?: string[];
};

export type AudioJobResponse = {
  job_id: string;
  status: string;
  category: string;
  provider: string;
  model: string;
  prompt: string;
  duration_seconds: number;
  charged_credits: number;
  audio_url?: string | null;
  latency_ms?: number | null;
  error?: string | null;
  created_at: string;
};

type AudioPreset = {
  id: string;
  label: string;
  category: "music" | "voice" | "sfx";
  model: string;
  duration: number;
  instrumental?: boolean;
  loop?: boolean;
  language?: string;
  voice?: string;
  prompt: string;
  lyrics?: string;
};

const AUDIO_PRESETS: AudioPreset[] = [
  {
    id: "odia-voiceover",
    label: "Odia Voiceover (ଓଡ଼ିଆ)",
    category: "voice",
    model: "elevenlabs-v3-indic",
    duration: 15,
    language: "or",
    voice: "Aria",
    prompt:
      "ନମସ୍କାର! ଆଜି ଆମେ ଏଆଇ ସାହାଯ୍ୟରେ ସୁନ୍ଦର ଓଡ଼ିଆ ଭିଡିଓ ଏବଂ ଅଡିଓ ତିଆରି କରିବା ଶିଖିବା।",
  },
  {
    id: "odia-folk-song",
    label: "Odia / Sambalpuri Song",
    category: "music",
    model: "ace-step-lyrics",
    duration: 30,
    language: "or",
    prompt:
      "odia folk sambalpuri fusion, rhythmic dhol and madal percussion, melodic bansuri flute, festive acoustic guitar, soulful Odia vocals, 108 BPM",
    lyrics:
      "[verse]\nSuna mo Odisha, mati ra mahaka\nBarsa ra chhita re, mana hue chahaka\n[chorus]\nNacha re nacha re, Sambalpuri taale\nKhusi ra geeta gaa, sabu din sakale",
  },
  {
    id: "hindi-bollywood-song",
    label: "Hindi Bollywood Song",
    category: "music",
    model: "ace-step-lyrics",
    duration: 30,
    language: "hi",
    prompt:
      "bollywood romantic indie fusion, warm acoustic guitar, tabla percussion, bansuri flute, soulful Hindi male vocals, 96 BPM",
    lyrics:
      "[verse]\nShaam ki hawa mein khushboo teri\nDil ki dhadkan mein baatein teri\n[chorus]\nChal saath mere nayi subah ki ore\nSapno ka aasmaan, ab nahi koi shor",
  },
  {
    id: "hindi-voiceover",
    label: "Hindi Reel Voiceover",
    category: "voice",
    model: "kokoro-hindi",
    duration: 15,
    language: "hi",
    voice: "hf_alpha",
    prompt:
      "नमस्ते दोस्तों! आज हम देखेंगे कि कैसे आप सिर्फ 30 सेकंड में शानदार AI वीडियो और म्यूजिक बना सकते हैं।",
  },
  {
    id: "cinematic-sfx",
    label: "Cinematic Impact SFX",
    category: "sfx",
    model: "mmaudio-v2",
    duration: 5,
    prompt:
      "Deep cinematic sub-bass riser building into a crisp metallic trailer hit with shimmering reverb tail",
  },
];

const INR_PER_CREDIT = 0.86;

function collectAvailableLanguages(
  models: AudioModelOption[],
  category: "music" | "voice" | "sfx",
): AudioLanguageOption[] {
  const seen = new Map<string, AudioLanguageOption>();
  for (const m of models) {
    if (m.category !== category) continue;
    for (const lang of m.supported_languages) {
      if (!seen.has(lang.code)) {
        seen.set(lang.code, lang);
      }
    }
  }
  return Array.from(seen.values());
}

function pickBestAudioModelForLanguage(
  models: AudioModelOption[],
  langCode: string,
  category: "music" | "voice" | "sfx",
  needsLyrics = false,
): AudioModelOption | null {
  const candidates = models.filter(
    (m) =>
      m.category === category &&
      (m.supported_languages.length === 0 ||
        m.supported_languages.some((l) => l.code === langCode)),
  );
  if (candidates.length === 0) {
    return models.find((m) => m.category === category) ?? models[0] ?? null;
  }

  if (category === "voice") {
    const preferredOrder =
      langCode === "or"
        ? ["sarvam-bulbul", "elevenlabs-v3-indic"]
        : langCode === "hi"
          ? ["kokoro-hindi", "sarvam-bulbul", "elevenlabs-indian-tts", "elevenlabs-v3-indic"]
          : ["sarvam-bulbul", "elevenlabs-indian-tts", "elevenlabs-v3-indic", "kokoro-hindi"];
    for (const id of preferredOrder) {
      const hit = candidates.find((m) => m.model === id);
      if (hit) return hit;
    }
    return candidates[0];
  }

  if (category === "music") {
    if (needsLyrics) {
      const lyricsHit =
        candidates.find((m) => m.model === "ace-step-lyrics") ??
        candidates.find((m) => m.supports_lyrics) ??
        models.find((m) => m.category === "music" && m.supports_lyrics);
      if (lyricsHit) return lyricsHit;
    } else {
      const instHit =
        candidates.find((m) => m.model === "ace-step") ??
        candidates.find((m) => m.supports_instrumental);
      if (instHit) return instHit;
    }
  }

  return candidates[0];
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

type AudioGeneratorPanelProps = {
  token: string;
  sessionCredits: number | null;
  externalTemplate?: NewYearTemplatePayload | null;
  onRequireAuth: (pendingSubmit: (accessToken: string) => Promise<void>) => void;
  onOpenUpgrade: () => void;
  onSessionExpired: () => void;
  onCreateMusicVideo?: (audioFile: File) => void;
};

export default function AudioGeneratorPanel({
  token,
  sessionCredits,
  externalTemplate,
  onRequireAuth,
  onOpenUpgrade,
  onSessionExpired,
  onCreateMusicVideo,
}: AudioGeneratorPanelProps) {
  const [options, setOptions] = useState<AudioModelOption[]>([]);
  const [optionsError, setOptionsError] = useState("");
  const [optionsLoading, setOptionsLoading] = useState(true);

  const [categoryFilter, setCategoryFilter] = useState<"all" | "music" | "voice" | "sfx">("all");
  const [prompt, setPrompt] = useState("");
  const [lyrics, setLyrics] = useState("");
  const [selectedModel, setSelectedModel] = useState("ace-step");
  const [duration, setDuration] = useState<number>(30);
  const [instrumental, setInstrumental] = useState(true);
  const [loop, setLoop] = useState(false);
  const [language, setLanguage] = useState("hi");
  const [voice, setVoice] = useState("");
  const [speed, setSpeed] = useState<number>(1.0);
  const [activePreset, setActivePreset] = useState<string | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [modelAutoNotice, setModelAutoNotice] = useState("");
  const [job, setJob] = useState<AudioJobResponse | null>(null);
  const [audioBlobUrl, setAudioBlobUrl] = useState("");
  const [audioFilename, setAudioFilename] = useState("trelon-audio.wav");
  const audioUrlRef = useRef("");
  const audioBlobRef = useRef<Blob | null>(null);

  useEffect(() => {
    if (!externalTemplate || externalTemplate.tab !== "audio-gen") return;
    const timer = window.setTimeout(() => {
      if (externalTemplate.prompt) setPrompt(externalTemplate.prompt);
      if (externalTemplate.lyrics !== undefined) setLyrics(externalTemplate.lyrics);
      if (externalTemplate.language) setLanguage(externalTemplate.language);
      if (externalTemplate.category) {
        setCategoryFilter(externalTemplate.category);
      }

      const targetCategory =
        externalTemplate.category ?? (externalTemplate.lyrics ? "music" : undefined);
      if (
        externalTemplate.model &&
        (options.length === 0 || options.some((m) => m.model === externalTemplate.model))
      ) {
        setSelectedModel(externalTemplate.model);
        const matched = options.find((m) => m.model === externalTemplate.model);
        if (matched) {
          setDuration(matched.durations_seconds[0] ?? 30);
          if (matched.default_voice) setVoice(matched.default_voice);
        }
      } else if (options.length > 0 && targetCategory) {
        const best = pickBestAudioModelForLanguage(
          options,
          externalTemplate.language || language || "hi",
          targetCategory,
          Boolean(externalTemplate.lyrics),
        );
        if (best) {
          setSelectedModel(best.model);
          setDuration(best.durations_seconds[0] ?? 30);
          if (best.default_voice) setVoice(best.default_voice);
        }
      }
      setActivePreset(null);
      setModelAutoNotice("");
    }, 0);
    return () => window.clearTimeout(timer);
  }, [externalTemplate, options]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    return () => {
      if (audioUrlRef.current) {
        URL.revokeObjectURL(audioUrlRef.current);
      }
    };
  }, []);

  function replaceAudioUrl(nextUrl: string, filename: string) {
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
    }
    audioUrlRef.current = nextUrl;
    setAudioBlobUrl(nextUrl);
    setAudioFilename(filename);
  }

  useEffect(() => {
    let active = true;
    async function loadOptions() {
      setOptionsLoading(true);
      setOptionsError("");
      try {
        const response = await fetch("/api/v1/audio/options");
        if (!response.ok) {
          throw new Error(await readErrorMessage(response));
        }
        const data = (await response.json()) as AudioOptionsResponse;
        if (!active) return;
        const models = data.models ?? [];
        setOptions(models);
        if (models.length > 0 && !models.some((m) => m.model === selectedModel)) {
          setSelectedModel(models[0].model);
          setDuration(models[0].durations_seconds[0] ?? 30);
        }
      } catch (err) {
        if (!active) return;
        setOptionsError(
          err instanceof Error
            ? err.message
            : "Could not load audio generation models.",
        );
      } finally {
        if (active) setOptionsLoading(false);
      }
    }
    void loadOptions();
    return () => {
      active = false;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const filteredOptions =
    categoryFilter === "all"
      ? options
      : options.filter((opt) => opt.category === categoryFilter);

  const selectedOption =
    filteredOptions.find((opt) => opt.model === selectedModel) ??
    filteredOptions[0] ??
    null;

  const effectiveDuration =
    selectedOption && selectedOption.durations_seconds.includes(duration)
      ? duration
      : selectedOption?.durations_seconds[0] ?? 30;

  const categoryLanguages = selectedOption
    ? collectAvailableLanguages(options, selectedOption.category)
    : [];

  const effectiveLanguage =
    categoryLanguages.some((l) => l.code === language)
      ? language
      : selectedOption?.supported_languages[0]?.code ?? categoryLanguages[0]?.code ?? "hi";

  const effectiveVoice =
    selectedOption && selectedOption.voices.some((v) => v.id === voice)
      ? voice
      : selectedOption?.default_voice ?? selectedOption?.voices[0]?.id ?? "";

  function handleLanguageChange(nextLang: string) {
    setLanguage(nextLang);
    setModelAutoNotice("");
    if (!selectedOption) return;
    const currentSupports = selectedOption.supported_languages.some(
      (l) => l.code === nextLang,
    );
    if (!currentSupports) {
      const best = pickBestAudioModelForLanguage(
        options,
        nextLang,
        selectedOption.category,
        selectedOption.supports_lyrics || lyrics.trim().length > 0,
      );
      if (best && best.model !== selectedOption.model) {
        setSelectedModel(best.model);
        setDuration(
          best.durations_seconds.includes(duration)
            ? duration
            : best.durations_seconds[0] ?? 30,
        );
        if (best.default_voice) setVoice(best.default_voice);
        const langLabel =
          categoryLanguages.find((l) => l.code === nextLang)?.label ?? nextLang.toUpperCase();
        setModelAutoNotice(`Switched model to ${best.name} for ${langLabel}.`);
      }
    }
  }

  function handleMusicLyricsMode(withLyrics: boolean) {
    setModelAutoNotice("");
    setInstrumental(!withLyrics);
    const best = pickBestAudioModelForLanguage(
      options,
      effectiveLanguage,
      "music",
      withLyrics,
    );
    if (best && best.model !== selectedOption?.model) {
      setSelectedModel(best.model);
      setDuration(
        best.durations_seconds.includes(duration)
          ? duration
          : best.durations_seconds[0] ?? 30,
      );
      setModelAutoNotice(
        withLyrics
          ? `Assigned ${best.name} to sing your custom lyrics.`
          : `Assigned ${best.name} for instrumental music.`,
      );
    }
  }

  // Compute live credit estimate (character-based for TTS, duration/track-based for music & SFX)
  const estimatedCredits: number | undefined = (() => {
    if (!selectedOption) return undefined;
    if (
      selectedOption.billing_unit === "1k_chars" &&
      selectedOption.estimated_credits_per_1k_chars
    ) {
      const charCount = Math.max(1, prompt.trim().length || 200);
      return Math.max(
        1,
        Math.ceil((charCount / 1000) * selectedOption.estimated_credits_per_1k_chars),
      );
    }
    return selectedOption.estimated_credits_by_duration?.[String(effectiveDuration)];
  })();

  const hasInsufficientCredits =
    Boolean(token) &&
    sessionCredits !== null &&
    estimatedCredits !== undefined &&
    sessionCredits < estimatedCredits;

  const creditShortfall =
    hasInsufficientCredits && sessionCredits !== null && estimatedCredits !== undefined
      ? estimatedCredits - sessionCredits
      : 0;

  function applyPreset(preset: AudioPreset) {
    setActivePreset(preset.id);
    setCategoryFilter("all");
    setPrompt(preset.prompt);
    setLyrics(preset.lyrics ?? "");
    setInstrumental(Boolean(preset.instrumental));
    setLoop(Boolean(preset.loop));
    if (preset.language) setLanguage(preset.language);
    if (preset.voice) setVoice(preset.voice);
    if (preset.id === "odia-voiceover" && options.some((opt) => opt.model === "sarvam-bulbul")) {
      setSelectedModel("sarvam-bulbul");
      setVoice("shubh");
      setDuration(preset.duration);
    } else if (options.some((opt) => opt.model === preset.model)) {
      setSelectedModel(preset.model);
      setDuration(preset.duration);
    }
  }

  async function submitAudioGeneration(accessToken: string) {
    if (!selectedOption) {
      setError("No audio generation models are currently available.");
      return;
    }
    if (!prompt.trim()) {
      setError(
        selectedOption.category === "voice"
          ? "Enter the text script you want spoken."
          : "Describe the music or sound effect you want to create.",
      );
      return;
    }
    if (selectedOption.requires_lyrics && lyrics.trim().length < 10) {
      setError(
        `${selectedOption.name} requires song lyrics (at least 10 characters, e.g. [verse] and [chorus]).`,
      );
      return;
    }

    setLoading(true);
    setError("");
    replaceAudioUrl("", "trelon-audio.wav");

    try {
      const idempotencyKey =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `aud-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

      const response = await fetch("/api/v1/audio", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${accessToken}`,
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify({
          prompt: prompt.trim(),
          model: selectedOption.model,
          duration_seconds: effectiveDuration,
          ...(selectedOption.supports_lyrics && lyrics.trim()
            ? { lyrics: lyrics.trim() }
            : {}),
          ...(selectedOption.supports_instrumental ? { instrumental } : {}),
          ...(selectedOption.supports_loop ? { loop } : {}),
          ...(selectedOption.supported_languages.length > 0
            ? { language: effectiveLanguage }
            : {}),
          ...(selectedOption.voices.length > 0 && effectiveVoice
            ? { voice: effectiveVoice, speed }
            : {}),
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

      const createdJob = (await response.json()) as AudioJobResponse;
      setJob(createdJob);
      dispatchAuthChange();

      if (createdJob.audio_url) {
        const fileRes = await fetch(createdJob.audio_url, {
          headers: { Authorization: `Bearer ${accessToken}` },
        });
        if (fileRes.ok) {
          const blob = await fileRes.blob();
          audioBlobRef.current = blob;
          const url = URL.createObjectURL(blob);
          const ext = blob.type.includes("mpeg")
            ? "mp3"
            : blob.type.includes("flac")
              ? "flac"
              : blob.type.includes("ogg")
                ? "ogg"
                : "wav";
          replaceAudioUrl(url, `trelon-audio-${createdJob.job_id}.${ext}`);
        }
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Audio generation failed.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!prompt.trim()) {
      setError(
        selectedOption?.category === "voice"
          ? "Enter the text script you want spoken."
          : "Describe the music or sound effect you want to create.",
      );
      return;
    }
    if (selectedOption?.requires_lyrics && lyrics.trim().length < 10) {
      setError(
        `${selectedOption.name} requires song lyrics (at least 10 characters).`,
      );
      return;
    }
    if (!token) {
      onRequireAuth(submitAudioGeneration);
      return;
    }
    if (hasInsufficientCredits) {
      onOpenUpgrade();
      return;
    }
    await submitAudioGeneration(token);
  }

  const isVoiceModel = selectedOption?.category === "voice";

  return (
    <div className="space-y-4">
      {/* Category Filter (desktop slider, hidden on mobile) + Quick Presets */}
      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
        <SubFeatureSlider ariaLabel="Audio type filter">
          {(
            [
              { id: "all", label: "All Audio", icon: AudioLines },
              { id: "music", label: "Music & Songs", icon: Music },
              { id: "voice", label: "Indian Voice", icon: Mic },
              { id: "sfx", label: "Sound Effects", icon: Volume2 },
            ] as const
          ).map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={categoryFilter === id}
              onClick={() => {
                setCategoryFilter(id);
                const nextList =
                  id === "all"
                    ? options
                    : options.filter((opt) => opt.category === id);
                if (
                  nextList.length > 0 &&
                  !nextList.some((opt) => opt.model === selectedModel)
                ) {
                  setSelectedModel(nextList[0].model);
                  setDuration(nextList[0].durations_seconds[0] ?? 30);
                }
              }}
              className={`inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                categoryFilter === id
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
          {AUDIO_PRESETS.map((preset) => {
            const isSelected = activePreset === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => applyPreset(preset)}
                className={`shrink-0 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
                  isSelected
                    ? "border-violet-400/70 bg-violet-600/25 text-white"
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
        {/* Music Mode Switch: Instrumental vs Vocals & Lyrics */}
        {selectedOption?.category === "music" &&
          options.some((opt) => opt.category === "music" && opt.supports_lyrics) && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 py-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Music Mode
              </span>
              <div className="inline-flex items-center rounded-full border border-white/10 bg-[#070b16] p-0.5">
                <button
                  type="button"
                  onClick={() => handleMusicLyricsMode(false)}
                  className={`rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                    !selectedOption.supports_lyrics
                      ? "bg-white text-zinc-950 shadow-sm"
                      : "text-slate-300 hover:text-white"
                  }`}
                >
                  Instrumental / BGM
                </button>
                <button
                  type="button"
                  onClick={() => handleMusicLyricsMode(true)}
                  className={`rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                    selectedOption.supports_lyrics
                      ? "bg-gradient-to-r from-[#7028F5] to-[#B322E8] text-white shadow-sm"
                      : "text-slate-300 hover:text-white"
                  }`}
                >
                  With Vocals &amp; Lyrics
                </button>
              </div>
            </div>
          )}

        {/* Prompt / Voice Script */}
        <div className="rounded-2xl border border-white/10 bg-[#070b16] p-3 transition focus-within:border-violet-500/70">
          <div className="flex items-center justify-between mb-1.5">
            <label
              htmlFor="audio-prompt"
              className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400"
            >
              {isVoiceModel ? (
                <Mic className="h-3.5 w-3.5 text-violet-400" />
              ) : (
                <AudioLines className="h-3.5 w-3.5 text-violet-400" />
              )}
              <span>
                {isVoiceModel
                  ? "Voiceover Script (Hindi / Indian Languages)"
                  : selectedOption?.category === "sfx"
                    ? "Sound Effect Description"
                    : "Music Style & Instruments Prompt"}
              </span>
            </label>
            <span className="text-[11px] text-slate-500">
              {prompt.length}/{selectedOption?.model === "minimax-music" ? 300 : 2000}
            </span>
          </div>
          <textarea
            id="audio-prompt"
            rows={isVoiceModel ? 3 : 2}
            maxLength={selectedOption?.model === "minimax-music" ? 300 : 2000}
            value={prompt}
            onChange={(event) => {
              setPrompt(event.target.value);
              setActivePreset(null);
            }}
            placeholder={
              isVoiceModel
                ? "Type or paste your Odia (ଓଡ଼ିଆ), Hindi, Tamil, Telugu, Bengali, Marathi, Gujarati, Kannada, Malayalam or Punjabi script here..."
                : selectedOption?.category === "sfx"
                  ? "Describe the sound effect — e.g. crisp espresso pour, futuristic UI click, heavy rain on glass..."
                  : "Describe genre, instruments & mood — e.g. Bollywood romantic fusion, tabla, bansuri flute, acoustic guitar, 96 BPM..."
            }
            className="w-full resize-none bg-transparent text-base sm:text-sm text-white placeholder-slate-400 outline-none leading-relaxed"
          />
        </div>

        {/* Lyrics Textarea (shown for ACE-Step Indian Songs & MiniMax Music) */}
        {selectedOption?.supports_lyrics && (
          <div className="rounded-2xl border border-violet-500/30 bg-[#070b16] p-3 transition focus-within:border-violet-500">
            <div className="flex items-center justify-between mb-1.5">
              <label
                htmlFor="audio-lyrics"
                className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-violet-300"
              >
                <Music className="h-3.5 w-3.5 text-violet-400" />
                <span>
                  Song Lyrics (Hindi / Regional / Hinglish · Use [verse], [chorus])
                </span>
              </label>
              <span className="text-[11px] text-slate-500">
                {lyrics.length}/3000
              </span>
            </div>
            <textarea
              id="audio-lyrics"
              rows={4}
              maxLength={3000}
              value={lyrics}
              onChange={(event) => setLyrics(event.target.value)}
              placeholder={"[verse]\nWrite Hindi, Odia, Punjabi, Tamil, Telugu or Hinglish verse lines...\n[chorus]\nWrite your catchy chorus hook here..."}
              className="w-full resize-none bg-transparent text-sm text-white placeholder-slate-500 outline-none font-mono"
            />
            {selectedOption.supports_lyrics &&
              /[\u0900-\u0D7F]/.test(lyrics) && (
                <p className="mt-1.5 rounded-lg border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-1.5 text-[11px] text-emerald-300">
                  Odia, Hindi &amp; regional script lyrics are automatically converted to phonetic singing notation.
                </p>
              )}
          </div>
        )}

        {/* Controls Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {/* Model Selector */}
          <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
            <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <SlidersHorizontal className="h-3 w-3 text-violet-400" />
              <span>Model</span>
            </div>
            <select
              id="audio-model"
              value={selectedOption?.model ?? ""}
              onChange={(event) => {
                const next = filteredOptions.find(
                  (opt) => opt.model === event.target.value,
                );
                if (next) {
                  setSelectedModel(next.model);
                  setDuration(
                    next.durations_seconds.includes(duration)
                      ? duration
                      : next.durations_seconds[0],
                  );
                }
              }}
              disabled={optionsLoading || filteredOptions.length === 0}
              className="w-full bg-transparent text-sm font-semibold text-white outline-none"
            >
              {filteredOptions.map((opt) => {
                const baseDur = opt.durations_seconds[0];
                const cr = opt.estimated_credits_by_duration[String(baseDur)];
                return (
                  <option
                    key={opt.model}
                    value={opt.model}
                    className="bg-[#0c1527] text-white"
                  >
                    {opt.name} ({opt.tier_badge}) — from {cr} cr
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

          {/* Language Selector (shows all languages in category & auto-assigns compatible model) */}
          {selectedOption && categoryLanguages.length > 0 && (
            <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
              <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <Globe className="h-3 w-3 text-violet-400" />
                <span>Language</span>
              </div>
              <select
                id="audio-language"
                value={effectiveLanguage}
                onChange={(event) => handleLanguageChange(event.target.value)}
                disabled={categoryLanguages.length <= 1}
                className="w-full bg-transparent text-sm font-semibold text-white outline-none disabled:opacity-75"
              >
                {categoryLanguages.map((lang) => (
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
          )}

          {/* Voice Selector (for TTS models) OR Duration Selector (for Music/SFX) */}
          {isVoiceModel && selectedOption && selectedOption.voices.length > 0 ? (
            <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
              <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <Mic className="h-3 w-3 text-violet-400" />
                <span>Voice</span>
              </div>
              <select
                id="audio-voice"
                value={effectiveVoice}
                onChange={(event) => setVoice(event.target.value)}
                className="w-full bg-transparent text-sm font-semibold text-white outline-none"
              >
                {selectedOption.voices.map((v) => (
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
          ) : (
            <div className="rounded-xl border border-white/10 bg-[#070b16] p-2.5 transition focus-within:border-violet-500">
              <div className="flex items-center gap-1.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <Clock className="h-3 w-3 text-violet-400" />
                <span>Duration</span>
              </div>
              <select
                id="audio-duration"
                value={effectiveDuration}
                onChange={(event) => setDuration(Number(event.target.value))}
                disabled={(selectedOption?.durations_seconds.length ?? 0) <= 1}
                className="w-full bg-transparent text-sm font-semibold text-white outline-none disabled:opacity-70"
              >
                {(selectedOption?.durations_seconds ?? [30]).map((sec) => {
                  const cr = selectedOption?.estimated_credits_by_duration[String(sec)];
                  return (
                    <option
                      key={sec}
                      value={sec}
                      className="bg-[#0c1527] text-white"
                    >
                      {selectedOption?.model === "minimax-music"
                        ? `Full Track (~${sec}s)`
                        : `${sec} seconds`}{" "}
                      {cr !== undefined ? `— ${cr} cr` : ""}
                    </option>
                  );
                })}
              </select>
            </div>
          )}
        </div>

        {/* Model Info + Optional Toggles */}
        {selectedOption && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-slate-300">
            <span>
              <strong className="text-violet-300">{selectedOption.name}:</strong>{" "}
              {selectedOption.description}
            </span>
            <div className="flex flex-wrap items-center gap-3">
              {isVoiceModel && (
                <label className="inline-flex items-center gap-1.5 text-xs text-slate-200">
                  <span>Speed: {speed.toFixed(1)}x</span>
                  <input
                    type="range"
                    min={0.7}
                    max={1.3}
                    step={0.1}
                    value={speed}
                    onChange={(event) => setSpeed(Number(event.target.value))}
                    className="w-16 accent-violet-500"
                  />
                </label>
              )}
              {selectedOption.supports_instrumental && (
                <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-slate-200">
                  <input
                    type="checkbox"
                    checked={instrumental}
                    onChange={(event) => setInstrumental(event.target.checked)}
                    className="rounded border-white/20 bg-[#070e1c] text-violet-600 focus:ring-violet-500"
                  />
                  <span>Instrumental only</span>
                </label>
              )}
              {selectedOption.supports_loop && (
                <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-slate-200">
                  <input
                    type="checkbox"
                    checked={loop}
                    onChange={(event) => setLoop(event.target.checked)}
                    className="rounded border-white/20 bg-[#070e1c] text-violet-600 focus:ring-violet-500"
                  />
                  <span>Seamless loop</span>
                </label>
              )}
              <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                {selectedOption.tier_badge}
              </span>
            </div>
          </div>
        )}

        {modelAutoNotice && (
          <p className="rounded-xl border border-sky-400/30 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-300">
            {modelAutoNotice}
          </p>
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
                <span>Generating Audio...</span>
              </>
            ) : hasInsufficientCredits ? (
              <span>✦ Insufficient Credits (+{creditShortfall} needed)</span>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                <span>
                  {isVoiceModel
                    ? "Generate Voiceover"
                    : selectedOption?.category === "sfx"
                      ? "Generate Sound Effect"
                      : "Generate Music Track"}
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
              {estimatedCredits === undefined
                ? "Unavailable"
                : `${estimatedCredits} ${estimatedCredits === 1 ? "Credit" : "Credits"}`}
            </strong>
            {estimatedCredits !== undefined && (
              <span className="text-[11px] font-medium text-emerald-300/90">
                (~₹{Math.max(1, Math.round(estimatedCredits * INR_PER_CREDIT))})
              </span>
            )}
            {isVoiceModel && selectedOption?.estimated_credits_per_1k_chars && (
              <span className="text-[11px] text-slate-400">
                ({selectedOption.estimated_credits_per_1k_chars} cr / 1,000 chars)
              </span>
            )}
          </div>
          <span className="text-[11px] text-slate-400">
            Royalty-free output · Auto-refund on failure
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

      {/* Audio Player & Download */}
      {audioBlobUrl && job && (
        <div className="rounded-2xl border border-white/10 bg-[#070e1c] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
              {job.category === "voice" ? (
                <Mic className="h-3.5 w-3.5 text-violet-400" />
              ) : (
                <Music className="h-3.5 w-3.5 text-violet-400" />
              )}
              <span>Generated Audio</span>
            </span>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
              {job.charged_credits} {job.charged_credits === 1 ? "credit" : "credits"} ·{" "}
              {job.duration_seconds}s
              {job.latency_ms ? ` · ${(job.latency_ms / 1000).toFixed(1)}s` : ""}
            </span>
          </div>

          <audio controls src={audioBlobUrl} className="w-full rounded-xl" />

          <div className="flex flex-wrap items-center gap-2">
            <a
              href={audioBlobUrl}
              download={audioFilename}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-4 py-2 text-xs font-semibold text-white shadow transition hover:brightness-110"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download Audio</span>
            </a>
            {onCreateMusicVideo && (
              <button
                type="button"
                onClick={() => {
                  const blob = audioBlobRef.current;
                  if (!blob) return;
                  const file = new File([blob], audioFilename, {
                    type: blob.type || "audio/wav",
                  });
                  onCreateMusicVideo(file);
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white px-4 py-2 text-xs font-semibold text-zinc-950 shadow transition hover:bg-zinc-200"
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>Make Music Video →</span>
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
