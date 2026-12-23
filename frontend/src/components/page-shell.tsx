import Link from "next/link";
import type { ReactNode } from "react";

import { ArrowRightIcon } from "./icons";
import { Logo } from "./logo";
import { SiteFooter } from "./site-footer";
import { ThemeToggle } from "./theme-toggle";

/** Layout for the content pages (About, FAQs): same header and footer as the home screen. */
export function PageShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-1 flex-col">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-5 py-5">
        <Link href="/" aria-label="PasteRoom home">
          <Logo />
        </Link>
        <ThemeToggle />
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-5">{children}</main>
      <SiteFooter />
    </div>
  );
}

/** Big centred heading with a soft accent glow behind it. */
export function PageHero({ eyebrow, title, children }: { eyebrow: string; title: ReactNode; children: ReactNode }) {
  return (
    <section className="relative isolate py-16 text-center sm:py-24">
      <div
        aria-hidden="true"
        className="absolute inset-x-0 top-0 -z-10 mx-auto h-72 max-w-2xl rounded-full bg-accent/20 blur-3xl dark:bg-accent/15"
      />
      <p className="mx-auto inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3.5 py-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-accent-text">
        <span className="size-1.5 rounded-full bg-accent" />
        {eyebrow}
      </p>
      <h1 className="mx-auto mt-6 max-w-3xl font-display text-[clamp(2.25rem,8vw,3.75rem)] font-extrabold leading-[1.08] tracking-tight">
        {title}
      </h1>
      <p className="mx-auto mt-6 max-w-2xl text-lg leading-8 text-muted">{children}</p>
    </section>
  );
}

/** Closing call to action that sends people back to the app. */
export function CtaBanner({ title, text }: { title: string; text: string }) {
  return (
    <section className="relative isolate my-16 overflow-hidden rounded-3xl bg-accent px-6 py-12 text-center text-accent-ink shadow-xl shadow-accent/25 sm:my-24 sm:px-12 sm:py-16">
      {/* Light dot grid and two glows, drawn in CSS so nothing extra loads. */}
      <div
        aria-hidden="true"
        className="absolute inset-0 -z-10 bg-[radial-gradient(rgb(255_255_255/0.18)_1px,transparent_1px)] bg-[size:20px_20px]"
      />
      <div aria-hidden="true" className="absolute -left-24 -top-24 -z-10 size-72 rounded-full bg-white/20 blur-3xl" />
      <div aria-hidden="true" className="absolute -bottom-32 -right-16 -z-10 size-80 rounded-full bg-indigo-400/40 blur-3xl" />
      <h2 className="mx-auto max-w-2xl font-display text-3xl font-extrabold tracking-tight sm:text-4xl">{title}</h2>
      <p className="mx-auto mt-4 max-w-xl text-accent-ink/85">{text}</p>
      <Link
        href="/"
        className="group mt-8 inline-flex items-center gap-2 rounded-full bg-white px-6 py-3 text-sm font-semibold text-[#1d4ed8] shadow-lg transition hover:brightness-95 active:scale-[0.98]"
      >
        Open PasteRoom
        <ArrowRightIcon className="size-4 transition-transform group-hover:translate-x-0.5" />
      </Link>
    </section>
  );
}
