"use client";

import { useEffect, useRef, useState } from "react";

import { MAX_FILE_BYTES } from "@/lib/config";
import { formatBytes } from "@/lib/format";
import { ArrowRightIcon, PaperclipIcon } from "./icons";
import { btnPrimary, btnSmall, card } from "./ui";

type Props = {
  onShareText: (text: string) => Promise<string | null>;
  onShareFiles: (files: File[], onProgress?: (name: string | null) => void) => Promise<string | null>;
};

/** One place to share anything: type or paste text, paste a screenshot, attach or drop files. */
export function Composer({ onShareText, onShareFiles }: Props) {
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [sending, setSending] = useState(false);
  const [uploading, setUploading] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  // Errors are momentary: clear them after a few seconds.
  useEffect(() => {
    if (!error) return;
    const id = setTimeout(() => setError(null), 6000);
    return () => clearTimeout(id);
  }, [error]);

  async function submit() {
    if (sending || !text.trim()) return;
    setSending(true);
    const result = await onShareText(text);
    setSending(false);
    setError(result);
    if (result === null) setText("");
  }

  async function shareFiles(files: FileList | File[] | null) {
    if (!files || files.length === 0) return;
    const list = [...files]; // copy now: the FileList is cleared when the input resets
    setError(await onShareFiles(list, setUploading));
  }

  return (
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
        void shareFiles(e.dataTransfer.files);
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
        onKeyDown={(e) => {
          // Enter shares (fast path); Shift+Enter inserts a new line.
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void submit();
          }
        }}
        onPaste={(e) => {
          // Pasting a screenshot or copied file shares it directly.
          if (e.clipboardData.files.length > 0) {
            e.preventDefault();
            void shareFiles(e.clipboardData.files);
          }
        }}
        className="block min-h-32 w-full resize-y bg-transparent px-4 pb-2 pt-4 font-mono text-[15px] leading-relaxed outline-hidden placeholder:font-sans placeholder:text-muted/80"
      />

      <div className="flex items-center gap-3 border-t border-line px-2 pb-1 pt-2">
        <button
          type="button"
          onClick={() => fileInput.current?.click()}
          disabled={uploading !== null}
          className={btnSmall}
        >
          <PaperclipIcon /> Attach Files
        </button>
        {uploading !== null ? (
          <p role="status" className="min-w-0 flex-1 truncate text-xs font-medium text-accent-text">
            Uploading {uploading}…
          </p>
        ) : (
        <p className="hidden flex-1 text-xs text-muted sm:block">
          <kbd className="font-sans font-semibold text-ink">Enter</kbd> to share ·{" "}
          <kbd className="font-sans font-semibold text-ink">Shift+Enter</kbd> new line · drop files here (up to{" "}
          {formatBytes(MAX_FILE_BYTES)})
        </p>
        )}
        {uploading === null && <span className="flex-1 sm:hidden" />}
        <button type="button" onClick={() => void submit()} disabled={!text.trim() || sending} className={btnPrimary}>
          {sending ? "Sharing…" : "Share"} <ArrowRightIcon />
        </button>
      </div>

      {error && (
        <p role="alert" className="px-3 pb-2 pt-1 text-xs font-medium text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {dragging && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center rounded-3xl bg-surface/90 font-display text-xl font-bold text-accent-text">
          Drop to Share
        </div>
      )}

      <input
        ref={fileInput}
        type="file"
        multiple
        className="hidden"
        onChange={(e) => {
          void shareFiles(e.target.files);
          e.target.value = ""; // allow choosing the same file again
        }}
      />
    </section>
  );
}
