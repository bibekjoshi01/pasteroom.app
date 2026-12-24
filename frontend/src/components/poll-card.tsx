"use client";

import { useRef, useState } from "react";

import { timeAgo } from "@/lib/format";
import type { Poll } from "@/lib/types";
import { CheckIcon, LockIcon, PollIcon, TrashIcon, TrophyIcon } from "./icons";
import { Modal } from "./modal";
import { btnGhost, btnSmall, card } from "./ui";

type Props = {
  poll: Poll;
  now: number;
  onVote: (poll: Poll, optionIds: string[]) => Promise<string | null>;
  onClose: (poll: Poll) => Promise<string | null>;
  onDelete: (poll: Poll) => Promise<string | null>;
};

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function PollCard({ poll, now, onVote, onClose, onDelete }: Props) {
  const [voting, setVoting] = useState(false);
  const [confirm, setConfirm] = useState<"close" | "delete" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const trashRef = useRef<HTMLButtonElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  const picked = new Set(poll.myVotes);
  const counts = poll.options.map((o) => o.votes ?? 0);
  const top = Math.max(0, ...counts);
  const showResults = poll.resultsVisible;

  async function choose(optionId: string) {
    // One vote in flight at a time: each is the whole answer, so they can't cross.
    if (voting || poll.closed) return;
    let next: string[];
    if (poll.multiple) {
      next = picked.has(optionId) ? poll.myVotes.filter((id) => id !== optionId) : [...poll.myVotes, optionId];
    } else {
      next = picked.has(optionId) ? [] : [optionId]; // tap your answer again to take it back
    }
    setVoting(true);
    setError(await onVote(poll, next));
    setVoting(false);
  }

  function dismiss() {
    const back = confirm === "delete" ? trashRef : closeRef;
    setConfirm(null);
    back.current?.focus();
  }

  async function confirmed() {
    const action = confirm;
    setConfirm(null);
    setError(await (action === "close" ? onClose(poll) : onDelete(poll)));
  }

  return (
    <li className={`${card} p-4 sm:p-5`} aria-label={`Poll: ${poll.question}`}>
      <div className="flex items-center gap-3">
        <span
          className={`flex size-9 shrink-0 items-center justify-center rounded-xl ${
            poll.mine ? "bg-accent text-accent-ink" : "border border-line bg-paper text-muted"
          }`}
          aria-hidden="true"
        >
          <PollIcon />
        </span>
        <p className="min-w-0 flex-1 truncate text-sm">
          <span className="font-semibold">{poll.mine ? "You" : poll.sender}</span>
          <span className="text-muted"> · {timeAgo(poll.createdAt, now)}</span>
        </p>
        {poll.canManage && (
          <div className="flex shrink-0 items-center gap-1.5">
            {!poll.closed && (
              <button
                type="button"
                ref={closeRef}
                onClick={() => setConfirm("close")}
                aria-haspopup="dialog"
                className={btnSmall}
              >
                <LockIcon className="size-3.5" /> <span className="hidden sm:inline">Close Poll</span>
                <span className="sm:hidden">Close</span>
              </button>
            )}
            <button
              type="button"
              ref={trashRef}
              onClick={() => setConfirm("delete")}
              aria-label="Delete Poll"
              title="Delete Poll"
              aria-haspopup="dialog"
              className="inline-flex size-8 cursor-pointer items-center justify-center rounded-full text-red-600 transition hover:bg-red-500/10 dark:text-red-400"
            >
              <TrashIcon />
            </button>
          </div>
        )}
      </div>

      <h3 className="mt-3 break-words font-display text-lg font-bold leading-snug tracking-tight">{poll.question}</h3>
      <p className="mt-1.5 flex items-center gap-2 text-xs text-muted">
        <span
          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold ${
            poll.closed ? "bg-ink/5 text-muted" : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"
          }`}
        >
          {poll.closed ? (
            <>
              <LockIcon className="size-3" /> Closed
            </>
          ) : (
            <>
              <span className="size-1.5 rounded-full bg-current" aria-hidden="true" /> Open
            </>
          )}
        </span>
        {poll.closed ? "Final Results" : poll.multiple ? "Pick One or More" : "Pick One"}
      </p>

      <ul className="mt-3 flex flex-col gap-2" aria-label="Options">
        {poll.options.map((option, n) => {
          const votes = counts[n];
          const pct = showResults && poll.voters > 0 ? Math.round((votes / poll.voters) * 100) : 0;
          const mine = picked.has(option.id);
          const winner = poll.closed && top > 0 && votes === top;
          return (
            <li key={option.id}>
              <button
                type="button"
                onClick={() => void choose(option.id)}
                disabled={poll.closed || voting}
                aria-pressed={mine}
                aria-label={
                  showResults
                    ? `${option.text}: ${plural(votes, "vote", "votes")}, ${pct}%${mine ? ", your answer" : ""}`
                    : `${option.text}${mine ? ", your answer" : ""}`
                }
                className={`group relative flex w-full items-center gap-3 overflow-hidden rounded-xl border px-3.5 py-3 text-left transition ${
                  mine ? "border-accent" : "border-line"
                } ${
                  poll.closed
                    ? "cursor-default"
                    : "cursor-pointer hover:border-accent/60 disabled:cursor-wait"
                }`}
              >
                {/* The result bar, behind the text. */}
                {showResults && (
                  <span
                    aria-hidden="true"
                    className={`absolute inset-y-0 left-0 transition-[width] duration-500 ease-out ${
                      mine || winner ? "bg-accent/15" : "bg-ink/5"
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                )}
                <span
                  aria-hidden="true"
                  className={`relative grid size-5 shrink-0 place-items-center border-2 transition ${
                    poll.multiple ? "rounded-md" : "rounded-full"
                  } ${
                    mine
                      ? "border-accent bg-accent text-accent-ink"
                      : `border-ink/25 ${poll.closed ? "" : "group-hover:border-accent/60"}`
                  }`}
                >
                  {mine && <CheckIcon className="size-3" />}
                </span>
                <span className={`relative min-w-0 flex-1 break-words text-sm ${winner ? "font-bold" : "font-medium"}`}>
                  {option.text}
                </span>
                {winner && <TrophyIcon className="relative size-4 shrink-0 text-amber-500" />}
                {showResults && (
                  <span className="relative shrink-0 text-right tabular-nums">
                    <span className="block text-sm font-semibold">{pct}%</span>
                    <span className="block text-[11px] text-muted">{plural(votes, "vote", "votes")}</span>
                  </span>
                )}
              </button>
            </li>
          );
        })}
      </ul>

      <p className="mt-3 text-xs text-muted">
        {plural(poll.voters, "person voted", "people voted")}
        {!poll.closed &&
          (showResults
            ? poll.myVotes.length > 0 && !poll.multiple && " · Tap your answer again to take it back"
            : " · Results show after you vote")}
      </p>

      {error && (
        <p role="alert" className="mt-2 text-xs font-medium text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {confirm && (
        <Modal title={confirm === "close" ? "Close This Poll?" : "Delete This Poll?"} onClose={dismiss}>
          <p className="text-sm text-muted">
            {confirm === "close"
              ? "Voting ends and everyone sees the final results. This can't be undone."
              : "This removes the poll and all its votes for everyone. It can't be undone."}
          </p>
          <p className="mt-4 rounded-xl bg-paper p-3 text-sm font-medium">{poll.question}</p>
          <div className="mt-6 grid grid-cols-2 gap-2">
            <button type="button" autoFocus onClick={dismiss} className={`${btnGhost} cursor-pointer`}>
              Cancel
            </button>
            {confirm === "close" ? (
              <button
                type="button"
                onClick={() => void confirmed()}
                className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-accent-ink transition hover:brightness-110 active:scale-[0.98]"
              >
                <LockIcon /> Close Poll
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void confirmed()}
                className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-full bg-red-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-red-700 active:scale-[0.98]"
              >
                <TrashIcon /> Delete
              </button>
            )}
          </div>
        </Modal>
      )}
    </li>
  );
}
