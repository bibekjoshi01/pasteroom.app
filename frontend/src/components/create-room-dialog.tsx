"use client";

import { useState } from "react";

import { generateCode } from "@/lib/code";
import {
  CODE_MAX_LENGTH,
  CODE_MIN_LENGTH,
  EXPIRY_OPTIONS,
  ROOM_NAME_MAX,
} from "@/lib/config";
import type { CreateRoomInput, FieldError } from "@/lib/types";
import { ExpiryChips, Switch } from "./controls";
import { RefreshIcon } from "./icons";
import { Field, Modal } from "./modal";
import { btnGhost, btnPrimary, field } from "./ui";

type Props = {
  defaultExpiryMs: number;
  onCreate: (input: CreateRoomInput) => Promise<FieldError | null>;
  onClose: () => void;
};

export function CreateRoomDialog({
  defaultExpiryMs,
  onCreate,
  onClose,
}: Props) {
  const [name, setName] = useState("");
  const [code, setCode] = useState(generateCode);
  const [isPrivate, setIsPrivate] = useState(false);
  const [password, setPassword] = useState("");
  const [expiryMs, setExpiryMs] = useState(defaultExpiryMs);
  const [error, setError] = useState<FieldError | null>(null);
  const [busy, setBusy] = useState(false);

  const errorFor = (f: FieldError["field"]) =>
    error?.field === f ? error.message : undefined;
  // Editing a field clears its error straight away; other fields keep theirs.
  const clearError = (f: FieldError["field"]) =>
    setError((e) => (e?.field === f ? null : e));

  return (
    <Modal title="New Room" description="" onClose={onClose}>
      <form
        noValidate
        className="flex flex-col gap-5"
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          setBusy(true);
          const result = await onCreate({
            name,
            code,
            password: isPrivate ? password : null,
            expiryMs,
          });
          // On success the app switches to the room view, which unmounts this dialog.
          if (result) {
            setError(result);
            setBusy(false);
          }
        }}
      >
        <Field id="room-name" label="Room Name" error={errorFor("name")}>
          <input
            id="room-name"
            autoFocus
            value={name}
            maxLength={ROOM_NAME_MAX}
            placeholder="e.g. Networks Lab"
            onChange={(e) => {
              setName(e.target.value);
              clearError("name");
            }}
            aria-invalid={Boolean(errorFor("name"))}
            aria-describedby="room-name-msg"
            className={field}
          />
        </Field>

        <Field
          id="room-code"
          label="Room Code"
          hint=""
          error={errorFor("code")}
        >
          <div className="relative">
            <input
              id="room-code"
              value={code}
              maxLength={CODE_MAX_LENGTH}
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              onChange={(e) => {
                setCode(e.target.value.toLowerCase());
                clearError("code");
              }}
              aria-invalid={Boolean(errorFor("code"))}
              aria-describedby="room-code-msg"
              className={`${field} pr-12 font-mono text-lg tracking-[0.15em]`}
            />
            <button
              type="button"
              aria-label="Generate New Code"
              title="Generate New Code"
              onClick={() => {
                setCode(generateCode());
                clearError("code");
              }}
              className="absolute right-2 top-1/2 inline-flex size-9 -translate-y-1/2 items-center justify-center rounded-full text-muted transition hover:bg-ink/5 hover:text-ink"
            >
              <RefreshIcon />
            </button>
          </div>
        </Field>

        <div className="flex flex-col gap-3">
          <Switch
            id="room-private"
            label="Password Protection"
            description=""
            checked={isPrivate}
            onChange={(on) => {
              setIsPrivate(on);
              clearError("password");
            }}
          />
          {isPrivate && (
            <Field
              id="room-password"
              label="Password"
              error={errorFor("password")}
            >
              <input
                id="room-password"
                type="password"
                autoFocus
                autoComplete="new-password"
                value={password}
                placeholder="At least 4 characters"
                onChange={(e) => {
                  setPassword(e.target.value);
                  clearError("password");
                }}
                aria-invalid={Boolean(errorFor("password"))}
                aria-describedby="room-password-msg"
                className={field}
              />
            </Field>
          )}
        </div>

        <ExpiryChips
          label="Delete Room After"
          name="room-expiry"
          value={expiryMs}
          options={EXPIRY_OPTIONS}
          onChange={setExpiryMs}
        />

        {errorFor("form") && (
          <p
            role="alert"
            className="rounded-2xl bg-red-500/10 px-4 py-3 text-sm font-medium text-red-700 dark:text-red-300"
          >
            {errorFor("form")}
          </p>
        )}

        <div className="mt-1 flex gap-2">
          <button type="button" onClick={onClose} className={btnGhost}>
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className={`${btnPrimary} flex-1 py-3`}
          >
            {busy ? "Creating…" : "Create Room"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
