import type { Item, Poll } from "@/lib/types";
import { ItemCard } from "./item-card";
import { PollCard } from "./poll-card";

type Props = {
  items: Item[];
  polls: Poll[];
  loaded: boolean;
  now: number;
  onRemove: (ids: string[]) => void;
  onEdit: (id: string, text: string) => Promise<string | null>;
  onDownload: (item: Item) => Promise<string | null>;
  onVote: (poll: Poll, optionIds: string[]) => Promise<string | null>;
  onClosePoll: (poll: Poll) => Promise<string | null>;
  onDeletePoll: (poll: Poll) => Promise<string | null>;
};

type Entry = { at: number } & ({ kind: "message"; items: Item[] } | { kind: "poll"; poll: Poll });

/**
 * Items shared together (same batch id) become one message. The list is newest
 * first, so a message sits where its newest item would: it rises to the top
 * when its last file lands. Inside a message: text first, then files in the
 * order they were sent.
 */
function toMessages(items: Item[]): Item[][] {
  const messages: Item[][] = [];
  const byBatch = new Map<string, Item[]>();
  for (const item of items) {
    const group = item.batchId ? byBatch.get(item.batchId) : undefined;
    if (group) {
      group.push(item);
    } else {
      const fresh = [item];
      if (item.batchId) byBatch.set(item.batchId, fresh);
      messages.push(fresh);
    }
  }
  const order = (i: Item) => (i.kind === "text" ? 0 : 1);
  return messages.map((m) => (m.length > 1 ? [...m].sort((a, b) => order(a) - order(b) || a.createdAt - b.createdAt) : m));
}

/** Messages and polls in one feed, newest first. A message counts from its newest item. */
function toEntries(items: Item[], polls: Poll[]): Entry[] {
  const messages: Entry[] = toMessages(items).map((m) => ({
    kind: "message",
    items: m,
    at: Math.max(...m.map((i) => i.createdAt)),
  }));
  const asked: Entry[] = polls.map((poll) => ({ kind: "poll", poll, at: poll.createdAt }));
  return [...messages, ...asked].sort((a, b) => b.at - a.at);
}

export function ItemList({ items, polls, loaded, now, onRemove, onEdit, onDownload, onVote, onClosePoll, onDeletePoll }: Props) {
  if (!loaded && items.length === 0 && polls.length === 0) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Loading">
        <div className="h-32 animate-pulse rounded-2xl bg-line/60" />
        <div className="h-32 animate-pulse rounded-2xl bg-line/40" />
      </div>
    );
  }
  if (items.length === 0 && polls.length === 0) {
    return (
      <div className="rounded-2xl border-2 border-dashed border-line px-6 py-12 text-center">
        <p className="font-display text-xl font-bold">Nothing Here Yet</p>
        <p className="mx-auto mt-1 max-w-xs text-sm text-muted">
          Paste something above or drop a file. It shows up on every device in this room.
        </p>
      </div>
    );
  }
  return (
    <ul className="flex flex-col gap-3">
      {toEntries(items, polls).map((entry) =>
        entry.kind === "poll" ? (
          <PollCard
            key={`poll-${entry.poll.id}`}
            poll={entry.poll}
            now={now}
            onVote={onVote}
            onClose={onClosePoll}
            onDelete={onDeletePoll}
          />
        ) : (
          <ItemCard
            key={entry.items[0].batchId ?? entry.items[0].id}
            items={entry.items}
            now={now}
            onRemove={() => onRemove(entry.items.map((i) => i.id))}
            onEdit={onEdit}
            onDownload={onDownload}
          />
        ),
      )}
    </ul>
  );
}
