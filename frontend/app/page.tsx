"use client";

import { useCallback, useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  LayoutDashboard,
  Compass,
  FolderOpen,
  Clapperboard,
  WandSparkles,
  BriefcaseBusiness,
  Briefcase,
  Images,
  CreditCard,
  Settings,
  Search,
  Coins,
  Bell,
  Crown,
  ChevronDown,
  X,
  Sparkles,
  UserRound,
  Scissors,
  MessageSquareQuote,
  Wand2,
  Maximize2,
  Film,
  RefreshCcw,
  FolderKanban,
} from "lucide-react";
import HeroCarousel from "./HeroCarousel";
import NewYear2027Banner from "./NewYear2026Banner";
import VideoGenerator from "./VideoGenerator";
import NavAuthButtons from "./NavAuthButtons";
import MobileNav from "./MobileNav";
import UpgradeModal from "./UpgradeModal";
import { TrelonLogo } from "../components/brand/TrelonLogo";
import { MotionPreview, type MotionCurve } from "../components/MotionPreview";
import { startRazorpayCheckout } from "./razorpayCheckout";
import { useAuthSession } from "./useAuthSession";
import {
  convertPlanAmountForCurrency,
  fetchPlanCatalog,
  formatPlanPrice,
  resolvePlanPricing,
  type BillingInterval,
  type CheckoutCurrency,
  type PlanItem,
} from "./dashboard/planPricing";

export type ActiveView =
  | "studio"
  | "discover"
  | "templates"
  | "creations"
  | "tools"
  | "projects"
  | "assets"
  | "billing"
  | "settings";

const QUICK_START_CARDS: Array<{
  id: string;
  title: string;
  category: string;
  duration: string;
  image: string;
  video: string;
  motionCurve: MotionCurve;
  prompt: string;
}> = [
  {
    id: "product-ad",
    title: "Product Ad",
    category: "Commercial",
    duration: "0:08",
    image:
      "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-waves-in-the-water-1164-large.mp4",
    motionCurve: "dolly-in",
    prompt:
      "Luxury glass perfume bottle rotating on a polished marble surface, shimmering gold dust floating, dramatic studio lighting, 8k, slow motion commercial.",
  },
  {
    id: "cinematic-scene",
    title: "Cinematic Scene",
    category: "Cinema",
    duration: "0:10",
    image:
      "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-cloudy-sky-118-large.mp4",
    motionCurve: "pan-right",
    prompt:
      "Cinematic aerial drone shot of jagged mountain peaks shrouded in morning mist at sunrise, golden light rays breaking through clouds, photorealistic.",
  },
  {
    id: "social-reel",
    title: "Social Reel",
    category: "Social",
    duration: "0:15",
    image:
      "https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-daytime-city-traffic-aerial-view-56-large.mp4",
    motionCurve: "pan-left",
    prompt:
      "Energetic creator smiling and walking along sun-drenched coastal boardwalk at golden hour, vibrant cinematic colors, dynamic handheld motion.",
  },
  {
    id: "animation",
    title: "Animation",
    category: "Anime / 3D",
    duration: "0:08",
    image:
      "https://images.unsplash.com/photo-1563089145-599997674d42?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-abstract-neon-lights-background-animation-42777-large.mp4",
    motionCurve: "dolly-in",
    prompt:
      "Cute 3D animated adventurer boy exploring a magical glowing cavern filled with crystal flowers and gentle flying fireflies, Pixar Disney aesthetic.",
  },
  {
    id: "ai-avatar",
    title: "AI Avatar",
    category: "Portrait / Speech",
    duration: "0:10",
    image:
      "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?auto=format&fit=crop&w=600&q=80",
    video:
      "https://videos.pexels.com/video-files/5992517/5992517-hd_1920_1080_30fps.mp4",
    motionCurve: "pan-right",
    prompt:
      "Photorealistic business professional speaking directly to camera in modern minimalist office, natural eye contact, high-definition lipsync.",
  },
  {
    id: "festive-brand-greeting",
    title: "2027 Corporate Wish",
    category: "New Year 2027",
    duration: "0:08",
    image:
      "https://images.unsplash.com/photo-1467810563316-b5476525c0f9?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-bright-fireworks-in-the-night-sky-4166-large.mp4",
    motionCurve: "pan-left",
    prompt:
      "Luxury corporate New Year 2027 greeting animation with golden champagne sparkles forming sleek 3D '2027' on midnight navy silk, warm executive lighting.",
  },
];


const DISCOVER_ITEMS: Array<{
  id: string;
  title: string;
  duration: string;
  image: string;
  video: string;
  motionCurve: MotionCurve;
}> = [
  {
    id: "disc-1",
    title: "Deep Space Astronaut",
    duration: "0:50",
    image: "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-spinning-around-the-earth-29351-large.mp4",
    motionCurve: "dolly-in",
  },
  {
    id: "disc-2",
    title: "Electric Hypercar",
    duration: "0:10",
    image: "https://images.unsplash.com/photo-1503376780353-7e6692767b70?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-daytime-city-traffic-aerial-view-56-large.mp4",
    motionCurve: "pan-right",
  },
  {
    id: "disc-3",
    title: "Studio Model Portrait",
    duration: "0:10",
    image: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=600&q=80",
    video: "https://videos.pexels.com/video-files/5992517/5992517-hd_1920_1080_30fps.mp4",
    motionCurve: "pan-left",
  },
  {
    id: "disc-4",
    title: "Wild Bengal Tiger",
    duration: "0:05",
    image: "https://images.unsplash.com/photo-1561731216-c3a4d99437d5?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-waves-in-the-water-1164-large.mp4",
    motionCurve: "dolly-in",
  },
  {
    id: "disc-5",
    title: "Sunset Pagoda",
    duration: "0:06",
    image: "https://images.unsplash.com/photo-1509198397868-475647b2a1e5?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-cloudy-sky-118-large.mp4",
    motionCurve: "pan-right",
  },
  {
    id: "disc-6",
    title: "Bioluminescent Bloom",
    duration: "0:16",
    image: "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-abstract-neon-lights-background-animation-42777-large.mp4",
    motionCurve: "pan-left",
  },
  {
    id: "disc-7",
    title: "Autonomous Android",
    duration: "0:10",
    image: "https://images.unsplash.com/photo-1485827404703-89b55fcc595e?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-abstract-tunnel-with-neon-lights-41981-large.mp4",
    motionCurve: "dolly-in",
  },
  {
    id: "disc-8",
    title: "Tokyo Cyber Alley",
    duration: "0:08",
    image: "https://images.unsplash.com/photo-1508739773434-c26b3d09e071?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-festive-fireworks-in-the-night-sky-4168-large.mp4",
    motionCurve: "pan-right",
  },
];

const TEMPLATE_CARDS: Array<{
  title: string;
  subtitle: string;
  category: string;
  image: string;
  video: string;
  motionCurve: MotionCurve;
  prompt: string;
}> = [
  {
    title: "Product Ad",
    subtitle: "Showcase your product",
    category: "Ads",
    image: "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-waves-in-the-water-1164-large.mp4",
    motionCurve: "dolly-in",
    prompt: "Luxury product reveal with cinematic studio lighting and smooth rotating turntable camera.",
  },
  {
    title: "Brand Film",
    subtitle: "Tell your brand story",
    category: "Film",
    image: "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-cloudy-sky-118-large.mp4",
    motionCurve: "pan-right",
    prompt: "Epic wide landscape with atmospheric haze and emotional orchestral movement.",
  },
  {
    title: "Social Reel",
    subtitle: "Short engaging videos",
    category: "Social",
    image: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-daytime-city-traffic-aerial-view-56-large.mp4",
    motionCurve: "pan-left",
    prompt: "Vibrant lifestyle portrait with quick camera zoom and engaging modern aesthetic.",
  },
  {
    title: "Explainer Video",
    subtitle: "Present ideas clearly",
    category: "Business",
    image: "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?auto=format&fit=crop&w=600&q=80",
    video: "https://videos.pexels.com/video-files/5992517/5992517-hd_1920_1080_30fps.mp4",
    motionCurve: "dolly-in",
    prompt: "Professional host presenting concepts in clean modern high-tech studio.",
  },
  {
    title: "Animation",
    subtitle: "Bring ideas to life",
    category: "Animation",
    image: "https://images.unsplash.com/photo-1563089145-599997674d42?auto=format&fit=crop&w=600&q=80",
    video: "https://assets.mixkit.co/videos/preview/mixkit-abstract-neon-lights-background-animation-42777-large.mp4",
    motionCurve: "pan-right",
    prompt: "Expressive 3D stylized character running through whimsical colorful wonderland.",
  },
  {
    title: "UGC Ad",
    subtitle: "Realistic, relatable ads",
    category: "Ads",
    image: "https://images.unsplash.com/photo-1517841905240-472988babdf9?auto=format&fit=crop&w=600&q=80",
    video: "https://videos.pexels.com/video-files/855029/855029-hd_1920_1080_30fps.mp4",
    motionCurve: "pan-left",
    prompt: "Authentic selfie-perspective customer review highlighting product benefits with natural smile.",
  },
];

const CREATIVE_TOOLS = [
  {
    name: "Video Editor",
    icon: Scissors,
    badge: "Essential",
    description: "Trim, crop, merge and split generated video clips seamlessly.",
  },
  {
    name: "Subtitles",
    icon: MessageSquareQuote,
    badge: "Auto AI",
    description: "Auto-generate, sync, and translate animated video captions.",
  },
  {
    name: "Background Removal",
    icon: Wand2,
    badge: "Instant",
    description: "Remove image & video backgrounds with clean alpha matte export.",
  },
  {
    name: "Image Upscale",
    icon: Maximize2,
    badge: "4K Clarity",
    description: "Enhance keyframes and reference images up to crystal 4K resolution.",
  },
  {
    name: "Frame Extractor",
    icon: Film,
    badge: "Precision",
    description: "Capture exact high-res still frames directly from any video clip.",
  },
  {
    name: "Format Convert",
    icon: RefreshCcw,
    badge: "Universal",
    description: "Convert video assets between MP4, MOV, WebM, ProRes & GIF formats.",
  },
];

export default function Home() {
  const router = useRouter();
  const [activeView, setActiveView] = useState<ActiveView>("studio");
  const [toolsOpen, setToolsOpen] = useState(false);
  const [creationFilter, setCreationFilter] = useState<"All" | "Videos" | "Images" | "Audio" | "Projects">("All");
  const [upgradeModalOpen, setUpgradeModalOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [billingInterval, setBillingInterval] =
    useState<BillingInterval>("monthly");
  const [checkoutCurrency, setCheckoutCurrency] =
    useState<CheckoutCurrency>("USD");
  const [usdToInrRate, setUsdToInrRate] = useState<number>(86);
  const [plans, setPlans] = useState<PlanItem[] | null>(null);
  const [plansLoading, setPlansLoading] = useState(false);
  const [plansError, setPlansError] = useState("");
  const [checkoutPlanId, setCheckoutPlanId] = useState<string | null>(null);
  const [checkoutError, setCheckoutError] = useState("");
  const [checkoutSuccess, setCheckoutSuccess] = useState("");
  const [razorpayConfigured, setRazorpayConfigured] = useState<boolean | null>(
    null,
  );
  const [subscribedPlanId, setSubscribedPlanId] = useState<string | null>(null);
  const [subscribedInterval, setSubscribedInterval] = useState<string | null>(
    null,
  );

  const { credits, token, isValidated, networkError } = useAuthSession();
  const isAuthenticated = Boolean(token && (isValidated || networkError));

  const fetchPlans = useCallback(async (signal?: AbortSignal) => {
    setPlansLoading(true);
    setPlansError("");
    setPlans(null);
    try {
      setPlans(await fetchPlanCatalog(fetch, signal));
    } catch (err) {
      if (signal?.aborted) return;
      setPlansError(
        err instanceof Error ? err.message : "Could not load plans.",
      );
    } finally {
      if (!signal?.aborted) setPlansLoading(false);
    }
  }, []);

  const fetchBillingState = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const cfgRes = await fetch("/api/v1/billing/razorpay/config", {
          cache: "no-store",
          signal,
        });
        if (cfgRes.ok) {
          const cfg = (await cfgRes.json()) as { enabled?: boolean };
          setRazorpayConfigured(Boolean(cfg.enabled));
        }
      } catch {
        // Non-fatal
      }

      try {
        const currRes = await fetch("/api/v1/billing/currencies", {
          cache: "no-store",
          signal,
        });
        if (currRes.ok) {
          const curr = (await currRes.json()) as { usd_to_inr_rate?: number };
          if (
            typeof curr.usd_to_inr_rate === "number" &&
            curr.usd_to_inr_rate > 0
          ) {
            setUsdToInrRate(curr.usd_to_inr_rate);
          }
        }
      } catch {
        // Non-fatal
      }

      if (!token) {
        setSubscribedPlanId(null);
        setSubscribedInterval(null);
        return;
      }
      try {
        const sumRes = await fetch("/api/v1/billing/summary", {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
          signal,
        });
        if (sumRes.ok) {
          const sum = (await sumRes.json()) as {
            active_subscription?: {
              plan_id?: string;
              billing_interval?: string;
            } | null;
          };
          setSubscribedPlanId(sum.active_subscription?.plan_id ?? null);
          setSubscribedInterval(
            sum.active_subscription?.billing_interval ?? null,
          );
        }
      } catch {
        // Non-fatal
      }
    },
    [token],
  );

  useEffect(() => {
    if (activeView !== "billing") return;
    const controller = new AbortController();
    queueMicrotask(() => {
      if (!controller.signal.aborted) {
        void fetchPlans(controller.signal);
        void fetchBillingState(controller.signal);
      }
    });
    return () => controller.abort();
  }, [activeView, fetchPlans, fetchBillingState]);

  async function handleStudioPlanCheckout(planId: string, planName: string) {
    setCheckoutError("");
    setCheckoutSuccess("");
    if (!token || !isAuthenticated) {
      router.push("/login?redirect=%2F%3Fview%3Dbilling");
      return;
    }
    setCheckoutPlanId(planId);
    try {
      const res = await startRazorpayCheckout({
        token,
        planId,
        billingInterval,
        currency: checkoutCurrency,
      });
      setCheckoutSuccess(
        `${planName} (${billingInterval}) activated! New balance: ${res.balance_credits.toLocaleString()} credits.`,
      );
      setSubscribedPlanId(planId);
      setSubscribedInterval(billingInterval);
      window.dispatchEvent(new Event("prismxp:credits-updated"));
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Checkout could not be completed.";
      if (msg !== "Checkout cancelled.") {
        setCheckoutError(msg);
      }
    } finally {
      setCheckoutPlanId(null);
    }
  }

  // Listen to navigation events and query params
  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const v = params.get("view") as ActiveView | null;
      if (v) {
        queueMicrotask(() => setActiveView(v));
      }
    }
    const handleNavEvent = (event: Event) => {
      const customEvent = event as CustomEvent<{ view: ActiveView }>;
      if (customEvent.detail?.view) {
        setActiveView(customEvent.detail.view);
      }
    };
    window.addEventListener("prismxp:nav-view", handleNavEvent);
    return () => window.removeEventListener("prismxp:nav-view", handleNavEvent);
  }, []);

  // Handle setting a prompt into VideoGenerator
  function handleSelectQuickStart(
    prompt: string,
    mode: "text-to-video" | "image-to-video" = "text-to-video",
    aspectRatio = "9:16",
  ) {
    if (typeof window !== "undefined") {
      window.dispatchEvent(
        new CustomEvent("prismxp:set-prompt", {
          detail: { prompt, mode, aspectRatio },
        }),
      );
      setActiveView("studio");
      const consoleElement = document.getElementById("studio-console");
      if (consoleElement) {
        consoleElement.scrollIntoView({ behavior: "smooth" });
      }
    }
  }


  return (
    <div className="min-h-screen bg-[#09090B] text-zinc-100 flex flex-col antialiased overflow-x-hidden selection:bg-sky-400 selection:text-zinc-950">
      {/* Search Modal */}
      {searchOpen && (
        <div
          className="fixed inset-0 z-[300] flex items-start justify-center bg-black/80 p-4 pt-16 sm:pt-20 backdrop-blur-md"
          onClick={() => setSearchOpen(false)}
        >
          <div
            className="w-full max-w-xl rounded-2xl border border-white/15 bg-[#121318] p-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-3 border-b border-white/10 pb-3">
              <Search className="h-4 w-4 text-slate-400 shrink-0" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search templates, tools, or creations..."
                autoFocus
                className="w-full bg-transparent text-sm text-white outline-none placeholder:text-slate-500"
              />
              <button
                type="button"
                onClick={() => setSearchOpen(false)}
                className="inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-semibold text-slate-400 hover:text-white"
              >
                <X className="h-3.5 w-3.5" />
                <span>ESC</span>
              </button>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
              <span className="text-slate-500 text-[11px]">Popular:</span>
              <button
                type="button"
                onClick={() => {
                  handleSelectQuickStart(
                    "Cinematic mountain landscape with golden hour reflections, 8k.",
                  );
                  setSearchOpen(false);
                }}
                className="rounded-lg bg-white/5 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-violet-600/30 hover:text-white"
              >
                Cinematic Drone
              </button>
              <button
                type="button"
                onClick={() => {
                  handleSelectQuickStart(
                    "Futuristic sports car accelerating through rain-soaked neon street.",
                  );
                  setSearchOpen(false);
                }}
                className="rounded-lg bg-white/5 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-violet-600/30 hover:text-white"
              >
                Cyberpunk Car
              </button>
              <button
                type="button"
                onClick={() => {
                  handleSelectQuickStart(
                    "Luxury glass perfume bottle rotating on marble with gold particles.",
                  );
                  setSearchOpen(false);
                }}
                className="rounded-lg bg-white/5 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-violet-600/30 hover:text-white"
              >
                Product Ad
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Outer Layout: Single Left Sidebar + Main Content Area (No duplicated horizontal nav) */}
      <div className="flex flex-1 min-h-screen w-full">
        {/* Left Sidebar (Desktop: Google Flow-inspired calm obsidian rail) */}
        <aside className="hidden lg:flex lg:w-[232px] flex-col justify-between border-r border-white/[0.07] bg-[#0C0D10] p-3.5 shrink-0 sticky top-0 h-screen overflow-y-auto no-scrollbar">
          {/* Top Brand & Navigation */}
          <div>
            {/* Brand Logo */}
            <div
              onClick={() => setActiveView("studio")}
              className="flex flex-col items-start gap-1.5 px-2 py-2.5 cursor-pointer transition hover:opacity-90"
            >
              <TrelonLogo className="h-6 w-auto" />
              <span className="text-[9px] font-semibold tracking-wider text-slate-400 uppercase">
                AI Creative Studio
              </span>
            </div>

            {/* Sidebar Navigation Items (Matching Design Baseline) */}
            <nav className="mt-5 flex flex-col gap-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setActiveView("studio")}
                className={`flex w-full items-center gap-2.5 rounded-2xl px-3.5 py-2.5 text-left transition ${
                  activeView === "studio"
                    ? "bg-[#7928F5] text-white shadow-lg shadow-purple-950/60 font-bold"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                <LayoutDashboard className="h-4 w-4 shrink-0" />
                <span className="text-xs">Studio</span>
              </button>

              <button
                type="button"
                onClick={() => setActiveView("discover")}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition ${
                  activeView === "discover"
                    ? "bg-white/[0.09] text-white border border-white/[0.06] shadow-md shadow-violet-950/50"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                <Compass className="h-4 w-4 shrink-0" />
                <span className="text-xs font-semibold">Discover</span>
              </button>

              <button
                type="button"
                onClick={() => setActiveView("templates")}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition ${
                  activeView === "templates"
                    ? "bg-white/[0.09] text-white border border-white/[0.06] shadow-md shadow-violet-950/50"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                <FolderOpen className="h-4 w-4 shrink-0" />
                <span className="text-xs font-semibold">Templates</span>
              </button>

              <button
                type="button"
                onClick={() => setActiveView("creations")}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition ${
                  activeView === "creations"
                    ? "bg-white/[0.09] text-white border border-white/[0.06] shadow-md shadow-violet-950/50"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                <Clapperboard className="h-4 w-4 shrink-0" />
                <span className="text-xs font-semibold">My Creations</span>
              </button>

              {/* Tools with Sub-items Accordion */}
              <div>
                <button
                  type="button"
                  onClick={() => {
                    setToolsOpen(!toolsOpen);
                    setActiveView("tools");
                  }}
                  className={`flex w-full items-center justify-between rounded-xl px-3 py-2 transition ${
                    activeView === "tools"
                      ? "bg-white/[0.09] text-white border border-white/[0.06]"
                      : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                  }`}
                >
                  <div className="flex items-center gap-2.5">
                    <WandSparkles className="h-4 w-4 shrink-0" />
                    <span className="text-xs font-semibold">Tools</span>
                  </div>
                  <ChevronDown
                    className={`h-3.5 w-3.5 text-slate-400 transition-transform ${
                      toolsOpen ? "rotate-180" : ""
                    }`}
                  />
                </button>

                {toolsOpen && (
                  <div className="mt-1 ml-6 flex flex-col gap-1 border-l border-white/10 pl-2 text-xs">
                    <button
                      type="button"
                      onClick={() => setActiveView("tools")}
                      className="rounded-lg px-2 py-1 text-left text-slate-400 hover:text-white"
                    >
                      Video Editor
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveView("tools")}
                      className="rounded-lg px-2 py-1 text-left text-slate-400 hover:text-white"
                    >
                      Image Tools
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveView("tools")}
                      className="rounded-lg px-2 py-1 text-left text-slate-400 hover:text-white"
                    >
                      Audio Tools
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveView("tools")}
                      className="rounded-lg px-2 py-1 text-left text-slate-400 hover:text-white"
                    >
                      Utilities
                    </button>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => setActiveView("projects")}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition ${
                  activeView === "projects"
                    ? "bg-white/[0.09] text-white border border-white/[0.06]"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                <BriefcaseBusiness className="h-4 w-4 shrink-0" />
                <span className="text-xs font-semibold">Projects</span>
              </button>

              <button
                type="button"
                onClick={() => setActiveView("assets")}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition ${
                  activeView === "assets"
                    ? "bg-white/[0.09] text-white border border-white/[0.06]"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                <Images className="h-4 w-4 shrink-0" />
                <span className="text-xs font-semibold">Assets</span>
              </button>

              <div className="my-1 border-t border-white/[0.06]" />

              <button
                type="button"
                onClick={() => setActiveView("billing")}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition ${
                  activeView === "billing"
                    ? "bg-white/[0.09] text-white border border-white/[0.06]"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                <CreditCard className="h-4 w-4 shrink-0" />
                <span className="text-xs font-semibold">Usage & Billing</span>
              </button>

              <button
                type="button"
                onClick={() => setActiveView("settings")}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition ${
                  activeView === "settings"
                    ? "bg-white/[0.09] text-white border border-white/[0.06]"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                <Settings className="h-4 w-4 shrink-0" />
                <span className="text-xs font-semibold">Settings</span>
              </button>
            </nav>
          </div>

          {/* Credit balance (clickable -> Credit Ledger) */}
          <div className="rounded-2xl border border-white/[0.07] bg-[#121318] p-3">
            <Link
              href={isAuthenticated ? "/dashboard?tab=credits" : "/login"}
              className="group flex items-center justify-between gap-2 rounded-lg p-1 -m-1 transition hover:bg-white/[0.04]"
              title={isAuthenticated ? "View Credit Ledger & usage history" : "Sign in to view credits"}
            >
              <span className="flex items-center gap-1.5 text-xs font-medium text-zinc-300 group-hover:text-white transition">
                <Coins className="h-3.5 w-3.5 shrink-0 text-sky-400" />
                Credit Balance
              </span>
              <span className="font-mono text-xs font-semibold text-white">
                {credits !== null
                  ? credits.toLocaleString()
                  : token
                    ? "..."
                    : "Sign in"}
              </span>
            </Link>
            {isAuthenticated && (
              <Link
                href="/dashboard?tab=credits"
                className="mt-1.5 block text-[11px] font-medium text-zinc-400 hover:text-sky-300 transition"
              >
                View ledger & history →
              </Link>
            )}
            <button
              type="button"
              onClick={() => setUpgradeModalOpen(true)}
              className="mt-2.5 flex w-full items-center justify-center rounded-xl bg-white py-1.5 text-xs font-semibold text-zinc-950 transition hover:bg-zinc-200"
            >
              Upgrade Plan
            </button>
          </div>
        </aside>

        {/* Main Workspace Column */}
        <div className="flex-1 min-w-0 flex flex-col w-full">
          {/* Top Corporate Utility Header + New Year 2027 Executive Ribbon */}
          <header className="sticky top-0 z-50 border-b border-white/[0.08] bg-[#060913]/95 backdrop-blur-xl shadow-lg shadow-black/30">
            {/* Slim Corporate New Year 2027 Announcement Bar */}
            <div className="border-b border-amber-400/25 bg-gradient-to-r from-[#181130] via-[#241734] to-[#181130] px-3 py-1.5 sm:px-6">
              <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 text-xs sm:text-[13px]">
                <span className="truncate font-semibold text-amber-100">
                  <span className="font-extrabold text-amber-300">✨ New Year 2027:</span>{" "}
                  <span className="sm:hidden">Corporate &amp; Personal Greetings</span>
                  <span className="hidden sm:inline">
                    Corporate &amp; Personal AI Greetings in English, Hindi &amp; Odia
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setActiveView("studio");
                    window.setTimeout(() => {
                      document
                        .getElementById("new-year-2027")
                        ?.scrollIntoView({ behavior: "smooth", block: "start" });
                    }, 60);
                  }}
                  className="shrink-0 rounded-full bg-gradient-to-r from-amber-300 to-amber-400 px-3 py-1 text-[11px] sm:text-xs font-extrabold text-slate-950 shadow-sm transition hover:brightness-110 active:scale-95"
                >
                  Create →
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between gap-2 sm:gap-3 px-3 py-2.5 sm:px-6 sm:py-3 w-full max-w-full overflow-hidden">
              {/* Left: Mobile Brand & Corporate Tag */}
              <div className="flex items-center gap-2 shrink-0 min-w-0">
                <div className="lg:hidden flex items-center gap-2">
                  <MobileNav />
                  <div
                    onClick={() => setActiveView("studio")}
                    className="flex items-center gap-2 cursor-pointer transition hover:opacity-90"
                  >
                    <TrelonLogo className="h-[18px] sm:h-6 w-auto" />
                  </div>
                </div>
                <div className="hidden lg:flex items-center gap-2 text-xs font-semibold tracking-wide text-slate-300">
                  <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" />
                  <span>Enterprise AI Creative Suite</span>
                </div>
              </div>

              {/* Center: Search Bar (Desktop dominant) */}
              <div className="flex-1 max-w-md hidden lg:block mx-auto">
                <div
                  onClick={() => setSearchOpen(true)}
                  className="flex items-center justify-between rounded-full border border-white/10 bg-[#121318] px-4 py-2 text-xs text-slate-400 cursor-pointer transition hover:border-white/20 hover:bg-white/[0.05] w-full"
                >
                  <div className="flex items-center gap-2.5 truncate">
                    <Search className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                    <span className="truncate">Search templates, tools, or creations...</span>
                  </div>
                  <span className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-mono text-slate-400 ml-2 shrink-0">
                    Ctrl K
                  </span>
                </div>
              </div>

              {/* Right: Clean non-clipping mobile actions + desktop workspace */}
              <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
                {/* Search icon only on tablet (sm..lg) to prevent narrow-mobile crowding */}
                <button
                  type="button"
                  onClick={() => setSearchOpen(true)}
                  aria-label="Search"
                  className="hidden sm:flex lg:hidden h-9 w-9 items-center justify-center rounded-full border border-white/15 bg-white/[0.04] text-slate-300 transition hover:text-white"
                >
                  <Search className="h-4 w-4" />
                </button>

                {/* Workspace Selector Dropdown */}
                <div
                  title="My Workspace"
                  className="hidden lg:flex items-center gap-1.5 rounded-full border border-white/10 bg-[#121318] px-3.5 py-1.5 text-xs font-medium text-slate-200 cursor-pointer hover:bg-white/5 transition"
                >
                  <Briefcase className="h-3.5 w-3.5 text-slate-400" />
                  <span className="hidden xl:inline">My Workspace</span>
                  <span className="sr-only xl:hidden">My Workspace</span>
                  <ChevronDown className="h-3 w-3 text-slate-400" />
                </div>

                {/* Readable mobile credit pill / Guest CTA — guaranteed never to clip on 320px+ */}
                {isAuthenticated ? (
                  <>
                    <Link
                      href="/dashboard?tab=credits"
                      aria-label={`${credits !== null ? credits.toLocaleString() : "Loading"} Credits`}
                      className="flex lg:hidden min-h-9 items-center gap-1 rounded-full border border-amber-400/45 bg-amber-950/35 px-2.5 py-1 text-xs font-bold text-amber-200 transition hover:border-amber-300"
                    >
                      <Coins className="h-3.5 w-3.5 text-amber-400 shrink-0" />
                      <span className="whitespace-nowrap">
                        {credits !== null ? `${credits.toLocaleString()} cr` : "..."}
                      </span>
                    </Link>
                    <button
                      type="button"
                      onClick={() => setUpgradeModalOpen(true)}
                      aria-label="Upgrade"
                      className="inline-flex lg:hidden h-9 items-center justify-center gap-1 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] px-2.5 sm:px-3.5 text-xs font-bold text-white shadow-md shadow-violet-950/40 transition hover:brightness-110 active:scale-95"
                    >
                      <Crown className="h-3.5 w-3.5 shrink-0" />
                      <span className="hidden min-[400px]:inline">Upgrade</span>
                    </button>
                  </>
                ) : (
                  <>
                    <Link
                      href="/login"
                      className="hidden min-[420px]:flex lg:hidden min-h-9 items-center rounded-full border border-white/15 bg-white/[0.04] px-3 py-1 text-xs font-semibold text-slate-200 transition hover:bg-white/10"
                    >
                      Sign In
                    </Link>
                    <Link
                      href="/register"
                      className="flex lg:hidden min-h-9 items-center gap-1 rounded-full bg-gradient-to-r from-[#7028F5] via-[#B322E8] to-[#F02DAD] px-3 py-1 text-xs font-bold text-white shadow-md shadow-violet-950/40 whitespace-nowrap transition hover:brightness-110"
                    >
                      <Sparkles className="h-3.5 w-3.5 shrink-0" />
                      <span>Start Free</span>
                    </Link>
                  </>
                )}

                {/* Notifications Bell with Badge */}
                <div className="relative hidden lg:block">
                  <button
                    type="button"
                    aria-label="Notifications"
                    className="flex h-9 w-9 items-center justify-center rounded-full border border-white/10 bg-[#121318] text-slate-400 transition hover:text-white"
                  >
                    <Bell className="h-4 w-4" />
                  </button>
                  <span className="absolute -right-0.5 -top-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-rose-500 text-[9px] font-bold text-white shadow">
                    1
                  </span>
                </div>

                {/* User Profile Avatar / Auth Controls */}
                <div className="flex items-center gap-2">
                  <Link
                    href={isAuthenticated ? "/dashboard" : "/login"}
                    aria-label={isAuthenticated ? "Open account" : "Sign in to your account"}
                    className="hidden lg:flex h-9 w-9 items-center justify-center overflow-hidden rounded-full border border-violet-500/60 bg-slate-800 text-slate-300 shrink-0 transition hover:border-violet-400 hover:text-white"
                  >
                    {isAuthenticated ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src="https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=120&q=80"
                        alt=""
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <UserRound aria-hidden="true" className="h-4 w-4" />
                    )}
                  </Link>
                  <div className="hidden lg:block">
                    <NavAuthButtons />
                  </div>
                </div>
              </div>
            </div>
          </header>

          {/* Main Content Scroll Area with Mobile Bottom Nav Padding (pb-28 on mobile, pb-12 on desktop) */}
          <main className="flex-1 p-3 sm:p-6 lg:p-8 max-w-7xl mx-auto w-full pb-28 lg:pb-12 overflow-x-hidden">
            {/* View Switching */}
            {activeView === "studio" && (
              <>
                {/* Mobile Quick-Access Studio Jump Strip */}
                <nav
                  aria-label="Quick Studio Navigation"
                  className="mb-4 flex lg:hidden items-center gap-2 overflow-x-auto pb-1 no-scrollbar"
                >
                  <button
                    type="button"
                    onClick={() => {
                      document
                        .getElementById("new-year-2027")
                        ?.scrollIntoView({ behavior: "smooth", block: "start" });
                    }}
                    className="shrink-0 min-h-10 inline-flex items-center gap-1.5 rounded-full border border-amber-400/50 bg-amber-500/15 px-3.5 py-2 text-xs font-bold text-amber-200"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-amber-300" />
                    <span>2027 Greetings</span>
                  </button>
                  {(
                    [
                      { mode: "image-gen", label: "Images" },
                      { mode: "text-to-video", label: "Video" },
                      { mode: "audio-gen", label: "Audio & Odia" },
                      { mode: "avatar-video", label: "Avatar" },
                    ] as const
                  ).map((item) => (
                    <button
                      key={item.mode}
                      type="button"
                      onClick={() => {
                        if (typeof window !== "undefined") {
                          window.dispatchEvent(
                            new CustomEvent("prismxp:set-mode", {
                              detail: { mode: item.mode },
                            }),
                          );
                        }
                        document
                          .getElementById("studio-console")
                          ?.scrollIntoView({ behavior: "smooth", block: "start" });
                      }}
                      className="shrink-0 min-h-10 rounded-full border border-white/15 bg-[#121318] px-3.5 py-2 text-xs font-semibold text-slate-200 transition active:scale-95 hover:border-violet-400"
                    >
                      {item.label}
                    </button>
                  ))}
                </nav>

                {/* Highlighted New Year 2027 & Corporate Greetings Campaign */}
                <NewYear2027Banner />

                {/* Google Flow Logged-In Studio Header vs. Guest Marketing Hero */}
                {isAuthenticated ? (
                  <div className="mb-5 flex flex-wrap items-end justify-between gap-3 border-b border-white/[0.07] pb-4">
                    <div>
                      <p className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-sky-400">
                        TRELON STUDIO
                      </p>
                      <h1 className="mt-1 text-xl sm:text-2xl font-semibold tracking-tight text-white">
                        Create a new scene
                      </h1>
                    </div>
                    <div className="flex items-center gap-2">
                      <Link
                        href="/dashboard?tab=videos"
                        className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.1] bg-[#121318] px-3.5 py-1.5 text-xs font-medium text-zinc-200 transition hover:border-white/20 hover:bg-white/[0.06] hover:text-white"
                      >
                        <Clapperboard className="h-3.5 w-3.5 text-zinc-400" />
                        <span>My Library</span>
                      </Link>
                      <Link
                        href="/dashboard?tab=credits"
                        className="hidden sm:inline-flex items-center gap-1.5 rounded-full border border-white/[0.1] bg-[#121318] px-3.5 py-1.5 font-mono text-xs font-medium text-zinc-200 transition hover:border-sky-400/40 hover:text-white"
                      >
                        <Coins className="h-3.5 w-3.5 text-sky-400" />
                        <span>{credits !== null ? `${credits.toLocaleString()} credits` : "..."}</span>
                      </Link>
                    </div>
                  </div>
                ) : (
                  <HeroCarousel
                    onSelectMode={(mode) => {
                      if (typeof window !== "undefined") {
                        window.dispatchEvent(
                          new CustomEvent("prismxp:set-mode", { detail: { mode } }),
                        );
                      }
                    }}
                    onExploreStudio={() => {
                      const consoleEl = document.getElementById("studio-console");
                      if (consoleEl) {
                        consoleEl.scrollIntoView({ behavior: "smooth" });
                      }
                    }}
                  />
                )}

                {/* Studio Generation Console Card */}
                <section id="studio-console" className="scroll-mt-24 mb-8 sm:mb-12 w-full">
                  <VideoGenerator />
                </section>

                {/* Quick Templates Section (Unified naming across desktop & mobile) */}
                <section className="mb-8 sm:mb-12 w-full">
                  <div className="flex items-center justify-between mb-3">
                    <h2 className="text-base sm:text-xl font-bold text-white">Quick Templates</h2>
                    <button
                      type="button"
                      onClick={() => setActiveView("templates")}
                      className="text-xs font-semibold text-violet-400 hover:text-violet-300 transition"
                    >
                      View All Templates →
                    </button>
                  </div>

                  {/* Cards Grid — balanced 2x3 on mobile, 3x2 on tablet, 6-col on xl */}
                  <div className="grid grid-cols-2 min-[480px]:grid-cols-3 lg:grid-cols-6 gap-2.5 sm:gap-3">
                    {QUICK_START_CARDS.map((card) => (
                      <div
                        key={card.id}
                        onClick={() => handleSelectQuickStart(card.prompt, "text-to-video", "9:16")}
                        className="group relative cursor-pointer overflow-hidden rounded-2xl border border-white/10 bg-[#121318] transition hover:-translate-y-1 hover:border-violet-500/50 hover:shadow-xl hover:shadow-violet-950/30"
                      >
                        <div className="relative aspect-[4/3] w-full overflow-hidden bg-[#09090B]">
                          <MotionPreview
                            videoSrc={card.video}
                            poster={card.image}
                            alt={card.title}
                            motionCurve={card.motionCurve}
                            playOnHover
                            className="absolute inset-0 h-full w-full"
                          />
                          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent" />
                          <span className="pointer-events-none absolute top-2 right-2 rounded bg-black/65 px-1.5 py-0.5 font-mono text-[9px] text-zinc-200 backdrop-blur-sm">
                            {card.duration}
                          </span>
                          <div className="pointer-events-none absolute inset-x-2 bottom-2 text-center">
                            <span className="inline-block rounded-lg bg-black/60 px-2 py-1 text-[11px] font-semibold text-white backdrop-blur-md">
                              {card.title}
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </section>

                {/* Recent Creations Section */}
                <section className="mb-8 sm:mb-12 w-full">
                  <div className="mb-3.5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex items-center justify-between gap-2 sm:block">
                      <h2 className="text-lg sm:text-xl font-bold text-white">
                        Recent Creations
                      </h2>
                      <button
                        type="button"
                        onClick={() => setActiveView("creations")}
                        className="min-h-11 shrink-0 px-2 text-xs font-semibold text-violet-400 hover:text-violet-300 sm:hidden"
                      >
                        View All →
                      </button>
                    </div>

                    <div className="flex w-full items-center gap-1 sm:w-auto sm:justify-end sm:gap-2">
                      {/* Filter pills */}
                      <div className="flex w-full items-center gap-1 sm:w-auto sm:gap-1.5">
                        {(["All", "Videos", "Images", "Audio"] as const).map(
                          (filter) => (
                            <button
                              key={filter}
                              type="button"
                              onClick={() => setCreationFilter(filter)}
                              className={`min-h-11 flex-1 rounded-lg px-1.5 py-1 text-xs font-medium transition sm:flex-none sm:px-2.5 ${
                                creationFilter === filter
                                  ? "bg-violet-600 text-white font-semibold"
                                  : "text-slate-400 hover:text-white"
                              }`}
                            >
                              {filter}
                            </button>
                          ),
                        )}
                      </div>

                      <button
                        type="button"
                        onClick={() => setActiveView("creations")}
                        className="hidden shrink-0 text-xs font-semibold text-violet-400 hover:text-violet-300 sm:block"
                      >
                        View All →
                      </button>
                    </div>
                  </div>

                  {/* Popular Sample Creations with 1-click Remix Prompt for zero-creation users */}
                  <div className="rounded-2xl border border-white/10 bg-[#121318]/70 p-4 sm:p-5">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-bold text-white">Try these popular templates</h3>
                        <p className="text-xs text-slate-400">
                          Click Remix Prompt on any showcase to load it straight into Studio.
                        </p>
                      </div>
                      <span className="rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-violet-300">
                        9:16 Ready
                      </span>
                    </div>

                    <div className="flex gap-3 overflow-x-auto snap-x snap-mandatory pb-2 pr-4 no-scrollbar sm:grid sm:grid-cols-3 sm:overflow-visible sm:pb-0 sm:pr-0">
                      {[
                        {
                          id: "sample-d2c",
                          badge: "D2C Product Ad",
                          title: "Luxury Skincare Serum Reveal",
                          meta: "9:16 • 5s Draft",
                          mode: "image-to-video" as const,
                          motionCurve: "dolly-in" as MotionCurve,
                          image:
                            "https://images.unsplash.com/photo-1620916566398-39f1143ab7be?auto=format&fit=crop&w=600&q=80",
                          video:
                            "https://assets.mixkit.co/videos/preview/mixkit-waves-in-the-water-1164-large.mp4",
                          prompt:
                            "Cinematic studio shot of a luxury skincare serum bottle on wet marble with golden morning sunlight, slow camera push-in, crisp droplets",
                        },
                        {
                          id: "sample-festive",
                          badge: "Festive Promo",
                          title: "Diwali & New Year Gift Hamper",
                          meta: "9:16 • 6s Draft",
                          mode: "text-to-video" as const,
                          motionCurve: "pan-left" as MotionCurve,
                          image:
                            "https://images.unsplash.com/photo-1513151233558-d860c5398176?auto=format&fit=crop&w=600&q=80",
                          video:
                            "https://assets.mixkit.co/videos/preview/mixkit-hands-holding-sparklers-in-a-celebration-43093-large.mp4",
                          prompt:
                            "Vibrant Indian festive promo: glowing brass diyas and golden sparkles floating gently around a luxury festive gift box, warm commercial bokeh",
                        },
                        {
                          id: "sample-reels",
                          badge: "Reels Hook",
                          title: "Artisan Cafe Coffee Pour",
                          meta: "9:16 • 5s Draft",
                          mode: "text-to-video" as const,
                          motionCurve: "pan-right" as MotionCurve,
                          image:
                            "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=600&q=80",
                          video:
                            "https://videos.pexels.com/video-files/855029/855029-hd_1920_1080_30fps.mp4",
                          prompt:
                            "Dynamic vertical Reels hook: slow-motion espresso pour into crystal glass with rising steam, warm sunlit cafe table, ultra-crisp commercial food videography",
                        },
                      ].map((sample) => (
                        <div
                          key={sample.id}
                          className="group flex w-[68%] min-w-[210px] shrink-0 snap-start flex-col overflow-hidden rounded-xl border border-white/10 bg-[#0B0C10] transition hover:border-sky-400/50 sm:w-auto sm:min-w-0"
                        >
                          <div className="relative aspect-[4/5] w-full overflow-hidden bg-[#09090B]">
                            <MotionPreview
                              videoSrc={sample.video}
                              poster={sample.image}
                              alt={sample.title}
                              motionCurve={sample.motionCurve}
                              className="absolute inset-0 h-full w-full"
                            />
                            <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent" />
                            <span className="pointer-events-none absolute left-2 top-2 rounded-full bg-black/70 px-2 py-0.5 text-[10px] font-semibold text-sky-200 backdrop-blur-sm">
                              {sample.badge}
                            </span>
                            <span className="pointer-events-none absolute bottom-2 right-2 rounded bg-black/70 px-1.5 py-0.5 text-[10px] font-medium text-slate-200">
                              {sample.meta}
                            </span>
                          </div>
                          <div className="flex flex-1 flex-col justify-between p-3">
                            <div>
                              <h4 className="text-xs font-bold text-white">{sample.title}</h4>
                              <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">
                                {sample.prompt}
                              </p>
                            </div>
                            <button
                              type="button"
                              onClick={() =>
                                handleSelectQuickStart(sample.prompt, sample.mode, "9:16")
                              }
                              className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-violet-600/20 border border-violet-500/40 px-3 py-1.5 text-xs font-semibold text-violet-200 transition hover:bg-violet-600 hover:text-white"
                            >
                              <Sparkles className="h-3.5 w-3.5" />
                              <span>Remix Prompt</span>
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </section>
              </>
            )}

            {/* Sub-Screen: Discover */}
            {activeView === "discover" && (
              <section id="discover" className="space-y-5">
                <div>
                  <h2 className="text-xl sm:text-2xl font-bold text-white">Discover</h2>
                  <p className="mt-1 text-xs sm:text-sm text-slate-400">
                    Explore trending creations and get inspired.
                  </p>
                </div>

                {/* Search Bar in Discover */}
                <div className="flex items-center gap-2.5 rounded-xl border border-white/10 bg-[#121318] px-3.5 py-2 text-xs text-slate-400 max-w-lg">
                  <Search className="h-4 w-4 text-slate-400 shrink-0" />
                  <input
                    type="text"
                    placeholder="Search videos, prompts, or creators..."
                    className="w-full bg-transparent text-white outline-none placeholder:text-slate-500"
                  />
                </div>

                {/* Filter Pills */}
                <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar text-xs">
                  {["All", "Trending", "Film", "Ads", "Animation", "Product", "Social"].map(
                    (tab, idx) => (
                      <button
                        key={tab}
                        type="button"
                        className={`rounded-lg px-3 py-1.5 font-semibold transition ${
                          idx === 1
                            ? "bg-violet-600 text-white shadow-md shadow-violet-950/40"
                            : "bg-white/5 text-slate-400 hover:text-white"
                        }`}
                      >
                        {tab}
                      </button>
                    ),
                  )}
                </div>

                {/* 8-Card Responsive Grid */}
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
                  {DISCOVER_ITEMS.map((item) => (
                    <div
                      key={item.id}
                      className="group relative overflow-hidden rounded-2xl border border-white/10 bg-[#121318] transition hover:border-violet-500/50"
                    >
                      <div className="relative aspect-[4/3] w-full overflow-hidden bg-[#09090B]">
                        <MotionPreview
                          videoSrc={item.video}
                          poster={item.image}
                          alt={item.title}
                          motionCurve={item.motionCurve}
                          playOnHover
                          className="absolute inset-0 h-full w-full"
                        />
                        <div className="pointer-events-none absolute bottom-2 left-2 flex h-6 w-6 items-center justify-center rounded-full bg-black/60 text-white backdrop-blur-md">
                          <span className="text-[10px]">▶</span>
                        </div>
                        <span className="pointer-events-none absolute bottom-2 right-2 rounded-md bg-black/80 px-1.5 py-0.5 font-mono text-[10px] text-white">
                          {item.duration}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Sub-Screen: Templates */}
            {activeView === "templates" && (
              <section id="templates" className="space-y-5">
                <div>
                  <h2 className="text-xl sm:text-2xl font-bold text-white">Templates</h2>
                  <p className="mt-1 text-xs sm:text-sm text-slate-400">
                    Ready-to-use prompts and settings for professional content.
                  </p>
                </div>

                {/* Filter Pills */}
                <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar text-xs">
                  {["All", "Ads", "Film", "Social", "Animation", "Business"].map(
                    (tab, idx) => (
                      <button
                        key={tab}
                        type="button"
                        className={`rounded-lg px-3 py-1.5 font-semibold transition ${
                          idx === 0
                            ? "bg-violet-600 text-white shadow-md shadow-violet-950/40"
                            : "bg-white/5 text-slate-400 hover:text-white"
                        }`}
                      >
                        {tab}
                      </button>
                    ),
                  )}
                </div>

                {/* 6 Template Cards Grid */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                  {TEMPLATE_CARDS.map((tpl) => (
                    <div
                      key={tpl.title}
                      className="rounded-2xl border border-white/10 bg-[#121318] overflow-hidden group shadow-lg flex flex-col justify-between"
                    >
                      <div>
                        <div className="relative aspect-[16/10] w-full overflow-hidden bg-[#09090B]">
                          <MotionPreview
                            videoSrc={tpl.video}
                            poster={tpl.image}
                            alt={tpl.title}
                            motionCurve={tpl.motionCurve}
                            playOnHover
                            className="absolute inset-0 h-full w-full"
                          />
                        </div>
                        <div className="p-3.5">
                          <h3 className="text-sm font-bold text-white">{tpl.title}</h3>
                          <p className="mt-0.5 text-xs text-slate-400">{tpl.subtitle}</p>
                        </div>
                      </div>
                      <div className="p-3.5 pt-0">
                        <button
                          type="button"
                          onClick={() => handleSelectQuickStart(tpl.prompt)}
                          className="w-full rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 py-2 text-xs font-semibold text-white shadow-md shadow-violet-950/40 hover:brightness-110 transition"
                        >
                          Use Template
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Sub-Screen: My Creations */}
            {activeView === "creations" && (
              <section id="creations" className="space-y-5">
                <div>
                  <h2 className="text-xl sm:text-2xl font-bold text-white">My Creations</h2>
                  <p className="mt-1 text-xs sm:text-sm text-slate-400">
                    All your generated content and project history.
                  </p>
                </div>

                {/* Filter Pills with Honest Counts */}
                <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar text-xs">
                  {[
                    { label: "All (0)", active: true },
                    { label: "Videos (0)", active: false },
                    { label: "Images (0)", active: false },
                    { label: "Audio (0)", active: false },
                    { label: "Projects (0)", active: false },
                  ].map((filter) => (
                    <button
                      key={filter.label}
                      type="button"
                      className={`rounded-lg px-3 py-1.5 font-semibold transition ${
                        filter.active
                          ? "bg-violet-600 text-white shadow-md shadow-violet-950/40"
                          : "bg-white/5 text-slate-400 hover:text-white"
                      }`}
                    >
                      {filter.label}
                    </button>
                  ))}
                </div>

                {/* Honest Empty State */}
                <div className="rounded-2xl border border-dashed border-white/10 bg-[#121318]/60 px-6 py-12 text-center">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-white/5 text-slate-400 border border-white/10">
                    <FolderOpen className="h-6 w-6 text-violet-400" />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-white">No creations saved</h3>
                  <p className="mt-1 text-xs text-slate-400 max-w-sm mx-auto">
                    You have not generated any creative content yet. Start in the Studio to generate your first video or artwork.
                  </p>
                  <button
                    type="button"
                    onClick={() => setActiveView("studio")}
                    className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-md shadow-violet-950/40 hover:brightness-110 transition"
                  >
                    <span>Open Studio</span>
                    <span>✦</span>
                  </button>
                </div>
              </section>
            )}

            {/* Sub-Screen: Creative Tools */}
            {activeView === "tools" && (
              <section id="tools" className="space-y-5">
                <div>
                  <h2 className="text-xl sm:text-2xl font-bold text-white">Creative Tools</h2>
                  <p className="mt-1 text-xs sm:text-sm text-slate-400">
                    Enhance, edit, and repurpose your content.
                  </p>
                </div>

                {/* 6 Tool Cards Grid (3x2) matching mockup */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                  {CREATIVE_TOOLS.map((tool) => (
                    <div
                      key={tool.name}
                      className="rounded-2xl border border-white/10 bg-[#121318] p-5 shadow-lg flex flex-col justify-between transition hover:border-violet-500/40"
                    >
                      <div>
                        <div className="flex items-center justify-between">
                          <tool.icon className="h-6 w-6 text-violet-400" />
                          <span className="rounded bg-violet-600/20 px-2 py-0.5 text-[10px] font-semibold text-violet-300">
                            {tool.badge}
                          </span>
                        </div>
                        <h3 className="mt-3 text-sm font-bold text-white">{tool.name}</h3>
                        <p className="mt-1 text-xs leading-relaxed text-slate-400">
                          {tool.description}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => setActiveView("studio")}
                        className="mt-4 rounded-xl border border-white/10 bg-white/5 py-1.5 text-xs font-semibold text-slate-200 hover:bg-white/10 hover:text-white transition"
                      >
                        Launch Tool
                      </button>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Sub-Screen: Projects */}
            {activeView === "projects" && (
              <section id="projects" className="space-y-5">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-xl sm:text-2xl font-bold text-white">Projects</h2>
                    <p className="mt-1 text-xs sm:text-sm text-slate-400">
                      Organize your creative workspaces, teams, and assets.
                    </p>
                  </div>
                  <button
                    type="button"
                    className="rounded-xl bg-violet-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-md shadow-violet-950/40 hover:brightness-110"
                  >
                    + New Project
                  </button>
                </div>

                {/* Honest Empty State for Projects */}
                <div className="rounded-2xl border border-dashed border-white/10 bg-[#121318]/60 px-6 py-12 text-center">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-white/5 text-slate-400 border border-white/10">
                    <FolderKanban className="h-6 w-6 text-violet-400" />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-white">No projects created yet</h3>
                  <p className="mt-1 text-xs text-slate-400 max-w-sm mx-auto">
                    Organize your videos, generation prompts, and media into shared creative project spaces.
                  </p>
                  <button
                    type="button"
                    className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-violet-600 px-4 py-2 text-xs font-semibold text-white shadow-md shadow-violet-950/40 hover:brightness-110 transition"
                  >
                    <span>+ Create First Project</span>
                  </button>
                </div>
              </section>
            )}

            {/* Sub-Screen: Assets */}
            {activeView === "assets" && (
              <section id="assets" className="space-y-5">
                <div>
                  <h2 className="text-xl sm:text-2xl font-bold text-white">Assets</h2>
                  <p className="mt-1 text-xs sm:text-sm text-slate-400">
                    Manage your uploaded media, logos, audio stems, and character references.
                  </p>
                </div>

                <div className="rounded-2xl border-2 border-dashed border-white/15 bg-[#121318]/60 p-8 text-center">
                  <Images className="h-8 w-8 text-violet-400 mx-auto" />
                  <h3 className="mt-2 text-sm font-bold text-white">Asset Media Library</h3>
                  <p className="mt-1 text-xs text-slate-400 max-w-sm mx-auto">
                    Drag and drop logos, audio stems, and character photos here to reuse across generations.
                  </p>
                  <button
                    type="button"
                    className="mt-4 rounded-xl bg-white/10 px-4 py-2 text-xs font-semibold text-white hover:bg-white/15"
                  >
                    Upload Media Asset
                  </button>
                </div>
              </section>
            )}

            {/* Sub-Screen: Plans & Billing */}
            {activeView === "billing" && (
              <section id="billing" className="space-y-5">
                <div className="text-center max-w-xl mx-auto">
                  <h2 className="text-xl sm:text-2xl font-bold text-white">Plans & Billing</h2>
                  <p className="mt-1 text-xs sm:text-sm text-slate-400">
                    Instant USD plan upgrades via Razorpay Checkout.{" "}
                    {isAuthenticated && (
                      <Link
                        href="/dashboard"
                        className="font-semibold text-violet-400 hover:text-violet-300 underline"
                      >
                        Manage subscription &amp; payment history →
                      </Link>
                    )}
                  </p>

                  {razorpayConfigured === false && (
                    <div className="mt-3 rounded-xl border border-amber-500/25 bg-amber-500/10 px-4 py-2.5 text-center text-xs text-amber-200">
                      Razorpay keys are not configured on the backend yet. Set{" "}
                      <code className="font-mono text-amber-100">RAZORPAY_KEY_ID</code> and{" "}
                      <code className="font-mono text-amber-100">RAZORPAY_KEY_SECRET</code>{" "}
                      in <code className="font-mono text-amber-100">.env</code> and restart Uvicorn to accept payments.
                    </div>
                  )}

                  {checkoutError && (
                    <div className="mt-3 rounded-xl border border-red-500/30 bg-red-950/30 px-4 py-2.5 text-center text-xs text-red-200">
                      {checkoutError}
                    </div>
                  )}

                  {checkoutSuccess && (
                    <div className="mt-3 rounded-xl border border-emerald-500/30 bg-emerald-950/30 px-4 py-2.5 text-center text-xs text-emerald-200">
                      {checkoutSuccess}
                    </div>
                  )}

                  <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
                    <div
                      aria-label="Billing interval"
                      className="inline-flex items-center rounded-xl border border-white/10 bg-[#121318] p-1 text-xs"
                      role="group"
                    >
                      <button
                        type="button"
                        aria-pressed={billingInterval === "monthly"}
                        onClick={() => setBillingInterval("monthly")}
                        className={`rounded-lg px-3 py-1 font-semibold transition ${
                          billingInterval === "monthly"
                            ? "bg-violet-600 text-white"
                            : "text-slate-400 hover:text-white"
                        }`}
                      >
                        Monthly
                      </button>
                      <button
                        type="button"
                        aria-pressed={billingInterval === "annual"}
                        onClick={() => setBillingInterval("annual")}
                        className={`rounded-lg px-3 py-1 font-semibold transition ${
                          billingInterval === "annual"
                            ? "bg-violet-600 text-white"
                            : "text-slate-400 hover:text-white"
                        }`}
                      >
                        Annual
                      </button>
                    </div>

                    <div
                      aria-label="Checkout currency"
                      className="inline-flex items-center rounded-xl border border-white/10 bg-[#121318] p-1 text-xs"
                      role="group"
                    >
                      <button
                        type="button"
                        aria-pressed={checkoutCurrency === "USD"}
                        onClick={() => setCheckoutCurrency("USD")}
                        className={`rounded-lg px-3 py-1 font-semibold transition ${
                          checkoutCurrency === "USD"
                            ? "bg-violet-600 text-white"
                            : "text-slate-400 hover:text-white"
                        }`}
                      >
                        USD (Cards)
                      </button>
                      <button
                        type="button"
                        aria-pressed={checkoutCurrency === "INR"}
                        onClick={() => setCheckoutCurrency("INR")}
                        className={`rounded-lg px-3 py-1 font-semibold transition ${
                          checkoutCurrency === "INR"
                            ? "bg-violet-600 text-white"
                            : "text-slate-400 hover:text-white"
                        }`}
                      >
                        INR (UPI &amp; Netbanking)
                      </button>
                    </div>
                  </div>
                  {checkoutCurrency === "INR" && (
                    <p className="mt-2 text-xs text-emerald-300">
                      INR checkout enables UPI (Google Pay, PhonePe, Paytm), Netbanking, Wallets, and Indian Cards.
                    </p>
                  )}
                  {billingInterval === "annual" && (
                    <p className="mt-3 text-xs text-slate-300">
                      Credits are released monthly – same amount as the monthly plan.
                    </p>
                  )}
                </div>

                {plansLoading && (
                  <div className="flex h-48 items-center justify-center rounded-2xl border border-white/10 bg-[#121318]">
                    <div className="flex flex-col items-center gap-3">
                      <div className="h-7 w-7 animate-spin rounded-full border-4 border-violet-500 border-t-transparent" />
                      <p className="text-xs text-slate-400">Loading plans...</p>
                    </div>
                  </div>
                )}

                {plansError && !plansLoading && (
                  <div className="rounded-2xl border border-red-500/20 bg-red-950/20 p-6 text-center">
                    <p className="text-sm text-red-300">{plansError}</p>
                    <button
                      type="button"
                      onClick={() => void fetchPlans()}
                      className="mt-3 rounded-xl border border-red-500/40 px-4 py-2 text-xs font-medium text-red-200 hover:bg-red-900/30"
                    >
                      Retry
                    </button>
                  </div>
                )}

                {!plansLoading && !plansError && plans?.length === 0 && (
                  <div className="rounded-2xl border border-white/10 bg-[#121318] p-6 text-center text-sm text-slate-300">
                    No plans are currently available.
                  </div>
                )}

                {!plansLoading && !plansError && plans && plans.length > 0 && (
                  <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                    {plans.map((plan) => {
                      const pricing = resolvePlanPricing(plan, billingInterval);
                      const convertedPrice =
                        !pricing.is_free && pricing.amount_cents !== null
                          ? convertPlanAmountForCurrency(
                              pricing.amount_cents,
                              pricing.currency,
                              checkoutCurrency,
                              usdToInrRate,
                            )
                          : null;
                      return (
                      <div
                        key={plan.id}
                        className="flex flex-col justify-between rounded-2xl border border-white/10 bg-[#121318] p-5 shadow-lg sm:p-6"
                      >
                        <div>
                          <div className="flex items-center justify-between gap-2">
                            <h3 className="text-base font-bold text-white">{plan.name}</h3>
                            {pricing.is_free && (
                              <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[9px] font-semibold text-emerald-400">
                                Introductory
                              </span>
                            )}
                          </div>
                          <p className="mt-3 text-2xl font-black text-white">
                            {pricing.is_free
                              ? "Free"
                              : convertedPrice !== null
                                ? formatPlanPrice(
                                    convertedPrice.amountSubunits,
                                    convertedPrice.currency,
                                  )
                                : "Unavailable"}
                            {!pricing.is_free &&
                              pricing.amount_cents !== null && (
                                <span className="ml-1 text-xs font-normal text-slate-400">
                                  / {billingInterval === "annual" ? "year" : "month"}
                                </span>
                              )}
                          </p>
                          <div className="mt-3 min-h-10 text-xs leading-relaxed text-slate-300">
                            {pricing.is_free ? (
                              <p>
                                {pricing.introductory_credits !== null
                                  ? `${pricing.introductory_credits.toLocaleString()} introductory credits. No recurring monthly allowance or annual paid option.`
                                  : "Introductory credit information is unavailable."}
                              </p>
                            ) : billingInterval === "annual" &&
                              pricing.monthly_credit_release !== null &&
                              pricing.annual_credit_total !== null ? (
                              <div className="space-y-1">
                                <p className="text-sm font-bold text-violet-300">
                                  {pricing.annual_credit_total.toLocaleString()}{" "}
                                  credits / year
                                </p>
                                <p className="text-xs font-medium text-slate-200">
                                  {pricing.monthly_credit_release.toLocaleString()}{" "}
                                  credits released monthly
                                </p>
                                <p className="text-[11px] text-slate-400">
                                  Unused monthly credits do not roll over.
                                </p>
                              </div>
                            ) : pricing.monthly_credit_release !== null ? (
                              <p>
                                {pricing.monthly_credit_release.toLocaleString()}{" "}
                                monthly credits
                              </p>
                            ) : (
                              <p>
                                {`${billingInterval === "annual" ? "Annual" : "Monthly"} pricing is not available for this plan.`}
                              </p>
                            )}
                          </div>
                          {plan.concurrency_limit !== undefined && (
                            <p className="mt-3 text-xs text-slate-400">
                              {plan.concurrency_limit} simultaneous active{" "}
                              {plan.concurrency_limit === 1 ? "job" : "jobs"}
                            </p>
                          )}
                        </div>
                        {pricing.is_free ? (
                          <button
                            type="button"
                            onClick={() => setActiveView("studio")}
                            className="mt-6 w-full rounded-xl border border-white/15 bg-white/5 py-2 text-xs font-semibold text-white hover:bg-white/10"
                          >
                            Open Studio
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={
                              pricing.amount_cents === null ||
                              checkoutPlanId !== null ||
                              razorpayConfigured === false ||
                              (subscribedPlanId === plan.id &&
                                subscribedInterval === billingInterval)
                            }
                            onClick={() =>
                              void handleStudioPlanCheckout(plan.id, plan.name)
                            }
                            className="mt-6 w-full rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 py-2.5 text-xs font-semibold text-white shadow-md transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {checkoutPlanId === plan.id
                              ? "Opening Razorpay..."
                              : subscribedPlanId === plan.id &&
                                  subscribedInterval === billingInterval
                                ? `Subscribed (${billingInterval})`
                                : !isAuthenticated
                                  ? `Sign in to Upgrade`
                                  : `Upgrade to ${plan.name}`}
                          </button>
                        )}
                      </div>
                      );
                    })}
                  </div>
                )}
              </section>
            )}

            {/* Sub-Screen: Settings & Account Overview */}
            {activeView === "settings" && (
              <section id="settings" className="space-y-5">
                <div>
                  <h2 className="text-xl sm:text-2xl font-bold text-white">Account & Settings</h2>
                  <p className="mt-1 text-xs sm:text-sm text-slate-400">
                    Access your profile, credit ledger, subscription plans, and security controls.
                  </p>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 max-w-3xl">
                  <Link
                    href={isAuthenticated ? "/dashboard?tab=security" : "/login"}
                    className="rounded-2xl border border-white/10 bg-[#121318] p-4 transition hover:border-violet-500/50"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold text-white">Profile & Security</span>
                      <span className="text-xs font-semibold text-violet-400">Open →</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">
                      {isAuthenticated
                        ? "View your email, connected OAuth accounts, change password, or manage account security."
                        : "Sign in to access your profile, password settings, and connected accounts."}
                    </p>
                  </Link>

                  <Link
                    href={isAuthenticated ? "/dashboard?tab=credits" : "/register"}
                    className="rounded-2xl border border-white/10 bg-[#121318] p-4 transition hover:border-amber-500/50"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold text-white">Credit Ledger & Usage</span>
                      <span className="text-xs font-semibold text-amber-300">
                        {isAuthenticated && credits !== null
                          ? `${credits.toLocaleString()} Credits →`
                          : "Get 2 Free Drafts →"}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">
                      Inspect every generation charge, refund, bonus credit, and monthly cycle release.
                    </p>
                  </Link>

                  <button
                    type="button"
                    onClick={() => setActiveView("billing")}
                    className="rounded-2xl border border-white/10 bg-[#121318] p-4 text-left transition hover:border-violet-500/50"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold text-white">Plans & Billing</span>
                      <span className="text-xs font-semibold text-violet-400">View Plans →</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">
                      Compare Monthly & Annual plans in USD or INR (UPI / Netbanking / Cards).
                    </p>
                  </button>

                  <Link
                    href={isAuthenticated ? "/dashboard?tab=videos" : "/login"}
                    className="rounded-2xl border border-white/10 bg-[#121318] p-4 transition hover:border-violet-500/50"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-bold text-white">My Video Generations</span>
                      <span className="text-xs font-semibold text-violet-400">Open →</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">
                      Watch, download MP4s, or review job status and history.
                    </p>
                  </Link>
                </div>
              </section>
            )}

            {/* FAQ Section */}
            <section id="faq" className="mt-12 sm:mt-16 border-t border-white/[0.08] pt-10">
              <div className="text-center mb-6">
                <span className="section-eyebrow">HELP & GUIDANCE</span>
                <h2 className="mt-1 text-lg sm:text-2xl font-bold text-white">
                  Frequently Asked Questions
                </h2>
              </div>

              <div className="mx-auto max-w-3xl divide-y divide-white/10 rounded-2xl border border-white/10 bg-[#121318] px-4 sm:px-6 text-xs sm:text-sm text-slate-300">
                <details className="group py-3.5">
                  <summary className="flex cursor-pointer list-none items-center justify-between font-semibold text-white">
                    What is TRELON?
                    <span className="text-violet-400 font-bold">＋</span>
                  </summary>
                  <p className="mt-2 text-[13px] leading-relaxed text-slate-400 sm:text-xs">
                    TRELON is an AI creative studio designed for creators, marketers, and filmmakers to generate high-resolution cinematic videos from text prompts or reference images.
                  </p>
                </details>

                <details className="group py-3.5">
                  <summary className="flex cursor-pointer list-none items-center justify-between font-semibold text-white">
                    How do credits and generation costs work?
                    <span className="text-violet-400 font-bold">＋</span>
                  </summary>
                  <p className="mt-2 text-[13px] leading-relaxed text-slate-400 sm:text-xs">
                    Each generation consumes credits based on the selected AI model and duration (seconds). An exact cost estimate is displayed right in the console before you press Generate.
                  </p>
                </details>

                <details className="group py-3.5">
                  <summary className="flex cursor-pointer list-none items-center justify-between font-semibold text-white">
                    Can I download my finished videos?
                    <span className="text-violet-400 font-bold">＋</span>
                  </summary>
                  <p className="mt-2 text-[13px] leading-relaxed text-slate-400 sm:text-xs">
                    Yes! Completed videos can be previewed directly in the studio player and downloaded securely as standard MP4 files.
                  </p>
                </details>
              </div>
            </section>
          </main>

          {/* Unified Corporate Footer (Compliance & Support Links) */}
          <footer className="border-t border-white/[0.07] bg-[#0C0D10] px-4 py-6 pb-24 lg:pb-8 text-xs text-zinc-400 sm:px-6">
            <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 sm:flex-row">
              <div className="flex items-center gap-2.5">
                <TrelonLogo className="h-5 w-auto" />
                <span>© 2027 TRELON Labs · trelonlabs.com</span>
              </div>
              <nav aria-label="Legal and support links" className="flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs font-medium">
                <Link href="/privacy" className="transition hover:text-white">
                  Privacy Policy
                </Link>
                <Link href="/terms" className="transition hover:text-white">
                  Terms &amp; Conditions
                </Link>
                <Link href="/refund" className="transition hover:text-white">
                  Refund Policy
                </Link>
                <Link href="/contact" className="transition hover:text-white">
                  Contact Us
                </Link>
                <a
                  href="mailto:support@trelonlabs.com"
                  className="text-violet-400 transition hover:text-violet-300"
                >
                  support@trelonlabs.com
                </a>
                <button
                  type="button"
                  onClick={() => setActiveView("billing")}
                  className="transition hover:text-white"
                >
                  Pricing
                </button>
              </nav>
            </div>
          </footer>
        </div>
      </div>

      {/* Focused Mobile Bottom Navigation Bar: Studio, 2027, Creations, Pricing, Account */}
      <nav
        aria-label="Mobile Bottom Navigation"
        className="mobile-bottom-nav fixed inset-x-0 bottom-0 z-50 flex items-center justify-around border-t border-white/15 bg-[#060913]/95 px-1.5 pt-1.5 pb-2 backdrop-blur-xl lg:hidden shadow-2xl"
      >
        <button
          type="button"
          onClick={() => {
            setActiveView("studio");
            const el = document.getElementById("studio-console");
            el?.scrollIntoView({ behavior: "smooth" });
          }}
          className={`flex min-h-12 flex-1 flex-col items-center justify-center gap-1 py-1 text-xs font-semibold ${
            activeView === "studio" ? "text-violet-400" : "text-slate-300"
          }`}
        >
          <LayoutDashboard className="h-5 w-5" />
          <span>Studio</span>
        </button>

        <button
          type="button"
          onClick={() => {
            setActiveView("studio");
            window.setTimeout(() => {
              document
                .getElementById("new-year-2027")
                ?.scrollIntoView({ behavior: "smooth", block: "start" });
            }, 60);
          }}
          className="flex min-h-12 flex-1 flex-col items-center justify-center gap-1 py-1 text-xs font-bold text-amber-300"
        >
          <Sparkles className="h-5 w-5" />
          <span>2027</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveView("creations")}
          className={`flex min-h-12 flex-1 flex-col items-center justify-center gap-1 py-1 text-xs font-semibold ${
            activeView === "creations" ? "text-violet-400" : "text-slate-300"
          }`}
        >
          <Clapperboard className="h-5 w-5" />
          <span>Creations</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveView("billing")}
          className={`flex min-h-12 flex-1 flex-col items-center justify-center gap-1 py-1 text-xs font-semibold ${
            activeView === "billing" ? "text-violet-400" : "text-slate-300"
          }`}
        >
          <CreditCard className="h-5 w-5" />
          <span>Pricing</span>
        </button>

        <Link
          href={isAuthenticated ? "/dashboard?tab=security" : "/login"}
          className="flex min-h-12 flex-1 flex-col items-center justify-center gap-1 py-1 text-xs font-semibold text-slate-300 transition hover:text-violet-400"
        >
          <UserRound className="h-5 w-5" />
          <span>{isAuthenticated ? "Account" : "Sign In"}</span>
        </Link>
      </nav>

      {/* Upgrade Modal */}
      <UpgradeModal
        isOpen={upgradeModalOpen}
        balance={credits ?? 0}
        requiredCredits={20}
        onClose={() => setUpgradeModalOpen(false)}
        onViewPlans={() => {
          setUpgradeModalOpen(false);
          setActiveView("billing");
        }}
      />
    </div>
  );
}
