import type { Item } from "@/lib/types";
import { ItemCard } from "./item-card";

type Props = {
  items: Item[];
  loaded: boolean;
  now: number;
  onRemove: (ids: string[]) => void;
  onDownload: (item: Item) => Promise<string | null>;
};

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

export function ItemList({ items, loaded, now, onRemove, onDownload }: Props) {
  if (!loaded && items.length === 0) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Loading">
        <div className="h-32 animate-pulse rounded-2xl bg-line/60" />
        <div className="h-32 animate-pulse rounded-2xl bg-line/40" />
      </div>
    );
  }
  if (items.length === 0) {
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
      {toMessages(items).map((message) => (
        <ItemCard
          key={message[0].batchId ?? message[0].id}
          items={message}
          now={now}
          onRemove={() => onRemove(message.map((i) => i.id))}
          onDownload={onDownload}
        />
      ))}
    </ul>
  );
}
