import type { MetadataRoute } from "next";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/contact", "/privacy", "/terms", "/refund"],
        disallow: [
          "/admin",
          "/dashboard",
          "/api/",
          "/forgot-password",
          "/reset-password",
        ],
      },
    ],
    sitemap: "https://trelonlabs.com/sitemap.xml",
    host: "https://trelonlabs.com",
  };
}
