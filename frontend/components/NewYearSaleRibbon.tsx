"use client";

import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";

export const NEW_YEAR_SALE_END_ISO = "2027-01-10T23:59:59+05:30";

export function isNewYearSaleActive(nowMs: number = Date.now()): boolean {
  return nowMs <= new Date(NEW_YEAR_SALE_END_ISO).getTime();
}

interface TimeParts {
  h: string;
  m: string;
  s: string;
}

function getDailyOfferRemaining(nowMs: number): TimeParts {
  // Count down to the next local midnight (or final sale end) so urgent HH/MM/SS tiles stay crisp
  const now = new Date(nowMs);
  const nextMidnight = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate() + 1,
    0,
    0,
    0,
  ).getTime();
  const saleEnd = new Date(NEW_YEAR_SALE_END_ISO).getTime();
  const target = Math.min(nextMidnight, saleEnd);
  const diffSec = Math.max(0, Math.floor((target - nowMs) / 1000));

  const hours = Math.floor(diffSec / 3600);
  const minutes = Math.floor((diffSec % 3600) / 60);
  const seconds = diffSec % 60;
  const pad = (n: number) => String(n).padStart(2, "0");

  return { h: pad(hours), m: pad(minutes), s: pad(seconds) };
}

interface NewYearSaleRibbonProps {
  onClaimOffer: () => void;
}

export function NewYearSaleRibbon({ onClaimOffer }: NewYearSaleRibbonProps) {
  const [expired, setExpired] = useState(false);
  const [time, setTime] = useState<TimeParts | null>(null);

  useEffect(() => {
    const saleEndMs = new Date(NEW_YEAR_SALE_END_ISO).getTime();
    const tick = () => {
      const now = Date.now();
      if (now > saleEndMs) {
        setExpired(true);
        return;
      }
      setTime(getDailyOfferRemaining(now));
    };
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, []);

  if (expired) return null;

  return (
    <div className="ny-sale-ribbon border-b border-white/10 bg-[#0B0D14] px-2.5 py-1.5 sm:px-6 text-white">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 sm:justify-center sm:gap-4">
        {/* Countdown cluster: "Offer ends in [03 h] [56 m] [10 s]" */}
        <div className="flex items-center gap-1.5 shrink-0">
          <span className="hidden md:inline text-[11px] font-medium text-zinc-300">
            Offer ends in
          </span>
          <div
            aria-label="New Year sale countdown"
            className="flex items-center gap-1 font-mono text-[11px] font-bold"
          >
            <span className="inline-flex items-baseline gap-0.5 rounded-md border border-white/15 bg-white/10 px-1.5 py-0.5 text-white">
              <span>{time?.h ?? "00"}</span>
              <span className="text-[9px] font-normal text-sky-300">h</span>
            </span>
            <span className="inline-flex items-baseline gap-0.5 rounded-md border border-white/15 bg-white/10 px-1.5 py-0.5 text-white">
              <span>{time?.m ?? "00"}</span>
              <span className="text-[9px] font-normal text-sky-300">m</span>
            </span>
            <span className="inline-flex items-baseline gap-0.5 rounded-md border border-white/15 bg-white/10 px-1.5 py-0.5 text-white">
              <span>{time?.s ?? "00"}</span>
              <span className="text-[9px] font-normal text-sky-300">s</span>
            </span>
          </div>
        </div>

        {/* Promo Copy */}
        <p className="min-w-0 truncate text-[11px] sm:text-xs font-medium text-zinc-100">
          <span className="sm:hidden">
            <strong className="font-extrabold text-amber-300">50% OFF</strong> New Year Sale
          </span>
          <span className="hidden sm:inline">
            Get up to{" "}
            <strong className="font-extrabold text-amber-300">50% OFF</strong>{" "}
            premium plans with our{" "}
            <span className="font-semibold text-white">New Year Sale</span>
          </span>
        </p>

        {/* CTA Pill */}
        <button
          type="button"
          onClick={onClaimOffer}
          className="inline-flex shrink-0 items-center gap-1 rounded-full bg-gradient-to-r from-sky-400 to-indigo-500 px-3 py-1 text-[11px] font-bold text-white shadow-sm transition hover:brightness-110 active:scale-95"
        >
          <Sparkles className="h-3 w-3 shrink-0" />
          <span className="sm:hidden">Claim</span>
          <span className="hidden sm:inline">Claim Offer →</span>
        </button>
      </div>
    </div>
  );
}
