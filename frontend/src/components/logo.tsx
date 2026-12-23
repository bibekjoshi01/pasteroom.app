/** Defined once in the root layout (LogoDefs), which navigation never hides. */
const GRADIENT = "url(#pasteroom-logo-gradient)";

/**
 * The logo's gradient, rendered once in the root layout. Defining it per logo would
 * repeat the same id on pages Next keeps mounted but hidden, and a gradient inside a
 * hidden page doesn't paint, which can leave the visible logo blank.
 */
export function LogoDefs() {
  return (
    <svg width="0" height="0" aria-hidden="true" focusable="false" className="absolute">
      <defs>
        <linearGradient id="pasteroom-logo-gradient" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#3b74ff" />
          <stop offset="1" stopColor="#1d4ed8" />
        </linearGradient>
      </defs>
    </svg>
  );
}

/**
 * The PasteRoom mark: a clipboard with a "paste in" arrow, on a blue tile.
 * Same drawing as app/icon.svg (the favicon); keep the two in sync.
 */
export function LogoMark({ className = "size-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden="true">
      <rect width="64" height="64" rx="16" fill={GRADIENT} />
      <rect x="17" y="15" width="30" height="37" rx="7" fill="#fff" />
      <rect x="24" y="10.5" width="16" height="10" rx="4" fill="#fff" stroke={GRADIENT} strokeWidth="3" />
      <path
        d="M24 31.5l8 8 8-8"
        fill="none"
        stroke={GRADIENT}
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark />
      <span className="font-display text-2xl font-extrabold tracking-tight">
        Paste<span className="text-accent">Room</span>
      </span>
    </span>
  );
}
