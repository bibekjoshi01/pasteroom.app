import type { Metadata, Viewport } from "next";
import { Inter, Inter_Tight, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

// Display face for headings: a tighter cut of Inter.
const interTight = Inter_Tight({
  variable: "--font-inter-tight",
  subsets: ["latin"],
});

// Code, shared text and the room code.
const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
});

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "https://pasteroom.app";
const DESCRIPTION = "Share text, code and files across your devices in seconds. No sign-up, and everything deletes itself.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL), // makes the preview image URL absolute
  title: { default: "PasteRoom: Your Clipboard, On Every Device", template: "%s · PasteRoom" },
  description: DESCRIPTION,
  applicationName: "PasteRoom",
  openGraph: {
    type: "website",
    siteName: "PasteRoom",
    url: "/",
    title: "PasteRoom: Your Clipboard, On Every Device",
    description: DESCRIPTION,
  },
  twitter: { card: "summary_large_image" },
};

// Colors the browser's address bar on phones to match the page.
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f6f7f9" },
    { media: "(prefers-color-scheme: dark)", color: "#0b0f17" },
  ],
};

// Runs before the first paint so dark-theme users never see a white flash.
// Uses the saved choice if there is one, otherwise the operating system setting.
const themeScript = `(function(){try{var t=localStorage.getItem("pasteroom.theme");var d=t?t==="dark":window.matchMedia("(prefers-color-scheme: dark)").matches;if(d)document.documentElement.classList.add("dark")}catch(e){}})()`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // suppressHydrationWarning: the script above may add "dark" before React hydrates.
    <html
      lang="en"
      suppressHydrationWarning
      className={`${inter.variable} ${interTight.variable} ${jetbrainsMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
