import ShareApp from "@/components/share-app";

import { SITE_URL as siteUrl, jsonLd } from "@/lib/site";

const DESCRIPTION =
  "A free online clipboard for sharing text, code, links, and files between devices through temporary rooms.";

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
  ],
};

export default function Home() {
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: jsonLd(structuredData) }}
      />
      <ShareApp />
    </>
  );
}
