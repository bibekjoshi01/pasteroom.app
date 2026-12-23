import type { ReactNode } from "react";

import { CONTACT_EMAIL, LEGAL_UPDATED } from "@/lib/site";
import { PageShell } from "./page-shell";

export type LegalSection = { id: string; title: string; body: ReactNode };

const updated = new Date(`${LEGAL_UPDATED}T00:00:00Z`).toLocaleDateString("en-US", {
  year: "numeric",
  month: "long",
  day: "numeric",
  timeZone: "UTC",
});

/**
 * Layout for the Privacy Policy and Terms: a plain header, an optional summary,
 * a sticky table of contents on wide screens, and numbered sections.
 */
export function LegalPage({
  eyebrow,
  title,
  intro,
  summary,
  sections,
}: {
  eyebrow: string;
  title: string;
  intro: ReactNode;
  summary?: ReactNode;
  sections: LegalSection[];
}) {
  return (
    <PageShell>
      <header className="border-b border-line pb-10 pt-12 sm:pt-16">
        <p className="text-sm font-semibold uppercase tracking-[0.14em] text-accent-text">{eyebrow}</p>
        <h1 className="mt-3 font-display text-4xl font-extrabold tracking-tight sm:text-5xl">{title}</h1>
        <p className="mt-4 text-sm text-muted">
          Last updated <time dateTime={LEGAL_UPDATED}>{updated}</time>
        </p>
        <p className="mt-6 max-w-3xl text-base leading-7 text-muted sm:text-lg sm:leading-8">{intro}</p>
      </header>

      <div className="grid gap-12 py-12 lg:grid-cols-[14rem_1fr] lg:gap-16">
        <nav aria-label="On This Page" className="lg:sticky lg:top-8 lg:self-start">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted">On This Page</p>
          <ol className="mt-4 flex flex-col gap-1 border-l border-line text-sm">
            {sections.map(({ id, title }, i) => (
              <li key={id}>
                <a
                  href={`#${id}`}
                  className="-ml-px flex gap-2 border-l border-transparent py-1 pl-4 text-muted transition hover:border-accent hover:text-ink"
                >
                  <span className="w-5 shrink-0 text-right tabular-nums text-muted/70">{i + 1}.</span>
                  {title}
                </a>
              </li>
            ))}
          </ol>
        </nav>

        <div className="min-w-0 max-w-3xl">
          {summary && (
            <aside
              aria-label="Summary"
              className="mb-12 rounded-2xl border border-accent/25 bg-accent/5 p-6 text-[15px] leading-7"
            >
              {summary}
            </aside>
          )}

          {/* Prose styles for the section bodies, kept here rather than in every section. */}
          <div className="flex flex-col gap-12 text-[15px] leading-7 text-muted [&_a]:font-medium [&_a]:text-accent-text [&_a]:underline [&_a]:underline-offset-2 [&_li]:pl-1 [&_p+p]:mt-4 [&_p+ul]:mt-3 [&_strong]:font-semibold [&_strong]:text-ink [&_ul+p]:mt-4 [&_ul]:flex [&_ul]:list-disc [&_ul]:flex-col [&_ul]:gap-2 [&_ul]:pl-5 [&_ul]:marker:text-accent">
            {sections.map(({ id, title, body }, i) => (
              <section key={id} id={id} aria-labelledby={`${id}-heading`} className="scroll-mt-8">
                <h2 id={`${id}-heading`} className="mb-4 flex gap-3 font-display text-2xl font-bold tracking-tight text-ink">
                  <span className="text-accent-text tabular-nums">{i + 1}.</span>
                  {title}
                </h2>
                {body}
              </section>
            ))}
          </div>
        </div>
      </div>
    </PageShell>
  );
}

/** "email us at x" when an address is configured, a neutral fallback otherwise. */
export function ContactLine({ topic }: { topic: string }) {
  if (!CONTACT_EMAIL) return <>contact the operator of this site</>;
  return (
    <>
      email{" "}
      <a href={`mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(topic)}`}>{CONTACT_EMAIL}</a>
    </>
  );
}
