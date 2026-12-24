"use client";

import { useEffect, useRef, useState } from "react";

import type { NewPoll } from "@/lib/api";
import { newBatchId } from "@/lib/batch";
import { MAX_FILE_BYTES } from "@/lib/config";
import { formatBytes } from "@/lib/format";
import type { UploadState } from "@/hooks/use-share-state";
import { CreatePollDialog } from "./create-poll-dialog";
import { ArrowRightIcon, CloseIcon, FileIcon, LockIcon, PaperclipIcon, PollIcon } from "./icons";
import { btnPrimary, btnSmall, card } from "./ui";
import { UploadProgress, type UploadView } from "./upload-progress";

type Props = {
  onShareText: (text: string, batchId?: string | null) => Promise<string | null>;
  onShareFiles: (
    files: File[],
    onProgress?: (upload: UploadState | null) => void,
    signal?: AbortSignal,
    batchId?: string | null,
  ) => Promise<{ shared: File[]; error: string | null }>;
  /** The room's admin: may create polls, and share even when sharing is admin-only. */
  isOwner: boolean;
  /** "Only Admin Can Share" is on and this device isn't the admin. */
  locked: boolean;
  onCreatePoll: (poll: NewPoll) => Promise<string | null>;
};

/** Same file picked twice (or pasted again) shouldn't be queued twice. */
const fileKey = (f: File) => `${f.name}:${f.size}:${f.lastModified}`;

/** Speed is averaged over this window, so the number is steady but still follows changes. */
const SPEED_WINDOW_MS = 3000;

/** One place to share anything: type or paste text, paste a screenshot, attach or drop files. */
export function Composer({ onShareText, onShareFiles, isOwner, locked, onCreatePoll }: Props) {
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [sending, setSending] = useState(false);
  // Files wait here until Share: picking, dropping or pasting never sends by itself.
  const [pending, setPending] = useState<File[]>([]);
  const [upload, setUpload] = useState<UploadView | null>(null);
  const [pollOpen, setPollOpen] = useState(false);
  const uploading = upload !== null;
  const fileInput = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  const samples = useRef<{ at: number; sent: number }[]>([]);

  // Leaving the room (unmounting) stops an upload in flight.
  useEffect(() => () => controller.current?.abort(), []);

  // Closing or reloading the tab mid-upload would lose it: ask first.
  useEffect(() => {
    if (!uploading) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [uploading]);

  // Errors are momentary: clear them after a few seconds.
  useEffect(() => {
    if (!error) return;
    const id = setTimeout(() => setError(null), 6000);
    return () => clearTimeout(id);
  }, [error]);

  const hasText = text.trim().length > 0;
  const canShare = (hasText || pending.length > 0) && !sending && !uploading;

  /** Queue files for the next Share. Oversized ones are refused right away. */
  function addFiles(files: FileList | File[] | null) {
    if (!files || files.length === 0) return;
    const list = [...files]; // copy now: the FileList is cleared when the input resets
    const tooBig = list.filter((f) => f.size > MAX_FILE_BYTES);
    if (tooBig.length) {
      setError(`${tooBig.map((f) => f.name).join(", ")}: over the ${formatBytes(MAX_FILE_BYTES)} limit.`);
    }
    setPending((queued) => {
      const seen = new Set(queued.map(fileKey));
      return [...queued, ...list.filter((f) => f.size <= MAX_FILE_BYTES && !seen.has(fileKey(f)))];
    });
  }

  function removePending(file: File) {
    setPending((queued) => queued.filter((f) => f !== file));
  }

  /**
   * Share sends everything in the composer: the text first, then the files.
   * When that's more than one thing, they share a batch id and show up as one message.
   */
  async function submit() {
    if (!canShare) return;
    setError(null);
    const files = pending;
    const batchId = (hasText ? 1 : 0) + files.length > 1 ? newBatchId() : null;
    if (hasText) {
      const sent = text;
      setSending(true);
      const result = await onShareText(sent, batchId);
      setSending(false);
      if (result !== null) return setError(result); // keep the files queued too
      // Only clear what was sent: anything typed meanwhile stays.
      setText((current) => (current === sent ? "" : current));
    }
    if (files.length > 0) await uploadFiles(files, batchId);
  }

  function trackProgress(state: UploadState | null) {
    if (state === null) return setUpload(null);
    // Measure speed from recent samples only (older ones fall out of the window).
    const at = performance.now();
    const recent = [...samples.current.filter((s) => at - s.at <= SPEED_WINDOW_MS), { at, sent: state.sent }];
    samples.current = recent;
    const first = recent[0];
    const elapsed = (at - first.at) / 1000;
    const speed = elapsed >= 0.5 ? (state.sent - first.sent) / elapsed : null;
    setUpload({ ...state, speed });
  }

  async function uploadFiles(files: File[], batchId: string | null) {
    if (controller.current) return;
    controller.current = new AbortController();
    samples.current = [];
    try {
      const { shared, error } = await onShareFiles(files, trackProgress, controller.current.signal, batchId);
      // What went through leaves the tray; failed or cancelled files stay, ready to retry.
      setPending((queued) => queued.filter((f) => !shared.includes(f)));
      setError(error);
    } finally {
      controller.current = null;
      setUpload(null);
    }
  }

  // Sharing turned admin-only: say so plainly. Only the form is swapped out, so
  // anything typed or queued is still here if the admin turns it back off, and
  // an upload already running stays in view until it finishes.
  if (locked && !uploading) {
    return (
      <section
        aria-label="Sharing Is Admin Only"
        className={`${card} flex items-start gap-3 p-4 sm:items-center sm:p-5`}
      >
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-accent/10 text-accent-text">
          <LockIcon className="size-5" />
        </span>
        <div className="min-w-0">
          <p className="font-display text-base font-bold">Only the Admin Can Share Here</p>
          <p className="mt-0.5 text-sm text-muted">
            You can still view, copy and download everything, and vote in polls.
          </p>
          {error && (
            <p role="alert" className="mt-1 text-xs font-medium text-red-600 dark:text-red-400">
              {error}
            </p>
          )}
        </div>
      </section>
    );
  }

  return (
    <>
    <section
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(e) => {
        // Ignore moves between child elements; only leaving the card counts.
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        addFiles(e.dataTransfer.files);
      }}
      className={`${card} relative p-2 shadow-sm transition focus-within:border-accent focus-within:ring-4 focus-within:ring-accent/15 ${dragging ? "border-accent ring-4 ring-accent/20" : ""}`}
    >
      <label htmlFor="composer" className="sr-only">
        Text to Share
      </label>
      <textarea
        id="composer"
        autoFocus
        value={text}
        rows={4}
        placeholder="Paste or type anything to share…"
        onChange={(e) => setText(e.target.value)}
        onPaste={(e) => {
          // Pasting a screenshot or copied file adds it to the tray (sent on Share).
          if (e.clipboardData.files.length > 0) {
            e.preventDefault();
            addFiles(e.clipboardData.files);
          }
        }}
        className="block min-h-32 w-full resize-y bg-transparent px-4 pb-2 pt-4 font-mono text-[15px] leading-relaxed outline-hidden placeholder:font-sans placeholder:text-muted/80"
      />

      {upload ? (
        <UploadProgress upload={upload} onCancel={() => controller.current?.abort()} />
      ) : (
        pending.length > 0 && (
          <ul aria-label="Files to Share" className="mx-2 mb-2 flex flex-wrap gap-2">
            {pending.map((file) => (
              <li
                key={fileKey(file)}
                className="flex max-w-full items-center gap-2 rounded-xl border border-line bg-paper/60 py-1.5 pl-2 pr-1"
              >
                <span className="grid size-7 shrink-0 place-items-center rounded-lg bg-accent/10 text-accent-text">
                  <FileIcon className="size-4" />
                </span>
                <span className="min-w-0">
                  <span className="block max-w-[14rem] truncate text-xs font-medium" title={file.name}>
                    {file.name}
                  </span>
                  <span className="block text-[11px] text-muted">{formatBytes(file.size)}</span>
                </span>
                <button
                  type="button"
                  onClick={() => removePending(file)}
                  aria-label={`Remove ${file.name}`}
                  title="Remove"
                  className="grid size-7 shrink-0 cursor-pointer place-items-center rounded-full text-muted transition hover:bg-ink/5 hover:text-ink"
                >
                  <CloseIcon className="size-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )
      )}

      <div className="flex items-center gap-3 border-t border-line px-2 pb-1 pt-2">
        <button
          type="button"
          onClick={() => fileInput.current?.click()}
          disabled={uploading}
          className={btnSmall}
        >
          <PaperclipIcon /> <span className="sm:hidden">Attach</span>
          <span className="hidden sm:inline">Attach Files</span>
        </button>
        {isOwner && (
          <button type="button" onClick={() => setPollOpen(true)} aria-haspopup="dialog" className={btnSmall}>
            <PollIcon /> <span className="sm:hidden">Poll</span>
            <span className="hidden sm:inline">Create Poll</span>
          </button>
        )}
        <p className="hidden flex-1 text-xs text-muted sm:block">
          {uploading
            ? "Uploading…"
            : pending.length > 0
              ? "Click Share to send. Add more or remove any first."
              : `Or drop files here (up to ${formatBytes(MAX_FILE_BYTES)})`}
        </p>
        <span className="flex-1 sm:hidden" />
        <button type="button" onClick={() => void submit()} disabled={!canShare} className={btnPrimary}>
          {sending ? "Sharing…" : uploading ? "Uploading…" : "Share"}
          <ArrowRightIcon />
        </button>
      </div>

      {error && (
        <p role="alert" className="px-3 pb-2 pt-1 text-xs font-medium text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {dragging && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center rounded-2xl bg-surface/90 font-display text-xl font-bold text-accent-text">
          Drop to Add
        </div>
      )}

      <input
        ref={fileInput}
        type="file"
        multiple
        className="hidden"
        onChange={(e) => {
          addFiles(e.target.files);
          e.target.value = ""; // allow choosing the same file again
        }}
      />
    </section>
    {/* Outside the drop zone: dropping a file on the dialog mustn't queue it. */}
    {pollOpen && <CreatePollDialog onCreate={onCreatePoll} onClose={() => setPollOpen(false)} />}
    </>
  );
}
