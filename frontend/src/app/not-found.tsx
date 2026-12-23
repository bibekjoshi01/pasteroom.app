import type { Metadata } from "next";
import Link from "next/link";

import { ArrowRightIcon } from "@/components/icons";
import { PageShell } from "@/components/page-shell";

export const metadata: Metadata = {
  title: "Page Not Found",
  robots: { index: false },
};

export default function NotFound() {
  return (
    <PageShell>
      <section className="flex min-h-[60svh] flex-col items-center justify-center py-16 text-center">
        <p className="font-display text-7xl font-extrabold tracking-tight text-accent sm:text-8xl">404</p>
        <h1 className="mt-4 font-display text-3xl font-bold tracking-tight sm:text-4xl">This Page Doesn&apos;t Exist</h1>
        <p className="mt-4 max-w-md text-muted">
          The link may be mistyped, or the page has moved. Rooms open from the home page with their code.
        </p>
        <Link
          href="/"
          className="group mt-8 inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-sm font-semibold text-accent-ink shadow-lg shadow-accent/25 transition hover:brightness-110 active:scale-[0.98]"
        >
          Go to PasteRoom
          <ArrowRightIcon className="size-4 transition-transform group-hover:translate-x-0.5" />
        </Link>
      </section>
    </PageShell>
  );
}
