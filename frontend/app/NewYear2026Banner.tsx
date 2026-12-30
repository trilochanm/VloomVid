"use client";

import { useEffect, useState } from "react";
import {
  AudioLines,
  Building2,
  Image as ImageIcon,
  PartyPopper,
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
  category: "corporate" | "personal";
  tab: StudioTab;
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
    category: "corporate",
    tab: "image-gen",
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
    category: "corporate",
    tab: "text-to-video",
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
    category: "corporate",
    tab: "avatar-video",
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
    category: "personal",
    tab: "image-gen",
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
    category: "personal",
    tab: "text-to-video",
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
    category: "personal",
    tab: "audio-gen",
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
        iconBg: "bg-amber-500/20 text-amber-300 border-amber-400/30",
        pill: "text-amber-300",
      };
    case "audio-gen":
      return {
        iconBg: "bg-emerald-500/20 text-emerald-300 border-emerald-400/30",
        pill: "text-emerald-300",
      };
    case "avatar-video":
      return {
        iconBg: "bg-pink-500/20 text-pink-300 border-pink-400/30",
        pill: "text-pink-300",
      };
    default:
      return {
        iconBg: "bg-violet-500/20 text-violet-300 border-violet-400/30",
        pill: "text-violet-300",
      };
  }
}

type FilterTab = "all" | "corporate" | "personal";

const FILTER_CYCLE: readonly FilterTab[] = ["all", "corporate", "personal"];

const TAB_COPY: Record<
  FilterTab,
  { prefix: string; highlight: string; suffix: string; description: string }
> = {
  all: {
    prefix: "Create Branded ",
    highlight: "2027 Greetings",
    suffix: " in 1 Click",
    description:
      "Executive corporate videos, gold-foil greeting cards, CEO talking wishes (English, Hindi & Odia), and festive jingles.",
  },
  corporate: {
    prefix: "Executive ",
    highlight: "2027 Corporate",
    suffix: " Greetings",
    description:
      "Impress clients, partners, and teams with branded 2027 videos, gold-foil company cards, and CEO talking wishes.",
  },
  personal: {
    prefix: "Festive ",
    highlight: "New Year 2027",
    suffix: " Reels & Wishes",
    description:
      "Share dazzling 2027 fireworks reels, personalized WhatsApp greeting cards, and celebration jingles with friends and family.",
  },
};

export default function NewYear2027Banner() {
  const [dismissed, setDismissed] = useState(false);
  const [expired, setExpired] = useState(false);
  const [filter, setFilter] = useState<FilterTab>("all");
  const [autoSwitchPaused, setAutoSwitchPaused] = useState(false);
  const [brandName, setBrandName] = useState("");
  const [lang, setLang] = useState<GreetingLanguage>("en");

  useEffect(() => {
    if (Date.now() > new Date(NEW_YEAR_CAMPAIGN_END_ISO).getTime()) {
      setExpired(true);
    }
  }, []);

  // Auto-cycle All -> Corporate -> Personal every 5s until user interacts
  useEffect(() => {
    if (autoSwitchPaused || dismissed || expired) return;
    const timer = window.setInterval(() => {
      setFilter((prev) => {
        const idx = FILTER_CYCLE.indexOf(prev);
        return FILTER_CYCLE[(idx + 1) % FILTER_CYCLE.length];
      });
    }, 5000);
    return () => window.clearInterval(timer);
  }, [autoSwitchPaused, dismissed, expired]);

  if (!NEW_YEAR_CAMPAIGN_ENABLED || dismissed || expired) {
    return null;
  }

  const activeCopy = TAB_COPY[filter];

  const visibleTemplates =
    filter === "all"
      ? NEW_YEAR_TEMPLATES
      : NEW_YEAR_TEMPLATES.filter((t) => t.category === filter);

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
      className="scroll-mt-28 relative mb-5 sm:mb-8 overflow-hidden rounded-2xl sm:rounded-3xl border border-amber-400/35 bg-gradient-to-br from-[#16112d] via-[#0e152b] to-[#1e1326] p-4 sm:p-6 shadow-2xl shadow-amber-950/25"
    >
      {/* Top Executive Gold Accent Line */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-transparent via-amber-400/80 to-transparent"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-20 -right-16 h-56 w-56 rounded-full bg-amber-400/15 blur-3xl"
      />

      {/* Header Row */}
      <div className="relative flex items-start justify-between gap-3">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/40 bg-amber-500/15 px-3 py-1 text-xs font-bold tracking-wide text-amber-200">
            <PartyPopper className="h-3.5 w-3.5 text-amber-300 shrink-0" />
            <span>New Year 2027 · Corporate &amp; Personal Edition</span>
          </div>
          <h2 className="text-2xl sm:text-3xl lg:text-[34px] font-black tracking-tight text-white leading-tight drop-shadow-[0_2px_16px_rgba(251,191,36,0.18)]">
            {activeCopy.prefix}
            <span className="bg-gradient-to-r from-amber-200 via-amber-400 to-orange-300 bg-clip-text text-transparent">
              {activeCopy.highlight}
            </span>
            {activeCopy.suffix}
          </h2>
          <p className="text-sm sm:text-base text-slate-200 leading-relaxed max-w-2xl">
            {activeCopy.description}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setDismissed(true)}
          aria-label="Dismiss New Year 2027 banner"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/15 bg-white/5 text-slate-300 transition hover:bg-white/10 hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Personalization + Filter Bar (Zero clipping on 320px-390px screens) */}
      <div className="relative mt-4 space-y-2.5 sm:space-y-0 sm:flex sm:flex-wrap sm:items-center sm:gap-2.5">
        <div className="grid grid-cols-3 sm:inline-flex rounded-xl sm:rounded-full border border-white/15 bg-[#070b16]/90 p-1">
          {(
            [
              { id: "all", label: "All" },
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
              }}
              className={`min-h-9 rounded-lg sm:rounded-full px-3.5 py-1.5 text-xs font-bold transition ${
                filter === item.id
                  ? "bg-gradient-to-r from-amber-300 to-amber-400 text-slate-950 shadow"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="flex flex-col min-[420px]:flex-row flex-1 gap-2">
          <div className="flex flex-1 min-w-0 items-center gap-2 rounded-xl sm:rounded-full border border-white/15 bg-[#070b16]/90 px-3.5 min-h-11">
            <Building2 className="h-4 w-4 shrink-0 text-amber-300" />
            <input
              type="text"
              value={brandName}
              maxLength={60}
              onFocus={() => setAutoSwitchPaused(true)}
              onChange={(e) => setBrandName(e.target.value)}
              placeholder="Your Name or Company Name..."
              className="w-full bg-transparent text-base sm:text-sm text-white placeholder-slate-400 outline-none"
            />
          </div>

          <select
            aria-label="Greeting language"
            value={lang}
            onFocus={() => setAutoSwitchPaused(true)}
            onChange={(e) => setLang(e.target.value as GreetingLanguage)}
            className="min-h-11 shrink-0 rounded-xl sm:rounded-full border border-white/15 bg-[#070b16]/90 px-3.5 text-sm font-semibold text-white outline-none"
          >
            <option value="en" className="bg-[#0c1527]">English</option>
            <option value="hi" className="bg-[#0c1527]">Hindi (हिन्दी)</option>
            <option value="or" className="bg-[#0c1527]">Odia (ଓଡ଼ିଆ)</option>
          </select>
        </div>
      </div>

      {/* Greeting Template Cards — evenly aligned, full-width text, zero awkward wraps */}
      <div className="relative mt-4 grid grid-cols-2 lg:grid-cols-3 items-stretch gap-2.5 sm:gap-3">
        {visibleTemplates.map((tpl) => {
          const Icon = tabIcon(tpl.tab);
          const accent = cardAccent(tpl.tab);
          return (
            <button
              key={tpl.id}
              type="button"
              onClick={() => handleApplyTemplate(tpl)}
              className="group flex h-full flex-col justify-between rounded-2xl border border-white/10 bg-[#070b16]/90 p-3.5 sm:p-4 text-left transition hover:border-amber-400/60 hover:bg-[#0d1428] active:scale-[0.98]"
            >
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border ${accent.iconBg}`}
                  >
                    <Icon className="h-4 w-4" />
                  </span>
                  <span
                    className={`shrink-0 whitespace-nowrap rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 text-[11px] font-semibold ${accent.pill}`}
                  >
                    {tpl.badge}
                  </span>
                </div>

                <div className="space-y-1">
                  <p className="text-sm font-bold text-white leading-snug group-hover:text-amber-200">
                    {tpl.title}
                  </p>
                  <p className="text-xs text-slate-400 leading-snug">
                    {tpl.subtitle}
                  </p>
                </div>
              </div>

              <div className="mt-3 pt-2.5 border-t border-white/[0.07] flex items-center justify-between text-xs font-bold text-amber-300 group-hover:text-amber-200">
                <span className="inline-flex items-center gap-1">
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Create</span>
                </span>
                <span aria-hidden="true" className="transition-transform group-hover:translate-x-0.5">
                  →
                </span>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
