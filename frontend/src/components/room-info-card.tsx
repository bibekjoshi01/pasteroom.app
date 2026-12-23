"use client";

import { useEffect, useState, type ReactNode } from "react";

import { formatCountdown, formatDateTime } from "@/lib/format";
import type { RoomInfo } from "@/lib/types";
import { CheckIcon, ClockIcon, CopyIcon, GlobeIcon, LockIcon } from "./icons";
import { btnSmall, card } from "./ui";

type Props = {
  room: RoomInfo;
  origin: string;
  /** Without the card frame, for showing inside a dialog on small screens. */
  bare?: boolean;
};

/** Ticks every second. Kept inside this card so only the countdown re-renders, not the whole room. */
function useSecondClock(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  return now;
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-2.5">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="flex items-center gap-1.5 text-right text-sm font-semibold">{children}</dd>
    </div>
  );
}

export function RoomInfoCard({ room, origin, bare = false }: Props) {
  const now = useSecondClock();
  const [copied, setCopied] = useState<"code" | "link" | null>(null);

  async function copy(kind: "code" | "link", value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(kind);
      setTimeout(() => setCopied(null), 1500);
    } catch {
      /* clipboard needs a secure context (https or localhost) */
    }
  }

  const remainingMs = Math.max(0, room.expiresAt - now);
  const lifetime = room.expiresAt - room.createdAt;
  const remainingPct = lifetime > 0 ? Math.min(100, (remainingMs / lifetime) * 100) : 0;
  const almostGone = remainingMs < 5 * 60_000;

  return (
    <section className={bare ? "" : `${card} p-5`} aria-label="Room Info">
      <p className="text-xs font-semibold uppercase tracking-[0.14em] text-center text-muted">Invite With This Code</p>
      <p className="mt-3 select-all break-all rounded-xl border-2 border-dashed border-line bg-paper py-4 text-center font-mono text-3xl font-semibold tracking-[0.2em]">
        {room.code}
      </p>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <button type="button" className={btnSmall} onClick={() => copy("code", room.code)}>
          {copied === "code" ? <CheckIcon /> : <CopyIcon />} {copied === "code" ? "Copied" : "Copy Code"}
        </button>
        <button type="button" className={btnSmall} onClick={() => copy("link", `${origin}/?room=${room.code}`)}>
          {copied === "link" ? <CheckIcon /> : <CopyIcon />} {copied === "link" ? "Copied" : "Copy Link"}
        </button>
      </div>

      <dl className="mt-5 divide-y divide-line border-t border-line">
        <Row label="Access">
          {room.isProtected ? (
            <>
              <LockIcon className="size-3.5" /> Password Protected
            </>
          ) : (
            <>
              <GlobeIcon className="size-3.5" /> Public
            </>
          )}
        </Row>
        <Row label="Created">
          <time dateTime={new Date(room.createdAt).toISOString()}>{formatDateTime(room.createdAt, now)}</time>
        </Row>
        <Row label="Deleted At">
          <time dateTime={new Date(room.expiresAt).toISOString()}>{formatDateTime(room.expiresAt, now)}</time>
        </Row>
      </dl>

      <div className={`mt-2 rounded-xl p-4 ${almostGone ? "bg-amber-500/10" : "bg-paper"}`}>
        <div className="flex items-center justify-between gap-3">
          <p className="flex items-center gap-1.5 text-sm text-muted">
            <ClockIcon className="size-4" /> Time Remaining
          </p>
          {/* Not announced every second; screen readers can read it on demand. */}
          <p
            className={`font-mono text-xl font-semibold tabular-nums ${almostGone ? "text-amber-700 dark:text-amber-400" : ""}`}
            aria-label={`Time Remaining: ${formatCountdown(remainingMs)}`}
          >
            {formatCountdown(remainingMs)}
          </p>
        </div>
        <div
          className="mt-3 h-1.5 overflow-hidden rounded-full bg-line"
          role="progressbar"
          aria-label="Room Lifetime Remaining"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(remainingPct)}
        >
          <div className={`h-full rounded-full transition-[width] ${almostGone ? "bg-amber-500" : "bg-accent"} duration-1000 ease-linear`} style={{ width: `${remainingPct}%` }} />
        </div>
      </div>
    </section>
  );
}
