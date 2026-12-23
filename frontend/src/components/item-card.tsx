"use client";

import { useState } from "react";

import { formatBytes, timeAgo } from "@/lib/format";
import type { Item } from "@/lib/types";
import { CheckIcon, CopyIcon, DownloadIcon, FileIcon, TextIcon, TrashIcon } from "./icons";
import { btnSmall, card } from "./ui";

type Props = {
  item: Item;
  now: number;
  onRemove: () => void;
  onDownload: () => Promise<string | null>;
};

export function ItemCard({ item, now, onRemove, onDownload }: Props) {
  const [copied, setCopied] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function download() {
    setDownloading(true);
    setError(await onDownload());
    setDownloading(false);
  }

  async function copy() {
    if (item.kind !== "text") return;
    try {
      await navigator.clipboard.writeText(item.text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard needs a secure context (https or localhost) */
    }
  }

  return (
    <li className={`${card} p-4 sm:p-5`}>
      <div className="flex items-center gap-3">
        <span
          className={`flex size-9 shrink-0 items-center justify-center rounded-xl ${
            item.mine ? "bg-accent text-accent-ink" : "border border-line bg-paper text-muted"
          }`}
          aria-hidden="true"
        >
          {item.kind === "text" ? <TextIcon /> : <FileIcon />}
        </span>
        <p className="min-w-0 flex-1 truncate text-sm">
          <span className="font-semibold">{item.mine ? "You" : item.sender}</span>
          <span className="text-muted"> · {timeAgo(item.createdAt, now)}</span>
        </p>

        <div className="flex shrink-0 items-center gap-1.5">
          {item.kind === "text" ? (
            <button type="button" onClick={copy} className={btnSmall}>
              {copied ? <CheckIcon /> : <CopyIcon />}
              {copied ? "Copied" : "Copy"}
            </button>
          ) : (
            <button type="button" onClick={() => void download()} disabled={downloading} className={btnSmall}>
              <DownloadIcon /> {downloading ? "Downloading…" : "Download"}
            </button>
          )}
          {/* Only your own items, or any item if you created the room. */}
          {item.canDelete && (
            <button
              type="button"
              onClick={onRemove}
              aria-label="Delete for Everyone"
              title="Delete for Everyone"
              className="inline-flex size-8 items-center justify-center rounded-full text-red-600 transition hover:bg-red-500/10 dark:text-red-400"
            >
              <TrashIcon />
            </button>
          )}
        </div>
      </div>

      {item.kind === "text" ? (
        <pre className="mt-3 max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-xl bg-paper p-4 font-mono text-sm leading-relaxed">
          {item.text}
        </pre>
      ) : (
        <div className="mt-3 flex items-center gap-3 rounded-xl bg-paper p-4">
          <FileIcon className="size-7 shrink-0 text-muted" />
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{item.file.name}</p>
            <p className="text-xs text-muted">{formatBytes(item.file.size)}</p>
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-2 text-xs font-medium text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
    </li>
  );
}
