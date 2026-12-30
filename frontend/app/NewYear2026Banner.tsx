"use client";

import { useEffect, useState } from "react";
import {
  AudioLines,
  Building2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Film,
  Image as ImageIcon,
  Sparkles,
  UserRound,
  Video,
  X,
} from "lucide-react";
import type { StudioTab } from "./VideoGenerator";

/**
 * Temporary New Year 2027 Campaign Configuration.
 * Flip NEW_YEAR_CAMPAIGN_ENABLED to false (or set NEXT_PUBLIC_NEW_YEAR_CAMPAIGN=false)
 * to instantly remove the campaign, or let it auto-expire after CAMPAIGN_END_ISO.
 */
export const NEW_YEAR_CAMPAIGN_ENABLED =
  process.env.NEXT_PUBLIC_NEW_YEAR_CAMPAIGN !== "false";
export const NEW_YEAR_CAMPAIGN_END_ISO = "2027-01-10T23:59:59+05:30";
const NEW_YEAR_MIDNIGHT_ISO = "2027-01-01T00:00:00+05:30";

export type NewYearTemplatePayload = {
  tab: StudioTab;
  prompt?: string;
  script?: string;
  language?: string;
  model?: string;
  aspectRatio?: string;
};

type GreetingLanguage = "en" | "hi" | "or";

type NewYearTemplate = {
  id: string;
  title: string;
  subtitle: string;
  badge: string;
  meta: string;
  category: "corporate" | "personal";
  tab: StudioTab;
  moodGradient: string;
  model?: string;
  aspectRatio?: string;
  buildPayload: (brandName: string, lang: GreetingLanguage) => NewYearTemplatePayload;
};

const NEW_YEAR_TEMPLATES: NewYearTemplate[] = [
  {
    id: "corp-card-2027",
    title: "Corporate Greeting Card",
    subtitle: "Gold-foil branded poster",
    badge: "Image",
    meta: "4:3 · Gold Foil",
    category: "corporate",
    tab: "image-gen",
    moodGradient:
      "from-amber-400/30 via-yellow-500/15 to-transparent",
    model: "recraft-v3",
    aspectRatio: "4:3",
    buildPayload: (brandName) => ({
      tab: "image-gen",
      model: "recraft-v3",
      aspectRatio: "4:3",
      prompt: `Executive luxury corporate greeting card with crisp gold-foil serif typography reading 'HAPPY NEW YEAR 2027'${
        brandName ? ` and '${brandName}' at the bottom` : ""
      }, deep royal navy textured background, subtle golden geometric fireworks lines, minimal modern editorial graphic design`,
    }),
  },
  {
    id: "corp-video-2027",
    title: "Corporate Greeting Video",
    subtitle: "16:9 executive showcase",
    badge: "Video",
    meta: "16:9 · Cinema",
    category: "corporate",
    tab: "text-to-video",
    moodGradient:
      "from-amber-300/25 via-indigo-500/20 to-transparent",
    aspectRatio: "16:9",
    buildPayload: (brandName) => ({
      tab: "text-to-video",
      aspectRatio: "16:9",
      prompt: `Luxury corporate New Year 2027 video greeting${
        brandName ? ` from ${brandName}` : ""
      }, shimmering golden champagne bokeh particles forming sleek 3D metallic '2027' on deep midnight navy silk background, warm cinematic lens flare, executive celebration aesthetic, clean corner space for company logo`,
    }),
  },
  {
    id: "ceo-avatar-2027",
    title: "CEO Talking Wish",
    subtitle: "English, Hindi & Odia",
    badge: "Avatar",
    meta: "3 Languages",
    category: "corporate",
    tab: "avatar-video",
    moodGradient:
      "from-rose-400/25 via-amber-400/15 to-transparent",
    buildPayload: (brandName, lang) => {
      const org = brandName || "our entire team";
      const scripts: Record<GreetingLanguage, string> = {
        en: `Warmest New Year 2027 greetings from ${org}! Thank you for your trust and partnership this past year. Wishing you, your colleagues, and your family a prosperous, healthy, and inspiring 2027!`,
        hi: `${brandName ? `${brandName} की ओर से` : "हमारी पूरी टीम की ओर से"} आप सभी को नव वर्ष 2027 की हार्दिक शुभकामनाएं! आपके विश्वास और साथ के लिए धन्यवाद। नया साल आपके लिए सुख, समृद्धि और नई सफलताएं लेकर आए!`,
        or: `${brandName ? `${brandName} ପକ୍ଷରୁ` : "ଆମ ସମ୍ପୂର୍ଣ୍ଣ ଟିମ୍ ପକ୍ଷରୁ"} ଆପଣ ସମସ୍ତଙ୍କୁ ନୂତନ ବର୍ଷ ୨୦୨୭ ର ହାର୍ଦ୍ଦିକ ଶୁଭେଚ୍ଛା! ଆପଣଙ୍କ ବିଶ୍ୱାସ ଓ ସହଯୋଗ ପାଇଁ ଧନ୍ୟବାଦ। ନୂଆ ବର୍ଷ ଆପଣଙ୍କ ପାଇଁ ସୁଖ, ଶାନ୍ତି ଓ ସମୃଦ୍ଧି ଆଣିଦେଉ!`,
      };
      return {
        tab: "avatar-video",
        script: scripts[lang],
        language: lang,
      };
    },
  },
  {
    id: "festive-card-2027",
    title: "Festive 2027 Card",
    subtitle: "1 Credit · Instant share",
    badge: "Image",
    meta: "1:1 · 1 Cr",
    category: "personal",
    tab: "image-gen",
    moodGradient:
      "from-orange-400/30 via-amber-300/15 to-transparent",
    model: "z-image-turbo",
    aspectRatio: "1:1",
    buildPayload: (brandName) => ({
      tab: "image-gen",
      model: "z-image-turbo",
      aspectRatio: "1:1",
      prompt: `Warm festive New Year 2027 greeting illustration${
        brandName ? ` signed by ${brandName}` : ""
      }, glowing golden sparklers, fairy lights, festive marigold and champagne gold accents against a starry indigo night sky, joyful celebration postcard aesthetic`,
    }),
  },
  {
    id: "whatsapp-reel-2027",
    title: "Reels & Status Video",
    subtitle: "9:16 fireworks wishes",
    badge: "Video",
    meta: "9:16 · Viral",
    category: "personal",
    tab: "text-to-video",
    moodGradient:
      "from-sky-400/25 via-amber-300/20 to-transparent",
    aspectRatio: "9:16",
    buildPayload: (brandName) => ({
      tab: "text-to-video",
      aspectRatio: "9:16",
      prompt: `Vibrant vertical 9:16 New Year 2027 celebration reel${
        brandName ? ` by ${brandName}` : ""
      }, dazzling golden and violet fireworks bursting over a glowing city skyline at midnight, floating sparkling lanterns, joyful festive atmosphere, ultra-crisp cinematic motion`,
    }),
  },
  {
    id: "newyear-jingle-2027",
    title: "Celebration Jingle",
    subtitle: "2 Credits · Festive BGM",
    badge: "Music",
    meta: "BGM · 2 Cr",
    category: "personal",
    tab: "audio-gen",
    moodGradient:
      "from-emerald-400/25 via-amber-300/15 to-transparent",
    model: "ace-step",
    buildPayload: (_brandName, lang) => ({
      tab: "audio-gen",
      model: "ace-step",
      language: lang,
      prompt:
        lang === "en"
          ? "Uplifting celebratory New Year 2027 countdown anthem, sparkling synth chimes, warm orchestral strings, energetic pop drums, joyful festive corporate jingle, 122 BPM"
          : "Joyful Indian festive New Year 2027 celebration music, upbeat dhol and acoustic guitar, sparkling chimes, celebratory Bollywood fusion instrumental, 120 BPM",
    }),
  },
];

const BOKEH_PARTICLES = [
  { top: "14%", left: "8%", size: "h-2 w-2", delay: "0s", color: "bg-amber-200/70" },
  { top: "28%", left: "26%", size: "h-1.5 w-1.5", delay: "1.2s", color: "bg-yellow-300/60" },
  { top: "12%", left: "58%", size: "h-2.5 w-2.5", delay: "2.1s", color: "bg-amber-300/50" },
  { top: "22%", left: "82%", size: "h-2 w-2", delay: "0.7s", color: "bg-amber-200/80" },
  { top: "48%", left: "92%", size: "h-1.5 w-1.5", delay: "1.8s", color: "bg-sky-300/60" },
  { top: "68%", left: "14%", size: "h-1.5 w-1.5", delay: "2.6s", color: "bg-amber-400/55" },
  { top: "76%", left: "74%", size: "h-2 w-2", delay: "0.4s", color: "bg-amber-200/50" },
  { top: "36%", left: "44%", size: "h-1 w-1", delay: "1.5s", color: "bg-white/75" },
] as const;

function tabIcon(tab: StudioTab) {
  switch (tab) {
    case "image-gen":
      return ImageIcon;
    case "audio-gen":
      return AudioLines;
    case "avatar-video":
      return UserRound;
    default:
      return Video;
  }
}

function cardAccent(tab: StudioTab) {
  switch (tab) {
    case "image-gen":
      return {
        iconBg: "bg-amber-400/15 text-amber-200 border-amber-300/30",
        pill: "text-amber-200 border-amber-300/20 bg-amber-400/10",
      };
    case "audio-gen":
      return {
        iconBg: "bg-emerald-400/15 text-emerald-200 border-emerald-300/30",
        pill: "text-emerald-200 border-emerald-300/20 bg-emerald-400/10",
      };
    case "avatar-video":
      return {
        iconBg: "bg-rose-400/15 text-rose-200 border-rose-300/30",
        pill: "text-rose-200 border-rose-300/20 bg-rose-400/10",
      };
    default:
      return {
        iconBg: "bg-sky-400/15 text-sky-200 border-sky-300/30",
        pill: "text-sky-200 border-sky-300/20 bg-sky-400/10",
      };
  }
}

type FilterTab = "all" | "corporate" | "personal";

const TAB_COPY: Record<
  FilterTab,
  { prefix: string; highlight: string; suffix: string; description: string }
> = {
  all: {
    prefix: "Direct Cinematic ",
    highlight: "2027 Greetings",
    suffix: " in 1 Click",
    description:
      "Gold-foil corporate posters, midnight fireworks reels, multilingual CEO talking wishes (English, Hindi & Odia), and festive countdown anthems.",
  },
  corporate: {
    prefix: "Executive ",
    highlight: "2027 Corporate",
    suffix: " Showcase",
    description:
      "Delight clients, partners, and teams with branded 2027 cinema intros, gold-foil company cards, and multilingual CEO video wishes.",
  },
  personal: {
    prefix: "Midnight ",
    highlight: "New Year 2027",
    suffix: " Reels & Wishes",
    description:
      "Create dazzling 9:16 fireworks reels, personalized WhatsApp greeting cards, and festive celebration jingles for friends and family.",
  },
};

function formatCountdown(targetMs: number, nowMs: number): { isLive: boolean; label: string } {
  const diff = targetMs - nowMs;
  if (diff <= 0) {
    return { isLive: true, label: "HAPPY NEW YEAR 2027" };
  }
  const totalSeconds = Math.floor(diff / 1000);
  const days = Math.floor(totalSeconds / 86400);
  const hours = Math.floor((totalSeconds % 86400) / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  if (days > 0) {
    return {
      isLive: false,
      label: `2027 IN ${days}d ${pad(hours)}h ${pad(minutes)}m`,
    };
  }
  return {
    isLive: false,
    label: `2027 IN ${pad(hours)}:${pad(minutes)}:${pad(seconds)}`,
  };
}

const CARDS_PER_SLIDE = 3;
const ALL_SLIDE_LABELS = ["Corporate Showcase", "Festive & Personal"] as const;

export default function NewYear2027Banner() {
  const [dismissed, setDismissed] = useState(false);
  const [expired, setExpired] = useState(false);
  const [filter, setFilter] = useState<FilterTab>("all");
  const [slideIndex, setSlideIndex] = useState(0);
  const [autoSwitchPaused, setAutoSwitchPaused] = useState(false);
  const [brandName, setBrandName] = useState("");
  const [lang, setLang] = useState<GreetingLanguage>("en");
  const [countdown, setCountdown] = useState<{ isLive: boolean; label: string } | null>(null);

  useEffect(() => {
    const endMs = new Date(NEW_YEAR_CAMPAIGN_END_ISO).getTime();
    const midnightMs = new Date(NEW_YEAR_MIDNIGHT_ISO).getTime();

    const tick = () => {
      const now = Date.now();
      if (now > endMs) {
        setExpired(true);
        return;
      }
      setCountdown(formatCountdown(midnightMs, now));
    };

    tick();
    const interval = window.setInterval(tick, 1000);
    return () => window.clearInterval(interval);
  }, []);

  // Auto-slide between the two 3-card sets in "All Scenes" every 5.5s until user interacts
  useEffect(() => {
    if (autoSwitchPaused || dismissed || expired || filter !== "all") return;
    const timer = window.setInterval(() => {
      setSlideIndex((prev) => (prev + 1) % 2);
    }, 5500);
    return () => window.clearInterval(timer);
  }, [autoSwitchPaused, dismissed, expired, filter]);

  if (!NEW_YEAR_CAMPAIGN_ENABLED || dismissed || expired) {
    return null;
  }

  const activeCopy = TAB_COPY[filter];

  const visibleTemplates =
    filter === "all"
      ? NEW_YEAR_TEMPLATES
      : NEW_YEAR_TEMPLATES.filter((t) => t.category === filter);

  const slides: NewYearTemplate[][] = [];
  for (let i = 0; i < visibleTemplates.length; i += CARDS_PER_SLIDE) {
    slides.push(visibleTemplates.slice(i, i + CARDS_PER_SLIDE));
  }
  const totalSlides = Math.max(1, slides.length);
  const activeSlide = slideIndex % totalSlides;

  function handleApplyTemplate(template: NewYearTemplate) {
    const payload = template.buildPayload(brandName.trim(), lang);
    if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent("prismxp:apply-template", { detail: payload }),
      );
      const el = document.getElementById("studio-console");
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
  }

  return (
    <section
      id="new-year-2027"
      aria-label="New Year 2027 Greetings Studio"
      onMouseEnter={() => setAutoSwitchPaused(true)}
      onTouchStart={() => setAutoSwitchPaused(true)}
      className="scroll-mt-28 relative mb-6 sm:mb-8 overflow-hidden rounded-2xl sm:rounded-3xl border border-amber-300/25 bg-[radial-gradient(ellipse_at_top_right,_rgba(251,191,36,0.16)_0%,_rgba(18,19,24,0.96)_48%,_#09090B_100%)] p-4 sm:p-7 shadow-[0_28px_80px_-24px_rgba(0,0,0,0.95),0_0_60px_-20px_rgba(245,158,11,0.22)]"
    >
      {/* Top Cinema Champagne Gold Shimmer Beam */}
      <div
        aria-hidden="true"
        className="ny-gold-shimmer pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-transparent via-amber-200 via-50% to-transparent opacity-90"
      />

      {/* Ambient Cinema Spotlights */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 right-8 h-72 w-72 rounded-full bg-amber-400/15 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-28 -left-16 h-64 w-64 rounded-full bg-indigo-500/12 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 left-1/2 h-48 w-96 -translate-x-1/2 -translate-y-1/2 rounded-full bg-amber-500/[0.05] blur-3xl"
      />

      {/* Subtle Animated Firework Burst Halos */}
      <div
        aria-hidden="true"
        className="ny-firework-ring pointer-events-none absolute -top-8 right-14 hidden sm:block h-44 w-44 rounded-full border border-amber-300/30"
      />
      <div
        aria-hidden="true"
        style={{ animationDelay: "2.4s" }}
        className="ny-firework-ring pointer-events-none absolute top-6 right-44 hidden md:block h-28 w-28 rounded-full border border-yellow-200/25"
      />

      {/* Floating Champagne Bokeh & Starlight Particles */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        {BOKEH_PARTICLES.map((p, idx) => (
          <span
            key={idx}
            style={{ top: p.top, left: p.left, animationDelay: p.delay }}
            className={`ny-bokeh absolute rounded-full blur-[0.5px] ${p.size} ${p.color}`}
          />
        ))}
      </div>

      {/* Architectural Watermark "2027" Cinema Backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none select-none absolute -top-3 right-12 hidden sm:block font-display text-[112px] lg:text-[148px] font-black leading-none tracking-tighter bg-gradient-to-b from-amber-200/[0.14] via-amber-400/[0.06] to-transparent bg-clip-text text-transparent"
      >
        2027
      </div>

      {/* Header Row */}
      <div className="relative flex items-start justify-between gap-3">
        <div className="space-y-2.5">
          {/* Eyebrow Badges: Gala Tag + Live Countdown */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center gap-1.5 rounded-full border border-amber-300/35 bg-amber-400/10 px-3 py-1 text-[11px] font-semibold tracking-wider uppercase text-amber-200 backdrop-blur-md">
              <Film className="h-3.5 w-3.5 text-amber-300 shrink-0" />
              <span>New Year 2027 · Gala Edition</span>
            </div>

            {countdown && (
              <div className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-black/50 px-3 py-1 font-mono text-[11px] font-semibold tracking-wide text-amber-100 backdrop-blur-md">
                <span className="relative flex h-2 w-2">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-300 opacity-75" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-amber-400" />
                </span>
                <Clock className="h-3 w-3 text-amber-300/90 shrink-0" />
                <span>{countdown.label}</span>
              </div>
            )}
          </div>

          <h2 className="font-display text-2xl sm:text-3xl lg:text-[38px] font-bold tracking-tight text-white leading-[1.12]">
            {activeCopy.prefix}
            <span className="ny-gold-shimmer bg-gradient-to-r from-amber-100 via-amber-300 via-50% to-yellow-500 bg-clip-text text-transparent drop-shadow-[0_2px_22px_rgba(251,191,36,0.28)]">
              {activeCopy.highlight}
            </span>
            {activeCopy.suffix}
          </h2>
          <p className="text-sm sm:text-[15px] text-zinc-300/95 leading-relaxed max-w-2xl">
            {activeCopy.description}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setDismissed(true)}
          aria-label="Dismiss New Year 2027 banner"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/10 bg-black/40 text-zinc-400 backdrop-blur-md transition hover:border-amber-300/35 hover:bg-white/10 hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Personalization + Filter Bar (Obsidian Glass + Champagne Gold) */}
      <div className="relative mt-5 space-y-2.5 sm:space-y-0 sm:flex sm:flex-wrap sm:items-center sm:gap-2.5">
        <div className="grid grid-cols-3 sm:inline-flex rounded-xl sm:rounded-full border border-white/10 bg-black/55 p-1 backdrop-blur-md">
          {(
            [
              { id: "all", label: "All Scenes" },
              { id: "corporate", label: "Corporate" },
              { id: "personal", label: "Personal" },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setAutoSwitchPaused(true);
                setFilter(item.id);
                setSlideIndex(0);
              }}
              className={`min-h-9 rounded-lg sm:rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                filter === item.id
                  ? "bg-gradient-to-r from-amber-200 via-amber-300 to-yellow-400 text-zinc-950 shadow-[0_4px_18px_rgba(251,191,36,0.35)]"
                  : "text-zinc-300 hover:text-white"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="flex flex-col min-[420px]:flex-row flex-1 gap-2">
          <div className="flex flex-1 min-w-0 items-center gap-2 rounded-xl sm:rounded-full border border-white/10 bg-black/55 px-3.5 min-h-11 backdrop-blur-md transition focus-within:border-amber-300/50 focus-within:ring-2 focus-within:ring-amber-300/15">
            <Building2 className="h-4 w-4 shrink-0 text-amber-300" />
            <input
              type="text"
              value={brandName}
              maxLength={60}
              onFocus={() => setAutoSwitchPaused(true)}
              onChange={(e) => setBrandName(e.target.value)}
              placeholder="Personalize with Your Name or Brand..."
              className="w-full bg-transparent text-base sm:text-sm text-white placeholder-zinc-400 outline-none"
            />
          </div>

          <select
            aria-label="Greeting language"
            value={lang}
            onFocus={() => setAutoSwitchPaused(true)}
            onChange={(e) => setLang(e.target.value as GreetingLanguage)}
            className="min-h-11 shrink-0 rounded-xl sm:rounded-full border border-white/10 bg-black/55 px-3.5 text-sm font-medium text-zinc-100 backdrop-blur-md outline-none transition focus:border-amber-300/50"
          >
            <option value="en" className="bg-[#121318]">English</option>
            <option value="hi" className="bg-[#121318]">Hindi (हिन्दी)</option>
            <option value="or" className="bg-[#121318]">Odia (ଓଡ଼ିଆ)</option>
          </select>
        </div>
      </div>

      {/* Cinematic 3-Card Sliding Scene Carousel */}
      <div className="relative mt-5">
        <div className="overflow-hidden">
          <div
            className="flex transition-transform duration-500 ease-out"
            style={{ transform: `translateX(-${activeSlide * 100}%)` }}
          >
            {slides.map((slideCards, sIdx) => (
              <div
                key={sIdx}
                className="w-full shrink-0 grid grid-cols-1 sm:grid-cols-3 items-stretch gap-2.5 sm:gap-3.5"
              >
                {slideCards.map((tpl) => {
                  const Icon = tabIcon(tpl.tab);
                  const accent = cardAccent(tpl.tab);
                  return (
                    <button
                      key={tpl.id}
                      type="button"
                      onClick={() => handleApplyTemplate(tpl)}
                      className="group relative flex h-full flex-col justify-between overflow-hidden rounded-2xl border border-white/[0.09] bg-[#0B0C10]/85 p-3.5 sm:p-4 text-left backdrop-blur-md transition duration-200 hover:-translate-y-0.5 hover:border-amber-300/50 hover:bg-[#121318] hover:shadow-[0_14px_36px_-12px_rgba(245,158,11,0.28)] active:scale-[0.985]"
                    >
                      {/* Atmospheric Scene Mood Glow */}
                      <div
                        aria-hidden="true"
                        className={`pointer-events-none absolute inset-x-0 top-0 h-20 bg-gradient-to-b ${tpl.moodGradient} opacity-65 transition-opacity duration-300 group-hover:opacity-100`}
                      />
                      {/* Top Gold Rim Highlight on Hover */}
                      <div
                        aria-hidden="true"
                        className="pointer-events-none absolute inset-x-4 top-0 h-[1px] bg-gradient-to-r from-transparent via-amber-200/70 to-transparent opacity-0 transition-opacity duration-300 group-hover:opacity-100"
                      />

                      <div className="relative space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border backdrop-blur-sm transition-transform duration-200 group-hover:scale-105 ${accent.iconBg}`}
                          >
                            <Icon className="h-4 w-4" />
                          </span>
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-[10px] font-medium text-zinc-400">
                              {tpl.meta}
                            </span>
                            <span
                              className={`shrink-0 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[10px] font-semibold tracking-wide uppercase ${accent.pill}`}
                            >
                              {tpl.badge}
                            </span>
                          </div>
                        </div>

                        <div className="space-y-1">
                          <p className="font-display text-sm sm:text-[15px] font-semibold text-white leading-snug transition-colors group-hover:text-amber-100">
                            {tpl.title}
                          </p>
                          <p className="text-xs text-zinc-400 leading-snug">
                            {tpl.subtitle}
                          </p>
                        </div>
                      </div>

                      <div className="relative mt-3.5 pt-2.5 border-t border-white/[0.07] flex items-center justify-between text-xs font-semibold text-amber-200/90 group-hover:text-amber-200">
                        <span className="inline-flex items-center gap-1.5">
                          <Sparkles className="h-3.5 w-3.5 text-amber-300" />
                          <span>Load Scene</span>
                        </span>
                        <span
                          aria-hidden="true"
                          className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-white/[0.05] text-[11px] transition-all group-hover:translate-x-0.5 group-hover:bg-amber-300 group-hover:text-zinc-950"
                        >
                          →
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </div>

        {/* Slide Controls (visible when All Scenes has 2 slides of 3 cards each) */}
        {totalSlides > 1 && (
          <div className="mt-3.5 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-[11px] font-medium text-zinc-400">
              <span className="font-mono text-amber-300">
                0{activeSlide + 1} / 0{totalSlides}
              </span>
              <span aria-hidden="true" className="text-zinc-600">·</span>
              <span className="text-zinc-300">
                {ALL_SLIDE_LABELS[activeSlide] ?? `Slide ${activeSlide + 1}`}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1.5" role="tablist" aria-label="New Year scene slides">
                {slides.map((_, idx) => (
                  <button
                    key={idx}
                    type="button"
                    role="tab"
                    aria-selected={activeSlide === idx}
                    aria-label={`Show slide ${idx + 1}: ${ALL_SLIDE_LABELS[idx] ?? ""}`}
                    onClick={() => {
                      setAutoSwitchPaused(true);
                      setSlideIndex(idx);
                    }}
                    className={`h-1.5 rounded-full transition-all duration-300 ${
                      activeSlide === idx
                        ? "w-7 bg-gradient-to-r from-amber-200 to-amber-400"
                        : "w-2 bg-white/20 hover:bg-white/40"
                    }`}
                  />
                ))}
              </div>

              <div className="ml-1 flex items-center gap-1.5">
                <button
                  type="button"
                  aria-label="Previous 3 scenes"
                  onClick={() => {
                    setAutoSwitchPaused(true);
                    setSlideIndex((prev) => (prev - 1 + totalSlides) % totalSlides);
                  }}
                  className="flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-black/50 text-zinc-300 backdrop-blur-md transition hover:border-amber-300/50 hover:bg-white/10 hover:text-amber-200"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  aria-label="Next 3 scenes"
                  onClick={() => {
                    setAutoSwitchPaused(true);
                    setSlideIndex((prev) => (prev + 1) % totalSlides);
                  }}
                  className="flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-black/50 text-zinc-300 backdrop-blur-md transition hover:border-amber-300/50 hover:bg-white/10 hover:text-amber-200"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
