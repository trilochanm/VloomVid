"use client";

import { useEffect, useRef, useState } from "react";

export type MotionCurve = "dolly-in" | "pan-right" | "pan-left";

interface MotionPreviewProps {
  /** Direct looping MP4 video URL (optional; if omitted or fails to load, plays smooth Ken Burns motion on poster). */
  videoSrc?: string;
  /** High-resolution poster / fallback image URL. */
  poster: string;
  /** Accessible alt text for the preview. */
  alt: string;
  /** Extra classes applied to the outer container (default fills parent). */
  className?: string;
  /** Camera motion curve used for the poster layer while buffering or as fallback. */
  motionCurve?: MotionCurve;
  /** If true, only plays video while pointer hovers (great for dense grids); otherwise auto-plays when visible in viewport. */
  playOnHover?: boolean;
  /** Optional subtle LIVE/MOTION pill in top-left corner when video is actively playing. */
  showMotionBadge?: boolean;
}

function curveClass(curve: MotionCurve): string {
  switch (curve) {
    case "pan-right":
      return "kb-pan-right";
    case "pan-left":
      return "kb-pan-left";
    default:
      return "kb-dolly-in";
  }
}

/**
 * Studio Motion Preview:
 * - Plays real muted looping HTML5 <video> when visible in viewport (IntersectionObserver).
 * - Cross-fades seamlessly from an animated Ken Burns poster so there is never a black flash.
 * - Falls back gracefully to smooth cinematic Ken Burns motion if a video stream is unavailable.
 */
export function MotionPreview({
  videoSrc,
  poster,
  alt,
  className = "absolute inset-0 h-full w-full",
  motionCurve = "dolly-in",
  playOnHover = false,
  showMotionBadge = false,
}: MotionPreviewProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [inView, setInView] = useState(!playOnHover);
  const [hovered, setHovered] = useState(false);
  const [videoReady, setVideoReady] = useState(false);
  const [videoFailed, setVideoFailed] = useState(false);

  // Reset video state when videoSrc changes (e.g. HeroCarousel slide switch)
  const [prevSrc, setPrevSrc] = useState(videoSrc);
  if (videoSrc !== prevSrc) {
    setPrevSrc(videoSrc);
    setVideoReady(false);
    setVideoFailed(false);
  }

  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (entry) {
          setInView(entry.isIntersecting);
        }
      },
      { rootMargin: "120px 0px", threshold: 0.1 },
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const shouldPlay = Boolean(videoSrc) && !videoFailed && inView && (!playOnHover || hovered);

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !videoSrc || videoFailed) return;

    if (shouldPlay) {
      const playPromise = video.play();
      if (playPromise !== undefined) {
        playPromise.catch(() => {
          // Autoplay may be blocked in strict browser modes; poster Ken Burns stays active
        });
      }
    } else {
      video.pause();
    }
  }, [shouldPlay, videoSrc, videoFailed]);

  return (
    <div
      ref={containerRef}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className={`overflow-hidden bg-[#09090B] ${className}`}
    >
      {/* Layer 1: Smooth Ken Burns cinematic poster (instant render + zero-failure fallback) */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={poster}
        alt={alt}
        loading="lazy"
        className={`h-full w-full object-cover will-change-transform ${curveClass(motionCurve)}`}
      />

      {/* Layer 2: Real looping HTML5 motion video cross-faded cleanly on top */}
      {videoSrc && !videoFailed && inView && (
        <video
          ref={videoRef}
          key={videoSrc}
          src={videoSrc}
          poster={poster}
          muted
          loop
          playsInline
          autoPlay={!playOnHover}
          preload="metadata"
          onCanPlay={() => setVideoReady(true)}
          onError={() => {
            setVideoFailed(true);
            setVideoReady(false);
          }}
          className={`pointer-events-none absolute inset-0 h-full w-full object-cover transition-opacity duration-500 ${
            videoReady ? "opacity-100" : "opacity-0"
          }`}
        />
      )}

      {/* Optional subtle live motion indicator */}
      {showMotionBadge && videoReady && !videoFailed && (
        <span className="pointer-events-none absolute top-2.5 left-2.5 z-10 inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-black/60 px-2 py-0.5 text-[10px] font-semibold tracking-wide text-zinc-100 backdrop-blur-md">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
          <span>MOTION</span>
        </span>
      )}
    </div>
  );
}
