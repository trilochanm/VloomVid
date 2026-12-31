"use client";

import { useRef, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";

interface SubFeatureSliderProps {
  ariaLabel: string;
  children: ReactNode;
  /** Max visible width on desktop so only a few sub-features show at once and the rest slide. */
  maxWidthClass?: string;
}

/**
 * Desktop-only horizontal slider for studio sub-feature buttons.
 * Hidden on mobile (< sm) so mobile stays focused on main features only.
 */
export function SubFeatureSlider({
  ariaLabel,
  children,
  maxWidthClass = "sm:max-w-[320px] md:max-w-[360px] lg:max-w-[400px]",
}: SubFeatureSliderProps) {
  const scrollerRef = useRef<HTMLDivElement | null>(null);

  function scrollByAmount(delta: number) {
    scrollerRef.current?.scrollBy({ left: delta, behavior: "smooth" });
  }

  return (
    <div className={`hidden sm:flex items-center gap-1 min-w-0 ${maxWidthClass}`}>
      <button
        type="button"
        aria-label={`Scroll ${ariaLabel} left`}
        onClick={() => scrollByAmount(-160)}
        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-white/10 bg-[#070b16] text-slate-400 transition hover:border-white/25 hover:text-white"
      >
        <ChevronLeft className="h-3.5 w-3.5" />
      </button>

      <div
        ref={scrollerRef}
        role="tablist"
        aria-label={ariaLabel}
        className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto no-scrollbar scroll-smooth rounded-full border border-white/10 bg-[#070b16] p-1"
      >
        {children}
      </div>

      <button
        type="button"
        aria-label={`Scroll ${ariaLabel} right`}
        onClick={() => scrollByAmount(160)}
        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-white/10 bg-[#070b16] text-slate-400 transition hover:border-white/25 hover:text-white"
      >
        <ChevronRight className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}
