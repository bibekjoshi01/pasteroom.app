import type { Item } from "@/lib/types";
import { ItemCard } from "./item-card";

type Props = {
  items: Item[];
  loaded: boolean;
  now: number;
  device: string;
  onRemove: (id: string) => void;
  onDownload: (item: Item) => Promise<string | null>;
};

export function ItemList({ items, loaded, now, device, onRemove, onDownload }: Props) {
  if (!loaded && items.length === 0) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Loading">
        <div className="h-32 animate-pulse rounded-3xl bg-line/60" />
        <div className="h-32 animate-pulse rounded-3xl bg-line/40" />
      </div>
    );
  }
  if (items.length === 0) {
    return (
      <div className="rounded-3xl border-2 border-dashed border-line px-6 py-12 text-center">
        <p className="font-display text-xl font-bold">Nothing Here Yet</p>
        <p className="mx-auto mt-1 max-w-xs text-sm text-muted">
          Paste something above or drop a file. It shows up on every device in this room.
        </p>
      </div>
    );
  }
  return (
    <ul className="flex flex-col gap-3">
      {items.map((item) => (
        <ItemCard
          key={item.id}
          item={item}
          now={now}
          isMine={item.sender === device}
          onRemove={() => onRemove(item.id)}
          onDownload={() => onDownload(item)}
        />
      ))}
    </ul>
  );
}
