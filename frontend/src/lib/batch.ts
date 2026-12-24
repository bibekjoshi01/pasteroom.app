/**
 * A new random UUID v4: for items shared together, and for polls (sending the
 * same poll id twice can only ever make one poll).
 *
 * Not crypto.randomUUID(): browsers offer it only on https or localhost, and a
 * phone testing the dev server over the LAN (http://192.168…) has neither.
 * getRandomValues works everywhere.
 */
export function newId(): string {
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; // version 4
  b[8] = (b[8] & 0x3f) | 0x80; // RFC 4122 variant
  const hex = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** The id that makes items one message. */
export const newBatchId = newId;
