"use client";

import { useState, type ComponentType, type ReactNode } from "react";
import Link from "next/link";

import type { ShareState } from "@/hooks/use-share-state";
import { CreateRoomDialog } from "./create-room-dialog";
import { timeLeft } from "@/lib/format";
import type { RoomInfo } from "@/lib/types";
import { ArrowRightIcon, CloseIcon, EnterIcon, LockIcon, PlusIcon } from "./icons";
import { JoinRoomDialog } from "./join-room-dialog";
import { Logo, LogoMark } from "./logo";
import { ThemeToggle } from "./theme-toggle";

type Props = Pick<
  ShareState,
  | "now"
  | "roomExpiryMs"
  | "linkedCode"
  | "notice"
  | "dismissNotice"
  | "createRoom"
  | "joinRoom"
  | "remembered"
  | "continueRoom"
  | "forgetRoom"
> & {
  /** Server-rendered sections shown below the hero (guide, FAQ). */
  children?: ReactNode;
};

const STEPS = [
  ["Create or Join a Room", "One person creates it and gets a short code."],
  ["Paste Text or Drop Files", "Code, links, notes, documents: anything you need."],
  ["Open It on Another Device", "Enter the same code there. It's all waiting for you."],
] as const;

function ActionTile({
  title,
  text,
  icon: Icon,
  accent = false,
  onClick,
}: {
  title: string;
  text: string;
  icon: ComponentType<{ className?: string }>;
  accent?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`group flex items-center gap-4 rounded-2xl p-5 text-left transition duration-150 active:scale-[0.98] sm:p-6 ${
        accent
          ? "bg-accent text-accent-ink shadow-lg shadow-accent/25 hover:brightness-110"
          : "border border-line bg-surface hover:border-ink/25 hover:bg-ink/[0.03]"
      }`}
    >
      <span className="flex min-w-0 flex-1 flex-col items-start gap-2">
        <span className="flex items-center gap-3">
          <span
            className={`flex size-10 shrink-0 items-center justify-center rounded-xl ${
              accent ? "bg-accent-ink/15" : "border border-line bg-paper"
            }`}
          >
            <Icon className="size-5" />
          </span>
          <span className="font-display text-xl font-bold tracking-tight sm:text-2xl">{title}</span>
        </span>
        <span className={`text-sm ${accent ? "text-accent-ink/80" : "text-muted"}`}>{text}</span>
      </span>
      {/* The arrow says "this goes somewhere"; it nudges forward on hover. */}
      <span
        aria-hidden="true"
        className={`flex size-11 shrink-0 items-center justify-center rounded-full transition-transform duration-200 group-hover:translate-x-1 ${
          accent ? "bg-accent-ink text-accent" : "bg-ink text-paper"
        }`}
      >
        <ArrowRightIcon className="size-5" />
      </span>
    </button>
  );
}

/** Rooms this browser is still in: one click back, or ✕ to forget (shared computers). */
function ContinueList({
  rooms,
  now,
  onContinue,
  onForget,
}: {
  rooms: RoomInfo[];
  now: number;
  onContinue: (code: string) => void;
  onForget: (code: string) => void;
}) {
  if (rooms.length === 0) return null;
  return (
    <section aria-label="Your Rooms" className="mt-6">
      <ul className="flex flex-col gap-2">
        {rooms.slice(0, 3).map((room) => (
          <li
            key={room.code}
            className="flex items-center gap-1 rounded-2xl border border-line bg-surface p-1.5 pl-1.5 transition hover:border-ink/25"
          >
            <button
              type="button"
              onClick={() => onContinue(room.code)}
              className="group flex min-w-0 flex-1 cursor-pointer items-center gap-3 rounded-xl px-2.5 py-2 text-left"
            >
              <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-accent/10 text-accent-text">
                <EnterIcon className="size-4" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-1.5 text-sm font-semibold">
                  <span className="truncate">Continue in “{room.name}”</span>
                  {room.isProtected && <LockIcon className="size-3.5 shrink-0 text-muted" />}
                </span>
                <span className="block text-xs text-muted">
                  <span className="font-mono">{room.code}</span> · {timeLeft(room.expiresAt, now)} left
                </span>
              </span>
              <ArrowRightIcon className="size-4 shrink-0 text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-ink" />
            </button>
            <button
              type="button"
              onClick={() => onForget(room.code)}
              aria-label={`Forget “${room.name}” on This Device`}
              title="Forget on This Device"
              className="grid size-9 shrink-0 cursor-pointer place-items-center rounded-full text-muted transition hover:bg-ink/5 hover:text-ink"
            >
              <CloseIcon className="size-4" />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function HomeScreen({
  now,
  roomExpiryMs,
  linkedCode,
  notice,
  dismissNotice,
  createRoom,
  joinRoom,
  remembered,
  continueRoom,
  forgetRoom,
  children,
}: Props) {
  // Opening a shared link (/?room=code) lands here with the Join prompt ready.
  // The code is only known once the browser state loads, so open it when it arrives
  // (state adjusted during render, as React recommends, rather than in an effect).
  const [dialog, setDialog] = useState<"create" | "join" | null>(linkedCode ? "join" : null);
  const [seenLinkedCode, setSeenLinkedCode] = useState(linkedCode);
  if (linkedCode !== seenLinkedCode) {
    setSeenLinkedCode(linkedCode);
    if (linkedCode) setDialog("join");
  }

  return (
    // data-home: hidden before first paint while a saved room is restoring (see layout.tsx).
    <div data-home className="flex flex-1 flex-col">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-5 py-5">
        <Link href="/" aria-label="PasteRoom home">
          <Logo />
        </Link>
        <ThemeToggle />
      </header>

      <main className="mx-auto w-full max-w-5xl px-5">
        {/* The hero fills the first screen; the guide and FAQ follow below the fold. */}
        <section
          aria-labelledby="hero-title"
          className="flex min-h-[calc(100svh-5rem)] flex-col justify-center pb-12 pt-6"
        >
          {notice && (
            <div
              role="status"
              className="mb-8 flex w-fit items-center gap-3 rounded-full border border-line bg-surface py-1.5 pl-4 pr-1.5 text-sm"
            >
              <span>{notice}</span>
              <button
                type="button"
                onClick={dismissNotice}
                className="rounded-full bg-ink px-3 py-1 text-xs font-semibold text-paper"
              >
                OK
              </button>
            </div>
          )}

          <p className="inline-flex w-fit items-center gap-2 rounded-full border border-line bg-surface px-3.5 py-1.5 text-xs font-medium text-muted">
            <span className="size-1.5 rounded-full bg-accent" />
            No Sign-Up · Auto-Deletes · Works on Any Device
          </p>

          <h1 id="hero-title" className="mt-6 font-display text-[clamp(2.25rem,10vw,4.5rem)] font-extrabold leading-[1.1] tracking-tight">
            Your Clipboard.
            <br />
            <span className="text-accent">On Every Device.</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg text-muted">
            Move text, code and files between devices in seconds. Make a room, share its code, and
            everything you drop in shows up on the other side.
          </p>

          <div className="mt-10 grid gap-4 sm:grid-cols-2">
            <ActionTile
              accent
              icon={PlusIcon}
              title="Create a Room"
              text="Get a code to share with your devices or classmates."
              onClick={() => setDialog("create")}
            />
            <ActionTile
              icon={EnterIcon}
              title="Join a Room"
              text="Got a code? Enter it to see what's been shared."
              onClick={() => setDialog("join")}
            />
          </div>

          <ContinueList rooms={remembered} now={now} onContinue={continueRoom} onForget={forgetRoom} />

          <ol className="mt-14 grid gap-8 border-t border-line pt-8 sm:grid-cols-3">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="flex gap-4">
                <span className="font-display text-3xl font-bold leading-none text-accent">{i + 1}</span>
                <span>
                  <span className="block text-sm font-semibold">{title}</span>
                  <span className="mt-1 block text-sm text-muted">{text}</span>
                </span>
              </li>
            ))}
          </ol>
        </section>

        {children}
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex w-full max-w-5xl flex-col gap-3 px-5 py-8 text-sm text-muted sm:flex-row sm:items-center sm:justify-between">
          <span className="inline-flex items-center gap-2 font-semibold text-ink">
            <LogoMark className="size-6" /> PasteRoom
          </span>
          <p>Free, temporary sharing of text, code and files between your devices.</p>
        </div>
      </footer>

      {dialog === "create" && (
        <CreateRoomDialog
          defaultExpiryMs={roomExpiryMs}
          onCreate={createRoom}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "join" && (
        <JoinRoomDialog initialCode={linkedCode ?? ""} onJoin={joinRoom} onClose={() => setDialog(null)} />
      )}
    </div>
  );
}
