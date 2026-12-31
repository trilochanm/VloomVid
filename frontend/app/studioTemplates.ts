import type { MotionCurve } from "../components/MotionPreview";

export type TemplateCategory =
  | "All"
  | "Video Ads"
  | "Image & Brand"
  | "Audio & Voice"
  | "Avatar & UGC";

export type StudioTemplateMode =
  | "text-to-video"
  | "image-to-video"
  | "image-gen"
  | "audio-gen"
  | "avatar-video";

export interface StudioTemplate {
  id: string;
  title: string;
  subtitle: string;
  category: Exclude<TemplateCategory, "All">;
  mode: StudioTemplateMode;
  modeBadge: "Video" | "Image" | "Audio" | "Avatar";
  aspectRatio: string;
  formatLabel: string;
  image: string;
  video?: string;
  motionCurve: MotionCurve;
  defaultBrand: string;
  buildPrompt: (brand: string) => string;
}

export const TEMPLATE_CATEGORIES: TemplateCategory[] = [
  "All",
  "Video Ads",
  "Image & Brand",
  "Audio & Voice",
  "Avatar & UGC",
];

export const STUDIO_TEMPLATES: StudioTemplate[] = [
  // --- VIDEO ADS ---
  {
    id: "d2c-skincare-reveal",
    title: "Luxury Skincare Serum Reveal",
    subtitle: "9:16 D2C product commercial with golden light & water droplets",
    category: "Video Ads",
    mode: "text-to-video",
    modeBadge: "Video",
    aspectRatio: "9:16",
    formatLabel: "9:16 • 5s Reel",
    image:
      "https://images.unsplash.com/photo-1620916566398-39f1143ab7be?auto=format&fit=crop&w=700&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-waves-in-the-water-1164-large.mp4",
    motionCurve: "dolly-in",
    defaultBrand: "VedaGlow Botanical Serum",
    buildPrompt: (brand) =>
      `Cinematic 4K commercial reveal of ${brand} in a frosted amber glass dropper bottle resting on wet travertine marble, warm golden morning sunbeams, micro water droplets glistening, slow macro push-in camera, ultra-crisp luxury beauty advertising.`,
  },
  {
    id: "smartwatch-360-launch",
    title: "Tech Gadget 360° Launch",
    subtitle: "High-impact orbital reveal for wearables & consumer tech",
    category: "Video Ads",
    mode: "text-to-video",
    modeBadge: "Video",
    aspectRatio: "16:9",
    formatLabel: "16:9 • 5s Hero",
    image:
      "https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=700&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-abstract-neon-lights-background-animation-42777-large.mp4",
    motionCurve: "pan-right",
    defaultBrand: "AeroPulse Titanium Watch",
    buildPrompt: (brand) =>
      `Sleek 360-degree studio orbit around ${brand} floating over matte obsidian slate, crisp cobalt rim lighting, brushed titanium reflections, subtle volumetric mist, Apple-keynote commercial cinematography, 4K HDR.`,
  },
  {
    id: "artisan-cafe-reel",
    title: "Food & Cafe Slow-Mo Pour",
    subtitle: "Mouth-watering vertical hook for restaurants & D2C F&B",
    category: "Video Ads",
    mode: "text-to-video",
    modeBadge: "Video",
    aspectRatio: "9:16",
    formatLabel: "9:16 • 5s Reel",
    image:
      "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=700&q=80",
    motionCurve: "pan-left",
    defaultBrand: "RoastCraft Cold Brew",
    buildPrompt: (brand) =>
      `Ultra-slow-motion espresso and chilled cream pouring into a crystal glass for ${brand}, rich golden crema swirling, sunlit artisan cafe table with rising steam, shallow depth of field, high-converting vertical Reels cinematography.`,
  },
  {
    id: "real-estate-drone-tour",
    title: "Luxury Real Estate Aerial",
    subtitle: "Golden-hour architectural showcase for builders & resorts",
    category: "Video Ads",
    mode: "text-to-video",
    modeBadge: "Video",
    aspectRatio: "16:9",
    formatLabel: "16:9 • 5s Cinema",
    image:
      "https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?auto=format&fit=crop&w=700&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-daytime-city-traffic-aerial-view-56-large.mp4",
    motionCurve: "pan-right",
    defaultBrand: "Skyline Villa Residences",
    buildPrompt: (brand) =>
      `Smooth cinematic drone glide approaching ${brand}, modern glass architectural villa with infinity pool reflecting warm sunset sky, palm silhouettes, architectural digest commercial grading, 4K 24fps.`,
  },

  // --- IMAGE & BRAND ---
  {
    id: "ecommerce-marble-packshot",
    title: "E-Commerce Studio Packshot",
    subtitle: "Clean 1:1 marketplace hero image on sculpted stone podium",
    category: "Image & Brand",
    mode: "image-gen",
    modeBadge: "Image",
    aspectRatio: "1:1",
    formatLabel: "1:1 • Packshot",
    image:
      "https://images.unsplash.com/photo-1585386959984-a4155224a1ad?auto=format&fit=crop&w=700&q=80",
    motionCurve: "dolly-in",
    defaultBrand: "Luxe Botanical Perfume",
    buildPrompt: (brand) =>
      `Commercial studio product photography of ${brand} centered on a sculpted beige travertine podium, soft diffused studio softbox lighting, gentle natural shadow, clean minimalist backdrop, ultra-sharp 8K advertising packshot.`,
  },
  {
    id: "minimalist-brand-logo",
    title: "Minimalist Brand Logo & Mark",
    subtitle: "Clean geometric vector identity for startups & creators",
    category: "Image & Brand",
    mode: "image-gen",
    modeBadge: "Image",
    aspectRatio: "1:1",
    formatLabel: "1:1 • Vector",
    image:
      "https://images.unsplash.com/photo-1626785774573-4b799315345d?auto=format&fit=crop&w=700&q=80",
    motionCurve: "pan-left",
    defaultBrand: "NovaFlow AI",
    buildPrompt: (brand) =>
      `Minimalist modern geometric vector brand logo mark for ${brand}, clean cobalt blue and indigo gradient emblem on pure matte white background, balanced negative space, flat Swiss graphic design presentation, crisp edges.`,
  },
  {
    id: "youtube-high-ctr-thumbnail",
    title: "High-CTR YouTube Thumbnail",
    subtitle: "16:9 dramatic studio frame built to stop the scroll",
    category: "Image & Brand",
    mode: "image-gen",
    modeBadge: "Image",
    aspectRatio: "16:9",
    formatLabel: "16:9 • Thumbnail",
    image:
      "https://images.unsplash.com/photo-1535016120720-40c646be5580?auto=format&fit=crop&w=700&q=80",
    motionCurve: "pan-right",
    defaultBrand: "AI Creator Studio",
    buildPrompt: (brand) =>
      `High-contrast YouTube thumbnail background for ${brand}, dramatic futuristic desk setup with glowing cyan and indigo holographic screens, strong rule-of-thirds composition with clean space for bold headline text, crisp 8K editorial lighting.`,
  },
  {
    id: "festive-sale-poster",
    title: "Festive Campaign Poster",
    subtitle: "3:4 luxury Indian festival & seasonal sale graphic",
    category: "Image & Brand",
    mode: "image-gen",
    modeBadge: "Image",
    aspectRatio: "3:4",
    formatLabel: "3:4 • Poster",
    image:
      "https://images.unsplash.com/photo-1513151233558-d860c5398176?auto=format&fit=crop&w=700&q=80",
    motionCurve: "dolly-in",
    defaultBrand: "Royal Festive Collection",
    buildPrompt: (brand) =>
      `Editorial luxury festive campaign poster for ${brand}, glowing warm golden bokeh, silk drapery and refined metallic gold accents, clean center composition for promotional offer typography, modern Indian luxury branding.`,
  },

  // --- AUDIO & VOICE ---
  {
    id: "festive-brand-jingle",
    title: "Upbeat Festive Brand Jingle",
    subtitle: "Joyful celebration soundtrack for Reels, ads & greetings",
    category: "Audio & Voice",
    mode: "audio-gen",
    modeBadge: "Audio",
    aspectRatio: "1:1",
    formatLabel: "Audio • 30s Music",
    image:
      "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?auto=format&fit=crop&w=700&q=80",
    motionCurve: "pan-right",
    defaultBrand: "TRELON Studio",
    buildPrompt: (brand) =>
      `Uplifting celebratory commercial jingle for ${brand}, sparkling synth chimes, warm acoustic guitar, energetic modern percussion with subtle festive Indian rhythm, bright optimistic mood, 120 BPM, broadcast-ready stereo mix.`,
  },
  {
    id: "hindi-commercial-voiceover",
    title: "Hindi Ad Voiceover Script",
    subtitle: "Warm, trustworthy Indian voice narration for D2C ads",
    category: "Audio & Voice",
    mode: "audio-gen",
    modeBadge: "Audio",
    aspectRatio: "1:1",
    formatLabel: "Audio • Hindi VO",
    image:
      "https://images.unsplash.com/photo-1590602847861-f357a9332bbc?auto=format&fit=crop&w=700&q=80",
    motionCurve: "dolly-in",
    defaultBrand: "VedaGlow",
    buildPrompt: (brand) =>
      `नमस्कार! ${brand} के साथ हर दिन को बनाएं और भी खास। बेहतरीन क्वालिटी और आधुनिक डिज़ाइन का परफेक्ट संगम — आज ही अनुभव करें और फर्क खुद महसूस करें।`,
  },
  {
    id: "odia-corporate-greeting-vo",
    title: "Odia Corporate Greeting Voice",
    subtitle: "Authentic regional Odia voiceover for clients & festivals",
    category: "Audio & Voice",
    mode: "audio-gen",
    modeBadge: "Audio",
    aspectRatio: "1:1",
    formatLabel: "Audio • Odia VO",
    image:
      "https://images.unsplash.com/photo-1478737270239-2f02b77fc618?auto=format&fit=crop&w=700&q=80",
    motionCurve: "pan-left",
    defaultBrand: "ଆମ ପରିବାର",
    buildPrompt: (brand) =>
      `ନମସ୍କାର! ${brand} ପକ୍ଷରୁ ଆପଣ ଏବଂ ଆପଣଙ୍କ ପରିବାରକୁ ହାର୍ଦ୍ଦିକ ଶୁଭେଚ୍ଛା ଓ ଅଭିନନ୍ଦନ। ଆଗାମୀ ଦିନଗୁଡ଼ିକ ଆପଣଙ୍କ ପାଇଁ ସୁଖ, ଶାନ୍ତି ଓ ସମୃଦ୍ଧି ନେଇ ଆସୁ।`,
  },
  {
    id: "podcast-intro-anthem",
    title: "Modern Podcast Intro Beat",
    subtitle: "Crisp lo-fi & tech synth intro bed for YouTube & podcasts",
    category: "Audio & Voice",
    mode: "audio-gen",
    modeBadge: "Audio",
    aspectRatio: "1:1",
    formatLabel: "Audio • Intro",
    image:
      "https://images.unsplash.com/photo-1598488035139-bdbb2231ce04?auto=format&fit=crop&w=700&q=80",
    motionCurve: "pan-right",
    defaultBrand: "Creator Cast",
    buildPrompt: (brand) =>
      `Clean modern tech podcast intro music for ${brand}, warm analog synth pads, crisp punchy electronic drums, subtle melodic bassline, confident forward-moving energy, 108 BPM, smooth fade-out tail.`,
  },

  // --- AVATAR & UGC ---
  {
    id: "founder-launch-pitch",
    title: "Founder Product Launch Pitch",
    subtitle: "Executive spokesperson script ready for lip-synced avatar",
    category: "Avatar & UGC",
    mode: "avatar-video",
    modeBadge: "Avatar",
    aspectRatio: "9:16",
    formatLabel: "Avatar • Pitch",
    image:
      "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?auto=format&fit=crop&w=700&q=80",
    motionCurve: "dolly-in",
    defaultBrand: "TRELON Studio",
    buildPrompt: (brand) =>
      `Hi everyone, we just launched ${brand} to help teams create studio-grade visuals in minutes instead of weeks. No complex editing, no agency delays — just your idea brought to life instantly. Try it free today!`,
  },
  {
    id: "ugc-customer-review",
    title: "UGC Customer Testimonial",
    subtitle: "Natural, high-trust social proof ad for Instagram & Meta",
    category: "Avatar & UGC",
    mode: "avatar-video",
    modeBadge: "Avatar",
    aspectRatio: "9:16",
    formatLabel: "Avatar • UGC",
    image:
      "https://images.unsplash.com/photo-1517841905240-472988babdf9?auto=format&fit=crop&w=700&q=80",
    motionCurve: "pan-left",
    defaultBrand: "VedaGlow Serum",
    buildPrompt: (brand) =>
      `Honestly, I was skeptical at first, but after using ${brand} for just one week, the difference is unreal. It's effortless, lightweight, and actually delivers what it promises. If you've been waiting to try it, this is your sign!`,
  },
  {
    id: "course-explainer-host",
    title: "Course & SaaS Explainer Host",
    subtitle: "Clear onboarding & tutorial presenter script",
    category: "Avatar & UGC",
    mode: "avatar-video",
    modeBadge: "Avatar",
    aspectRatio: "16:9",
    formatLabel: "Avatar • 16:9",
    image:
      "https://images.unsplash.com/photo-1560250097-0b93528c311a?auto=format&fit=crop&w=700&q=80",
    motionCurve: "dolly-in",
    defaultBrand: "Acme Cloud",
    buildPrompt: (brand) =>
      `Welcome to ${brand}! In the next sixty seconds, I'll show you how to automate your daily workflow in three simple steps so your team can focus on what matters most. Let's jump right in.`,
  },
  {
    id: "multilingual-festival-avatar",
    title: "Festive Client Greeting Host",
    subtitle: "Warm executive holiday wish for WhatsApp & LinkedIn",
    category: "Avatar & UGC",
    mode: "avatar-video",
    modeBadge: "Avatar",
    aspectRatio: "9:16",
    formatLabel: "Avatar • Greeting",
    image:
      "https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=700&q=80",
    motionCurve: "pan-right",
    defaultBrand: "TRELON Labs",
    buildPrompt: (brand) =>
      `Warmest wishes from everyone at ${brand}! Thank you for your trust and partnership throughout the year. Wishing you, your team, and your family joy, health, and extraordinary success in the year ahead.`,
  },
];

export function buildTemplatePrompt(
  template: StudioTemplate,
  customBrand: string,
): string {
  const name = customBrand.trim() || template.defaultBrand;
  return template.buildPrompt(name);
}

export type RecentCreationCategory = "Videos" | "Images" | "Audio" | "Avatar";

export interface RecentCreationSample {
  id: string;
  category: RecentCreationCategory;
  badge: string;
  title: string;
  meta: string;
  duration?: string;
  mode: StudioTemplateMode;
  aspectRatio: string;
  motionCurve: MotionCurve;
  image: string;
  video?: string;
  prompt: string;
  featuredInAll?: boolean;
}

export const RECENT_CREATION_SAMPLES: RecentCreationSample[] = [
  // --- VIDEOS ---
  {
    id: "rc-video-d2c",
    category: "Videos",
    badge: "D2C Product Ad",
    title: "Luxury Skincare Serum Reveal",
    meta: "9:16 • 5s Video",
    duration: "0:05",
    mode: "image-to-video",
    aspectRatio: "9:16",
    motionCurve: "dolly-in",
    image:
      "https://images.unsplash.com/photo-1620916566398-39f1143ab7be?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-waves-in-the-water-1164-large.mp4",
    prompt:
      "Cinematic studio shot of a luxury skincare serum bottle on wet marble with golden morning sunlight, slow camera push-in, crisp droplets",
    featuredInAll: true,
  },
  {
    id: "rc-video-festive",
    category: "Videos",
    badge: "Festive Promo",
    title: "Diwali & New Year Gift Hamper",
    meta: "9:16 • 6s Video",
    duration: "0:06",
    mode: "text-to-video",
    aspectRatio: "9:16",
    motionCurve: "pan-left",
    image:
      "https://images.unsplash.com/photo-1513151233558-d860c5398176?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-hands-holding-sparklers-in-a-celebration-43093-large.mp4",
    prompt:
      "Vibrant Indian festive promo: glowing brass diyas and golden sparkles floating gently around a luxury festive gift box, warm commercial bokeh",
    featuredInAll: true,
  },
  {
    id: "rc-video-cafe",
    category: "Videos",
    badge: "Reels Hook",
    title: "Artisan Cafe Coffee Pour",
    meta: "9:16 • 5s Video",
    duration: "0:05",
    mode: "text-to-video",
    aspectRatio: "9:16",
    motionCurve: "pan-right",
    image:
      "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-pouring-coffee-into-a-cup-in-slow-motion-41871-large.mp4",
    prompt:
      "Dynamic vertical Reels hook: slow-motion espresso pour into crystal glass with rising steam, warm sunlit cafe table, ultra-crisp commercial food videography",
  },
  {
    id: "rc-video-watch",
    category: "Videos",
    badge: "Tech Launch",
    title: "Titanium Smartwatch 360°",
    meta: "16:9 • 5s Video",
    duration: "0:05",
    mode: "text-to-video",
    aspectRatio: "16:9",
    motionCurve: "dolly-in",
    image:
      "https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=600&q=80",
    video:
      "https://assets.mixkit.co/videos/preview/mixkit-abstract-neon-lights-background-animation-42777-large.mp4",
    prompt:
      "Sleek 360-degree studio orbit around a brushed titanium smartwatch on dark obsidian slate, cobalt rim light, 4K keynote commercial reveal",
  },

  // --- IMAGES ---
  {
    id: "rc-image-packshot",
    category: "Images",
    badge: "Product Shot",
    title: "Perfume on Marble Podium",
    meta: "1:1 • Studio Image",
    mode: "image-gen",
    aspectRatio: "1:1",
    motionCurve: "dolly-in",
    image:
      "https://images.unsplash.com/photo-1585386959984-a4155224a1ad?auto=format&fit=crop&w=600&q=80",
    prompt:
      "Commercial studio product photography of a luxury glass perfume bottle on sculpted beige travertine stone, soft diffused softbox lighting, 8K packshot",
    featuredInAll: true,
  },
  {
    id: "rc-image-logo",
    category: "Images",
    badge: "Logo & Brand",
    title: "Minimalist Geometric Mark",
    meta: "1:1 • Vector Style",
    mode: "image-gen",
    aspectRatio: "1:1",
    motionCurve: "pan-left",
    image:
      "https://images.unsplash.com/photo-1626785774573-4b799315345d?auto=format&fit=crop&w=600&q=80",
    prompt:
      "Minimalist geometric vector brand logo mark with cobalt blue and indigo gradient on clean matte white backdrop, Swiss design identity",
    featuredInAll: true,
  },
  {
    id: "rc-image-thumbnail",
    category: "Images",
    badge: "YouTube Thumb",
    title: "Futuristic Creator Desk",
    meta: "16:9 • Thumbnail",
    mode: "image-gen",
    aspectRatio: "16:9",
    motionCurve: "pan-right",
    image:
      "https://images.unsplash.com/photo-1535016120720-40c646be5580?auto=format&fit=crop&w=600&q=80",
    prompt:
      "High-contrast YouTube thumbnail background of a sleek futuristic creator studio with glowing holographic screens and dramatic rim light",
  },
  {
    id: "rc-image-poster",
    category: "Images",
    badge: "Brand Poster",
    title: "Luxury Roastery Editorial",
    meta: "3:4 • Poster",
    mode: "image-gen",
    aspectRatio: "3:4",
    motionCurve: "dolly-in",
    image:
      "https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=600&q=80",
    prompt:
      "Minimalist luxury coffee roastery campaign poster with warm gold foil accents on matte obsidian background, clean editorial typography layout",
  },

  // --- AUDIO ---
  {
    id: "rc-audio-jingle",
    category: "Audio",
    badge: "Music & Jingle",
    title: "Festive Brand Anthem",
    meta: "30s • 120 BPM",
    mode: "audio-gen",
    aspectRatio: "1:1",
    motionCurve: "pan-right",
    image:
      "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?auto=format&fit=crop&w=600&q=80",
    prompt:
      "Uplifting festive brand celebration jingle with sparkling synth chimes, warm acoustic guitar, energetic modern drums, joyful commercial mood, 120 BPM",
    featuredInAll: true,
  },
  {
    id: "rc-audio-hindi",
    category: "Audio",
    badge: "Hindi Voiceover",
    title: "D2C Commercial Narration",
    meta: "Hindi • Indian VO",
    mode: "audio-gen",
    aspectRatio: "1:1",
    motionCurve: "dolly-in",
    image:
      "https://images.unsplash.com/photo-1590602847861-f357a9332bbc?auto=format&fit=crop&w=600&q=80",
    prompt:
      "नमस्कार! आधुनिक डिज़ाइन और बेहतरीन क्वालिटी का परफेक्ट संगम — आज ही अनुभव करें और अपने हर दिन को बनाएं और भी खास।",
  },
  {
    id: "rc-audio-odia",
    category: "Audio",
    badge: "Odia Voiceover",
    title: "Regional Corporate Wish",
    meta: "Odia • Indian VO",
    mode: "audio-gen",
    aspectRatio: "1:1",
    motionCurve: "pan-left",
    image:
      "https://images.unsplash.com/photo-1478737270239-2f02b77fc618?auto=format&fit=crop&w=600&q=80",
    prompt:
      "ନମସ୍କାର! ଆମ ପରିବାର ପକ୍ଷରୁ ଆପଣଙ୍କୁ ହାର୍ଦ୍ଦିକ ଶୁଭେଚ୍ଛା ଓ ଅଭିନନ୍ଦନ। ଆଗାମୀ ଦିନଗୁଡ଼ିକ ଆପଣଙ୍କ ପାଇଁ ସୁଖ ଓ ସମୃଦ୍ଧି ନେଇ ଆସୁ।",
  },
  {
    id: "rc-audio-podcast",
    category: "Audio",
    badge: "Podcast Bed",
    title: "Modern Tech Intro Beat",
    meta: "15s • 108 BPM",
    mode: "audio-gen",
    aspectRatio: "1:1",
    motionCurve: "pan-right",
    image:
      "https://images.unsplash.com/photo-1598488035139-bdbb2231ce04?auto=format&fit=crop&w=600&q=80",
    prompt:
      "Clean modern tech podcast intro beat with warm analog synth pads, crisp electronic percussion, confident forward-moving rhythm, 108 BPM",
  },

  // --- AVATAR ---
  {
    id: "rc-avatar-founder",
    category: "Avatar",
    badge: "Spokesperson",
    title: "Founder Launch Pitch",
    meta: "9:16 • AI Avatar",
    duration: "0:15",
    mode: "avatar-video",
    aspectRatio: "9:16",
    motionCurve: "dolly-in",
    image:
      "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?auto=format&fit=crop&w=600&q=80",
    video:
      "https://videos.pexels.com/video-files/5992517/5992517-hd_1920_1080_30fps.mp4",
    prompt:
      "Hi everyone! We built this to help teams produce studio-grade videos, visuals, and voiceovers in minutes instead of weeks. Try it free today!",
    featuredInAll: true,
  },
  {
    id: "rc-avatar-ugc",
    category: "Avatar",
    badge: "UGC Review",
    title: "Customer Testimonial Reel",
    meta: "9:16 • AI Avatar",
    duration: "0:12",
    mode: "avatar-video",
    aspectRatio: "9:16",
    motionCurve: "pan-left",
    image:
      "https://images.unsplash.com/photo-1517841905240-472988babdf9?auto=format&fit=crop&w=600&q=80",
    video:
      "https://videos.pexels.com/video-files/5992517/5992517-hd_1920_1080_30fps.mp4",
    prompt:
      "Honestly, after switching to this workflow for just one week, our campaign turnaround dropped from days to minutes. If you've been waiting to try it, this is your sign!",
  },
  {
    id: "rc-avatar-explainer",
    category: "Avatar",
    badge: "Explainer Host",
    title: "SaaS Onboarding Guide",
    meta: "16:9 • AI Avatar",
    duration: "0:20",
    mode: "avatar-video",
    aspectRatio: "16:9",
    motionCurve: "pan-right",
    image:
      "https://images.unsplash.com/photo-1560250097-0b93528c311a?auto=format&fit=crop&w=600&q=80",
    video:
      "https://videos.pexels.com/video-files/5992517/5992517-hd_1920_1080_30fps.mp4",
    prompt:
      "Welcome aboard! In the next sixty seconds, I'll walk you through three simple steps to launch your first automated campaign with zero friction.",
  },
];
