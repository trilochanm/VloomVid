"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import { useAuthSession } from "./useAuthSession";

const subscribe = () => () => {};

export default function NavAuthButtons() {
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  const { token, isValidated, networkError, logout } = useAuthSession();

  // Avoid hydration mismatch between server render and client mount
  if (!mounted) {
    return (
      <div className="flex shrink-0 items-center gap-2">
        <Link
          href="/login"
          className="hidden rounded-xl border border-white/15 bg-white/5 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:bg-white/10 hover:text-white lg:inline-flex"
        >
          Sign in
        </Link>
        <Link
          href="/register"
          className="shrink-0 whitespace-nowrap rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-3 py-1.5 text-xs font-semibold text-white shadow-lg shadow-violet-950/30 transition hover:brightness-110 sm:rounded-xl sm:px-4 sm:py-2"
        >
          Get started <span className="hidden sm:inline">free</span>
        </Link>
      </div>
    );
  }

  // Authenticated state
  if (token && (isValidated || networkError)) {
    return (
      <div className="flex shrink-0 items-center gap-2">
        <Link
          href="/dashboard"
          className="hidden rounded-xl border border-white/15 bg-white/5 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-violet-400 hover:text-white sm:inline-flex"
        >
          My Creations
        </Link>
        <button
          type="button"
          onClick={logout}
          className="shrink-0 whitespace-nowrap rounded-lg border border-white/15 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:border-white hover:text-white sm:rounded-xl sm:px-3 sm:py-1.5"
        >
          Sign out
        </button>
      </div>
    );
  }

  // Unauthenticated state
  return (
    <div className="flex shrink-0 items-center gap-2">
      <Link
        href="/login"
        className="hidden rounded-xl border border-white/15 bg-white/5 px-3.5 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-white/10 hover:text-white lg:inline-flex"
      >
        Sign in
      </Link>
      <Link
        href="/register"
        className="shrink-0 whitespace-nowrap rounded-lg bg-gradient-to-r from-violet-600 to-blue-600 px-3 py-1.5 text-xs font-semibold text-white shadow-lg shadow-violet-950/30 transition hover:brightness-110 sm:rounded-xl sm:px-4 sm:py-2"
      >
        Get started <span className="hidden sm:inline">free</span>
      </Link>
    </div>
  );
}
