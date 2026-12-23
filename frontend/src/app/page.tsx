import ShareApp from "@/components/share-app";

const siteUrl = (process.env.NEXT_PUBLIC_SITE_URL ?? "https://pasteroom.app").replace(/\/$/, "");

const DESCRIPTION =
  "A free online clipboard for sharing text, code, links, and files between devices through temporary rooms.";

const faqs = [
  {
    question: "How do I share text between my devices?",
    answer:
      "Create a PasteRoom and open it on your other device with the room code or share link. Paste text, code, or a link into the room to make it available there.",
  },
  {
    question: "Can I transfer files with PasteRoom?",
    answer:
      "Yes. You can upload files up to 100 MB to a room, then download them on any other device that has joined that room.",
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
  {
    question: "How long do rooms and shared items stay available?",
    answer:
      "Rooms are temporary and expire automatically. You can choose an expiry from 5 minutes up to 12 hours when creating a room. When a room expires, its text and files are deleted.",
  },
  {
    question: "Can I protect a room with a password?",
    answer:
      "Yes. A room can be public, so anyone with the code can join, or password-protected, so the code alone is not enough.",
  },
  {
    question: "Is my content private?",
    answer:
      "Content travels over an encrypted HTTPS connection and is deleted when the room expires. It is not end-to-end encrypted, so avoid sharing passwords or other highly sensitive data, and use a password-protected room for anything personal.",
  },
];

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": `${siteUrl}/#organization`,
      name: "PasteRoom",
      url: `${siteUrl}/`,
      logo: {
        "@type": "ImageObject",
        url: `${siteUrl}/icon-512.png`,
        width: 512,
        height: 512,
      },
    },
    {
      "@type": "WebSite",
      "@id": `${siteUrl}/#website`,
      name: "PasteRoom",
      url: `${siteUrl}/`,
      description: DESCRIPTION,
      inLanguage: "en",
      publisher: { "@id": `${siteUrl}/#organization` },
    },
    {
      "@type": "WebApplication",
      "@id": `${siteUrl}/#app`,
      name: "PasteRoom",
      url: `${siteUrl}/`,
      description: DESCRIPTION,
      applicationCategory: "UtilitiesApplication",
      operatingSystem: "Any",
      browserRequirements: "Requires JavaScript and a modern web browser.",
      inLanguage: "en",
      isAccessibleForFree: true,
      image: `${siteUrl}/opengraph-image.png`,
      publisher: { "@id": `${siteUrl}/#organization` },
      offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
      featureList: [
        "Share text, code, and links between devices",
        "Transfer files up to 100 MB",
        "Join rooms with a short code or link",
        "Optional password-protected rooms",
        "Automatic room and item expiry",
        "No account required",
      ],
    },
    {
      "@type": "FAQPage",
      "@id": `${siteUrl}/#faq`,
      isPartOf: { "@id": `${siteUrl}/#website` },
      mainEntity: faqs.map(({ question, answer }) => ({
        "@type": "Question",
        name: question,
        acceptedAnswer: { "@type": "Answer", text: answer },
      })),
    },
  ],
};

const features = [
  {
    title: "Text, Code, and Links",
    text: "Paste notes, URLs, or code on one device and copy them on another with one click.",
  },
  {
    title: "Temporary File Transfer",
    text: "Send files up to 100 MB through a room, then download them on any device in it.",
  },
  {
    title: "No Account Required",
    text: "Start with a short room code. Choose an expiry from 5 minutes up to 12 hours.",
  },
];

export default function Home() {
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData).replace(/</g, "\\u003c") }}
      />
      <ShareApp>
        <section aria-labelledby="sharing-heading" className="border-t border-line py-12 sm:py-16">
          <p className="text-sm font-semibold uppercase tracking-[0.14em] text-accent">PasteRoom Guide</p>
          <h2
            id="sharing-heading"
            className="mt-3 max-w-3xl font-display text-3xl font-bold tracking-tight sm:text-4xl"
          >
            A Simple Way to Share Your Clipboard Between Devices
          </h2>
          <p className="mt-5 max-w-3xl text-base leading-7 text-muted sm:text-lg">
            PasteRoom is a free, browser-based clipboard and file sharing tool. Use it to move a
            snippet of code from your laptop to your phone, send a link to a tablet, or transfer a
            document between computers. Create a temporary room, then join it on another device with
            a short code or link. There is no account to create, and the room and its contents
            expire automatically.
          </p>
          <div className="mt-8 grid gap-4 sm:grid-cols-3">
            {features.map(({ title, text }) => (
              <article key={title} className="rounded-2xl border border-line bg-surface p-5">
                <h3 className="font-display text-lg font-bold">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-muted">{text}</p>
              </article>
            ))}
          </div>
        </section>

        <section aria-labelledby="faq-heading" className="border-t border-line py-12 sm:py-16">
          <p className="text-sm font-semibold uppercase tracking-[0.14em] text-accent">Questions and Answers</p>
          <h2 id="faq-heading" className="mt-3 font-display text-3xl font-bold tracking-tight">
            Using PasteRoom
          </h2>
          <dl className="mt-8 divide-y divide-line">
            {faqs.map(({ question, answer }) => (
              <div key={question} className="py-5">
                <dt className="font-semibold">{question}</dt>
                <dd className="mt-2 max-w-3xl text-sm leading-6 text-muted">{answer}</dd>
              </div>
            ))}
          </dl>
        </section>
      </ShareApp>
    </>
  );
}
