import Link from "next/link";

import { SITE_LINKS } from "@/lib/site";
import { LogoMark } from "./logo";

/** The one place the site's pages are linked from. */
export function SiteFooter() {
  return (
    <footer className="border-t border-line">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-5 px-5 py-8 text-sm text-muted sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-col gap-1">
          <span className="inline-flex items-center gap-2 font-semibold text-ink">
            <LogoMark className="size-6" /> PasteRoom
          </span>
          <p>Free, temporary sharing of text, code and files between your devices.</p>
        </div>
        <nav aria-label="Site">
          <ul className="flex flex-wrap gap-x-6 gap-y-2">
            {SITE_LINKS.map(({ href, label }) => (
              <li key={href}>
                <Link href={href} className="font-medium transition hover:text-ink">
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </footer>
  );
}
