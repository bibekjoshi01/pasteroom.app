import type { Metadata } from "next";
import Link from "next/link";

import { ContactLine, LegalPage, type LegalSection } from "@/components/legal-page";
import { SITE_URL, jsonLd } from "@/lib/site";

const DESCRIPTION =
  "The rules for using PasteRoom: acceptable use, your content, temporary storage, and the limits of the service.";

export const metadata: Metadata = {
  title: "Terms of Service",
  description: DESCRIPTION,
  alternates: { canonical: "/terms" },
  openGraph: { url: "/terms", title: "PasteRoom Terms of Service", description: DESCRIPTION },
  twitter: { title: "PasteRoom Terms of Service", description: DESCRIPTION },
};

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebPage",
      "@id": `${SITE_URL}/terms#page`,
      url: `${SITE_URL}/terms`,
      name: "PasteRoom Terms of Service",
      description: DESCRIPTION,
      isPartOf: { "@id": `${SITE_URL}/#website` },
    },
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "Home", item: `${SITE_URL}/` },
        { "@type": "ListItem", position: 2, name: "Terms of Service", item: `${SITE_URL}/terms` },
      ],
    },
  ],
};

const SECTIONS: LegalSection[] = [
  {
    id: "agreement",
    title: "Agreement to These Terms",
    body: (
      <p>
        By creating, joining or using a room on PasteRoom (the “Service”), you agree to these Terms and to our{" "}
        <Link href="/privacy">Privacy Policy</Link>. If you do not agree, please do not use the Service. If you use it
        on behalf of a school or organisation, you confirm you may accept these Terms for it.
      </p>
    ),
  },
  {
    id: "the-service",
    title: "The Service",
    body: (
      <>
        <p>
          PasteRoom lets you share text and files between devices through temporary rooms. It is free and needs no
          account. In particular:
        </p>
        <ul>
          <li>Rooms and everything in them are deleted automatically when they expire.</li>
          <li>Files can be up to 100 MB each, and usage limits apply to keep the Service fair and fast.</li>
          <li>
            PasteRoom is <strong>not a storage or backup service</strong>. Keep your own copy of anything that
            matters.
          </li>
        </ul>
        <p>
          We may change, limit or stop any part of the Service at any time, for example to fix problems or prevent
          abuse.
        </p>
      </>
    ),
  },
  {
    id: "eligibility",
    title: "Who Can Use PasteRoom",
    body: (
      <p>
        You must be at least 13 years old, or the minimum age required where you live, to use the Service on your own.
        Younger users may use it only under the supervision of a parent, guardian or teacher who accepts these Terms.
      </p>
    ),
  },
  {
    id: "your-content",
    title: "Your Content",
    body: (
      <>
        <p>
          You keep all rights to what you share. You give us only the permission needed to store it, copy it and show
          it to the devices in your room until it expires or is deleted.
        </p>
        <p>You are responsible for what you share, and you confirm that:</p>
        <ul>
          <li>you have the right to share it;</li>
          <li>sharing it does not break any law or anyone else&apos;s rights, including copyright and privacy;</li>
          <li>
            you understand that anyone with a room&apos;s code, and its password if it has one, can see and download
            everything in it.
          </li>
        </ul>
        <p>
          The person who creates a room can delete any item in it, and each person can delete their own items. We do
          not review rooms before content is shared and are not responsible for content shared by others.
        </p>
      </>
    ),
  },
  {
    id: "acceptable-use",
    title: "Acceptable Use",
    body: (
      <>
        <p>You must not use PasteRoom to:</p>
        <ul>
          <li>share anything illegal, or content that sexually exploits or endangers children;</li>
          <li>share malware, phishing pages or anything meant to harm devices or people;</li>
          <li>harass, threaten or defame anyone, or share someone&apos;s private information without permission;</li>
          <li>infringe copyright, trademarks or other rights, or distribute pirated material;</li>
          <li>send spam, or use rooms to host or distribute files to the public at large;</li>
          <li>
            get around usage limits, guess room codes or passwords, or access rooms you have not been invited to;
          </li>
          <li>
            test, scan or overload the Service, interfere with its security, or run automated traffic against it
            without our written permission.
          </li>
        </ul>
      </>
    ),
  },
  {
    id: "enforcement",
    title: "Removal and Reporting",
    body: (
      <>
        <p>
          We may remove content, end a room early, or block access from an IP address or network, without notice, if
          we believe it breaks these Terms, puts people at risk, or is needed to comply with the law. Where the law
          requires it, we may report illegal content to the authorities.
        </p>
        <p>
          To report abuse or a copyright problem, <ContactLine topic="Abuse report" /> with the room code and a short
          description. Act quickly: rooms expire within hours.
        </p>
      </>
    ),
  },
  {
    id: "our-rights",
    title: "Our Rights",
    body: (
      <p>
        The PasteRoom name, logo, design and software belong to us or our licensors. These Terms do not give you any
        right to use them, apart from using the Service as intended.
      </p>
    ),
  },
  {
    id: "disclaimer",
    title: "No Warranty",
    body: (
      <p>
        The Service is provided <strong>“as is” and “as available”</strong>, without warranties of any kind, express
        or implied, including fitness for a particular purpose, availability, security, or that content will be
        delivered, kept or deleted at a particular time. Some places do not allow these exclusions, so they apply to
        you only as far as the law allows.
      </p>
    ),
  },
  {
    id: "liability",
    title: "Limitation of Liability",
    body: (
      <>
        <p>
          As far as the law allows, we are not liable for any indirect, incidental, special or consequential loss, or
          for any loss of data, content, profits or business, arising from your use of the Service or content shared
          by others, even if we were told it was possible.
        </p>
        <p>
          The Service is free, so our total liability for any claim relating to it is limited to the greater of the
          amount you paid us in the past 12 months (normally nothing) and the smallest amount the law allows. Nothing
          in these Terms limits liability that cannot be limited by law.
        </p>
      </>
    ),
  },
  {
    id: "indemnity",
    title: "Your Responsibility to Us",
    body: (
      <p>
        If someone makes a claim against us because of content you shared or your breach of these Terms, you agree to
        cover the reasonable costs, losses and legal fees that result, as far as the law allows.
      </p>
    ),
  },
  {
    id: "terms-changes",
    title: "Changes to These Terms",
    body: (
      <p>
        We may update these Terms. The new version applies from the “Last updated” date above. If you keep using the
        Service after that, you accept the updated Terms.
      </p>
    ),
  },
  {
    id: "general",
    title: "General",
    body: (
      <p>
        If any part of these Terms cannot be enforced, the rest still applies. If we do not enforce a right straight
        away, we have not given it up. These Terms and the Privacy Policy are the whole agreement between you and us
        about the Service.
      </p>
    ),
  },
  {
    id: "terms-contact",
    title: "Contact",
    body: <p>For questions about these Terms, <ContactLine topic="Terms question" />.</p>,
  },
];

export default function TermsPage() {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(structuredData) }} />
      <LegalPage
        eyebrow="Legal"
        title="Terms of Service"
        intro="These Terms set the rules for using PasteRoom. They are written to be read: please take a few minutes to go through them."
        summary={
          <>
            <p className="font-display text-lg font-bold text-ink">The Short Version</p>
            <ul className="mt-3 grid list-disc gap-x-8 gap-y-2 pl-5 text-muted marker:text-accent sm:grid-cols-2">
              <li>It&apos;s free, temporary, and offered as is.</li>
              <li>You own what you share and are responsible for it.</li>
              <li>Nothing illegal, harmful or someone else&apos;s.</li>
              <li>Rooms expire: keep your own copies.</li>
              <li>We may remove content or block abuse.</li>
              <li>Anyone with the code can see a public room.</li>
            </ul>
          </>
        }
        sections={SECTIONS}
      />
    </>
  );
}
