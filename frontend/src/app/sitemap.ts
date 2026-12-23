import type { MetadataRoute } from "next";

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "https://pasteroom.app";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    {
      url: new URL("/", SITE_URL).toString(),
      changeFrequency: "weekly",
      priority: 1,
    },
    { url: new URL("/about", SITE_URL).toString(), changeFrequency: "monthly", priority: 0.6 },
    { url: new URL("/faq", SITE_URL).toString(), changeFrequency: "monthly", priority: 0.7 },
    { url: new URL("/privacy", SITE_URL).toString(), changeFrequency: "yearly", priority: 0.3 },
    { url: new URL("/terms", SITE_URL).toString(), changeFrequency: "yearly", priority: 0.3 },
  ];
}
