/** Two overlapping sheets: something on one screen, the same on another. */
export function Logo() {
  return (
    <span className="inline-flex items-center gap-2.5">
      <span className="relative inline-block size-8" aria-hidden="true">
        <span className="absolute left-0 top-0 size-6 rounded-lg border-2 border-ink bg-surface" />
        <span className="absolute bottom-0 right-0 size-6 rounded-lg bg-accent" />
      </span>
      <span className="font-display text-xl font-bold tracking-tight">LocalShare</span>
    </span>
  );
}
