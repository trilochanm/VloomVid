import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  metadataBase: new URL("https://trelonlabs.com"),
  title: "TRELON — AI Video, Image, Audio & Talking Avatar Studio",
  description:
    "Create cinematic AI videos, greeting cards, Indian & Odia voiceovers, music tracks, and talking AI avatars in seconds on TRELON.",
  openGraph: {
    title: "TRELON — AI Video, Image, Audio & Talking Avatar Studio",
    description:
      "Generate AI videos, images, Indian & Odia music/voiceovers, corporate greetings, and talking avatars in one studio.",
    url: "https://trelonlabs.com",
    siteName: "TRELON",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "TRELON — AI Creative Studio",
    description:
      "Create AI videos, images, Indian & Odia audio/music, and talking avatars in seconds.",
  },
  icons: {
    icon: [{ url: "/favicon.svg", type: "image/svg+xml" }],
    shortcut: "/favicon.svg",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
