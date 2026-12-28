"use client";

import { useState } from "react";

import type { ShareState } from "@/hooks/use-share-state";
import type { RoomInfo } from "@/lib/types";
import { Composer } from "./composer";
import { ArrowLeftIcon, InfoIcon, LockIcon } from "./icons";
import { ItemList } from "./item-list";
import { Modal } from "./modal";
import { PresenceBadge } from "./presence-badge";
import { RoomInfoCard } from "./room-info-card";
import { ScrollToTop } from "./scroll-to-top";
import { ThemeToggle } from "./theme-toggle";
import { btnIcon } from "./ui";

export function RoomView({ state, room }: { state: ShareState; room: RoomInfo }) {
  // Small screens: room info lives behind the header's (i) button instead of
  // at the bottom of a long list of items.
  const [infoOpen, setInfoOpen] = useState(false);
  const status = state.offline ? "offline" : state.loaded ? "online" : "connecting";
  const you = { name: state.device, status } as const;
  const isOwner = state.settings?.isOwner ?? false;
  const locked = (state.settings?.ownerOnly ?? false) && !isOwner;
  const info = {
    room,
    origin: state.origin,
    you,
    onLeave: state.leaveRoom,
    settings: state.settings,
    onOwnerOnly: state.setOwnerOnly,
  };

  return (
    <div className="flex flex-1 flex-col">
      <header className="sticky top-0 z-10 border-b border-line bg-paper/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-5 py-3">
          <button type="button" onClick={state.goHome} aria-label="Back to Home" title="Back to Home" className={btnIcon}>
            <ArrowLeftIcon />
          </button>
          <h1 className="flex min-w-0 flex-1 items-center gap-2 font-display text-xl font-bold tracking-tight">
            <span className="truncate">{room.name}</span>
            {room.isProtected && (
              <LockIcon className="size-4 shrink-0 text-muted" />
            )}
          </h1>
          <PresenceBadge name={state.device} status={status} />
          <button
            type="button"
            onClick={() => setInfoOpen(true)}
            aria-label="Room Info"
            title="Room Info"
            aria-haspopup="dialog"
            className={`${btnIcon} lg:hidden`}
          >
            <InfoIcon className="size-5" />
          </button>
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
          <Composer
            onShareText={state.shareText}
            onShareFiles={state.shareFiles}
            isOwner={isOwner}
            locked={locked}
            onCreatePoll={state.createPoll}
          />
          <ItemList
            items={state.items}
            polls={state.polls}
            loaded={state.loaded}
            now={state.now}
            onRemove={state.removeItems}
            onEdit={state.editText}
            onDownload={state.downloadItem}
            onVote={state.votePoll}
            onClosePoll={state.closePoll}
            onDeletePoll={state.deletePoll}
          />
        </main>
        <aside className="hidden lg:sticky lg:top-24 lg:block">
          <RoomInfoCard {...info} />
        </aside>
      </div>
      <ScrollToTop />
      {infoOpen && (
        <Modal title={room.name} onClose={() => setInfoOpen(false)}>
          <RoomInfoCard {...info} bare />
        </Modal>
      )}
    </div>
  );
}
