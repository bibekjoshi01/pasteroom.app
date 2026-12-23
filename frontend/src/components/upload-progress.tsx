"use client";

import type { UploadState } from "@/hooks/use-share-state";
import { formatBytes, formatEta } from "@/lib/format";
import { CloseIcon, FileIcon } from "./icons";

/** An upload plus its measured speed (bytes per second; null until there's enough data). */
export type UploadView = UploadState & { speed: number | null };

type Props = { upload: UploadView; onCancel: () => void };

/** Progress for a batch upload: current file, a bar for the whole batch, size, speed and time left. */
export function UploadProgress({ upload, onCancel }: Props) {
  const { fileName, fileIndex, fileCount, fileSent, fileSize, sent, total, speed } = upload;
  const percent = total > 0 ? Math.floor((sent / total) * 100) : 0;
  // Every byte of this file is sent; the server is still saving it.
  const finishing = fileSize > 0 && fileSent >= fileSize;
  const eta = speed && speed > 0 ? formatEta((total - sent) / speed) : null;

  return (
    <div className="mx-2 mb-2 rounded-xl border border-line bg-paper/60 px-3 py-2.5">
      {/* Announced once per file, not on every percent. */}
      <p role="status" className="sr-only">
        Uploading {fileName}
        {fileCount > 1 && `, file ${fileIndex + 1} of ${fileCount}`}
      </p>
      <div className="flex items-center gap-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-accent/10 text-accent-text">
          <FileIcon />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium" title={fileName}>
            {fileName}
          </p>
          <p className="text-xs text-muted">
            {fileCount > 1 && `File ${fileIndex + 1} of ${fileCount} · `}
            {formatBytes(sent)} of {formatBytes(total)}
            {finishing ? " · Finishing…" : speed ? ` · ${formatBytes(speed)}/s` : ""}
            {!finishing && eta && <span className="hidden sm:inline"> · {eta}</span>}
          </p>
        </div>
        <span className="font-mono text-sm font-semibold tabular-nums text-accent-text" aria-hidden="true">
          {percent}%
        </span>
        <button
          type="button"
          onClick={onCancel}
          aria-label="Cancel Upload"
          title="Cancel Upload"
          className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-full text-muted transition hover:bg-red-500/10 hover:text-red-600 dark:hover:text-red-400"
        >
          <CloseIcon />
        </button>
      </div>

      <div
        role="progressbar"
        aria-label={`Uploading ${fileName}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-valuetext={`${percent}%, ${formatBytes(sent)} of ${formatBytes(total)}`}
        className="mt-2.5 h-1.5 overflow-hidden rounded-full bg-line"
      >
        <div
          className={`h-full rounded-full bg-accent transition-[width] duration-200 ease-out ${finishing ? "animate-pulse" : ""}`}
          style={{ width: `${Math.max(percent, 2)}%` }}
        />
      </div>
    </div>
  );
}
