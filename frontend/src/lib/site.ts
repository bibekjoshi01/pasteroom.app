/** Site-wide facts shared by the pages, their metadata and structured data. */

export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL ?? "https://pasteroom.app").replace(/\/$/, "");

/** The pages linked from the footer. */
export const SITE_LINKS = [
  { href: "/", label: "Home" },
  { href: "/about", label: "About" },
  { href: "/faq", label: "FAQs" },
  { href: "/privacy", label: "Privacy" },
  { href: "/terms", label: "Terms" },
] as const;

/** Where people reach the operator about privacy, abuse and the terms. Set it before going live. */
export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL?.trim() || null;

/** Shown as "Last updated" on the Privacy Policy and Terms. Change it whenever either changes. */
export const LEGAL_UPDATED = "2026-12-23";

export type Faq = { question: string; answer: string };

export const FAQ_GROUPS: { title: string; faqs: Faq[] }[] = [
  {
    title: "Getting Started",
    faqs: [
      {
        question: "How do I share text between my devices?",
        answer:
          "Create a PasteRoom and open it on your other device with the room code or share link. Paste text, code, or a link into the room to make it available there.",
      },
      {
        question: "Is PasteRoom free, and do I need an account?",
        answer:
          "PasteRoom is free to use and needs no account or sign-up. Create or join a room with its short code.",
      },
      {
        question: "Does it work on phones and tablets?",
        answer:
          "Yes. PasteRoom runs in any modern browser on Windows, macOS, Linux, Android, and iOS, so there is nothing to install.",
      },
    ],
  },
  {
    title: "Files and Rooms",
    faqs: [
      {
        question: "Can I transfer files with PasteRoom?",
        answer:
          "Yes. You can upload files up to 100 MB to a room, then download them on any other device that has joined that room.",
      },
      {
        question: "How long do rooms and shared items stay available?",
        answer:
          "Rooms are temporary and expire automatically. You can choose an expiry from 5 minutes up to 12 hours when creating a room. When a room expires, its text and files are deleted.",
      },
      {
        question: "Do new items show up on my other devices right away?",
        answer:
          "Yes. Everything shared in a room appears on every device in it within a moment, with no need to refresh the page.",
      },
    ],
  },
  {
    title: "Privacy and Security",
    faqs: [
      {
        question: "Can I protect a room with a password?",
        answer:
          "Yes. A room can be public, so anyone with the code can join, or password-protected, so the code alone is not enough.",
      },
      {
        question: "Can I delete something I shared?",
        answer:
          "Yes. You can delete your own items, and the person who created the room can delete any item in it. Deleting removes it from every device and from the server for good.",
      },
      {
        question: "Is my content private?",
        answer:
          "Content travels over an encrypted HTTPS connection and is deleted when the room expires. It is not end-to-end encrypted, so avoid sharing passwords or other highly sensitive data, and use a password-protected room for anything personal.",
      },
    ],
  },
];

export const FAQS: Faq[] = FAQ_GROUPS.flatMap((group) => group.faqs);

/** JSON-LD for a <script type="application/ld+json">, safe to inline in HTML. */
export function jsonLd(data: unknown): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
