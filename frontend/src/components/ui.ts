/** Shared class strings, built on the design tokens in globals.css. */

export const card = "rounded-2xl border border-line bg-surface shadow-[0_1px_2px_rgb(15_23_42/0.04)]";

export const btnPrimary =
  "inline-flex items-center justify-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-accent-ink transition hover:brightness-110 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40 disabled:active:scale-100";

export const btnGhost =
  "inline-flex items-center justify-center gap-2 rounded-full border border-line px-5 py-2.5 text-sm font-medium transition hover:border-ink/30 hover:bg-ink/5";

export const btnSmall =
  "inline-flex items-center justify-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1.5 text-xs font-medium transition hover:border-ink/30 hover:bg-ink/5 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-surface";

export const btnIcon =
  "inline-flex size-10 shrink-0 items-center justify-center rounded-full border border-line bg-surface transition hover:border-ink/30 hover:bg-ink/5";

export const field =
  "w-full rounded-xl border border-line bg-paper px-4 py-3 text-[15px] transition placeholder:text-muted/70 focus:border-accent focus:outline-hidden focus:ring-4 focus:ring-accent/15 aria-[invalid=true]:border-red-500 aria-[invalid=true]:focus:ring-red-500/15";
