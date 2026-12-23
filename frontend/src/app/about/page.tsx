import type { Metadata } from "next";
import type { ComponentType } from "react";

import { CtaBanner, PageHero, PageShell } from "@/components/page-shell";
import { BoltIcon, ClockIcon, DevicesIcon, FileIcon, LockIcon, ShieldIcon, TextIcon, UserOffIcon } from "@/components/icons";
import { SITE_URL, jsonLd } from "@/lib/site";

const DESCRIPTION =
  "PasteRoom is a free, browser-based clipboard for moving text, code, links and files between your devices through temporary rooms. No account, and everything auto-deletes.";

export const metadata: Metadata = {
  title: "About",
  description: DESCRIPTION,
  alternates: { canonical: "/about" },
  openGraph: { url: "/about", title: "About PasteRoom", description: DESCRIPTION },
  twitter: { title: "About PasteRoom", description: DESCRIPTION },
};

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "AboutPage",
      "@id": `${SITE_URL}/about#page`,
      url: `${SITE_URL}/about`,
      name: "About PasteRoom",
      description: DESCRIPTION,
      isPartOf: { "@id": `${SITE_URL}/#website` },
      about: { "@id": `${SITE_URL}/#app` },
    },
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "Home", item: `${SITE_URL}/` },
        { "@type": "ListItem", position: 2, name: "About", item: `${SITE_URL}/about` },
      ],
    },
  ],
};

const STATS = [
  ["100 MB", "Per File"],
  ["12 h", "Longest Room"],
  ["0", "Accounts Needed"],
  ["Any", "Device or Browser"],
] as const;

type Feature = { icon: ComponentType<{ className?: string }>; title: string; text: string; wide?: boolean };

const FEATURES: Feature[] = [
  {
    icon: TextIcon,
    title: "Text, Code and Links",
    text: "Paste a note, a URL or a block of code on one device and copy it on another with one click. Code keeps its spacing.",
    wide: true,
  },
  {
    icon: FileIcon,
    title: "Files up to 100 MB",
    text: "Drop in documents, photos or archives and download them anywhere in the room.",
  },
  {
    icon: BoltIcon,
    title: "Instant on Every Device",
    text: "New items appear on every device in the room straight away. No refreshing.",
  },
  {
    icon: LockIcon,
    title: "Optional Password",
    text: "Make a room public, or lock it so the code alone isn't enough.",
  },
  {
    icon: ClockIcon,
    title: "Gone When You're Done",
    text: "Pick an expiry from 5 minutes to 12 hours. When it runs out, everything in the room is deleted from the server.",
  },
];

const PRINCIPLES = [
  {
    icon: UserOffIcon,
    title: "No Accounts",
    text: "No sign-up, email or profile. You get a random name like “Swift Badger” for the life of a room.",
  },
  {
    icon: ClockIcon,
    title: "Temporary by Design",
    text: "Nothing is kept for later. Expired rooms and deleted items are removed for good, files included.",
  },
  {
    icon: ShieldIcon,
    title: "Honest About Security",
    text: "Everything travels over HTTPS, but it isn't end-to-end encrypted. Use a password-protected room for anything personal, and keep real secrets out.",
  },
];

const STEPS = [
  ["Create a Room", "Name it, choose how long it lives, and optionally add a password. You get a short code."],
  ["Open It Elsewhere", "Type the code on your phone, tablet or another computer, or open the share link."],
  ["Paste and Drop", "Everything you share shows up on every device in the room, ready to copy or download."],
] as const;

export default function AboutPage() {
  return (
    <PageShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(structuredData) }} />

      <PageHero
        eyebrow="About PasteRoom"
        title={
          <>
            The Shortest Path Between
            <br className="hidden sm:block" /> <span className="text-accent">Your Devices.</span>
          </>
        }
      >
        PasteRoom is a free, browser-based clipboard. Move a snippet from your laptop to your phone, send a
        link to a tablet, or pass a file to the computer next to you, without emailing it to yourself.
      </PageHero>

      {/* Key numbers */}
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-4">
        {STATS.map(([value, label]) => (
          <div key={label} className="flex flex-col-reverse items-center gap-1 bg-surface px-4 py-6 text-center">
            <dt className="text-xs font-medium uppercase tracking-wider text-muted">{label}</dt>
            <dd className="font-display text-3xl font-extrabold tracking-tight text-accent-text sm:text-4xl">
              {value}
            </dd>
          </div>
        ))}
      </dl>

      {/* What it does */}
      <section aria-labelledby="features-heading" className="pt-20 sm:pt-28">
        <SectionHeading id="features-heading" eyebrow="What It Does" title="Everything You Need, Nothing You Don't" />
        <ul className="mt-10 grid gap-4 sm:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, text, wide }) => (
            <li
              key={title}
              className={`group relative overflow-hidden rounded-2xl border border-line bg-surface p-6 transition duration-200 hover:-translate-y-0.5 hover:border-accent/40 hover:shadow-lg hover:shadow-accent/10 ${
                wide ? "sm:col-span-2" : ""
              }`}
            >
              <div
                aria-hidden="true"
                className="absolute -right-10 -top-10 size-32 rounded-full bg-accent/10 opacity-0 blur-2xl transition-opacity duration-300 group-hover:opacity-100"
              />
              <span className="grid size-11 place-items-center rounded-xl bg-accent/10 text-accent-text">
                <Icon className="size-5" />
              </span>
              <h3 className="mt-5 font-display text-xl font-bold tracking-tight">{title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted">{text}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* How it works */}
      <section aria-labelledby="steps-heading" className="pt-20 sm:pt-28">
        <SectionHeading id="steps-heading" eyebrow="How It Works" title="Three Steps, About Ten Seconds" />
        <ol className="relative mt-12 grid gap-10 sm:grid-cols-3 sm:gap-6">
          {/* The line that joins the step numbers on wide screens. */}
          <div
            aria-hidden="true"
            className="absolute left-[16.6%] right-[16.6%] top-6 hidden h-px bg-gradient-to-r from-accent/0 via-accent/50 to-accent/0 sm:block"
          />
          {STEPS.map(([title, text], i) => (
            <li key={title} className="relative flex flex-col items-center text-center">
              <span className="grid size-12 place-items-center rounded-full bg-accent font-display text-lg font-bold text-accent-ink shadow-lg shadow-accent/30 ring-8 ring-paper">
                {i + 1}
              </span>
              <h3 className="mt-5 font-display text-lg font-bold">{title}</h3>
              <p className="mt-2 max-w-xs text-sm leading-6 text-muted">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Principles */}
      <section aria-labelledby="principles-heading" className="pt-20 sm:pt-28">
        <SectionHeading id="principles-heading" eyebrow="What We Believe" title="Built to Forget" />
        <div className="mt-10 grid gap-4 sm:grid-cols-3">
          {PRINCIPLES.map(({ icon: Icon, title, text }) => (
            <article key={title} className="rounded-2xl border border-line bg-gradient-to-b from-surface to-paper p-6">
              <Icon className="size-6 text-accent-text" />
              <h3 className="mt-4 font-display text-lg font-bold">{title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted">{text}</p>
            </article>
          ))}
        </div>
        <p className="mt-8 flex items-center justify-center gap-2 text-sm text-muted">
          <DevicesIcon className="size-4" />
          Works in any modern browser on Windows, macOS, Linux, Android and iOS. Nothing to install.
        </p>
      </section>

      <CtaBanner
        title="Ready to Move Something?"
        text="Create a room in a couple of seconds and open it on your next device."
      />
    </PageShell>
  );
}

function SectionHeading({ id, eyebrow, title }: { id: string; eyebrow: string; title: string }) {
  return (
    <div className="text-center">
      <p className="text-sm font-semibold uppercase tracking-[0.14em] text-accent-text">{eyebrow}</p>
      <h2 id={id} className="mt-3 font-display text-3xl font-bold tracking-tight sm:text-4xl">
        {title}
      </h2>
    </div>
  );
}
