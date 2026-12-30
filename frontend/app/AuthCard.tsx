"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AUTH_TOKEN_KEY, setAuthToken } from "./useAuthSession";

export { AUTH_TOKEN_KEY };

export interface OAuthProviderInfo {
  google_enabled: boolean;
  google_client_id: string | null;
  apple_enabled: boolean;
  apple_client_id: string | null;
}

interface AuthCardProps {
  initialMode?: "signin" | "signup";
  onSuccess?: (token: string) => void;
  onClose?: () => void;
  isModal?: boolean;
  title?: string;
  subtitle?: string;
}

async function readAuthError(response: Response, defaultMessage: string): Promise<string> {
  try {
    const payload: unknown = await response.json();
    if (payload && typeof payload === "object" && "detail" in payload) {
      const detail = (payload as { detail: unknown }).detail;
      if (typeof detail === "string" && detail.trim() !== "") {
        return detail;
      }
      if (Array.isArray(detail)) {
        const messages = detail
          .map((item: unknown) => {
            if (typeof item === "string") return item;
            if (item && typeof item === "object") {
              const entry = item as Record<string, unknown>;
              if (typeof entry.msg === "string" && entry.msg.trim() !== "") {
                return entry.msg;
              }
            }
            return null;
          })
          .filter((msg): msg is string => Boolean(msg));
        if (messages.length > 0) return messages.join("; ");
      }
    }
  } catch {
    // Response was plain text, HTML, or non-JSON (e.g. 500 / 502 error)
  }
  if (response.status === 500) {
    return "A server error occurred. Please try again later or contact support.";
  }
  return `${defaultMessage} (${response.status})`;
}

export default function AuthCard({
  initialMode = "signin",
  onSuccess,
  onClose,
  isModal = false,
  title,
  subtitle,
}: AuthCardProps) {
  const [mode, setMode] = useState<"signin" | "signup">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [oauthLoading, setOauthLoading] = useState<"google" | "apple" | null>(null);
  const [error, setError] = useState("");
  const [conflictNotice, setConflictNotice] = useState<string | null>(null);

  const [providers, setProviders] = useState<OAuthProviderInfo | null>(null);
  const [providersLoading, setProvidersLoading] = useState(true);

  const googleBtnContainerRef = useRef<HTMLDivElement>(null);

  const handleAuthSuccess = useCallback((accessToken: string) => {
    setAuthToken(accessToken);
    if (onSuccess) {
      onSuccess(accessToken);
    } else {
      window.location.href = "/?authenticated=true#try-generator";
    }
  }, [onSuccess]);

  const handleGoogleCredential = useCallback(async (credential: string) => {
    setOauthLoading("google");
    setError("");
    setConflictNotice(null);

    try {
      const response = await fetch("/api/v1/auth/google", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_token: credential }),
      });

      if (response.status === 409) {
        const detail = await readAuthError(
          response,
          "An account with this email address already exists. Please sign in below with your password to link this provider."
        );
        setConflictNotice(detail);
        setMode("signin");
        return;
      }

      if (!response.ok) {
        throw new Error(await readAuthError(response, "Google authentication failed."));
      }

      const data = (await response.json()) as { access_token: string };
      handleAuthSuccess(data.access_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google authentication error.");
    } finally {
      setOauthLoading(null);
    }
  }, [handleAuthSuccess]);

  // 1. Fetch available OAuth providers
  useEffect(() => {
    let isMounted = true;
    async function fetchProviders() {
      try {
        const response = await fetch("/api/v1/auth/oauth/providers");
        if (response.ok) {
          const data = (await response.json()) as OAuthProviderInfo;
          if (isMounted) setProviders(data);
        } else {
          if (isMounted) {
            setProviders({
              google_enabled: false,
              google_client_id: null,
              apple_enabled: false,
              apple_client_id: null,
            });
          }
        }
      } catch {
        if (isMounted) {
          setProviders({
            google_enabled: false,
            google_client_id: null,
            apple_enabled: false,
            apple_client_id: null,
          });
        }
      } finally {
        if (isMounted) setProvidersLoading(false);
      }
    }

    void fetchProviders();
    return () => {
      isMounted = false;
    };
  }, []);

  // 2. Initialize Google Identity Services if configured
  useEffect(() => {
    if (!providers?.google_enabled || !providers?.google_client_id) return;

    const scriptId = "google-gsi-script";
    let script = document.getElementById(scriptId) as HTMLScriptElement | null;
    let resizeObserver: ResizeObserver | null = null;

    function renderGoogleButton() {
      if (!googleBtnContainerRef.current || !window.google) return;
      googleBtnContainerRef.current.innerHTML = "";
      const containerWidth = googleBtnContainerRef.current.clientWidth || 320;
      // Google Identity Services allowed width is between 200 and 400
      const buttonWidth = Math.max(200, Math.min(containerWidth, 400));
      window.google.accounts.id.renderButton(googleBtnContainerRef.current, {
        theme: "outline",
        size: "large",
        text: mode === "signup" ? "signup_with" : "signin_with",
        shape: "rectangular",
        width: buttonWidth,
      });
    }

    function initGoogle() {
      if (!window.google || !providers?.google_client_id) return;

      window.google.accounts.id.initialize({
        client_id: providers.google_client_id,
        callback: (response: GoogleCredentialResponse) => {
          if (response.credential) {
            void handleGoogleCredential(response.credential);
          }
        },
        auto_select: false,
        cancel_on_tap_outside: true,
      });

      renderGoogleButton();

      if (typeof ResizeObserver !== "undefined" && googleBtnContainerRef.current) {
        resizeObserver = new ResizeObserver(() => {
          renderGoogleButton();
        });
        resizeObserver.observe(googleBtnContainerRef.current);
      }
    }

    if (!script) {
      script = document.createElement("script");
      script.id = scriptId;
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.defer = true;
      script.onload = initGoogle;
      document.body.appendChild(script);
    } else if (window.google) {
      initGoogle();
    }

    return () => {
      if (resizeObserver) {
        resizeObserver.disconnect();
      }
    };
  }, [providers, mode, handleGoogleCredential]);

  // 3. Initialize Apple Sign In JS if configured
  useEffect(() => {
    if (!providers?.apple_enabled || !providers?.apple_client_id) return;

    const scriptId = "apple-auth-script";
    let script = document.getElementById(scriptId) as HTMLScriptElement | null;

    function initApple() {
      if (!window.AppleID || !providers?.apple_client_id) return;
      window.AppleID.auth.init({
        clientId: providers.apple_client_id,
        scope: "name email",
        redirectURI: window.location.origin,
        usePopup: true,
      });
    }

    if (!script) {
      script = document.createElement("script");
      script.id = scriptId;
      script.src = "https://appleid.cdn-apple.com/appleauth/static/jsapi/appleid/auth.js";
      script.async = true;
      script.defer = true;
      script.onload = initApple;
      document.body.appendChild(script);
    } else if (window.AppleID) {
      initApple();
    }
  }, [providers]);

  async function handleAppleSignIn() {
    if (!providers?.apple_enabled || !providers?.apple_client_id) return;
    if (!window.AppleID) {
      setError("Apple Sign-In is initializing. Please try again in a moment.");
      return;
    }

    setOauthLoading("apple");
    setError("");
    setConflictNotice(null);

    try {
      const appleResponse = await window.AppleID.auth.signIn();
      const idToken = appleResponse.authorization.id_token;
      if (!idToken) {
        throw new Error("No identity token returned from Apple.");
      }

      const response = await fetch("/api/v1/auth/apple", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_token: idToken }),
      });

      if (response.status === 409) {
        const detail = await readAuthError(
          response,
          "An account with this email address already exists. Please sign in below with your password to link this provider."
        );
        setConflictNotice(detail);
        setMode("signin");
        return;
      }

      if (!response.ok) {
        throw new Error(await readAuthError(response, "Apple authentication failed."));
      }

      const data = (await response.json()) as { access_token: string };
      handleAuthSuccess(data.access_token);
    } catch (err: unknown) {
      // Check for user cancellation
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("popup_closed_by_user") || msg.includes("canceled")) {
        // User closed the popup, cancel silently without noisy error
        return;
      }
      setError(msg || "Apple authentication error.");
    } finally {
      setOauthLoading(null);
    }
  }

  async function handleEmailPasswordSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setLoading(true);
    setError("");
    setConflictNotice(null);

    try {
      if (mode === "signup") {
        const regRes = await fetch("/api/v1/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: email.trim(), password }),
        });

        if (!regRes.ok) {
          throw new Error(await readAuthError(regRes, "Registration failed."));
        }
      }

      // Login to obtain JWT
      const loginRes = await fetch("/api/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
      });

      if (!loginRes.ok) {
        throw new Error(await readAuthError(loginRes, "Invalid email or password."));
      }

      const data = (await loginRes.json()) as { access_token: string };
      handleAuthSuccess(data.access_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div
      className={`w-full ${
        isModal
          ? "max-w-md rounded-3xl border border-white/10 bg-[#0c1527] p-6 text-white shadow-2xl shadow-black/80 sm:p-8"
          : "max-w-md rounded-3xl border border-white/10 bg-[#0c1527] p-6 text-white shadow-2xl shadow-black/80 sm:p-9"
      }`}
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 id="auth-card-title" className="text-xl font-bold tracking-tight text-white sm:text-2xl">
            {title || (mode === "signup" ? "Create your account" : "Welcome back")}
          </h2>
          <p className="mt-1.5 text-sm text-slate-300">
            {subtitle ||
              (mode === "signup"
                ? "Sign up to start creating AI videos"
                : "Sign in to access your videos and credits")}
          </p>
        </div>
        {isModal && onClose && (
          <button
            type="button"
            aria-label="Close dialog"
            onClick={onClose}
            className="-mr-2 -mt-2 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-400 transition hover:bg-white/10 hover:text-white focus:outline-none focus:ring-2 focus:ring-violet-500/20"
          >
            <svg aria-hidden="true" className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        )}
      </div>

      {/* OAuth Section */}
      <div className="mt-6 space-y-3">
        {/* Google Button */}
        {providers?.google_enabled ? (
          <div className="flex flex-col items-center">
            {/* Native Google Rendered Button if available */}
            <div ref={googleBtnContainerRef} className="w-full flex justify-center min-h-[44px]" />
            {oauthLoading === "google" && (
              <p className="mt-2 text-xs text-slate-400 animate-pulse">Connecting to Google...</p>
            )}
          </div>
        ) : (
          <div className="relative group">
            <button
              type="button"
              disabled
              aria-disabled="true"
              className="flex w-full items-center justify-center gap-3 rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-sm font-medium text-slate-400 cursor-not-allowed transition"
            >
              <svg className="h-4 w-4 opacity-50" viewBox="0 0 24 24">
                <path
                  fill="currentColor"
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                />
                <path
                  fill="currentColor"
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                />
                <path
                  fill="currentColor"
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
                />
                <path
                  fill="currentColor"
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
                />
              </svg>
              <span>{mode === "signup" ? "Sign up with Google" : "Sign in with Google"}</span>
            </button>
            <div className="mt-1 text-center">
              <span className="text-[11px] text-slate-500">
                {providersLoading ? "Checking Google..." : "Google sign-in is not configured"}
              </span>
            </div>
          </div>
        )}

        {/* Apple Button */}
        {providers?.apple_enabled ? (
          <div>
            <button
              type="button"
              onClick={() => void handleAppleSignIn()}
              disabled={oauthLoading !== null}
              className="flex w-full items-center justify-center gap-3 rounded-xl bg-white px-4 py-3 text-sm font-semibold text-black transition hover:bg-slate-200 active:scale-[0.99] disabled:opacity-60"
            >
              <svg className="h-4 w-4 fill-current" viewBox="0 0 170 170">
                <path d="M150.37 130.25c-2.45 5.66-5.35 10.87-8.71 15.66-4.58 6.53-8.33 11.05-11.22 13.56-4.48 4.12-9.28 6.23-14.42 6.35-3.69 0-8.14-1.05-13.32-3.18-5.19-2.12-9.97-3.17-14.34-3.17-4.58 0-9.49 1.05-14.75 3.17-5.26 2.13-9.5 3.24-12.74 3.35-4.35.13-9.16-1.9-14.42-6.08-3.69-3.04-7.69-7.8-12-14.28-6.19-9.13-11.22-19.9-15.08-32.32-3.86-12.41-5.79-24.08-5.79-35 0-14.34 3.49-26.31 10.48-35.91 6.99-9.6 15.82-14.52 26.51-14.76 4.9.11 10.22 1.35 15.96 3.73 5.74 2.37 9.53 3.63 11.38 3.79 1.74-.16 5.66-1.47 11.75-3.95 6.09-2.47 11.45-3.64 16.08-3.51 10.24.53 18.73 4.22 25.48 11.07 6.75 6.85 10.97 15.09 12.67 24.71-9.05 5.44-13.51 12.98-13.39 22.62.13 8.37 3.32 15.34 9.58 20.91 6.25 5.57 13.82 8.79 22.71 9.66-2.14 6.86-4.8 13.6-7.98 20.24zM119.22 33.63c-.11 3.59-1.28 7.42-3.51 11.5-2.23 4.08-5.29 7.43-9.18 10.05-3.89 2.62-7.85 4.12-11.88 4.51-.33-3.37.76-7.1 3.27-11.19 2.51-4.08 5.66-7.44 9.45-10.07 3.79-2.63 7.74-4.23 11.85-4.8z" />
              </svg>
              <span>
                {oauthLoading === "apple"
                  ? "Connecting to Apple..."
                  : mode === "signup"
                    ? "Sign up with Apple"
                    : "Sign in with Apple"}
              </span>
            </button>
          </div>
        ) : (
          <div className="relative group">
            <button
              type="button"
              disabled
              aria-disabled="true"
              className="flex w-full items-center justify-center gap-3 rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-sm font-medium text-slate-400 cursor-not-allowed transition"
            >
              <svg className="h-4 w-4 fill-current opacity-50" viewBox="0 0 170 170">
                <path d="M150.37 130.25c-2.45 5.66-5.35 10.87-8.71 15.66-4.58 6.53-8.33 11.05-11.22 13.56-4.48 4.12-9.28 6.23-14.42 6.35-3.69 0-8.14-1.05-13.32-3.18-5.19-2.12-9.97-3.17-14.34-3.17-4.58 0-9.49 1.05-14.75 3.17-5.26 2.13-9.5 3.24-12.74 3.35-4.35.13-9.16-1.9-14.42-6.08-3.69-3.04-7.69-7.8-12-14.28-6.19-9.13-11.22-19.9-15.08-32.32-3.86-12.41-5.79-24.08-5.79-35 0-14.34 3.49-26.31 10.48-35.91 6.99-9.6 15.82-14.52 26.51-14.76 4.9.11 10.22 1.35 15.96 3.73 5.74 2.37 9.53 3.63 11.38 3.79 1.74-.16 5.66-1.47 11.75-3.95 6.09-2.47 11.45-3.64 16.08-3.51 10.24.53 18.73 4.22 25.48 11.07 6.75 6.85 10.97 15.09 12.67 24.71-9.05 5.44-13.51 12.98-13.39 22.62.13 8.37 3.32 15.34 9.58 20.91 6.25 5.57 13.82 8.79 22.71 9.66-2.14 6.86-4.8 13.6-7.98 20.24zM119.22 33.63c-.11 3.59-1.28 7.42-3.51 11.5-2.23 4.08-5.29 7.43-9.18 10.05-3.89 2.62-7.85 4.12-11.88 4.51-.33-3.37.76-7.1 3.27-11.19 2.51-4.08 5.66-7.44 9.45-10.07 3.79-2.63 7.74-4.23 11.85-4.8z" />
              </svg>
              <span>{mode === "signup" ? "Sign up with Apple" : "Sign in with Apple"}</span>
            </button>
            <div className="mt-1 text-center">
              <span className="text-[11px] text-slate-500">
                {providersLoading ? "Checking Apple..." : "Apple sign-in is not configured"}
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Divider */}
      <div className="relative my-6">
        <div className="absolute inset-0 flex items-center">
          <div className="w-full border-t border-white/10" />
        </div>
        <div className="relative flex justify-center text-xs uppercase">
          <span className="bg-[#0c1527] px-3 text-slate-400">or continue with email</span>
        </div>
      </div>

      {/* Conflict Notice Banner (HTTP 409) */}
      {conflictNotice && (
        <div role="alert" className="mb-4 rounded-xl border border-amber-500/40 bg-amber-950/40 p-4 text-xs text-amber-200">
          <p className="font-semibold text-amber-300">Account Already Exists</p>
          <p className="mt-1 leading-relaxed break-words [overflow-wrap:anywhere]">{conflictNotice}</p>
        </div>
      )}

      {/* Error Message */}
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-red-500/40 bg-red-950/40 p-3.5 text-xs text-red-200">
          <p className="break-words [overflow-wrap:anywhere]">{error}</p>
        </div>
      )}

      {/* Email / Password Form */}
      <form onSubmit={(e) => void handleEmailPasswordSubmit(e)} className="space-y-4">
        <div>
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5" htmlFor="auth-email">
            Email address
          </label>
          <input
            id="auth-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="w-full rounded-xl border border-white/15 bg-[#070d18] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 transition focus:border-violet-500 focus:bg-[#0c1527] focus:outline-none focus:ring-2 focus:ring-violet-500/20"
          />
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300" htmlFor="auth-password">
              Password
            </label>
            {mode === "signup" ? (
              <span className="text-[11px] text-slate-400">Min. 8 characters</span>
            ) : (
              <Link
                href="/forgot-password"
                className="text-xs font-semibold text-violet-400 hover:text-violet-300 transition"
              >
                Forgot password?
              </Link>
            )}
          </div>
          <input
            id="auth-password"
            type="password"
            autoComplete={mode === "signup" ? "new-password" : "current-password"}
            minLength={mode === "signup" ? 8 : 1}
            maxLength={128}
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="w-full rounded-xl border border-white/15 bg-[#070d18] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 transition focus:border-violet-500 focus:bg-[#0c1527] focus:outline-none focus:ring-2 focus:ring-violet-500/20"
          />
        </div>

        <button
          type="submit"
          disabled={loading || oauthLoading !== null}
          className="w-full rounded-xl bg-gradient-to-r from-violet-600 via-indigo-600 to-blue-600 py-3 font-semibold text-white shadow-lg shadow-violet-950/40 transition hover:brightness-110 active:scale-[0.99] disabled:opacity-60"
        >
          {loading
            ? mode === "signup"
              ? "Creating account..."
              : "Signing in..."
            : mode === "signup"
              ? "Create account"
              : "Sign in"}
        </button>
      </form>

      {/* Mode Switcher */}
      <div className="mt-6 border-t border-white/10 pt-4 text-center">
        <button
          type="button"
          onClick={() => {
            setMode(mode === "signin" ? "signup" : "signin");
            setError("");
            setConflictNotice(null);
          }}
          className="text-xs font-semibold text-violet-400 hover:text-violet-300 transition"
        >
          {mode === "signin"
            ? "Don't have an account? Sign up"
            : "Already have an account? Sign in"}
        </button>
      </div>
    </div>
  );
}
