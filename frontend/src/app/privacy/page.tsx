import type { Metadata } from "next";
import Link from "next/link";

import { ContactLine, LegalPage, type LegalSection } from "@/components/legal-page";
import { SITE_URL, jsonLd } from "@/lib/site";

const DESCRIPTION =
  "How PasteRoom handles what you share: what is stored, for how long, what stays in your browser, and your choices. No accounts, no cookies, no tracking.";

export const metadata: Metadata = {
  title: "Privacy Policy",
  description: DESCRIPTION,
  alternates: { canonical: "/privacy" },
  openGraph: { url: "/privacy", title: "PasteRoom Privacy Policy", description: DESCRIPTION },
  twitter: { title: "PasteRoom Privacy Policy", description: DESCRIPTION },
};

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebPage",
      "@id": `${SITE_URL}/privacy#page`,
      url: `${SITE_URL}/privacy`,
      name: "PasteRoom Privacy Policy",
      description: DESCRIPTION,
      isPartOf: { "@id": `${SITE_URL}/#website` },
    },
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "Home", item: `${SITE_URL}/` },
        { "@type": "ListItem", position: 2, name: "Privacy Policy", item: `${SITE_URL}/privacy` },
      ],
    },
  ],
};

/** What this browser keeps, by key. Mirrors the keys used in src/hooks and src/components. */
const BROWSER_STORAGE = [
  ["pasteroom.theme", "Local storage", "Your light or dark theme choice.", "Until you clear it"],
  ["pasteroom.device", "Local storage", "The random name shown next to what you share, such as “Swift Badger”.", "Until you clear it"],
  ["pasteroom.rooms", "Local storage", "Rooms you are in, with the key that lets this browser back in, so you can continue later.", "Until the room expires, you leave it, or you forget it"],
  ["pasteroom.session", "Session storage", "The room open in this tab, so a reload keeps you in it.", "Until the tab is closed"],
] as const;

const SECTIONS: LegalSection[] = [
  {
    id: "what-we-collect",
    title: "What We Collect",
    body: (
      <>
        <p>PasteRoom has no accounts, so we never ask for your name, email address or phone number. We only handle what is needed to run a room:</p>
        <ul>
          <li>
            <strong>What you share.</strong> Text, links, code and files you add to a room, with each file&apos;s name,
            size and type.
          </li>
          <li>
            <strong>Room details.</strong> The room&apos;s name, its code, when it was created and when it expires. If
            you set a password, we store only a one-way hash of it, never the password itself.
          </li>
          <li>
            <strong>Your display name.</strong> A random name like “Swift Badger”, made up in your browser and shown
            next to what you share.
          </li>
          <li>
            <strong>Room access keys.</strong> When you create or join a room, your browser receives a random key. We
            store only a hash of it, with when it was issued and last used, so we can let you back in and let you
            leave.
          </li>
          <li>
            <strong>Technical data.</strong> Your IP address and basic request details (time, page or action, browser
            type) reach our servers with every request, as they do for any website.
          </li>
        </ul>
      </>
    ),
  },
  {
    id: "how-we-use-it",
    title: "How We Use It",
    body: (
      <>
        <p>We use this information only to provide PasteRoom:</p>
        <ul>
          <li>to show what you share to the other devices in the same room;</li>
          <li>to check room passwords and let only people with a valid key into a room;</li>
          <li>to let you, or the room&apos;s creator, delete items;</li>
          <li>to limit how often one IP address can create rooms, join them or send items, which keeps the service fast and stops abuse;</li>
          <li>to keep the service secure, find faults and respond to legal requests or abuse reports.</li>
        </ul>
        <p>
          We do not sell your information, use it for advertising, build profiles, or look at the contents of rooms
          except when we must to investigate abuse or comply with the law.
        </p>
      </>
    ),
  },
  {
    id: "how-long-we-keep-it",
    title: "How Long We Keep It",
    body: (
      <>
        <ul>
          <li>
            <strong>Rooms and everything in them</strong>, including files, room details and access keys, are deleted
            automatically when the room expires, within about a minute. The creator picks the expiry, at most 12 hours
            for rooms made in the app.
          </li>
          <li>
            <strong>Items you delete</strong> are removed from our database and storage straight away and for good.
          </li>
          <li>
            <strong>IP addresses used for rate limits</strong> are kept in memory for at most one hour.
          </li>
          <li>
            <strong>Server logs</strong>, which may include IP addresses, are kept only for a limited period for
            security and troubleshooting, then deleted.
          </li>
        </ul>
        <p>
          We do not keep backups of room contents. Once something is deleted, we cannot recover it. Others in a room
          may have copied or downloaded what you shared before it was deleted; we cannot remove those copies.
        </p>
      </>
    ),
  },
  {
    id: "your-browser",
    title: "What Stays in Your Browser",
    body: (
      <>
        <p>
          PasteRoom does <strong>not use cookies</strong>, analytics or tracking scripts, and loads no third-party
          content. It keeps a few items in your browser&apos;s own storage, which never leaves your device except to
          send your room key with your requests:
        </p>
        <div className="mt-5 overflow-x-auto rounded-xl border border-line">
          <table className="w-full min-w-[36rem] text-left text-sm">
            <thead className="bg-paper text-xs uppercase tracking-wider text-muted">
              <tr>
                <th scope="col" className="px-4 py-3 font-semibold">Key</th>
                <th scope="col" className="px-4 py-3 font-semibold">Stored In</th>
                <th scope="col" className="px-4 py-3 font-semibold">Purpose</th>
                <th scope="col" className="px-4 py-3 font-semibold">Kept</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line bg-surface">
              {BROWSER_STORAGE.map(([key, where, purpose, kept]) => (
                <tr key={key} className="align-top">
                  <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-ink">{key}</td>
                  <td className="whitespace-nowrap px-4 py-3">{where}</td>
                  <td className="px-4 py-3">{purpose}</td>
                  <td className="px-4 py-3">{kept}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-4">
          These are needed for the app to work, so there is no consent banner. You can remove them at any time by
          clearing this site&apos;s data in your browser settings.
        </p>
      </>
    ),
  },
  {
    id: "sharing",
    title: "Who Can See What You Share",
    body: (
      <>
        <ul>
          <li>
            <strong>People in the room.</strong> Anyone who has the room&apos;s code can join a public room and see
            everything in it. A password-protected room also needs the password. Treat the code like a key.
          </li>
          <li>
            <strong>Our hosting providers</strong>, who run the servers and storage for us and process data only on
            our instructions.
          </li>
          <li>
            <strong>Authorities</strong>, only when the law requires it, or when needed to protect people from harm or
            to stop abuse of the service.
          </li>
        </ul>
        <p>We share your information with no one else.</p>
      </>
    ),
  },
  {
    id: "security",
    title: "Security",
    body: (
      <>
        <p>
          Everything travels over an encrypted HTTPS connection. Room passwords and access keys are stored only as
          hashes, and every request to a room is checked against its key.
        </p>
        <p>
          Room contents are <strong>not end-to-end encrypted</strong>: they are stored on our servers in a form the
          service can read until they are deleted. Please don&apos;t use PasteRoom for passwords, financial details or
          other highly sensitive information, and use a password-protected room for anything personal.
        </p>
      </>
    ),
  },
  {
    id: "your-choices",
    title: "Your Choices and Rights",
    body: (
      <>
        <ul>
          <li>Delete anything you shared, at any time, with the trash button on the item.</li>
          <li>Leave a room, which ends your access key on our side and removes it from your browser.</li>
          <li>Forget a room on one device from the home screen, or clear this site&apos;s data in your browser.</li>
        </ul>
        <p>
          Depending on where you live, you may have the right to ask what information we hold about you, to have it
          corrected or deleted, to object to how we use it, and to complain to your local data protection authority.
          Because PasteRoom has no accounts and keeps data for hours at most, we usually hold nothing that identifies
          you. To make a request, <ContactLine topic="Privacy request" /> and include the room code, so we can find
          what you mean.
        </p>
      </>
    ),
  },
  {
    id: "children",
    title: "Children",
    body: (
      <p>
        PasteRoom is not meant for children under 13, or the minimum age set by the law where they live, without a
        parent&apos;s or teacher&apos;s supervision. We do not knowingly collect personal information from children.
      </p>
    ),
  },
  {
    id: "international",
    title: "Where Data Is Processed",
    body: (
      <p>
        Our servers may be in a different country from you. Wherever your information is processed, it is protected as
        this policy describes.
      </p>
    ),
  },
  {
    id: "privacy-changes",
    title: "Changes to This Policy",
    body: (
      <p>
        If we change how we handle information, we will update this page and the “Last updated” date above. Because
        rooms last only hours, a change never applies to anything already deleted.
      </p>
    ),
  },
  {
    id: "privacy-contact",
    title: "Contact",
    body: (
      <p>
        For questions about this policy or your information, <ContactLine topic="Privacy question" />. See also our{" "}
        <Link href="/terms">Terms of Service</Link>.
      </p>
    ),
  },
];

export default function PrivacyPage() {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(structuredData) }} />
      <LegalPage
        eyebrow="Legal"
        title="Privacy Policy"
        intro="PasteRoom is built to keep as little about you as possible and to forget it quickly. This policy explains what we handle when you use PasteRoom, why, and for how long."
        summary={
          <>
            <p className="font-display text-lg font-bold text-ink">The Short Version</p>
            <ul className="mt-3 grid list-disc gap-x-8 gap-y-2 pl-5 text-muted marker:text-accent sm:grid-cols-2">
              <li>No accounts, names or email addresses.</li>
              <li>No cookies, analytics, ads or tracking.</li>
              <li>Rooms and their files are deleted when they expire.</li>
              <li>Deleted items are gone for good, with no backups.</li>
              <li>IP addresses are used only to stop abuse.</li>
              <li>Not end-to-end encrypted: keep real secrets out.</li>
            </ul>
          </>
        }
        sections={SECTIONS}
      />
    </>
  );
}
