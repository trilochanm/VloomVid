"use client";

import { useEffect, useRef, useState } from "react";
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
const NEW_YEAR_BG_VIDEO_URL = process.env.NEXT_PUBLIC_NEW_YEAR_BG_VIDEO_URL ?? "";

export type NewYearTemplatePayload = {
  tab: StudioTab;
  prompt?: string;
  script?: string;
  lyrics?: string;
  category?: "music" | "voice" | "sfx";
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
  previewImage: string;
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
    previewImage:
      "https://images.unsplash.com/photo-1513151233558-d860c5398176?auto=format&fit=crop&w=640&q=80",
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
    previewImage:
      "https://images.unsplash.com/photo-1467810563316-b5476525c0f9?auto=format&fit=crop&w=640&q=80",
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
    previewImage:
      "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?auto=format&fit=crop&w=640&q=80",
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
    previewImage:
      "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?auto=format&fit=crop&w=640&q=80",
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
    previewImage:
      "https://images.unsplash.com/photo-1498931299472-f7a63a5a1cfa?auto=format&fit=crop&w=640&q=80",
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
    previewImage:
      "https://images.unsplash.com/photo-1598488035139-bdbb2231ce04?auto=format&fit=crop&w=640&q=80",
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

/**
 * Real-time cinematic midnight firecrackers & fireworks backdrop.
 * Launches glowing rockets from the bottom horizon that burst into
 * champagne-gold, warm amber, rose, and sky-blue starbursts with gravity & crackle.
 */
function MidnightFireworksBackdrop() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let width = 0;
    let height = 0;
    let rafId = 0;

    type Rocket = {
      x: number;
      y: number;
      vx: number;
      vy: number;
      targetY: number;
      hue: number;
      trail: Array<{ x: number; y: number }>;
    };

    type Spark = {
      x: number;
      y: number;
      vx: number;
      vy: number;
      alpha: number;
      decay: number;
      size: number;
      color: string;
      twinkle: boolean;
    };

    type Star = {
      x: number;
      y: number;
      r: number;
      phase: number;
      speed: number;
    };

    const DARK_PALETTES = [
      ["#FEF08A", "#FBBF24", "#F59E0B", "#FFFFFF"], // Champagne gold
      ["#FED7AA", "#FB923C", "#FBBF24", "#FFFBEB"], // Warm amber firecracker
      ["#FECDD3", "#FDA4AF", "#FDE68A", "#FFFFFF"], // Rose gold gala
      ["#BAE6FD", "#38BDF8", "#FDE68A", "#FFFFFF"], // Midnight cyan + gold
    ];

    const LIGHT_PALETTES = [
      ["#0284C7", "#38BDF8", "#2563EB", "#6366F1"], // TRELON Sky & Indigo
      ["#4F46E5", "#6366F1", "#38BDF8", "#818CF8"], // Brand Indigo Spark
      ["#0EA5E9", "#0284C7", "#7C3AED", "#38BDF8"], // Cyan & Violet Burst
      ["#2563EB", "#0284C7", "#0EA5E9", "#4F46E5"], // Royal Sapphire Gala
    ];

    const isLightMode = () =>
      typeof document !== "undefined" &&
      document.documentElement.dataset.theme === "light";

    const rockets: Rocket[] = [];
    const sparks: Spark[] = [];
    let stars: Star[] = [];
    let skyFlash = 0;

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = Math.max(320, rect.width);
      height = Math.max(240, rect.height);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      stars = Array.from({ length: 42 }, () => ({
        x: Math.random() * width,
        y: Math.random() * height * 0.72,
        r: 0.6 + Math.random() * 1.1,
        phase: Math.random() * Math.PI * 2,
        speed: 0.015 + Math.random() * 0.03,
      }));
    };

    const spawnBurst = (x: number, y: number, paletteIdx?: number) => {
      const palettes = isLightMode() ? LIGHT_PALETTES : DARK_PALETTES;
      const palette =
        palettes[
          paletteIdx !== undefined
            ? paletteIdx % palettes.length
            : Math.floor(Math.random() * palettes.length)
        ];
      const count = 42 + Math.floor(Math.random() * 24);
      skyFlash = Math.min(0.22, skyFlash + 0.12);

      for (let i = 0; i < count; i++) {
        const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.18;
        const speed = 1.1 + Math.random() * 3.8;
        sparks.push({
          x,
          y,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed,
          alpha: 1,
          decay: 0.012 + Math.random() * 0.014,
          size: 1.2 + Math.random() * 1.8,
          color: palette[Math.floor(Math.random() * palette.length)],
          twinkle: Math.random() > 0.45,
        });
      }
    };

    const launchRocket = () => {
      const startX = width * (0.12 + Math.random() * 0.76);
      const targetY = height * (0.12 + Math.random() * 0.34);
      rockets.push({
        x: startX,
        y: height + 6,
        vx: (Math.random() - 0.5) * 1.1,
        vy: -(5.4 + Math.random() * 2.4),
        targetY,
        hue: Math.floor(Math.random() * DARK_PALETTES.length),
        trail: [],
      });
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);

    // Seed an immediate opening celebration burst
    spawnBurst(width * 0.78, height * 0.24, 0);
    spawnBurst(width * 0.26, height * 0.3, 1);

    if (reducedMotion) {
      ctx.fillStyle = isLightMode() ? "#F0F9FF" : "#08090E";
      ctx.fillRect(0, 0, width, height);
      for (const s of stars) {
        ctx.fillStyle = isLightMode()
          ? "rgba(2, 132, 199, 0.35)"
          : "rgba(254, 243, 199, 0.45)";
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fill();
      }
      return () => ro.disconnect();
    }

    let lastLaunch = performance.now();
    let frame = 0;

    const render = (now: number) => {
      rafId = window.requestAnimationFrame(render);
      if (document.hidden) return;
      frame++;
      const light = isLightMode();

      // Translucent trail fade creates smooth cinematic motion blur
      ctx.fillStyle = light
        ? "rgba(240, 249, 255, 0.28)"
        : "rgba(7, 8, 13, 0.22)";
      ctx.fillRect(0, 0, width, height);

      // Subtle sky flash when a firework bursts
      if (skyFlash > 0.005) {
        ctx.fillStyle = light
          ? `rgba(56, 189, 248, ${skyFlash * 0.14})`
          : `rgba(251, 191, 36, ${skyFlash * 0.22})`;
        ctx.fillRect(0, 0, width, height);
        skyFlash *= 0.92;
      }

      // Twinkling starfield / sky sparkles
      for (const star of stars) {
        star.phase += star.speed;
        const a = 0.2 + ((Math.sin(star.phase) + 1) / 2) * 0.55;
        ctx.fillStyle = light
          ? `rgba(2, 132, 199, ${(a * 0.4).toFixed(2)})`
          : `rgba(255, 250, 235, ${a.toFixed(2)})`;
        ctx.beginPath();
        ctx.arc(star.x, star.y, star.r, 0, Math.PI * 2);
        ctx.fill();
      }

      // Periodically shoot new firecrackers/rockets from the horizon
      if (now - lastLaunch > 850 + Math.random() * 650 && rockets.length < 4) {
        launchRocket();
        lastLaunch = now;
      }

      // Update & draw shooting rockets
      for (let i = rockets.length - 1; i >= 0; i--) {
        const r = rockets[i];
        r.trail.push({ x: r.x, y: r.y });
        if (r.trail.length > 9) r.trail.shift();

        r.x += r.vx;
        r.y += r.vy;
        r.vy += 0.045;

        // Draw rocket tail
        for (let t = 0; t < r.trail.length; t++) {
          const pt = r.trail[t];
          const ratio = (t + 1) / r.trail.length;
          ctx.fillStyle = light
            ? `rgba(2, 132, 199, ${(ratio * 0.65).toFixed(2)})`
            : `rgba(253, 224, 71, ${(ratio * 0.7).toFixed(2)})`;
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, 1.4 * ratio, 0, Math.PI * 2);
          ctx.fill();
        }

        // Rocket head glow
        ctx.fillStyle = light ? "#2563EB" : "#FFFBEB";
        ctx.beginPath();
        ctx.arc(r.x, r.y, 2.2, 0, Math.PI * 2);
        ctx.fill();

        if (r.y <= r.targetY || r.vy >= -0.8) {
          spawnBurst(r.x, r.y, r.hue);
          rockets.splice(i, 1);
        }
      }

      // Update & draw burst sparks
      for (let i = sparks.length - 1; i >= 0; i--) {
        const p = sparks[i];
        p.x += p.vx;
        p.y += p.vy;
        p.vx *= 0.985;
        p.vy = p.vy * 0.985 + 0.048; // gentle gravity willow droop
        p.alpha -= p.decay;

        if (p.alpha <= 0.02) {
          sparks.splice(i, 1);
          continue;
        }

        const flicker = p.twinkle && frame % 3 === 0 ? 0.55 : 1;
        ctx.globalAlpha = Math.max(0, p.alpha * flicker);
        ctx.fillStyle = p.color;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    };

    rafId = window.requestAnimationFrame(render);

    return () => {
      window.cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, []);

  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
      {/* Optional looping MP4 video backdrop if configured via NEXT_PUBLIC_NEW_YEAR_BG_VIDEO_URL */}
      {NEW_YEAR_BG_VIDEO_URL && (
        <video
          autoPlay
          muted
          loop
          playsInline
          className="absolute inset-0 h-full w-full object-cover opacity-55"
          src={NEW_YEAR_BG_VIDEO_URL}
        />
      )}
      {/* Real-time 60fps midnight firecrackers & fireworks canvas */}
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full opacity-90" />
      {/* Cinematic readability scrim (adapts to Champagne Ivory in Light Mode via .ny-scrim) */}
      <div className="ny-scrim absolute inset-0 bg-gradient-to-b from-[#07080D]/55 via-[#09090B]/55 to-[#09090B]/92" />
      <div className="ny-glow absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,_rgba(251,191,36,0.12)_0%,_transparent_58%)]" />
    </div>
  );
}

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

type FilterTab = "all" | "corporate" | "personal";

type HeadlineItem = {
  prefix: string;
  highlight: string;
  suffix: string;
  description: string;
};

const TAB_HEADLINES: Record<FilterTab, readonly HeadlineItem[]> = {
  all: [
    {
      prefix: "Direct Cinematic ",
      highlight: "2027 Greetings",
      suffix: " in 1 Click",
      description: "Branded videos, gold-foil cards, CEO wishes & festive jingles.",
    },
    {
      prefix: "Ring in ",
      highlight: "Happy New Year 2027",
      suffix: " with AI Cinema",
      description: "Launch midnight fireworks reels & festive promos fast.",
    },
    {
      prefix: "Turn Your Brand into a ",
      highlight: "2027 Showstopper",
      suffix: "",
      description: "Executive intros, talking wishes & viral social clips.",
    },
    {
      prefix: "Wish Every Client in ",
      highlight: "English, Hindi & Odia",
      suffix: "",
      description: "Studio-grade talking avatars & gold-foil posters.",
    },
    {
      prefix: "Create Viral ",
      highlight: "Midnight 2027 Reels",
      suffix: " in Seconds",
      description: "9:16 fireworks, sparklers & celebration anthems.",
    },
  ],
  corporate: [
    {
      prefix: "Executive ",
      highlight: "2027 Corporate",
      suffix: " Showcase",
      description: "Branded 2027 intros, gold-foil cards & CEO wishes.",
    },
    {
      prefix: "Delight Clients with ",
      highlight: "Branded 2027 Videos",
      suffix: "",
      description: "Add your company name & logo in 1 click.",
    },
    {
      prefix: "Send Multilingual ",
      highlight: "CEO Video Wishes",
      suffix: "",
      description: "Speak naturally in English, Hindi & Odia.",
    },
  ],
  personal: [
    {
      prefix: "Midnight ",
      highlight: "New Year 2027",
      suffix: " Reels & Wishes",
      description: "9:16 fireworks reels, WhatsApp cards & celebration BGM.",
    },
    {
      prefix: "Share Dazzling ",
      highlight: "2027 Fireworks",
      suffix: " Status Videos",
      description: "Vertical reels & sparkler cards ready to post.",
    },
    {
      prefix: "Compose Your ",
      highlight: "2027 Party Anthem",
      suffix: "",
      description: "Festive countdown music & Bollywood fusion beats.",
    },
  ],
};

function formatCountdown(targetMs: number, nowMs: number): { isLive: boolean; label: string } {
  const diff = targetMs - nowMs;
  if (diff <= 0) {
    return { isLive: true, label: "CELEBRATION LIVE" };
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
  const [titleIdx, setTitleIdx] = useState(0);
  const [typedChars, setTypedChars] = useState(0);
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

  // Character-by-character running-in and running-out CTA banner title animation (no slide/fade)
  useEffect(() => {
    if (dismissed || expired) return;
    const list = TAB_HEADLINES[filter];
    if (list.length === 0) return;

    let idx = 0;
    let charCount = 0;
    let deleting = false;
    let timerId = 0;

    const step = () => {
      const current = list[idx % list.length];
      const totalLen =
        current.prefix.length + current.highlight.length + current.suffix.length;

      if (!deleting) {
        charCount += 1;
        setTypedChars(charCount);
        if (charCount >= totalLen) {
          deleting = true;
          timerId = window.setTimeout(step, 2400);
          return;
        }
        timerId = window.setTimeout(step, 42);
      } else {
        charCount -= 1;
        setTypedChars(Math.max(0, charCount));
        if (charCount <= 0) {
          deleting = false;
          idx = (idx + 1) % list.length;
          setTitleIdx(idx);
          timerId = window.setTimeout(step, 260);
          return;
        }
        timerId = window.setTimeout(step, 22);
      }
    };

    timerId = window.setTimeout(step, 180);
    return () => window.clearTimeout(timerId);
  }, [dismissed, expired, filter]);

  if (!NEW_YEAR_CAMPAIGN_ENABLED || dismissed || expired) {
    return null;
  }

  const headlines = TAB_HEADLINES[filter];
  const activeCopy = headlines[titleIdx % headlines.length];

  const shownPrefix = activeCopy.prefix.slice(0, typedChars);
  const remAfterPrefix = Math.max(0, typedChars - activeCopy.prefix.length);
  const shownHighlight = activeCopy.highlight.slice(0, remAfterPrefix);
  const remAfterHighlight = Math.max(0, remAfterPrefix - activeCopy.highlight.length);
  const shownSuffix = activeCopy.suffix.slice(0, remAfterHighlight);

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
      className="scroll-mt-28 relative mb-8 sm:mb-10 overflow-hidden rounded-2xl sm:rounded-3xl border border-amber-300/30 bg-[#08090E] p-4 sm:p-7 shadow-[0_28px_80px_-24px_rgba(0,0,0,0.95),0_0_64px_-20px_rgba(245,158,11,0.25)]"
    >
      {/* Live Midnight Fireworks & Firecrackers Shooting Background */}
      <MidnightFireworksBackdrop />

      {/* Top Cinema Champagne Gold Shimmer Beam */}
      <div
        aria-hidden="true"
        className="ny-gold-shimmer pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-transparent via-amber-200 via-50% to-transparent opacity-90"
      />

      {/* Architectural Watermark "2027" Cinema Backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none select-none absolute -top-2 right-12 hidden sm:block font-display text-[118px] lg:text-[156px] font-black leading-none tracking-tighter bg-gradient-to-b from-amber-200/[0.14] via-amber-400/[0.06] to-transparent bg-clip-text text-transparent"
      >
        2027
      </div>

      {/* SECTION 1: Hero Title & Compact Description */}
      <div className="relative pb-5 sm:pb-6 border-b border-white/[0.12]">
        <div className="flex items-start justify-between gap-2 sm:gap-3">
          <div className="min-w-0 space-y-2 sm:space-y-3">
            {/* Eyebrow Badges: ultra-compact single row on mobile, full gala tag on desktop */}
            <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
              <div className="inline-flex items-center gap-1 sm:gap-1.5 rounded-full border border-amber-300/40 bg-black/55 px-2 py-0.5 sm:px-3 sm:py-1 text-[10px] sm:text-[11px] font-semibold tracking-wider uppercase text-amber-200 backdrop-blur-md">
                <Film className="h-3 w-3 sm:h-3.5 sm:w-3.5 text-amber-300 shrink-0" />
                <span className="sm:hidden">New Year 2027</span>
                <span className="hidden sm:inline">Happy New Year 2027 · Midnight Celebration</span>
              </div>

              {countdown && (
                <div className="hidden sm:inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-black/60 px-3 py-1 font-mono text-[11px] font-semibold tracking-wide text-amber-100 backdrop-blur-md">
                  <span className="relative flex h-1.5 w-1.5 sm:h-2 sm:w-2">
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-300 opacity-75" />
                    <span className="relative inline-flex h-1.5 w-1.5 sm:h-2 sm:w-2 rounded-full bg-amber-400" />
                  </span>
                  <Clock className="hidden sm:inline h-3 w-3 text-amber-300/90 shrink-0" />
                  <span>{countdown.label}</span>
                </div>
              )}
            </div>

            {/* Big Cinematic CTA Title (Running-in & Running-out Letters Only) */}
            <div className="space-y-2">
              <h2 className="min-h-[2.2em] sm:min-h-[1.2em] font-display text-[32px] sm:text-4xl lg:text-[48px] font-black tracking-tight text-white leading-[1.06] drop-shadow-[0_4px_24px_rgba(0,0,0,0.85)]">
                {shownPrefix}
                <span className="ny-gold-shimmer bg-gradient-to-r from-amber-100 via-amber-300 via-50% to-yellow-500 bg-clip-text text-transparent drop-shadow-[0_2px_22px_rgba(251,191,36,0.32)]">
                  {shownHighlight}
                </span>
                {shownSuffix}
                <span
                  aria-hidden="true"
                  className="ml-0.5 inline-block h-[0.88em] w-[3px] align-[-0.08em] bg-sky-400 animate-pulse"
                />
              </h2>

              <p className="text-[13px] sm:text-sm font-medium text-zinc-300 leading-relaxed max-w-xl">
                {activeCopy.description}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setDismissed(true)}
            aria-label="Dismiss New Year 2027 banner"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/15 bg-black/55 text-zinc-300 backdrop-blur-md transition hover:border-amber-300/45 hover:bg-white/10 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* SECTION 2: Personalization & Scene Filter Bar */}
      <div className="relative py-4 sm:py-5 border-b border-white/[0.12]">
        <div className="space-y-2.5 sm:space-y-0 sm:flex sm:flex-wrap sm:items-center sm:gap-2.5">
          <div className="grid grid-cols-3 sm:inline-flex rounded-xl sm:rounded-full border border-white/15 bg-black/65 p-1 backdrop-blur-md">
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
                  setSlideIndex(0);
                }}
                className={`min-h-9 whitespace-nowrap rounded-lg sm:rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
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
            <div className="flex flex-1 min-w-0 items-center gap-2 rounded-xl sm:rounded-full border border-white/15 bg-black/65 px-3.5 min-h-11 backdrop-blur-md transition focus-within:border-amber-300/55 focus-within:ring-2 focus-within:ring-amber-300/20">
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
              className="min-h-11 shrink-0 rounded-xl sm:rounded-full border border-white/15 bg-black/65 px-3.5 text-sm font-medium text-zinc-100 backdrop-blur-md outline-none transition focus:border-amber-300/55"
            >
              <option value="en" className="bg-[#121318]">English</option>
              <option value="hi" className="bg-[#121318]">Hindi (हिन्दी)</option>
              <option value="or" className="bg-[#121318]">Odia (ଓଡ଼ିଆ)</option>
            </select>
          </div>
        </div>
      </div>

      {/* SECTION 3: Cinematic 3-Card Sliding Scene Carousel */}
      <div className="relative pt-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
            <span className="hidden sm:inline text-amber-300/90">Featured 2027 Scenes</span>
            {totalSlides > 1 && (
              <>
                <span aria-hidden="true" className="hidden sm:inline text-zinc-600">·</span>
                <span className="font-mono text-zinc-300 whitespace-nowrap">
                  0{activeSlide + 1} / 0{totalSlides} · {ALL_SLIDE_LABELS[activeSlide] ?? `Slide ${activeSlide + 1}`}
                </span>
              </>
            )}
          </div>

          {totalSlides > 1 && (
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
                        : "w-2 bg-white/25 hover:bg-white/45"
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
                  className="flex h-8 w-8 items-center justify-center rounded-full border border-white/15 bg-black/60 text-zinc-200 backdrop-blur-md transition hover:border-amber-300/55 hover:bg-white/10 hover:text-amber-200"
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
                  className="flex h-8 w-8 items-center justify-center rounded-full border border-white/15 bg-black/60 text-zinc-200 backdrop-blur-md transition hover:border-amber-300/55 hover:bg-white/10 hover:text-amber-200"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}
        </div>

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
                  return (
                    <button
                      key={tpl.id}
                      type="button"
                      onClick={() => handleApplyTemplate(tpl)}
                      className="group relative flex h-full flex-col justify-between overflow-hidden rounded-2xl border border-white/[0.12] bg-[#0B0C10]/90 text-left backdrop-blur-md transition duration-200 hover:-translate-y-0.5 hover:border-sky-400/60 hover:bg-[#121318] hover:shadow-[0_14px_36px_-12px_rgba(56,189,248,0.28)] active:scale-[0.985]"
                    >
                      {/* Matching Visual Scene Thumbnail */}
                      <div className="relative h-28 sm:h-32 w-full overflow-hidden bg-black">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={tpl.previewImage}
                          alt={tpl.title}
                          loading="lazy"
                          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
                        />
                        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/75 via-black/15 to-transparent" />

                        <span className="pointer-events-none absolute top-2 left-2 inline-flex items-center gap-1 rounded-full bg-black/65 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white backdrop-blur-md">
                          <Icon className="h-3 w-3 shrink-0" />
                          <span>{tpl.badge}</span>
                        </span>

                        <span className="pointer-events-none absolute bottom-2 right-2 rounded-md bg-black/70 px-2 py-0.5 font-mono text-[10px] font-medium text-white backdrop-blur-md">
                          {tpl.meta}
                        </span>
                      </div>

                      {/* Clean Title, Subtitle & Action */}
                      <div className="flex flex-1 flex-col justify-between p-3.5">
                        <div className="space-y-0.5">
                          <p className="font-display text-sm sm:text-[15px] font-bold text-white leading-snug">
                            {tpl.title}
                          </p>
                          <p className="text-xs text-zinc-400 leading-snug">
                            {tpl.subtitle}
                          </p>
                        </div>

                        <div className="mt-3 pt-2.5 border-t border-white/[0.08] flex items-center justify-between text-xs font-bold text-amber-300 group-hover:text-sky-300">
                          <span className="inline-flex items-center gap-1.5">
                            <Sparkles className="h-3.5 w-3.5" />
                            <span>Load Scene</span>
                          </span>
                          <span
                            aria-hidden="true"
                            className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-sky-500/15 text-[11px] font-bold text-sky-300 transition-all group-hover:translate-x-0.5 group-hover:bg-sky-500 group-hover:text-white"
                          >
                            →
                          </span>
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
