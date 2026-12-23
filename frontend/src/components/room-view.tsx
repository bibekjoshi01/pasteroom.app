"use client";

import type { ShareState } from "@/hooks/use-share-state";
import type { RoomInfo } from "@/lib/types";
import { Composer } from "./composer";
import { ArrowLeftIcon, LockIcon } from "./icons";
import { ItemList } from "./item-list";
import { RoomInfoCard } from "./room-info-card";
import { ThemeToggle } from "./theme-toggle";
import { btnIcon } from "./ui";

export function RoomView({ state, room }: { state: ShareState; room: RoomInfo }) {
  return (
    <div className="flex flex-1 flex-col">
      <header className="sticky top-0 z-10 border-b border-line bg-paper/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-5 py-3">
          <button type="button" onClick={state.leaveRoom} aria-label="Leave Room" title="Leave Room" className={btnIcon}>
            <ArrowLeftIcon />
          </button>
          <h1 className="flex min-w-0 flex-1 items-center gap-2 font-display text-xl font-bold tracking-tight">
            <span className="truncate">{room.name}</span>
            {room.isProtected && (
              <LockIcon className="size-4 shrink-0 text-muted" />
            )}
          </h1>
          <ThemeToggle />
        </div>
      </header>

      {state.offline && (
        <p role="status" className="bg-accent-soft px-5 py-2 text-center text-sm font-medium text-accent-text">
          Connection lost. Retrying…
        </p>
      )}

      <div className="mx-auto grid w-full max-w-6xl flex-1 items-start gap-6 px-5 py-6 lg:grid-cols-[1fr_20rem]">
        <main className="flex min-w-0 flex-col gap-4">
          <Composer onShareText={state.shareText} onShareFiles={state.shareFiles} />
          <ItemList
            items={state.items}
            loaded={state.loaded}
            now={state.now}
            device={state.device}
            onRemove={state.removeItem}
            onDownload={state.downloadItem}
          />
        </main>
        <aside className="lg:sticky lg:top-24">
          <RoomInfoCard room={room} origin={state.origin} />
        </aside>
      </div>
    </div>
  );
}
