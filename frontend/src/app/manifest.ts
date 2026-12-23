import type { MetadataRoute } from "next";

/** Lets phones "Add to Home Screen" with a proper name, icon and colors. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "PasteRoom",
    short_name: "PasteRoom",
    description: "Share text, code and files across your devices in seconds. No sign-up.",
    start_url: "/",
    display: "standalone",
    background_color: "#f6f7f9",
    theme_color: "#2563eb",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      // Full-bleed square: Android crops it to its own shape (circle, squircle...).
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
