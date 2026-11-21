"use client";

import { useEffect, useState } from "react";
import AuthCard from "./AuthCard";
import { AUTH_TOKEN_KEY } from "./useAuthSession";

interface AuthPageClientProps {
  initialMode: "signin" | "signup";
}

export default function AuthPageClient({ initialMode }: AuthPageClientProps) {
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    let isMounted = true;

    async function checkExistingAuth() {
      if (typeof window === "undefined") return;

      const storedToken = window.sessionStorage.getItem(AUTH_TOKEN_KEY);
      if (!storedToken) {
        if (isMounted) setChecking(false);
        return;
      }

      try {
        const response = await fetch("/api/v1/credits/me", {
          headers: {
            Authorization: `Bearer ${storedToken}`,
          },
          cache: "no-store",
        });

        if (response.status === 401) {
          // Token is invalid / expired: remove it and allow form to render
          window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
          if (isMounted) setChecking(false);
          return;
        }

        if (response.ok) {
          // Token is valid: redirect to generator
          window.location.href = "/?authenticated=true#try-generator";
          return;
        }

        // Server 5xx: do not destroy token, allow form to render
        if (isMounted) setChecking(false);
      } catch {
        // Network error / offline: do not destroy token, allow form to render
        if (isMounted) setChecking(false);
      }
    }

    void checkExistingAuth();

    return () => {
      isMounted = false;
    };
  }, []);

  if (checking) {
    return (
      <div className="w-full max-w-md rounded-3xl border border-white/10 bg-[#0b1931]/80 p-8 text-center text-slate-300 shadow-xl backdrop-blur-sm">
        <p className="text-sm font-medium animate-pulse">Checking authentication status...</p>
      </div>
    );
  }

  return <AuthCard initialMode={initialMode} />;
}
