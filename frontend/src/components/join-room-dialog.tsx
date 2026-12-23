"use client";

import { useState } from "react";

import { CODE_MAX_LENGTH } from "@/lib/config";
import type { JoinResult } from "@/lib/types";
import { Field, Modal } from "./modal";
import { btnGhost, btnPrimary, field } from "./ui";

type Props = {
  initialCode?: string;
  onJoin: (code: string, password?: string) => Promise<JoinResult>;
  onClose: () => void;
};

const PROTECTED_NOTICE = "This room is password protected.";

export function JoinRoomDialog({ initialCode = "", onJoin, onClose }: Props) {
  const [code, setCode] = useState(initialCode);
  const [password, setPassword] = useState("");
  const [needsPassword, setNeedsPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Errors about the code belong under the code field; the rest under the password.
  const passwordError = needsPassword && error !== PROTECTED_NOTICE ? error : null;
  const codeError = needsPassword ? null : error;

  return (
    <Modal title="Join a Room" description="" onClose={onClose}>
      <form
        noValidate
        className="flex flex-col gap-5"
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          setBusy(true);
          const result = await onJoin(code, needsPassword ? password : undefined);
          if (result.ok) return; // the app switches to the room view
          setBusy(false);
          setError(result.error);
          if (result.needsPassword) setNeedsPassword(true);
        }}
      >
        <Field id="join-code" label="" error={codeError ?? undefined}>
          <input
            id="join-code"
            autoFocus={!initialCode}
            value={code}
            maxLength={CODE_MAX_LENGTH + 4}
            placeholder="room code"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            onChange={(e) => {
              setCode(e.target.value);
              // A different code may not need a password: start over.
              setNeedsPassword(false);
              setPassword("");
              setError(null);
            }}
            aria-invalid={Boolean(codeError)}
            aria-describedby="join-code-msg"
            className={`${field} py-4 text-center font-mono text-2xl tracking-[0.25em] placeholder:tracking-[0.25em]`}
          />
        </Field>

        {needsPassword && (
          <Field id="join-password" label="Password" hint={PROTECTED_NOTICE} error={passwordError ?? undefined}>
            <input
              id="join-password"
              type="password"
              autoFocus
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={Boolean(passwordError)}
              aria-describedby="join-password-msg"
              className={field}
            />
          </Field>
        )}

        <div className="mt-1 flex gap-2">
          <button type="submit" disabled={!code.trim() || busy} className={`${btnPrimary} flex-1 py-3`}>
            {busy ? "Joining…" : needsPassword ? "Unlock and Join" : "Join Room"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
