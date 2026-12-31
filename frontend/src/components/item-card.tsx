
"use client";

import { useRef, useState } from "react";

import { formatBytes, timeAgo } from "@/lib/format";
import { linkify } from "@/lib/linkify";
import type { Item } from "@/lib/types";
import { CheckIcon, CopyIcon, DownloadIcon, FileIcon, TextIcon, TrashIcon } from "./icons";
import { Modal } from "./modal";
import { btnGhost, btnSmall, card } from "./ui";

type FileItem = Extract<Item, { kind: "file" }>;
type TextItem = Extract<Item, { kind: "text" }>;

type Props = {
  /** One message: a single item, or everything shared together in one Share (text first). */
  items: Item[];
  now: number;
  onRemove: () => void;
  onEdit: (id: string, text: string) => Promise<string | null>;
  onDownload: (item: Item) => Promise<string | null>;
};

/** How many file names the delete dialog lists before "and N more". */
const PREVIEW_FILES = 3;

export function ItemCard({ items, now, onRemove, onEdit, onDownload }: Props) {
  const [copied, setCopied] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const trashRef = useRef<HTMLButtonElement>(null);

  const first = items[0];
  const texts = items.filter((i): i is TextItem => i.kind === "text");
  const files = items.filter((i): i is FileItem => i.kind === "file");
  const text = texts.map((t) => t.text).join("\n\n");
  const single = items.length === 1;
  const canDelete = items.every((i) => i.canDelete);

  function closeConfirm() {
    setConfirming(false);
    trashRef.current?.focus();
  }

  async function download(item: FileItem) {
    setDownloading(item.id);
    setError(await onDownload(item));
    setDownloading(null);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard needs a secure context (https or localhost) */
    }
  }

  function startEditing(item: TextItem) {
    setEditingId(item.id);
    setEditDraft(item.text);
    setEditError(null);
  }

  function cancelEditing() {
    setEditingId(null);
    setEditDraft("");
    setEditError(null);
  }

  async function saveEdit(item: TextItem) {
    setSavingEdit(true);
    setEditError(null);

    const result = await onEdit(item.id, editDraft);

    setSavingEdit(false);

    if (result) {
      setEditError(result);
      return;
    }

    cancelEditing();
  }

  return (
    <li className={`${card} p-4 sm:p-5`}>
      <div className="flex items-center gap-3">
        <span
          className={`flex size-9 shrink-0 items-center justify-center rounded-xl ${
            first.mine ? "bg-accent text-accent-ink" : "border border-line bg-paper text-muted"
          }`}
          aria-hidden="true"
        >
          {texts.length > 0 ? <TextIcon /> : <FileIcon />}
        </span>
        <p className="min-w-0 flex-1 truncate text-sm">
          <span className="font-semibold">{first.mine ? "You" : first.sender}</span>
          <span className="text-muted"> · {timeAgo(first.createdAt, now)}</span>
          {!single && files.length > 0 && (
            <span className="hidden text-muted sm:inline">
              {" "}
              · {files.length} {files.length === 1 ? "File" : "Files"}
            </span>
          )}
        </p>

        <div className="flex shrink-0 items-center gap-1.5">
          {texts.length > 0 ? (
            <button type="button" onClick={copy} className={btnSmall}>
              {copied ? <CheckIcon /> : <CopyIcon />}
              {copied ? "Copied" : "Copy"}
            </button>
          ) : (
            single && (
              <button
                type="button"
                onClick={() => void download(files[0])}
                disabled={downloading !== null}
                className={btnSmall}
              >
                <DownloadIcon /> {downloading ? "Downloading…" : "Download"}
              </button>
            )
          )}

          {canDelete && (
            <button
              type="button"
              ref={trashRef}
              onClick={() => setConfirming(true)}
              aria-label="Delete for Everyone"
              title="Delete for Everyone"
              aria-haspopup="dialog"
              className={`inline-flex size-8 cursor-pointer items-center justify-center rounded-full text-red-600 transition hover:bg-red-500/10 dark:text-red-400 ${
                confirming ? "bg-red-500/10" : ""
              }`}
            >
              <TrashIcon />
            </button>
          )}
        </div>
      </div>

      {texts.length > 0 && (
        <div className="mt-3 flex flex-col gap-3">
          {texts.map((item) => (
            <div key={item.id} className="min-w-0">
              {editingId === item.id ? (
                <div className="flex flex-col gap-2">
                  <textarea
                    value={editDraft}
                    onChange={(e) => setEditDraft(e.target.value)}
                    disabled={savingEdit}
                    aria-label="Edit shared text"
                    className="min-h-32 w-full resize-y rounded-xl border border-line bg-paper p-4 font-mono text-sm leading-relaxed outline-none focus:border-accent"
                    autoFocus
                  />

                  {editError && (
                    <p role="alert" className="text-xs font-medium text-red-600 dark:text-red-400">
                      {editError}
                    </p>
                  )}

                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={cancelEditing}
                      disabled={savingEdit}
                      className={btnGhost}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      onClick={() => void saveEdit(item)}
                      disabled={savingEdit || !editDraft.trim()}
                      className={btnSmall}
                    >
                      {savingEdit ? "Saving…" : "Save"}
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex flex-col gap-2">
                  <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-xl bg-paper p-4 font-mono text-sm leading-relaxed">
                    {linkify(item.text).map((part, n) =>
                      part.href ? (
                        <a
                          key={n}
                          href={part.href}
                          target="_blank"
                          rel="noopener noreferrer nofollow"
                          className="text-accent-text underline decoration-accent/40 underline-offset-2 transition-colors hover:decoration-accent"
                        >
                          {part.text}
                        </a>
                      ) : (
                        part.text
                      ),
                    )}
                  </pre>

                  {item.canEdit && (
                    <div className="flex justify-end">
                      <button
                        type="button"
                        onClick={() => startEditing(item)}
                        className={btnSmall}
                        aria-label="Edit your shared text"
                      >
                        Edit
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {files.length > 0 && (
        <ul className={`flex flex-col gap-2 ${texts.length > 0 ? "mt-2" : "mt-3"}`} aria-label="Files">
          {files.map((item) => (
            <li key={item.id} className="flex items-center gap-3 rounded-xl bg-paper p-4">
              <FileIcon className="size-7 shrink-0 text-muted" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold" title={item.file.name}>
                  {item.file.name}
                </p>
                <p className="text-xs text-muted">{formatBytes(item.file.size)}</p>
              </div>
              {!single && (
                <button
                  type="button"
                  onClick={() => void download(item)}
                  disabled={downloading !== null}
                  aria-label={`Download ${item.file.name}`}
                  title="Download"
                  className={`${btnSmall} shrink-0`}
                >
                  <DownloadIcon />
                  <span className="hidden sm:inline">
                    {downloading === item.id ? "Downloading…" : "Download"}
                  </span>
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {confirming && (
        <Modal title="Delete for Everyone?" onClose={closeConfirm}>
          <p className="text-sm text-muted">
            This removes {single ? "it" : "the whole message"} from the room on every device and from the server for
            good. It can&apos;t be undone.
          </p>
          <ul className="mt-4 flex flex-col gap-1 rounded-xl bg-paper p-3">
            {texts.length > 0 && (
              <li className="flex items-center gap-3">
                <TextIcon className="size-5 shrink-0 text-muted" />
                <p className="min-w-0 truncate text-sm font-medium">{text}</p>
              </li>
            )}
            {files.slice(0, PREVIEW_FILES).map((item) => (
              <li key={item.id} className="flex items-center gap-3">
                <FileIcon className="size-5 shrink-0 text-muted" />
                <p className="min-w-0 truncate text-sm font-medium">{item.file.name}</p>
              </li>
            ))}
            {files.length > PREVIEW_FILES && (
              <li className="pl-8 text-xs text-muted">and {files.length - PREVIEW_FILES} more</li>
            )}
          </ul>
          <div className="mt-6 grid grid-cols-2 gap-2">
            <button type="button" autoFocus onClick={closeConfirm} className={`${btnGhost} cursor-pointer`}>
              Cancel
            </button>
            <button
              type="button"
              onClick={() => {
                setConfirming(false);
                onRemove();
              }}
              className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-full bg-red-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-red-700 active:scale-[0.98]"
            >
              <TrashIcon /> Delete
            </button>
          </div>
        </Modal>
      )}

      {error && (
        <p role="alert" className="mt-2 text-xs font-medium text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
    </li>
  );
}
