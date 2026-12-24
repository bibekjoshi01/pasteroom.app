/**
 * Finds web links in shared text, so they can be shown as clickable.
 *
 * Only http(s) links and bare "www." addresses count. Anything else (javascript:,
 * data:, file:) stays plain text, so a shared "link" can never run code.
 */

export type Segment = { text: string; href?: string };

// http(s)://… or www.…, up to whitespace or a character that can't be in a URL here.
const URL_PATTERN = /\b(?:https?:\/\/|www\.)[^\s<>"'`]+/gi;

/** Punctuation that usually ends the sentence, not the link: "see example.com." */
const TRAILING = /[.,;:!?'"*_~]+$/;

/** Drop a trailing ")" or "]" unless the link opened one: (see https://x.com/a_(b)) */
function trimEnd(url: string): string {
  let end = url.replace(TRAILING, "");
  for (const [open, close] of [["(", ")"], ["[", "]"]] as const) {
    while (end.endsWith(close) && end.split(close).length > end.split(open).length) {
      end = end.slice(0, -1).replace(TRAILING, "");
    }
  }
  return end;
}

function safeHref(raw: string): string | null {
  try {
    const url = new URL(/^https?:\/\//i.test(raw) ? raw : `https://${raw}`);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

/** The text cut into plain pieces and links, in order. Joining every `text` gives back the input. */
export function linkify(text: string): Segment[] {
  const segments: Segment[] = [];
  let last = 0;
  for (const match of text.matchAll(URL_PATTERN)) {
    const start = match.index;
    const url = trimEnd(match[0]);
    const href = url.length > 4 ? safeHref(url) : null;
    if (!href) continue;
    if (start > last) segments.push({ text: text.slice(last, start) });
    segments.push({ text: url, href });
    last = start + url.length;
  }
  if (last < text.length) segments.push({ text: text.slice(last) });
  return segments;
}
