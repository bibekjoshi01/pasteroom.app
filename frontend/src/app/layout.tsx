import type { Metadata, Viewport } from "next";
import { Red_Hat_Display, Red_Hat_Mono, Red_Hat_Text } from "next/font/google";
import "./globals.css";
import { LogoDefs } from "@/components/logo";

// Body text: Red Hat Text is drawn for reading at small sizes.
const redHatText = Red_Hat_Text({
  variable: "--font-red-hat-text",
  subsets: ["latin"],
});

// Headings: the display cut of the same family.
const redHatDisplay = Red_Hat_Display({
  variable: "--font-red-hat-display",
  subsets: ["latin"],
});

// Code, shared text and the room code.
const redHatMono = Red_Hat_Mono({
  variable: "--font-red-hat-mono",
  subsets: ["latin"],
});

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "https://pasteroom.app";
const DESCRIPTION =
  "A free online clipboard for sharing text, code, links, and files between your devices. Create a temporary room, open it anywhere, and everything auto-deletes.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL), // makes the preview image URL absolute
  title: { default: "PasteRoom – Share Text, Code & Files Between Devices", template: "%s · PasteRoom" },
  description: DESCRIPTION,
  applicationName: "PasteRoom",
  category: "utilities",
  alternates: { canonical: "/" },
  robots: {
    index: true,
    follow: true,
    googleBot: { index: true, follow: true, "max-image-preview": "large", "max-snippet": -1 },
  },
  openGraph: {
    type: "website",
    siteName: "PasteRoom",
    url: "/",
    title: "PasteRoom – Share Text, Code & Files Between Devices",
    description: DESCRIPTION,
  },
  twitter: {
    card: "summary_large_image",
    title: "PasteRoom – Share Text, Code & Files Between Devices",
    description: DESCRIPTION,
  },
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
const themeScript = `(function(){try{var t=localStorage.getItem("pasteroom.theme");var d=t?t==="dark":window.matchMedia("(prefers-color-scheme: dark)").matches;if(d)document.documentElement.classList.add("dark")}catch(e){}try{var n=Date.now(),c=new URLSearchParams(location.search).get("room"),s=JSON.parse(sessionStorage.getItem("pasteroom.session")||"null"),r=JSON.parse(localStorage.getItem("pasteroom.rooms")||"{}")||{};c=c&&c.toLowerCase().replace(/\\s/g,"");var k=c&&r[c]&&r[c].session;if((s&&s.room&&s.room.expiresAt>n&&(!c||s.room.code===c))||(k&&k.room&&k.room.expiresAt>n))document.documentElement.setAttribute("data-restoring","")}catch(e){}})()`;

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    // suppressHydrationWarning: the script above may add "dark" before React hydrates.
    <html
      lang="en"
      suppressHydrationWarning
      className={`${redHatText.variable} ${redHatDisplay.variable} ${redHatMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-full flex flex-col">
        <LogoDefs />
        {children}
      </body>
    </html>
  );
}
