"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import {
  BriefcaseBusiness,
  Compass,
  CreditCard,
  Images,
  LayoutTemplate,
  Settings,
  WandSparkles,
} from "lucide-react";
import { useAuthSession } from "./useAuthSession";

const primaryNavItems = [
  { label: "Discover", view: "discover", icon: Compass },
  { label: "Templates", view: "templates", icon: LayoutTemplate },
  { label: "Creative Tools", view: "tools", icon: WandSparkles },
];

const workspaceNavItems = [
  { label: "Projects", view: "projects", icon: BriefcaseBusiness },
  { label: "Assets", view: "assets", icon: Images },
  { label: "Usage & Billing", view: "billing", icon: CreditCard },
  { label: "Settings", view: "settings", icon: Settings },
];

const subscribe = () => () => {};

export default function MobileNav() {
  const [open, setOpen] = useState(false);
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  const { token, credits, isValidated, networkError, logout } = useAuthSession();

  useEffect(() => {
    const desktopMediaQuery = window.matchMedia("(min-width: 1024px)");
    const closeMenuOnDesktop = (event: MediaQueryListEvent) => {
      if (event.matches) {
        setOpen(false);
      }
    };

    desktopMediaQuery.addEventListener("change", closeMenuOnDesktop);
    return () => desktopMediaQuery.removeEventListener("change", closeMenuOnDesktop);
  }, []);

  function handleSelectView(view: string) {
    if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent("prismxp:nav-view", {
          detail: { view },
        }),
      );
    }
    setOpen(false);
  }

  return (
    <>
      {open && typeof document !== "undefined"
        ? createPortal(
          <button
            type="button"
            aria-label="Close navigation menu"
            onClick={() => setOpen(false)}
            className="fixed inset-0 z-40 bg-black/60 backdrop-blur-[2px]"
          />,
          document.body,
        )
        : null}
      <div className="contents lg:hidden">
        <button
          type="button"
          aria-label={open ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={open}
          aria-controls="mobile-navigation"
          onClick={() => setOpen((value) => !value)}
          className="flex h-8 w-8 sm:h-9 sm:w-9 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/[0.03] text-white transition hover:bg-white/10"
        >
          {open ? (
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              className="h-4 w-4"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            >
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          ) : (
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              className="h-4 w-4"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            >
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          )}
        </button>

        {open && (
          <nav
            id="mobile-navigation"
            aria-label="Mobile navigation"
            className="absolute left-3 top-full z-[100] mt-2 w-64 max-w-[calc(100vw-24px)] rounded-2xl border border-white/[0.08] bg-[#121318] p-3 shadow-2xl backdrop-blur-xl"
          >
            <div className="flex flex-col gap-1">
              <span className="px-3 pt-1 pb-0.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                Explore &amp; Tools
              </span>
              {primaryNavItems.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.view}
                    type="button"
                    onClick={() => handleSelectView(item.view)}
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-semibold text-slate-300 transition hover:bg-white/5 hover:text-white group"
                  >
                    <Icon className="h-4 w-4 text-sky-400 transition group-hover:text-sky-300 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}

              <div className="my-1 border-t border-white/10" />

              <span className="px-3 pt-0.5 pb-0.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                Workspace
              </span>
              {workspaceNavItems.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.view}
                    type="button"
                    onClick={() => handleSelectView(item.view)}
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-semibold text-slate-300 transition hover:bg-white/5 hover:text-white group"
                  >
                    <Icon className="h-4 w-4 text-slate-400 transition group-hover:text-sky-400 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}

              <div className="my-1 border-t border-white/10" />

              {mounted && token && (isValidated || networkError) ? (
                <div className="flex flex-col gap-2 pt-1">
                  <a
                    href="/dashboard?tab=credits"
                    onClick={() => setOpen(false)}
                    className="flex items-center justify-between rounded-xl bg-violet-950/30 border border-violet-500/20 px-3 py-2 text-[11px] text-violet-200 transition hover:border-violet-400/50 hover:bg-violet-950/50"
                  >
                    <span>
                      Credits: <span className="font-bold text-white">{credits !== null ? credits : "..."}</span>
                    </span>
                    <span className="text-[10px] font-semibold text-violet-300">Ledger →</span>
                  </a>
                  <button
                    type="button"
                    onClick={() => {
                      logout();
                      setOpen(false);
                    }}
                    className="rounded-xl border border-white/15 px-3 py-1.5 text-center text-xs font-semibold text-rose-300 hover:bg-rose-500/10"
                  >
                    Sign out
                  </button>
                </div>
              ) : (
                <div className="flex flex-col gap-1.5 pt-1">
                  <a
                    href="/login"
                    onClick={() => setOpen(false)}
                    className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-center text-xs font-semibold text-slate-200"
                  >
                    Sign In
                  </a>
                  <a
                    href="/register"
                    onClick={() => setOpen(false)}
                    className="rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 px-3 py-2 text-center text-xs font-semibold text-white shadow-md shadow-violet-950/40"
                  >
                    Get 2 Free Drafts
                  </a>
                </div>
              )}
            </div>
          </nav>
        )}
      </div>
    </>
  );
}
