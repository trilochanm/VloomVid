"use client";

import { useCallback, useEffect, useState } from "react";

export const AUTH_TOKEN_KEY = "prismxp_access_token";
export const AUTH_CHANGE_EVENT = "prismxp_auth_change";

export interface AuthSessionState {
  token: string | null;
  credits: number | null;
  loading: boolean;
  isValidated: boolean;
  networkError: boolean;
}

export function dispatchAuthChange() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
  }
}

export function clearAuthToken() {
  if (typeof window !== "undefined") {
    window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
    dispatchAuthChange();
  }
}

export function setAuthToken(token: string) {
  if (typeof window !== "undefined") {
    window.sessionStorage.setItem(AUTH_TOKEN_KEY, token);
    dispatchAuthChange();
  }
}

export function useAuthSession() {
  const [session, setSession] = useState<AuthSessionState>({
    token: null,
    credits: null,
    loading: true,
    isValidated: false,
    networkError: false,
  });

  const checkSession = useCallback(async () => {
    if (typeof window === "undefined") return;

    const storedToken = window.sessionStorage.getItem(AUTH_TOKEN_KEY);
    if (!storedToken) {
      setSession({
        token: null,
        credits: null,
        loading: false,
        isValidated: false,
        networkError: false,
      });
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
        // Token is invalid or expired: clear it safely
        window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
        setSession({
          token: null,
          credits: null,
          loading: false,
          isValidated: false,
          networkError: false,
        });
        return;
      }

      if (response.ok) {
        const data = (await response.json()) as { balance_credits?: number };
        setSession({
          token: storedToken,
          credits: data.balance_credits ?? 0,
          loading: false,
          isValidated: true,
          networkError: false,
        });
        return;
      }

      // HTTP 5xx or server response error: do NOT sign out; preserve token
      setSession((prev) => ({
        ...prev,
        token: storedToken,
        loading: false,
        networkError: true,
      }));
    } catch {
      // Offline / network failure: do NOT sign out; preserve token
      setSession((prev) => ({
        ...prev,
        token: storedToken,
        loading: false,
        networkError: true,
      }));
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void checkSession();
    });

    function handleAuthChange() {
      void checkSession();
    }

    window.addEventListener(AUTH_CHANGE_EVENT, handleAuthChange);
    window.addEventListener("storage", handleAuthChange);

    return () => {
      window.removeEventListener(AUTH_CHANGE_EVENT, handleAuthChange);
      window.removeEventListener("storage", handleAuthChange);
    };
  }, [checkSession]);

  const logout = useCallback(() => {
    clearAuthToken();
  }, []);

  return {
    ...session,
    logout,
    refresh: checkSession,
  };
}
