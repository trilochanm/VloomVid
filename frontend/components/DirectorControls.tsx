"use client";

import { useState } from "react";
import {
  Camera,
  ChevronDown,
  Clapperboard,
  Sparkles,
  Sun,
  X,
} from "lucide-react";

export interface DirectorPreset {
  id: string;
  label: string;
  hint: string;
  directive: string;
}

export interface DirectorSelection {
  cameraId: string | null;
  vfxId: string | null;
  lookId: string | null;
}

export const CAMERA_PRESETS: readonly DirectorPreset[] = [
  {
    id: "dolly-in",
    label: "Dolly In",
    hint: "Smooth push-in",
    directive: "smooth cinematic dolly-in camera movement toward the subject",
  },
  {
    id: "pull-back",
    label: "Pull Back",
    hint: "Reveal wide scene",
    directive: "steady cinematic dolly pull-back revealing the full surrounding environment",
  },
  {
    id: "orbit-360",
    label: "360° Orbit",
    hint: "Bullet-time arc",
    directive: "fluid 360-degree orbital camera sweep circling the subject smoothly",
  },
  {
    id: "crash-zoom",
    label: "Crash Zoom",
    hint: "Dramatic fast zoom",
    directive: "dynamic dramatic crash-zoom rapidly focusing on the subject with crisp motion",
  },
  {
    id: "fpv-drone",
    label: "FPV Drone",
    hint: "High-speed aerial",
    directive: "agile high-speed FPV drone fly-through sweeping cinematically across the scene",
  },
  {
    id: "crane-up",
    label: "Crane Up",
    hint: "Rising jib shot",
    directive: "sweeping upward crane jib shot elevating smoothly above the subject",
  },
  {
    id: "pan-right",
    label: "Cinema Pan",
    hint: "Horizontal glide",
    directive: "silky stabilized horizontal camera pan gliding across the frame",
  },
  {
    id: "handheld",
    label: "Handheld",
    hint: "Natural creator feel",
    directive: "authentic organic handheld camera motion with subtle realistic micro-movement",
  },
  {
    id: "slow-macro",
    label: "Slow Macro",
    hint: "Luxury close-up",
    directive: "ultra-smooth slow-motion macro close-up glide capturing fine surface details",
  },
];

export const VFX_PRESETS: readonly DirectorPreset[] = [
  {
    id: "gold-sparkle",
    label: "Gold Sparkle",
    hint: "Festive shimmer",
    directive: "shimmering golden bokeh particles and festive champagne sparkles drifting cleanly through the air",
  },
  {
    id: "product-reveal",
    label: "Hero Reveal",
    hint: "D2C commercial pop",
    directive: "dramatic commercial product reveal with crisp rim light sweep and floating studio dust",
  },
  {
    id: "smoke-reveal",
    label: "Smoke Reveal",
    hint: "Atmospheric mist",
    directive: "cinematic swirling silk smoke parting smoothly to reveal the subject",
  },
  {
    id: "levitation",
    label: "Levitation",
    hint: "Zero-gravity float",
    directive: "weightless zero-gravity levitation with subtle floating debris and surreal cinema physics",
  },
  {
    id: "liquid-chrome",
    label: "Liquid Gloss",
    hint: "Metallic reflection",
    directive: "sleek liquid chrome reflections and glossy specular light ripples across the frame",
  },
  {
    id: "splash-motion",
    label: "Slow Splash",
    hint: "Water / droplets",
    directive: "high-speed 120fps slow-motion crystal water droplets and dynamic splash frozen in mid-air",
  },
  {
    id: "fire-aura",
    label: "Ember Glow",
    hint: "Warm fire sparks",
    directive: "cinematic warm glowing embers and gentle fire sparks rising dramatically in the background",
  },
  {
    id: "neon-glitch",
    label: "Cyber Pulse",
    hint: "Electric light wave",
    directive: "subtle electric cyan and indigo light pulse ripples with futuristic studio energy",
  },
];

export const LOOK_PRESETS: readonly DirectorPreset[] = [
  {
    id: "cinema-35mm",
    label: "35mm Cinema",
    hint: "Anamorphic film",
    directive: "shot on 35mm anamorphic cinema lens, shallow depth of field, rich filmic color grade",
  },
  {
    id: "studio-softbox",
    label: "Studio Softbox",
    hint: "Clean D2C ad",
    directive: "clean commercial studio softbox lighting, crisp shadows, luxury advertising look",
  },
  {
    id: "golden-hour",
    label: "Golden Hour",
    hint: "Warm sunset sun",
    directive: "warm golden-hour sunlight rays with soft natural lens flare and glowing highlights",
  },
  {
    id: "neon-night",
    label: "Neon Night",
    hint: "Cyber / nightlife",
    directive: "moody midnight lighting with vibrant cyan and indigo reflections on wet surfaces",
  },
  {
    id: "editorial-clean",
    label: "Bright Editorial",
    hint: "Minimal daylight",
    directive: "airy bright editorial daylight, crisp natural tones, modern magazine aesthetic",
  },
  {
    id: "dramatic-noir",
    label: "Dramatic Rim",
    hint: "High contrast",
    directive: "high-contrast dramatic rim lighting with deep shadows and sculpted highlights",
  },
];

export function composeDirectedPrompt(
  rawPrompt: string,
  selection: DirectorSelection,
): string {
  const base = rawPrompt.trim();
  const parts: string[] = [];

  const cam = CAMERA_PRESETS.find((p) => p.id === selection.cameraId);
  const vfx = VFX_PRESETS.find((p) => p.id === selection.vfxId);
  const look = LOOK_PRESETS.find((p) => p.id === selection.lookId);

  if (cam) parts.push(cam.directive);
  if (vfx) parts.push(vfx.directive);
  if (look) parts.push(look.directive);

  if (parts.length === 0) return base;
  return `${base}. ${parts.join(", ")}.`;
}

type DrawerTab = "camera" | "vfx" | "look";

interface DirectorControlsProps {
  value: DirectorSelection;
  onChange: (next: DirectorSelection) => void;
}

export function DirectorControls({ value, onChange }: DirectorControlsProps) {
  const [open, setOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<DrawerTab>("camera");

  const activeCamera = CAMERA_PRESETS.find((p) => p.id === value.cameraId) ?? null;
  const activeVfx = VFX_PRESETS.find((p) => p.id === value.vfxId) ?? null;
  const activeLook = LOOK_PRESETS.find((p) => p.id === value.lookId) ?? null;

  const activeCount = [activeCamera, activeVfx, activeLook].filter(Boolean).length;

  const clearAll = () => onChange({ cameraId: null, vfxId: null, lookId: null });

  const toggleItem = (tab: DrawerTab, id: string) => {
    if (tab === "camera") {
      onChange({ ...value, cameraId: value.cameraId === id ? null : id });
    } else if (tab === "vfx") {
      onChange({ ...value, vfxId: value.vfxId === id ? null : id });
    } else {
      onChange({ ...value, lookId: value.lookId === id ? null : id });
    }
  };

  const currentList =
    activeTab === "camera"
      ? CAMERA_PRESETS
      : activeTab === "vfx"
        ? VFX_PRESETS
        : LOOK_PRESETS;

  const selectedId =
    activeTab === "camera"
      ? value.cameraId
      : activeTab === "vfx"
        ? value.vfxId
        : value.lookId;

  return (
    <div className="mt-2.5 rounded-xl border border-white/[0.08] bg-[#0B0C10]/90">
      {/* Compact Single-Row Trigger Bar (Clean & Collapsed by default) */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-expanded={open}
          className="inline-flex items-center gap-2 text-xs font-semibold text-zinc-200 transition hover:text-white"
        >
          <Clapperboard className="h-3.5 w-3.5 text-sky-400 shrink-0" />
          <span>Director Controls</span>
          <span className="rounded-full border border-sky-400/25 bg-sky-500/10 px-2 py-0.5 text-[10px] font-semibold text-sky-300">
            {activeCount > 0 ? `${activeCount} Active` : "Camera · VFX · Look"}
          </span>
          <ChevronDown
            className={`h-3.5 w-3.5 text-zinc-400 transition-transform ${
              open ? "rotate-180" : ""
            }`}
          />
        </button>

        {/* Active removable summary chips (visible even when collapsed) */}
        <div className="flex flex-wrap items-center gap-1.5">
          {activeCamera && (
            <button
              type="button"
              onClick={() => onChange({ ...value, cameraId: null })}
              className="inline-flex items-center gap-1 rounded-full border border-sky-400/35 bg-sky-500/15 px-2 py-0.5 text-[10px] font-semibold text-sky-200 hover:bg-sky-500/25"
            >
              <span>{activeCamera.label}</span>
              <X className="h-2.5 w-2.5" />
            </button>
          )}
          {activeVfx && (
            <button
              type="button"
              onClick={() => onChange({ ...value, vfxId: null })}
              className="inline-flex items-center gap-1 rounded-full border border-violet-400/35 bg-violet-500/15 px-2 py-0.5 text-[10px] font-semibold text-violet-200 hover:bg-violet-500/25"
            >
              <span>{activeVfx.label}</span>
              <X className="h-2.5 w-2.5" />
            </button>
          )}
          {activeLook && (
            <button
              type="button"
              onClick={() => onChange({ ...value, lookId: null })}
              className="inline-flex items-center gap-1 rounded-full border border-amber-400/35 bg-amber-500/15 px-2 py-0.5 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/25"
            >
              <span>{activeLook.label}</span>
              <X className="h-2.5 w-2.5" />
            </button>
          )}
          {activeCount > 0 && (
            <button
              type="button"
              onClick={clearAll}
              className="text-[10px] font-medium text-zinc-400 underline hover:text-white"
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {/* Organized 3-Tab Drawer (Expanded only when user clicks Director Controls) */}
      {open && (
        <div className="border-t border-white/[0.08] p-3 space-y-3">
          {/* Segmented Category Tabs */}
          <div className="grid grid-cols-3 gap-1 rounded-xl border border-white/[0.08] bg-[#121318] p-1">
            {(
              [
                { id: "camera", label: "Camera Motion", icon: Camera, active: Boolean(activeCamera) },
                { id: "vfx", label: "VFX Effects", icon: Sparkles, active: Boolean(activeVfx) },
                { id: "look", label: "Look & Light", icon: Sun, active: Boolean(activeLook) },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-1.5 px-2 text-[11px] font-semibold transition ${
                    activeTab === tab.id
                      ? "bg-white text-zinc-950 shadow-sm"
                      : "text-zinc-400 hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">{tab.label}</span>
                  {tab.active && activeTab !== tab.id && (
                    <span className="h-1.5 w-1.5 rounded-full bg-sky-400 shrink-0" />
                  )}
                </button>
              );
            })}
          </div>

          {/* Preset Grid — clean 3-column mobile/desktop layout */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {currentList.map((preset) => {
              const isSelected = selectedId === preset.id;
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => toggleItem(activeTab, preset.id)}
                  className={`rounded-xl border px-3 py-2 text-left transition ${
                    isSelected
                      ? "border-sky-400 bg-sky-500/15 text-white ring-1 ring-sky-400/35"
                      : "border-white/[0.08] bg-[#121318] text-zinc-200 hover:border-white/25 hover:bg-white/[0.04]"
                  }`}
                >
                  <p className="text-xs font-semibold leading-tight">{preset.label}</p>
                  <p className="mt-0.5 text-[10px] text-zinc-400 leading-tight">
                    {preset.hint}
                  </p>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
