"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import {
  Video,
  Image,
  AudioLines,
  UserRound,
  Layers,
  Sparkles,
  Play,
  Volume2,
  Maximize2,
  ChevronLeft,
  ChevronRight,
  Zap,
  ShieldCheck,
} from "lucide-react";

export interface HeroSlide {
  id: string;
  categoryLabel: string;
  tabLabel: string;
  icon: typeof Video;
  headlinePrefix: string;
  headlineGradient: string;
  headlineSuffix: string;
  description: string;
  primaryCta: string;
  secondaryCta: string;
  targetMode: "text-to-video" | "image-to-video" | "image-gen" | "audio-gen" | "avatar-video";
  previewImage: string;
  techBadge: string;
  timecode: string;
}

const HERO_SLIDES: HeroSlide[] = [
  {
    id: "ai-videos",
    categoryLabel: "AI Creative Studio",
    tabLabel: "AI Videos",
    icon: Video,
    headlinePrefix: "Create Stunning ",
    headlineGradient: "Videos",
    headlineSuffix: " with AI",
    description:
      "Transform your ideas into professional videos, images, audio and marketing content using the power of AI.",
    primaryCta: "Start Creating →",
    secondaryCta: "Explore Studio",
    targetMode: "text-to-video",
    previewImage:
      "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=900&q=80",
    techBadge: "4K UHD • 60 FPS",
    timecode: "00:00 / 00:08",
  },
  {
    id: "ai-images",
    categoryLabel: "AI Image Studio",
    tabLabel: "AI Images",
    icon: Image,
    headlinePrefix: "Bring Your ",
    headlineGradient: "Imagination",
    headlineSuffix: " to Life",
    description:
      "Create stunning AI-generated images, product photography, artistic visuals and professional creative assets.",
    primaryCta: "Create AI Images →",
    secondaryCta: "Explore Studio",
    targetMode: "image-gen",
    previewImage:
      "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?auto=format&fit=crop&w=900&q=80",
    techBadge: "8K UHD • HDR",
    timecode: "Photorealistic 32-bit",
  },
  {
    id: "ai-audio",
    categoryLabel: "AI Audio Studio",
    tabLabel: "AI Audio",
    icon: AudioLines,
    headlinePrefix: "Create Powerful ",
    headlineGradient: "Audio",
    headlineSuffix: " with AI",
    description:
      "Generate natural voiceovers, engaging narration, sound effects and professional audio experiences.",
    primaryCta: "Create AI Audio →",
    secondaryCta: "Explore Studio",
    targetMode: "audio-gen",
    previewImage:
      "https://images.unsplash.com/photo-1598488035139-bdbb2231ce04?auto=format&fit=crop&w=900&q=80",
    techBadge: "Lossless • 48 kHz",
    timecode: "Multitrack Stems",
  },
  {
    id: "ai-avatars",
    categoryLabel: "AI Avatar Studio",
    tabLabel: "AI Avatars",
    icon: UserRound,
    headlinePrefix: "Bring AI ",
    headlineGradient: "Avatars",
    headlineSuffix: " to Life",
    description:
      "Create engaging AI presenters and talking-avatar videos for marketing, business presentations and education.",
    primaryCta: "Create Avatar Video →",
    secondaryCta: "Explore Studio",
    targetMode: "avatar-video",
    previewImage:
      "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?auto=format&fit=crop&w=900&q=80",
    techBadge: "Neural Voice • 60 FPS",
    timecode: "Lip-Sync HD",
  },
  {
    id: "marketing-content",
    categoryLabel: "Marketing Creative",
    tabLabel: "Marketing Content",
    icon: Layers,
    headlinePrefix: "Create Content That ",
    headlineGradient: "Converts",
    headlineSuffix: "",
    description:
      "Produce professional marketing creatives, social media content, promotional visuals and campaign assets with AI.",
    primaryCta: "Create Marketing Content →",
    secondaryCta: "Explore Studio",
    targetMode: "text-to-video",
    previewImage:
      "https://images.unsplash.com/photo-1557804506-669a67965ba0?auto=format&fit=crop&w=900&q=80",
    techBadge: "Multi-Format • 9:16 & 16:9",
    timecode: "High CTR Presets",
  },
];

interface HeroCarouselProps {
  onSelectMode: (mode: "text-to-video" | "image-to-video" | "image-gen" | "audio-gen" | "avatar-video") => void;
  onExploreStudio: () => void;
}

export default function HeroCarousel({ onSelectMode, onExploreStudio }: HeroCarouselProps) {
  const [activeSlideIndex, setActiveSlideIndex] = useState(0);
  const [isPaused, setIsPaused] = useState(false);
  const [touchStart, setTouchStart] = useState<number | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const totalSlides = HERO_SLIDES.length;
  const currentSlide = HERO_SLIDES[activeSlideIndex];

  const nextSlide = useCallback(() => {
    setActiveSlideIndex((prev) => (prev + 1) % totalSlides);
  }, [totalSlides]);

  const prevSlide = useCallback(() => {
    setActiveSlideIndex((prev) => (prev - 1 + totalSlides) % totalSlides);
  }, [totalSlides]);

  // Sync hero slide with active Studio tab so banner never mismatches the console below.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const onStudioTabChanged = (event: Event) => {
      const custom = event as CustomEvent<{ tab?: string }>;
      const tab = custom.detail?.tab;
      if (!tab) return;
      const targetIndex =
        tab === "image-gen"
          ? 1
          : tab === "audio-gen"
            ? 2
            : tab === "avatar-video"
              ? 3
              : 0;
      setActiveSlideIndex(targetIndex);
      setIsPaused(true);
    };
    window.addEventListener("prismxp:studio-tab-changed", onStudioTabChanged);
    return () => {
      window.removeEventListener("prismxp:studio-tab-changed", onStudioTabChanged);
    };
  }, []);

  // Auto-advance every 6 seconds, respecting pause & reduced motion
  useEffect(() => {
    if (typeof window === "undefined") return;

    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReducedMotion || isPaused) return;

    const timer = setInterval(() => {
      nextSlide();
    }, 6000);

    return () => clearInterval(timer);
  }, [isPaused, nextSlide]);

  // Keyboard navigation
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      prevSlide();
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      nextSlide();
    }
  };

  // Touch Swipe handlers
  const handleTouchStart = (e: React.TouchEvent) => {
    setTouchStart(e.touches[0].clientX);
  };

  const handleTouchEnd = (e: React.TouchEvent) => {
    if (touchStart === null) return;
    const touchEnd = e.changedTouches[0].clientX;
    const diff = touchStart - touchEnd;
    if (diff > 50) {
      nextSlide();
    } else if (diff < -50) {
      prevSlide();
    }
    setTouchStart(null);
  };

  const handlePrimaryCtaClick = () => {
    onSelectMode(currentSlide.targetMode);
    const consoleEl = document.getElementById("studio-console");
    if (consoleEl) {
      consoleEl.scrollIntoView({ behavior: "smooth" });
    }
  };

  return (
    <>
      {/* Compact Mobile Header (< 768px) so the Studio console sits immediately above the fold */}
      <div className="mb-3 flex md:hidden items-center justify-between gap-2 rounded-2xl border border-violet-500/25 bg-gradient-to-r from-[#0d1530] via-[#131238] to-[#1a1038] px-3.5 py-2.5 shadow-lg shadow-violet-950/30">
        <div className="min-w-0 flex items-center gap-2">
          <Sparkles className="h-4 w-4 shrink-0 text-pink-400" />
          <p className="truncate text-xs font-semibold text-white">
            AI Creative Studio{" "}
            <span className="font-normal text-violet-200">• Start with 2 Free Drafts</span>
          </p>
        </div>
        <button
          type="button"
          onClick={onExploreStudio}
          className="shrink-0 rounded-full bg-white/10 px-2.5 py-1 text-[10px] font-bold text-violet-200 transition hover:bg-white/20 hover:text-white"
        >
          Studio ↓
        </button>
      </div>

      {/* Full Interactive Hero Carousel on Desktop (>= 768px) */}
      <section
        ref={containerRef}
        role="region"
        aria-roledescription="carousel"
        aria-label="TRELON Creative Studio Highlights"
        tabIndex={0}
        onKeyDown={handleKeyDown}
        onMouseEnter={() => setIsPaused(true)}
        onMouseLeave={() => setIsPaused(false)}
        onFocus={() => setIsPaused(true)}
        onBlur={() => setIsPaused(false)}
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
        className="relative hidden md:block mb-4 sm:mb-5 rounded-3xl border border-white/10 bg-gradient-to-br from-[#0c1328]/95 via-[#0e1635]/90 to-[#15113d]/95 p-3 sm:p-4 lg:p-3 shadow-2xl shadow-violet-950/40 backdrop-blur-xl overflow-clip focus:outline-none focus:ring-1 focus:ring-violet-500/40 min-[1400px]:rounded-[32px] min-[1400px]:border-violet-500/35 min-[1400px]:p-6"
      >
      {/* Background ambient glow flares */}
      <div className="absolute -top-24 -left-24 h-72 w-72 rounded-full bg-violet-600/15 blur-3xl pointer-events-none" />
      <div className="absolute -bottom-24 -right-24 h-72 w-72 rounded-full bg-pink-500/15 blur-3xl pointer-events-none" />

      {/* Three-column composition on wide screens; narrower layouts keep their current flow. */}
      <div className="relative z-10 grid items-center grid-cols-1 gap-4 min-[1200px]:min-h-[360px] min-[1200px]:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] min-[1200px]:grid-rows-[auto_auto] min-[1200px]:gap-x-6 min-[1200px]:gap-y-3 min-[1400px]:min-h-[330px] min-[1400px]:grid-cols-[minmax(0,1fr)_280px_minmax(0,1.15fr)] min-[1400px]:grid-rows-1 min-[1400px]:gap-3">
        <svg
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-0 hidden h-full w-full min-[1400px]:block"
          viewBox="0 0 1000 330"
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id="hero-arc-gradient" x1="0%" y1="100%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#ec4899" />
              <stop offset="55%" stopColor="#8b5cf6" />
              <stop offset="100%" stopColor="#3b82f6" />
            </linearGradient>
          </defs>
          <path
            d="M 410 214 C 476 93, 590 22, 748 5"
            fill="none"
            stroke="url(#hero-arc-gradient)"
            strokeWidth="8"
            opacity="0.14"
          />
          <path
            d="M 410 214 C 476 93, 590 22, 748 5"
            fill="none"
            stroke="url(#hero-arc-gradient)"
            strokeWidth="2"
            opacity="0.85"
          />
        </svg>

        {/* Left Column: Badge, Headline, Subtitle, and CTAs */}
        <div className="relative z-10 flex flex-col justify-center text-left">
          {/* Top Category Badge */}
          <div className="flex items-center gap-2 mb-2.5 min-[1400px]:mb-4">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-violet-600/25 border border-violet-500/30 px-3 py-1 text-[11px] font-semibold text-violet-200 min-[1400px]:px-5 min-[1400px]:py-2 min-[1400px]:text-sm">
              <Sparkles className="h-3 w-3 text-pink-400 min-[1400px]:h-4 min-[1400px]:w-4" />
              <span>{currentSlide.categoryLabel}</span>
            </span>
          </div>

          {/* Dynamic Headline */}
          <h1 className="text-[24px] min-[480px]:text-[28px] sm:text-[40px] lg:text-[34px] xl:text-[38px] font-extrabold tracking-tight text-white leading-[1.08] [text-wrap:balance] min-[1400px]:text-[44px] min-[1400px]:leading-[1.04]">
            {currentSlide.headlinePrefix}
            <span className="bg-gradient-to-r from-pink-500 via-purple-400 to-indigo-300 bg-clip-text text-transparent">
              {currentSlide.headlineGradient}
            </span>
            {currentSlide.headlineSuffix}
          </h1>

          {/* Description */}
          <p className="mt-3 sm:mt-4 text-[14px] sm:text-base lg:mt-2 lg:text-sm lg:leading-[1.4] text-slate-300 font-normal max-w-[560px] [text-wrap:pretty] min-[1400px]:mt-4 min-[1400px]:text-base min-[1400px]:leading-[1.45]">
            {currentSlide.description}
          </p>

          {/* CTAs */}
          <div className="mt-5 sm:mt-6 flex flex-wrap items-center gap-3 sm:gap-4 lg:mt-3 lg:gap-1.5 min-[1400px]:mt-6 min-[1400px]:gap-3">
            <button
              type="button"
              onClick={handlePrimaryCtaClick}
              className="inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] h-11 sm:h-12 px-6 text-sm sm:text-base lg:px-2 lg:text-sm font-bold text-white shadow-lg shadow-purple-900/40 transition hover:brightness-110 active:scale-95 min-[1400px]:h-[54px] min-[1400px]:px-5 min-[1400px]:text-base"
            >
              <Sparkles className="h-4 w-4" />
              <span>{currentSlide.primaryCta}</span>
            </button>

            <button
              type="button"
              onClick={onExploreStudio}
              className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] h-11 sm:h-12 px-6 text-sm sm:text-base lg:px-2 lg:text-sm font-semibold text-slate-200 transition hover:bg-white/10 hover:text-white active:scale-95 min-[1400px]:h-[54px] min-[1400px]:px-5 min-[1400px]:text-base"
            >
              <Play className="h-3.5 w-3.5 fill-slate-300 text-slate-300 ml-0.5" />
              <span>{currentSlide.secondaryCta}</span>
            </button>
          </div>

          <div className="mt-5 hidden flex-wrap items-center gap-x-3 gap-y-2 text-xs font-medium text-slate-200 min-[1024px]:flex min-[1400px]:mt-8 min-[1400px]:gap-x-1 min-[1400px]:text-[11px]">
            <div className="inline-flex items-center gap-2 min-[1400px]:gap-1">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-400/10 text-slate-200 min-[1400px]:h-6 min-[1400px]:w-6">
                <Zap aria-hidden="true" className="h-4 w-4 min-[1400px]:h-3 min-[1400px]:w-3" />
              </span>
              <span>Lightning Fast</span>
            </div>
            <span aria-hidden="true" className="hidden h-7 w-px bg-indigo-300/30 min-[1400px]:block" />
            <div className="inline-flex items-center gap-2 min-[1400px]:gap-1">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-400/10 text-slate-200 min-[1400px]:h-6 min-[1400px]:w-6">
                <ShieldCheck aria-hidden="true" className="h-4 w-4 min-[1400px]:h-3 min-[1400px]:w-3" />
              </span>
              <span>Commercial Ready</span>
            </div>
            <span aria-hidden="true" className="hidden h-7 w-px bg-indigo-300/30 min-[1400px]:block" />
            <div className="inline-flex items-center gap-2 min-[1400px]:gap-1">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-400/10 text-slate-200 min-[1400px]:h-6 min-[1400px]:w-6">
                <Layers aria-hidden="true" className="h-4 w-4 min-[1400px]:h-3 min-[1400px]:w-3" />
              </span>
              <span>Multiple AI Models</span>
            </div>
          </div>
        </div>

        {/* Middle Column: Icon-only service category selectors */}
        <div
          aria-label="Creative studio categories"
          className="relative z-10 order-3 flex items-center justify-center gap-2 overflow-x-auto no-scrollbar pb-1 min-[1200px]:order-none min-[1200px]:col-start-1 min-[1200px]:row-start-2 min-[1200px]:justify-start min-[1200px]:gap-2.5 min-[1200px]:overflow-visible min-[1200px]:pb-0 min-[1400px]:col-start-2 min-[1400px]:row-start-1 min-[1400px]:justify-center min-[1400px]:border-l min-[1400px]:border-indigo-300/25 min-[1400px]:pl-4"
        >
          {HERO_SLIDES.map((slide, index) => {
            const Icon = slide.icon;
            const isActive = index === activeSlideIndex;
            return (
              <button
                key={slide.id}
                type="button"
                onClick={() => setActiveSlideIndex(index)}
                aria-label={slide.tabLabel}
                aria-pressed={isActive}
                title={slide.tabLabel}
                className={`inline-flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-xl border transition ${
                  isActive
                    ? "bg-gradient-to-r from-violet-600 to-purple-600 text-white shadow-md shadow-violet-950/60 border-violet-400/40"
                    : "bg-[#090f20]/60 text-slate-400 border-white/[0.06] hover:bg-white/[0.05] hover:text-slate-200"
                }`}
              >
                <Icon className={`h-[22px] w-[22px] ${isActive ? "text-white" : "text-slate-400"}`} />
              </button>
            );
          })}
        </div>

        {/* Right Column: Cinematic Service Preview with Viewport & Controls */}
        <div className="relative z-10 order-2 flex w-full items-center justify-center min-[1200px]:order-none min-[1200px]:col-start-2 min-[1200px]:row-start-1 min-[1200px]:row-span-2 min-[1200px]:justify-end min-[1400px]:col-start-3 min-[1400px]:row-start-1 min-[1400px]:row-span-1">
          <div className="relative w-full max-w-[560px] lg:max-w-[480px] rounded-2xl border border-white/15 bg-[#070b18]/90 overflow-hidden shadow-2xl shadow-violet-950/60 group min-[1400px]:rounded-[24px] min-[1400px]:border-violet-300/50">
            {/* Top Preview Tech Specs Badge */}
            <div className="absolute top-2.5 right-2.5 z-20 rounded-full bg-cyan-950/85 border border-cyan-400/40 px-2.5 py-0.5 text-[10px] font-semibold text-cyan-300 backdrop-blur-md shadow min-[1400px]:top-4 min-[1400px]:right-4 min-[1400px]:px-4 min-[1400px]:py-1.5 min-[1400px]:text-sm">
              {currentSlide.techBadge}
            </div>

            {/* 16:9 Aspect Ratio Canvas Preview */}
            <div className="relative aspect-[16/9] w-full overflow-hidden bg-black flex items-center justify-center">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={currentSlide.previewImage}
                alt={currentSlide.tabLabel}
                className="absolute inset-0 h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
              />

              {/* Ambient gradient overlay */}
              <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/20 to-transparent pointer-events-none" />

              {/* Centered Glowing Frosted Play Button */}
              <div className="relative z-10 flex items-center justify-center">
                <div className="absolute h-14 w-14 rounded-full bg-gradient-to-r from-pink-500 via-purple-600 to-cyan-400 blur-md opacity-60 group-hover:opacity-100 transition-opacity min-[1400px]:h-20 min-[1400px]:w-20" />
                <button
                  type="button"
                  onClick={handlePrimaryCtaClick}
                  aria-label="Preview video"
                  className="relative flex h-11 w-11 sm:h-12 sm:w-12 items-center justify-center rounded-full bg-gradient-to-tr from-pink-500 via-purple-600 to-indigo-500 p-[1.5px] shadow-lg shadow-purple-900/60 transition-transform duration-200 group-hover:scale-110 active:scale-95 min-[1400px]:h-16 min-[1400px]:w-16 min-[1400px]:p-[2px]"
                >
                  <div className="flex h-full w-full items-center justify-center rounded-full bg-[#0a1226]/85 backdrop-blur-md">
                    <Play className="h-4 w-4 fill-white text-white ml-0.5 drop-shadow-[0_0_6px_rgba(255,255,255,0.7)]" />
                  </div>
                </button>
              </div>

              {/* Bottom Video Progress Scrubber Bar matching Mockup */}
              <div className="absolute inset-x-0 bottom-0 z-10 flex items-center justify-between gap-2 border-t border-white/10 bg-[#050914]/90 px-3 py-2.5 text-[10px] font-mono text-slate-200 backdrop-blur-md sm:text-xs min-[1400px]:gap-3 min-[1400px]:px-5 min-[1400px]:py-3">
                <span className="shrink-0">{currentSlide.timecode}</span>
                <div className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-white/25">
                  <div className="h-full w-1/3 rounded-full bg-gradient-to-r from-pink-500 to-purple-500" />
                </div>
                <button type="button" aria-label="Volume" className="shrink-0 text-slate-300 transition hover:text-white">
                  <Volume2 className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  aria-label="Fullscreen preview"
                  className="shrink-0 text-slate-300 hover:text-white transition"
                >
                  <Maximize2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>

          {/* Previous / Next subtle chevron buttons */}
          <button
            type="button"
            onClick={prevSlide}
            aria-label="Previous slide"
            className="absolute -left-2 top-1/2 -translate-y-1/2 z-20 flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-[#090f20]/80 text-slate-300 shadow-md backdrop-blur-sm transition hover:bg-violet-600 hover:text-white active:scale-90"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={nextSlide}
            aria-label="Next slide"
            className="absolute -right-2 top-1/2 -translate-y-1/2 z-20 flex h-8 w-8 items-center justify-center rounded-full border border-white/10 bg-[#090f20]/80 text-slate-300 shadow-md backdrop-blur-sm transition hover:bg-violet-600 hover:text-white active:scale-90"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Slide Dot Indicators at Bottom */}
      <div className="relative z-10 mt-2 flex items-center justify-center gap-1.5 min-[1400px]:mt-3">
        {HERO_SLIDES.map((slide, index) => (
          <button
            key={slide.id}
            type="button"
            onClick={() => setActiveSlideIndex(index)}
            aria-label={`Go to slide ${index + 1}: ${slide.tabLabel}`}
            className={`h-1.5 rounded-full transition-all duration-300 ${
              index === activeSlideIndex
                ? "w-6 bg-gradient-to-r from-pink-500 to-violet-500 min-[1400px]:w-7"
                : "w-2 bg-white/20 hover:bg-white/40 min-[1400px]:w-2.5"
            }`}
          />
        ))}
      </div>
    </section>
    </>
  );
}
