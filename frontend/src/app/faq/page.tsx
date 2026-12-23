import type { Metadata } from "next";

import { CtaBanner, PageHero, PageShell } from "@/components/page-shell";
import { ChevronDownIcon } from "@/components/icons";
import { FAQ_GROUPS, FAQS, SITE_URL, jsonLd } from "@/lib/site";

const DESCRIPTION =
  "Answers to common questions about PasteRoom: sharing text and files between devices, room expiry, passwords, deleting items and privacy.";

export const metadata: Metadata = {
  title: "FAQs",
  description: DESCRIPTION,
  alternates: { canonical: "/faq" },
  openGraph: { url: "/faq", title: "PasteRoom FAQs", description: DESCRIPTION },
  twitter: { title: "PasteRoom FAQs", description: DESCRIPTION },
};

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "FAQPage",
      "@id": `${SITE_URL}/faq#page`,
      url: `${SITE_URL}/faq`,
      isPartOf: { "@id": `${SITE_URL}/#website` },
      mainEntity: FAQS.map(({ question, answer }) => ({
        "@type": "Question",
        name: question,
        acceptedAnswer: { "@type": "Answer", text: answer },
      })),
    },
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "Home", item: `${SITE_URL}/` },
        { "@type": "ListItem", position: 2, name: "FAQs", item: `${SITE_URL}/faq` },
      ],
    },
  ],
};

const slug = (title: string) => title.toLowerCase().replace(/[^a-z0-9]+/g, "-");

export default function FaqPage() {
  return (
    <PageShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(structuredData) }} />

      <PageHero
        eyebrow="Questions and Answers"
        title={
          <>
            Everything You <span className="text-accent">Wanted to Ask.</span>
          </>
        }
      >
        How PasteRoom works, how long things last, and what happens to what you share.
      </PageHero>

      {/* Jump to a topic */}
      <nav aria-label="Topics" className="relative -mt-6 flex flex-wrap justify-center gap-2">
        {FAQ_GROUPS.map(({ title, faqs }) => (
          <a
            key={title}
            href={`#${slug(title)}`}
            className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-4 py-2 text-sm font-medium transition hover:border-accent/40 hover:text-accent-text"
          >
            {title}
            <span className="rounded-full bg-accent/10 px-1.5 text-xs font-semibold text-accent-text">{faqs.length}</span>
          </a>
        ))}
      </nav>

      <div className="faq mx-auto mt-14 flex max-w-3xl flex-col gap-14">
        {FAQ_GROUPS.map(({ title, faqs }, g) => (
          <section key={title} id={slug(title)} aria-labelledby={`${slug(title)}-heading`} className="scroll-mt-8">
            <h2
              id={`${slug(title)}-heading`}
              className="flex items-center gap-3 font-display text-2xl font-bold tracking-tight"
            >
              <span className="grid size-8 place-items-center rounded-lg bg-accent text-sm font-bold text-accent-ink">
                {g + 1}
              </span>
              {title}
            </h2>
            <div className="mt-5 flex flex-col gap-3">
              {faqs.map(({ question, answer }, i) => (
                <details
                  key={question}
                  open={g === 0 && i === 0}
                  className="group rounded-2xl border border-line bg-surface transition open:border-accent/40 open:shadow-lg open:shadow-accent/5 hover:border-ink/20"
                >
                  <summary className="flex list-none items-center justify-between gap-4 px-5 py-4 font-semibold [&::-webkit-details-marker]:hidden">
                    {question}
                    <span className="grid size-8 shrink-0 place-items-center rounded-full bg-paper text-muted transition group-open:rotate-180 group-open:bg-accent group-open:text-accent-ink">
                      <ChevronDownIcon />
                    </span>
                  </summary>
                  <p className="px-5 pb-5 text-[15px] leading-7 text-muted">{answer}</p>
                </details>
              ))}
            </div>
          </section>
        ))}
      </div>

      <CtaBanner
        title="Easier to Try Than to Read About"
        text="Make a room, open it on your phone, and paste something. It takes about ten seconds."
      />
    </PageShell>
  );
}
