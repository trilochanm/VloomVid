"use client";

import { useEffect, useState } from "react";
import {
  AudioLines,
  Download,
  Image as ImageIcon,
  RefreshCw,
  UserRound,
} from "lucide-react";

type ImageHistoryItem = {
  job_id: string;
  status: string;
  model: string;
  prompt: string;
  aspect_ratio: string;
  quality_tier: string;
  num_images: number;
  charged_credits: number;
  image_urls: string[];
  created_at: string;
};

type AudioHistoryItem = {
  job_id: string;
  status: string;
  category: string;
  model: string;
  prompt: string;
  duration_seconds: number;
  charged_credits: number;
  audio_url?: string | null;
  created_at: string;
};

type AvatarHistoryItem = {
  job_id: string;
  status: string;
  model: string;
  input_mode: string;
  duration_seconds: number;
  charged_credits: number;
  video_url?: string | null;
  created_at: string;
};

export default function StudioAssetsSection({ token }: { token: string }) {
  const [tab, setTab] = useState<"images" | "audio" | "avatars">("images");
  const [images, setImages] = useState<ImageHistoryItem[]>([]);
  const [audios, setAudios] = useState<AudioHistoryItem[]>([]);
  const [avatars, setAvatars] = useState<AvatarHistoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const [error, setError] = useState("");

  async function loadAll() {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const headers = { Authorization: `Bearer ${token}` };
      const [imgRes, audRes, avtRes] = await Promise.all([
        fetch("/api/v1/images?limit=20", { headers }),
        fetch("/api/v1/audio?limit=20", { headers }),
        fetch("/api/v1/avatars?limit=20", { headers }),
      ]);
      if (imgRes.ok) {
        const d = (await imgRes.json()) as { jobs?: ImageHistoryItem[] };
        setImages(d.jobs ?? []);
      }
      if (audRes.ok) {
        const d = (await audRes.json()) as { jobs?: AudioHistoryItem[] };
        setAudios(d.jobs ?? []);
      }
      if (avtRes.ok) {
        const d = (await avtRes.json()) as { jobs?: AvatarHistoryItem[] };
        setAvatars(d.jobs ?? []);
      }
    } catch {
      setError("Could not load studio asset history.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, [token]); // eslint-disable-line react-hooks/exhaustive-deps

  async function downloadAuthenticatedFile(url: string, filename: string, key: string) {
    setDownloadingKey(key);
    try {
      const res = await fetch(url, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Download failed.");
      const blob = await res.blob();
      const objUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = objUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(objUrl), 2000);
    } catch {
      setError("Unable to download file. It may have expired.");
    } finally {
      setDownloadingKey(null);
    }
  }

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-white">
            Images, Audio &amp; Talking Avatars
          </h2>
          <p className="text-xs text-slate-400">
            Re-download your recent generated images, music, voiceovers, and talking avatars.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-full border border-slate-700 bg-slate-950 p-0.5">
            {(
              [
                { id: "images", label: `Images (${images.length})`, icon: ImageIcon },
                { id: "audio", label: `Audio (${audios.length})`, icon: AudioLines },
                { id: "avatars", label: `Avatars (${avatars.length})`, icon: UserRound },
              ] as const
            ).map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold transition ${
                  tab === id
                    ? "bg-violet-600 text-white"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{label}</span>
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => void loadAll()}
            disabled={loading}
            aria-label="Refresh studio assets"
            className="rounded-lg border border-slate-700 bg-slate-950 p-1.5 text-slate-300 transition hover:text-white disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {error && <p className="text-xs text-red-400">{error}</p>}

      {tab === "images" && (
        <div className="space-y-2">
          {images.length === 0 ? (
            <p className="text-xs text-slate-400 py-4 text-center">
              No generated images yet. Try the Image Generation tab in Studio.
            </p>
          ) : (
            images.map((item) => (
              <div
                key={item.job_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-white">{item.prompt}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    {item.model} · {item.aspect_ratio} · {item.num_images} img ·{" "}
                    {item.charged_credits} cr · {item.status}
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {item.image_urls.map((url, idx) => {
                    const key = `${item.job_id}-${idx}`;
                    return (
                      <button
                        key={key}
                        type="button"
                        disabled={downloadingKey === key}
                        onClick={() =>
                          void downloadAuthenticatedFile(
                            url,
                            `trelon-image-${item.job_id}-${idx + 1}.png`,
                            key,
                          )
                        }
                        className="inline-flex items-center gap-1 rounded-lg bg-violet-600/20 border border-violet-500/40 px-2.5 py-1 text-[11px] font-semibold text-violet-200 hover:bg-violet-600 hover:text-white disabled:opacity-50"
                      >
                        <Download className="h-3 w-3" />
                        <span>{item.image_urls.length > 1 ? `#${idx + 1}` : "Download"}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {tab === "audio" && (
        <div className="space-y-2">
          {audios.length === 0 ? (
            <p className="text-xs text-slate-400 py-4 text-center">
              No generated audio or music tracks yet.
            </p>
          ) : (
            audios.map((item) => (
              <div
                key={item.job_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-white">{item.prompt}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    {item.model} ({item.category}) · {item.duration_seconds}s ·{" "}
                    {item.charged_credits} cr · {item.status}
                  </p>
                </div>
                {item.audio_url && (
                  <button
                    type="button"
                    disabled={downloadingKey === item.job_id}
                    onClick={() =>
                      void downloadAuthenticatedFile(
                        item.audio_url!,
                        `trelon-audio-${item.job_id}.wav`,
                        item.job_id,
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-lg bg-violet-600/20 border border-violet-500/40 px-2.5 py-1 text-[11px] font-semibold text-violet-200 hover:bg-violet-600 hover:text-white disabled:opacity-50"
                  >
                    <Download className="h-3 w-3" />
                    <span>Download</span>
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {tab === "avatars" && (
        <div className="space-y-2">
          {avatars.length === 0 ? (
            <p className="text-xs text-slate-400 py-4 text-center">
              No talking avatar videos yet.
            </p>
          ) : (
            avatars.map((item) => (
              <div
                key={item.job_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-white">
                    {item.model} ({item.input_mode})
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    {item.duration_seconds}s · {item.charged_credits} cr · {item.status}
                  </p>
                </div>
                {item.video_url && (
                  <button
                    type="button"
                    disabled={downloadingKey === item.job_id}
                    onClick={() =>
                      void downloadAuthenticatedFile(
                        item.video_url!,
                        `trelon-avatar-${item.job_id}.mp4`,
                        item.job_id,
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-lg bg-violet-600/20 border border-violet-500/40 px-2.5 py-1 text-[11px] font-semibold text-violet-200 hover:bg-violet-600 hover:text-white disabled:opacity-50"
                  >
                    <Download className="h-3 w-3" />
                    <span>Download MP4</span>
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      )}
    </section>
  );
}
