"use client";

import { useSyncExternalStore } from "react";
import { Moon, Sun } from "lucide-react";

export type StudioTheme = "dark" | "light";

const STORAGE_KEY = "trelon_theme";
const THEME_EVENT = "trelon:theme-change";

function getThemeSnapshot(): StudioTheme {
  if (typeof document === "undefined") return "light";
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

function getServerSnapshot(): StudioTheme {
  return "light";
}

function subscribeTheme(callback: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const onTheme = () => callback();
  window.addEventListener(THEME_EVENT, onTheme);
  window.addEventListener("storage", onTheme);
  return () => {
    window.removeEventListener(THEME_EVENT, onTheme);
    window.removeEventListener("storage", onTheme);
  };
}

export function setStudioTheme(next: StudioTheme) {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = next;
  document.documentElement.style.colorScheme = next;
  try {
    window.localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // ignore storage errors
  }
  window.dispatchEvent(new CustomEvent(THEME_EVENT, { detail: next }));
}

interface ThemeToggleProps {
  compact?: boolean;
  className?: string;
}

export function ThemeToggle({ compact = false, className = "" }: ThemeToggleProps) {
  const theme = useSyncExternalStore(
    subscribeTheme,
    getThemeSnapshot,
    getServerSnapshot,
  );
  const isLight = theme === "light";

  const handleToggle = () => {
    setStudioTheme(isLight ? "dark" : "light");
  };

  if (compact) {
    return (
      <button
        type="button"
        onClick={handleToggle}
        aria-label={isLight ? "Switch to dark theme" : "Switch to light theme"}
        title={isLight ? "Switch to Dark Mode" : "Switch to Light Mode"}
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/10 bg-[#121318] text-zinc-200 transition hover:border-white/25 hover:text-white ${className}`}
      >
        {isLight ? (
          <Moon className="h-4 w-4 text-indigo-600" />
        ) : (
          <Sun className="h-4 w-4 text-amber-300" />
        )}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={handleToggle}
      aria-label={isLight ? "Switch to dark theme" : "Switch to light theme"}
      title={isLight ? "Switch to Dark Mode" : "Switch to Light Mode"}
      className={`inline-flex h-9 w-9 lg:w-auto shrink-0 items-center justify-center gap-1.5 rounded-full border border-white/10 bg-[#121318] lg:px-3 text-xs font-semibold text-zinc-200 transition hover:border-white/25 hover:text-white ${className}`}
    >
      {isLight ? (
        <>
          <Moon className="h-4 w-4 lg:h-3.5 lg:w-3.5 text-indigo-600 shrink-0" />
          <span className="hidden lg:inline">Dark</span>
        </>
      ) : (
        <>
          <Sun className="h-4 w-4 lg:h-3.5 lg:w-3.5 text-amber-300 shrink-0" />
          <span className="hidden lg:inline">Light</span>
        </>
      )}
    </button>
  );
}
