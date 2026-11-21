"use client";

import { useEffect } from "react";

export interface UpgradeModalProps {
  isOpen: boolean;
  balance: number;
  requiredCredits: number;
  onClose: () => void;
  onViewPlans?: () => void;
}

export default function UpgradeModal({
  isOpen,
  balance,
  requiredCredits,
  onClose,
  onViewPlans,
}: UpgradeModalProps) {
  useEffect(() => {
    if (!isOpen) return;

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const shortfall = Math.max(0, requiredCredits - balance);
  const isZeroBalance = balance <= 0;
  const title = isZeroBalance
    ? "You're out of credits"
    : "Not enough credits for this video";

  const handleViewPlans = () => {
    if (onViewPlans) {
      onViewPlans();
    } else if (typeof window !== "undefined") {
      const pricingElement = document.getElementById("pricing");
      if (pricingElement) {
        pricingElement.scrollIntoView({ behavior: "smooth" });
      } else {
        window.location.hash = "#pricing";
      }
    }
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-[200] overflow-y-auto bg-slate-950/75 p-4 backdrop-blur-md sm:p-6"
      onClick={onClose}
      role="presentation"
    >
      <div className="flex min-h-full items-center justify-center py-4">
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="upgrade-modal-title"
          onClick={(event) => event.stopPropagation()}
          className="relative w-full max-w-md rounded-3xl border border-white/10 bg-[#0c1527] p-6 text-white shadow-2xl shadow-black/80 sm:p-8"
        >
          {/* Close button */}
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="absolute right-5 top-5 rounded-full p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-white focus:outline-none"
          >
            ✕
          </button>

          {/* Header Icon & Title */}
          <div className="text-center">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-600/30 to-amber-500/20 text-2xl font-bold text-amber-400 border border-amber-500/30 shadow-lg shadow-black/40">
              ⚡
            </div>
            <h3
              id="upgrade-modal-title"
              className="mt-4 text-xl font-bold tracking-tight text-white sm:text-2xl"
            >
              {title}
            </h3>
            <p className="mt-2 text-sm text-slate-300">
              You need additional credits to create this video. Explore our plans
              to increase your generation allowance.
            </p>
          </div>

          {/* Balance Breakdown Stats */}
          <div className="mt-6 grid grid-cols-3 gap-2 rounded-2xl border border-white/10 bg-[#070d18] p-3 text-center sm:gap-3">
            <div className="rounded-xl border border-white/5 bg-[#111d35] p-2.5 shadow-sm">
              <span className="block text-[11px] font-medium text-slate-400">
                Your Balance
              </span>
              <strong className="mt-1 block text-sm font-semibold text-slate-200">
                {balance}
              </strong>
              <span className="text-[10px] text-slate-400">
                {balance === 1 ? "credit" : "credits"}
              </span>
            </div>

            <div className="rounded-xl border border-white/5 bg-[#111d35] p-2.5 shadow-sm">
              <span className="block text-[11px] font-medium text-slate-400">
                Required
              </span>
              <strong className="mt-1 block text-sm font-semibold text-slate-200">
                {requiredCredits}
              </strong>
              <span className="text-[10px] text-slate-400">
                {requiredCredits === 1 ? "credit" : "credits"}
              </span>
            </div>

            <div className="rounded-xl border border-amber-500/40 bg-amber-950/40 p-2.5 shadow-sm">
              <span className="block text-[11px] font-medium text-amber-300">
                Shortfall
              </span>
              <strong className="mt-1 block text-sm font-bold text-amber-400">
                +{shortfall}
              </strong>
              <span className="text-[10px] font-medium text-amber-300">
                {shortfall === 1 ? "credit" : "credits"}
              </span>
            </div>
          </div>

          {/* Purchasing status notice */}
          <div className="mt-5 rounded-xl border border-violet-500/30 bg-violet-950/40 p-3 text-xs text-violet-200">
            <p className="font-medium text-violet-100">
              Online subscription checkout is coming soon.
            </p>
            <p className="mt-0.5 text-violet-300/80">
              You can view and compare all plan tiers below to choose the right
              tier for your workflow.
            </p>
          </div>

          {/* Actions */}
          <div className="mt-6 flex flex-col gap-2.5">
            <button
              type="button"
              onClick={handleViewPlans}
              className="w-full rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 px-5 py-3.5 text-center text-sm font-semibold text-white shadow-lg shadow-violet-950/40 transition hover:brightness-110 focus:outline-none focus:ring-2 focus:ring-violet-400"
            >
              View Plans →
            </button>
            <button
              type="button"
              onClick={onClose}
              className="w-full rounded-xl border border-white/15 bg-white/5 px-5 py-2.5 text-center text-sm font-semibold text-slate-300 transition hover:bg-white/10 hover:text-white focus:outline-none"
            >
              Not now
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
