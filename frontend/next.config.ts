import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV !== "production";
// Empty in production: the API is served by the same domain under /api, so
// 'self' covers it. Set (e.g. http://localhost:8000) when it lives elsewhere.
const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const apiOrigin = apiBase ? new URL(apiBase).origin : "";
const siteUrl = process.env.NEXT_PUBLIC_SITE_URL ?? "";

/**
 * Room tokens live in localStorage, so the policy's main job is containment:
 * even if a script ever got injected, it could only talk to this site and our API.
 * 'unsafe-inline' scripts are needed for the static homepage (theme script,
 * JSON-LD, Next's inline payload); nonces would force every request to render.
 */
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  `connect-src 'self'${apiOrigin ? ` ${apiOrigin}` : ""}${isDev ? " ws: wss:" : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  // Only when served over https: otherwise a local production build couldn't load.
  ...((apiOrigin || siteUrl).startsWith("https:") ? ["upgrade-insecure-requests"] : []),
].join("; ");

const nextConfig: NextConfig = {
  // A self-contained server in .next/standalone, so the Docker image needs no node_modules.
  output: "standalone",
  poweredByHeader: false,
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: contentSecurityPolicy },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
