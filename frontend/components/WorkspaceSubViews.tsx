"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ThemeToggle } from "./ThemeToggle";
import {
  AudioLines,
  Check,
  Download,
  Film,
  FolderKanban,
  FolderOpen,
  Image as ImageIcon,
  Images,
  Loader2,
  Plus,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Upload,
  UserRound,
  Video,
} from "lucide-react";

type StudioTargetMode =
  | "text-to-video"
  | "image-to-video"
  | "image-gen"
  | "audio-gen"
  | "avatar-video";

type CreationType = "video" | "image" | "audio" | "avatar";

interface UnifiedCreation {
  id: string;
  type: CreationType;
  prompt: string;
  status: string;
  model: string;
  createdAt: string;
  downloadUrl: string;
  filename: string;
  targetMode: StudioTargetMode;
}

function formatShortDate(iso: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function statusPillClass(status: string): string {
  const s = status.toLowerCase();
  if (s === "completed" || s === "succeeded") {
    return "border-emerald-400/30 bg-emerald-500/15 text-emerald-300";
  }
  if (s === "failed" || s === "error" || s === "cancelled") {
    return "border-rose-400/30 bg-rose-500/15 text-rose-300";
  }
  return "border-amber-400/30 bg-amber-500/15 text-amber-200";
}

/* ============================================================================
 * 1. MY CREATIONS VIEW (Live fetch from /videos, /images, /audio, /avatars)
 * ============================================================================ */
export function MyCreationsView({
  token,
  isAuthenticated,
  onOpenStudio,
  onRemix,
}: {
  token: string | null;
  isAuthenticated: boolean;
  onOpenStudio: () => void;
  onRemix: (prompt: string, mode: StudioTargetMode) => void;
}) {
  const [items, setItems] = useState<UnifiedCreation[]>([]);
  const [loading, setLoading] = useState(Boolean(token));
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | CreationType>("all");
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const loadCreations = useCallback(() => {
    setLoading(Boolean(token));
    setError(null);
    setRefreshTick((t) => t + 1);
  }, [token]);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    const headers = { Authorization: `Bearer ${token}` };

    (async () => {
      try {
        const [vidRes, imgRes, audRes, avRes] = await Promise.all([
          fetch("/api/v1/videos?limit=30", { headers }).catch(() => null),
          fetch("/api/v1/images?limit=30", { headers }).catch(() => null),
          fetch("/api/v1/audio?limit=30", { headers }).catch(() => null),
          fetch("/api/v1/avatars?limit=30", { headers }).catch(() => null),
        ]);

        const merged: UnifiedCreation[] = [];

        if (vidRes && vidRes.ok) {
          const data = await vidRes.json();
          const list = Array.isArray(data) ? data : (data?.items ?? []);
          for (const v of list) {
            const id = String(v.job_id ?? v.id ?? "");
            if (!id) continue;
            merged.push({
              id: `video-${id}`,
              type: "video",
              prompt: String(v.prompt ?? "Generated video"),
              status: String(v.status ?? "unknown"),
              model: String(v.model_id ?? v.model ?? "Video"),
              createdAt: String(v.created_at ?? ""),
              downloadUrl: `/api/v1/videos/${id}/download`,
              filename: `trelon-video-${id.slice(0, 8)}.mp4`,
              targetMode:
                v.generation_mode === "image-to-video" ? "image-to-video" : "text-to-video",
            });
          }
        }

        if (imgRes && imgRes.ok) {
          const data = await imgRes.json();
          const list = Array.isArray(data) ? data : (data?.items ?? []);
          for (const im of list) {
            const id = String(im.job_id ?? im.id ?? "");
            if (!id) continue;
            merged.push({
              id: `image-${id}`,
              type: "image",
              prompt: String(im.prompt ?? "Generated image"),
              status: String(im.status ?? "unknown"),
              model: String(im.model_id ?? im.model ?? "Image"),
              createdAt: String(im.created_at ?? ""),
              downloadUrl: `/api/v1/images/${id}/files/0`,
              filename: `trelon-image-${id.slice(0, 8)}.png`,
              targetMode: "image-gen",
            });
          }
        }

        if (audRes && audRes.ok) {
          const data = await audRes.json();
          const list = Array.isArray(data) ? data : (data?.items ?? []);
          for (const au of list) {
            const id = String(au.job_id ?? au.id ?? "");
            if (!id) continue;
            merged.push({
              id: `audio-${id}`,
              type: "audio",
              prompt: String(au.prompt ?? au.text ?? "Generated audio"),
              status: String(au.status ?? "unknown"),
              model: String(au.model_id ?? au.model ?? "Audio"),
              createdAt: String(au.created_at ?? ""),
              downloadUrl: `/api/v1/audio/${id}/file`,
              filename: `trelon-audio-${id.slice(0, 8)}.mp3`,
              targetMode: "audio-gen",
            });
          }
        }

        if (avRes && avRes.ok) {
          const data = await avRes.json();
          const list = Array.isArray(data) ? data : (data?.items ?? []);
          for (const av of list) {
            const id = String(av.job_id ?? av.id ?? "");
            if (!id) continue;
            merged.push({
              id: `avatar-${id}`,
              type: "avatar",
              prompt: String(av.script ?? av.prompt ?? "Avatar video"),
              status: String(av.status ?? "unknown"),
              model: String(av.model_id ?? av.model ?? "Avatar"),
              createdAt: String(av.created_at ?? ""),
              downloadUrl: `/api/v1/avatars/${id}/file`,
              filename: `trelon-avatar-${id.slice(0, 8)}.mp4`,
              targetMode: "avatar-video",
            });
          }
        }

        merged.sort((a, b) => {
          const ta = a.createdAt ? new Date(a.createdAt).getTime() : 0;
          const tb = b.createdAt ? new Date(b.createdAt).getTime() : 0;
          return tb - ta;
        });

        if (!cancelled) {
          setItems(merged);
        }
      } catch {
        if (!cancelled) {
          setError("Could not load your creations right now.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [token, refreshTick]);

  const handleAuthorizedDownload = async (item: UnifiedCreation) => {
    if (!token) return;
    setDownloadingId(item.id);
    try {
      const res = await fetch(item.downloadUrl, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Download unavailable");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = item.filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError(`Could not download ${item.filename}.`);
    } finally {
      setDownloadingId(null);
    }
  };

  const counts = {
    all: items.length,
    video: items.filter((i) => i.type === "video").length,
    image: items.filter((i) => i.type === "image").length,
    audio: items.filter((i) => i.type === "audio").length,
    avatar: items.filter((i) => i.type === "avatar").length,
  };

  const filtered = filter === "all" ? items : items.filter((i) => i.type === filter);

  const typeIcon = (t: CreationType) => {
    switch (t) {
      case "image":
        return ImageIcon;
      case "audio":
        return AudioLines;
      case "avatar":
        return UserRound;
      default:
        return Video;
    }
  };

  return (
    <section id="creations" className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="section-eyebrow mb-1">LIBRARY</p>
          <h2 className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight text-white">
            My <span className="gradient-text">Creations</span>
          </h2>
          <p className="mt-1 text-xs text-zinc-400">
            Videos, images, audio &amp; avatars.
          </p>
        </div>

        {isAuthenticated && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void loadCreations()}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-[#121318] px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-white/10 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
            <Link
              href="/dashboard?tab=videos"
              className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-semibold text-white hover:bg-white/10"
            >
              Full Dashboard →
            </Link>
          </div>
        )}
      </div>

      {/* Live Filter Pills */}
      <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar text-xs">
        {(
          [
            { id: "all", label: `All (${counts.all})` },
            { id: "video", label: `Videos (${counts.video})` },
            { id: "image", label: `Images (${counts.image})` },
            { id: "audio", label: `Audio (${counts.audio})` },
            { id: "avatar", label: `Avatars (${counts.avatar})` },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setFilter(tab.id)}
            className={`shrink-0 rounded-full px-3.5 py-1.5 font-semibold transition ${
              filter === tab.id
                ? "bg-white text-zinc-950"
                : "border border-white/10 bg-[#121318] text-zinc-400 hover:text-white"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      )}

      {!isAuthenticated ? (
        <div className="rounded-2xl border border-dashed border-white/10 bg-[#121318]/70 px-6 py-12 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-white/10 bg-white/5">
            <FolderOpen className="h-6 w-6 text-sky-400" />
          </div>
          <h3 className="mt-3 text-sm font-semibold text-white">Sign in to view your library</h3>
          <p className="mt-1 text-xs text-zinc-400 max-w-sm mx-auto">
            Your generated videos, images, audio stems, and avatar clips are saved automatically to your account.
          </p>
          <div className="mt-4 flex items-center justify-center gap-2">
            <Link
              href="/login"
              className="rounded-full bg-white px-5 py-2 text-xs font-semibold text-zinc-950 hover:bg-zinc-200"
            >
              Sign In
            </Link>
            <button
              type="button"
              onClick={onOpenStudio}
              className="rounded-full border border-white/15 bg-white/5 px-4 py-2 text-xs font-semibold text-white hover:bg-white/10"
            >
              Open Studio
            </button>
          </div>
        </div>
      ) : loading && items.length === 0 ? (
        <div className="flex h-44 items-center justify-center rounded-2xl border border-white/10 bg-[#121318]">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <Loader2 className="h-4 w-4 animate-spin text-sky-400" />
            <span>Loading your creations...</span>
          </div>
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-white/10 bg-[#121318]/60 px-6 py-12 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-white/10 bg-white/5">
            <FolderOpen className="h-6 w-6 text-sky-400" />
          </div>
          <h3 className="mt-3 text-sm font-semibold text-white">
            {items.length === 0 ? "No creations yet" : `No ${filter} creations yet`}
          </h3>
          <p className="mt-1 text-xs text-zinc-400 max-w-sm mx-auto">
            Start in the Studio to generate your first video, image, audio track, or avatar clip.
          </p>
          <button
            type="button"
            onClick={onOpenStudio}
            className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-white px-5 py-2 text-xs font-semibold text-zinc-950 hover:bg-zinc-200"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>Open Studio</span>
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((item) => {
            const Icon = typeIcon(item.type);
            const isCompleted =
              item.status.toLowerCase() === "completed" ||
              item.status.toLowerCase() === "succeeded";
            return (
              <div
                key={item.id}
                className="flex flex-col justify-between rounded-2xl border border-white/[0.08] bg-[#121318] p-4 transition hover:border-white/20"
              >
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-[#0B0C10] px-2.5 py-1 text-[11px] font-semibold capitalize text-zinc-200">
                      <Icon className="h-3.5 w-3.5 text-sky-400" />
                      {item.type}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold capitalize ${statusPillClass(
                        item.status,
                      )}`}
                    >
                      {item.status}
                    </span>
                  </div>

                  <p className="line-clamp-3 text-xs leading-relaxed text-zinc-200">
                    {item.prompt}
                  </p>

                  <div className="flex items-center justify-between text-[11px] text-zinc-500">
                    <span className="font-mono truncate max-w-[55%]">{item.model}</span>
                    <span>{formatShortDate(item.createdAt)}</span>
                  </div>
                </div>

                <div className="mt-4 flex items-center gap-2 border-t border-white/[0.07] pt-3">
                  <button
                    type="button"
                    onClick={() => onRemix(item.prompt, item.targetMode)}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl border border-white/10 bg-[#0B0C10] py-1.5 text-xs font-semibold text-zinc-200 hover:bg-white/10 hover:text-white"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-sky-400" />
                    <span>Remix</span>
                  </button>
                  {isCompleted && (
                    <button
                      type="button"
                      disabled={downloadingId === item.id}
                      onClick={() => void handleAuthorizedDownload(item)}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-white py-1.5 text-xs font-semibold text-zinc-950 hover:bg-zinc-200 disabled:opacity-50"
                    >
                      {downloadingId === item.id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Download className="h-3.5 w-3.5" />
                      )}
                      <span>Download</span>
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

/* ============================================================================
 * 2. PROJECTS VIEW (Full localStorage-persisted Creative Workspaces)
 * ============================================================================ */
interface StudioProject {
  id: string;
  name: string;
  category: string;
  aspectRatio: "9:16" | "16:9" | "1:1";
  prompt: string;
  updatedAt: string;
}

const PROJECTS_STORAGE_KEY = "prismxp_projects";

function loadSavedProjects(): StudioProject[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(PROJECTS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function ProjectsView({
  onLaunchProject,
}: {
  onLaunchProject: (prompt: string, aspectRatio: string) => void;
}) {
  const [projects, setProjects] = useState<StudioProject[]>(() => loadSavedProjects());
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("Commercial Ad");
  const [aspectRatio, setAspectRatio] = useState<"9:16" | "16:9" | "1:1">("9:16");
  const [prompt, setPrompt] = useState("");

  const persist = (next: StudioProject[]) => {
    setProjects(next);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(PROJECTS_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
    }
  };

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    const item: StudioProject = {
      id: `proj-${Date.now()}`,
      name: name.trim(),
      category,
      aspectRatio,
      prompt:
        prompt.trim() ||
        `Cinematic ${category.toLowerCase()} video for ${name.trim()}, studio lighting, crisp motion`,
      updatedAt: new Date().toISOString(),
    };
    persist([item, ...projects]);
    setName("");
    setPrompt("");
    setCreating(false);
  };

  return (
    <section id="projects" className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="section-eyebrow mb-1">WORKSPACES</p>
          <h2 className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight text-white">
            Studio <span className="gradient-text">Projects</span>
          </h2>
          <p className="mt-1 text-xs text-zinc-400">
            Saved briefs, prompts &amp; aspect ratios.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setCreating((c) => !c)}
          className="inline-flex items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-semibold text-zinc-950 hover:bg-zinc-200"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>{creating ? "Close" : "New Project"}</span>
        </button>
      </div>

      {creating && (
        <form
          onSubmit={handleCreate}
          className="rounded-2xl border border-white/15 bg-[#121318] p-5 space-y-4"
        >
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="text-[11px] font-medium text-zinc-400">Project Name</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., New Year Skincare Launch"
                className="studio-input mt-1 w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-zinc-400">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="studio-input mt-1 w-full rounded-xl px-3 py-2 text-xs"
              >
                <option value="Commercial Ad">Commercial Ad</option>
                <option value="Social Reels">Social Reels</option>
                <option value="Festive Campaign">Festive Campaign</option>
                <option value="Brand Film">Brand Film</option>
                <option value="Product Explainer">Product Explainer</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] font-medium text-zinc-400">Default Aspect Ratio</label>
              <div className="mt-1 grid grid-cols-3 gap-1.5">
                {(["9:16", "16:9", "1:1"] as const).map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setAspectRatio(r)}
                    className={`rounded-xl py-2 font-mono text-xs font-semibold ${
                      aspectRatio === r
                        ? "bg-white text-zinc-950"
                        : "border border-white/10 bg-[#0B0C10] text-zinc-300"
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div>
            <label className="text-[11px] font-medium text-zinc-400">
              Master Scene Prompt / Creative Brief
            </label>
            <textarea
              rows={2}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Describe the visual style, lighting, and motion for this project..."
              className="studio-input mt-1 w-full rounded-xl p-3 text-xs"
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setCreating(false)}
              className="rounded-full border border-white/10 px-4 py-2 text-xs font-medium text-zinc-300 hover:text-white"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-full bg-white px-5 py-2 text-xs font-semibold text-zinc-950 hover:bg-zinc-200"
            >
              Create Project
            </button>
          </div>
        </form>
      )}

      {projects.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-white/10 bg-[#121318]/60 px-6 py-12 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-white/10 bg-white/5">
            <FolderKanban className="h-6 w-6 text-sky-400" />
          </div>
          <h3 className="mt-3 text-sm font-semibold text-white">No projects created yet</h3>
          <p className="mt-1 text-xs text-zinc-400 max-w-sm mx-auto">
            Organize your campaign briefs, saved prompts, and aspect ratios into dedicated project workspaces.
          </p>
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-white px-5 py-2 text-xs font-semibold text-zinc-950 hover:bg-zinc-200"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Create First Project</span>
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects.map((p) => (
            <div
              key={p.id}
              className="flex flex-col justify-between rounded-2xl border border-white/[0.08] bg-[#121318] p-5 transition hover:border-white/20"
            >
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded-full border border-sky-400/25 bg-sky-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-sky-300">
                    {p.category}
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[10px] text-zinc-400">{p.aspectRatio}</span>
                    <button
                      type="button"
                      aria-label={`Delete project ${p.name}`}
                      onClick={() => persist(projects.filter((x) => x.id !== p.id))}
                      className="rounded-md p-1 text-zinc-500 hover:bg-white/5 hover:text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <h3 className="font-display text-sm font-bold text-white">{p.name}</h3>
                <p className="line-clamp-3 text-xs leading-relaxed text-zinc-400">{p.prompt}</p>
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-white/[0.07] pt-3">
                <span className="text-[10px] text-zinc-500">{formatShortDate(p.updatedAt)}</span>
                <button
                  type="button"
                  onClick={() => onLaunchProject(p.prompt, p.aspectRatio)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-white px-3.5 py-1.5 text-xs font-semibold text-zinc-950 hover:bg-zinc-200"
                >
                  <Sparkles className="h-3 w-3" />
                  <span>Open in Studio</span>
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/* ============================================================================
 * 3. ASSETS VIEW (Media Library with Upload, Inline Preview & Brand Logo Sync)
 * ============================================================================ */
type AssetKind = "logo" | "image" | "video" | "audio";

interface MediaAsset {
  id: string;
  name: string;
  kind: AssetKind;
  size: number;
  previewUrl: string;
  addedAt: string;
  syncedLogoId?: string;
}

export function AssetsView({ token }: { token: string | null }) {
  const [assets, setAssets] = useState<MediaAsset[]>([]);
  const [filter, setFilter] = useState<"all" | AssetKind>("all");
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const handleFiles = (files: FileList | null, forceLogo = false) => {
    if (!files || files.length === 0) return;
    setNotice(null);
    const next: MediaAsset[] = [];
    Array.from(files).forEach((f) => {
      let kind: AssetKind = "image";
      if (forceLogo) kind = "logo";
      else if (f.type.startsWith("video/")) kind = "video";
      else if (f.type.startsWith("audio/")) kind = "audio";
      else if (f.name.toLowerCase().includes("logo")) kind = "logo";

      next.push({
        id: `asset-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        name: f.name,
        kind,
        size: f.size,
        previewUrl: URL.createObjectURL(f),
        addedAt: new Date().toISOString(),
      });
    });
    setAssets((prev) => [...next, ...prev]);
  };

  const handleUploadBrandLogo = async (asset: MediaAsset) => {
    if (!token) {
      setNotice("Sign in to sync brand logos to your cloud studio account.");
      return;
    }
    setSyncingId(asset.id);
    setNotice(null);
    try {
      const blob = await fetch(asset.previewUrl).then((r) => r.blob());
      const form = new FormData();
      form.append("logo", blob, asset.name);
      const res = await fetch("/api/v1/videos/logo", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      if (!res.ok) throw new Error("Upload failed");
      const data = await res.json();
      setAssets((prev) =>
        prev.map((a) => (a.id === asset.id ? { ...a, syncedLogoId: data.logo_id } : a)),
      );
      setNotice(`Brand logo "${asset.name}" synced to cloud studio.`);
    } catch {
      setNotice("Could not sync logo to backend. Ensure it is a PNG/JPG/WebP image.");
    } finally {
      setSyncingId(null);
    }
  };

  const filtered = filter === "all" ? assets : assets.filter((a) => a.kind === filter);

  return (
    <section id="assets" className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="section-eyebrow mb-1">MEDIA LIBRARY</p>
          <h2 className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight text-white">
            Brand <span className="gradient-text">Assets</span>
          </h2>
          <p className="mt-1 text-xs text-zinc-400">
            Logos, references, audio &amp; clips.
          </p>
        </div>

        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-semibold text-zinc-950 hover:bg-zinc-200">
          <Upload className="h-3.5 w-3.5" />
          <span>Upload Media</span>
          <input
            type="file"
            multiple
            accept="image/*,video/*,audio/*"
            className="hidden"
            onChange={(e) => handleFiles(e.target.files)}
          />
        </label>
      </div>

      {/* Category Filter */}
      <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar text-xs">
        {(["all", "logo", "image", "video", "audio"] as const).map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setFilter(k)}
            className={`shrink-0 rounded-full px-3.5 py-1.5 font-semibold capitalize transition ${
              filter === k
                ? "bg-white text-zinc-950"
                : "border border-white/10 bg-[#121318] text-zinc-400 hover:text-white"
            }`}
          >
            {k === "all" ? `All (${assets.length})` : `${k}s`}
          </button>
        ))}
      </div>

      {notice && (
        <div className="rounded-xl border border-sky-400/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
          {notice}
        </div>
      )}

      {/* Dropzone */}
      <label
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          handleFiles(e.dataTransfer.files);
        }}
        className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-white/15 bg-[#121318]/60 p-7 text-center transition hover:border-sky-400/50 hover:bg-[#121318]"
      >
        <Images className="h-8 w-8 text-sky-400" />
        <h3 className="mt-2 text-sm font-bold text-white">Drop logos, images, audio, or videos</h3>
        <p className="mt-1 text-xs text-zinc-400 max-w-sm">
          Organize assets for your session and sync PNG/JPG brand logos straight to your cloud studio.
        </p>
        <input
          type="file"
          multiple
          accept="image/*,video/*,audio/*"
          className="hidden"
          onChange={(e) => handleFiles(e.target.files)}
        />
      </label>

      {filtered.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((asset) => (
            <div
              key={asset.id}
              className="overflow-hidden rounded-2xl border border-white/[0.08] bg-[#121318] flex flex-col justify-between"
            >
              <div className="bg-[#0B0C10] p-3">
                {asset.kind === "video" ? (
                  <video
                    src={asset.previewUrl}
                    controls
                    className="h-40 w-full rounded-xl bg-black object-contain"
                  />
                ) : asset.kind === "audio" ? (
                  <div className="flex h-40 flex-col items-center justify-center gap-3 rounded-xl border border-white/5 bg-black/40 p-4">
                    <AudioLines className="h-8 w-8 text-sky-400" />
                    <audio src={asset.previewUrl} controls className="w-full" />
                  </div>
                ) : (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={asset.previewUrl}
                    alt={asset.name}
                    className="h-40 w-full rounded-xl object-contain bg-black/50"
                  />
                )}
              </div>

              <div className="p-3.5 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-white">{asset.name}</p>
                    <p className="font-mono text-[10px] text-zinc-400">
                      {asset.kind.toUpperCase()} · {formatFileSize(asset.size)}
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label={`Remove ${asset.name}`}
                    onClick={() => {
                      URL.revokeObjectURL(asset.previewUrl);
                      setAssets((prev) => prev.filter((x) => x.id !== asset.id));
                    }}
                    className="rounded-md p-1 text-zinc-500 hover:bg-white/5 hover:text-rose-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                {(asset.kind === "logo" || asset.kind === "image") && (
                  <button
                    type="button"
                    disabled={syncingId === asset.id || Boolean(asset.syncedLogoId)}
                    onClick={() => void handleUploadBrandLogo(asset)}
                    className={`flex w-full items-center justify-center gap-1.5 rounded-xl py-1.5 text-xs font-semibold transition ${
                      asset.syncedLogoId
                        ? "border border-emerald-400/35 bg-emerald-500/15 text-emerald-300"
                        : "border border-white/10 bg-white/5 text-zinc-200 hover:bg-white/10"
                    }`}
                  >
                    {syncingId === asset.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : asset.syncedLogoId ? (
                      <Check className="h-3.5 w-3.5" />
                    ) : (
                      <Film className="h-3.5 w-3.5" />
                    )}
                    <span>
                      {asset.syncedLogoId ? "Synced Brand Logo" : "Sync as Brand Logo"}
                    </span>
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/* ============================================================================
 * 4. STUDIO PREFERENCES PANEL (Embedded in Settings View)
 * ============================================================================ */
interface StudioPrefs {
  defaultAspectRatio: "9:16" | "16:9" | "1:1";
  defaultQuality: "draft" | "hd";
  preferredLanguage: "en" | "hi" | "or";
}

const PREFS_STORAGE_KEY = "prismxp_studio_prefs";

function loadStudioPrefs(): StudioPrefs {
  if (typeof window === "undefined") {
    return { defaultAspectRatio: "9:16", defaultQuality: "draft", preferredLanguage: "en" };
  }
  try {
    const raw = window.localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) {
      return { defaultAspectRatio: "9:16", defaultQuality: "draft", preferredLanguage: "en" };
    }
    const parsed = JSON.parse(raw);
    return {
      defaultAspectRatio: parsed.defaultAspectRatio ?? "9:16",
      defaultQuality: parsed.defaultQuality ?? "draft",
      preferredLanguage: parsed.preferredLanguage ?? "en",
    };
  } catch {
    return { defaultAspectRatio: "9:16", defaultQuality: "draft", preferredLanguage: "en" };
  }
}

export function StudioPreferencesPanel() {
  const [prefs, setPrefs] = useState<StudioPrefs>(() => loadStudioPrefs());
  const [saved, setSaved] = useState(false);

  const updatePrefs = (patch: Partial<StudioPrefs>) => {
    const next = { ...prefs, ...patch };
    setPrefs(next);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore
      }
    }
    setSaved(true);
    setTimeout(() => setSaved(false), 1800);
  };

  return (
    <div className="max-w-3xl rounded-2xl border border-white/[0.08] bg-[#121318] p-5 space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4 text-sky-400" />
          <h3 className="text-sm font-bold text-white">Studio Workspace Preferences</h3>
        </div>
        <div className="flex items-center gap-2">
          {saved && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300">
              <Check className="h-3 w-3" />
              Saved
            </span>
          )}
          <ThemeToggle />
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div>
          <label className="text-[11px] font-medium text-zinc-400">Default Aspect Ratio</label>
          <div className="mt-1.5 grid grid-cols-3 gap-1.5">
            {(["9:16", "16:9", "1:1"] as const).map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => updatePrefs({ defaultAspectRatio: r })}
                className={`rounded-xl py-1.5 font-mono text-xs font-semibold ${
                  prefs.defaultAspectRatio === r
                    ? "bg-white text-zinc-950"
                    : "border border-white/10 bg-[#0B0C10] text-zinc-300"
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="text-[11px] font-medium text-zinc-400">Default Quality Tier</label>
          <div className="mt-1.5 grid grid-cols-2 gap-1.5">
            {(
              [
                { id: "draft", label: "Draft (Fast)" },
                { id: "hd", label: "HD Pro" },
              ] as const
            ).map((q) => (
              <button
                key={q.id}
                type="button"
                onClick={() => updatePrefs({ defaultQuality: q.id })}
                className={`rounded-xl py-1.5 text-xs font-semibold ${
                  prefs.defaultQuality === q.id
                    ? "bg-white text-zinc-950"
                    : "border border-white/10 bg-[#0B0C10] text-zinc-300"
                }`}
              >
                {q.label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="text-[11px] font-medium text-zinc-400">Preferred Language</label>
          <select
            value={prefs.preferredLanguage}
            onChange={(e) =>
              updatePrefs({ preferredLanguage: e.target.value as StudioPrefs["preferredLanguage"] })
            }
            className="studio-input mt-1.5 w-full rounded-xl px-3 py-1.5 text-xs"
          >
            <option value="en" className="bg-[#121318]">English</option>
            <option value="hi" className="bg-[#121318]">Hindi (हिन्दी)</option>
            <option value="or" className="bg-[#121318]">Odia (ଓଡ଼ିଆ)</option>
          </select>
        </div>
      </div>
    </div>
  );
}
