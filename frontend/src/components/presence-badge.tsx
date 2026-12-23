export type Status = "online" | "connecting" | "offline";

export const LABEL: Record<Status, string> = {
  online: "Online",
  connecting: "Connecting…",
  offline: "Reconnecting…",
};

const DOT: Record<Status, string> = {
  online: "bg-emerald-500",
  connecting: "bg-amber-400",
  offline: "bg-amber-500",
};

function initials(name: string): string {
  return name
    .split(/\s+/)
    .map((word) => word[0] ?? "")
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

export function LiveDot({ status }: { status: Status }) {
  return (
    <span className="relative flex size-2.5 shrink-0" aria-hidden="true">
      {status === "online" && (
        <span className="absolute inset-0 animate-ping rounded-full bg-emerald-500/60 motion-reduce:hidden" />
      )}
      <span className={`relative size-2.5 rounded-full ${DOT[status]}`} />
    </span>
  );
}

/**
 * Who you are in this room (the name on everything you share) and whether you're live.
 * Phones get a compact avatar so the room name keeps its space.
 */
export function PresenceBadge({ name, status }: { name: string; status: Status }) {
  const hint = `You appear as “${name}” on everything you share · ${LABEL[status]}`;
  return (
    <>
      <span
        title={hint}
        className="relative grid size-10 shrink-0 place-items-center rounded-full border border-line bg-surface font-display text-xs font-bold sm:hidden"
        aria-hidden="true"
      >
        {initials(name)}
        <span className="absolute -right-0.5 -top-0.5 rounded-full ring-2 ring-paper">
          <LiveDot status={status} />
        </span>
      </span>
      <div
        title={hint}
        className="hidden min-w-0 shrink items-center gap-2 rounded-full border border-line bg-surface py-1.5 pl-2.5 pr-3 text-sm sm:flex"
        aria-hidden="true"
      >
        <LiveDot status={status} />
        <span className="max-w-[12rem] truncate font-medium">{name}</span>
        <span className="text-xs text-muted">· {LABEL[status]}</span>
      </div>
      <span role="status" className="sr-only">
        You are {name}, {LABEL[status]}
      </span>
    </>
  );
}
