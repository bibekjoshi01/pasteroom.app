"use client";

import { useLayoutEffect, useRef, useState } from "react";

import type { NewPoll } from "@/lib/api";
import { newId } from "@/lib/batch";
import { POLL_OPTION_MAX, POLL_OPTIONS_MAX, POLL_OPTIONS_MIN, POLL_QUESTION_MAX } from "@/lib/config";
import { Switch } from "./controls";
import { CloseIcon, PlusIcon } from "./icons";
import { Field, Modal } from "./modal";
import { btnPrimary, field } from "./ui";

type Props = {
  onCreate: (poll: NewPoll) => Promise<string | null>;
  onClose: () => void;
};

/** "Yes", "yes" and " yes " are the same answer. */
const sameText = (s: string) => s.trim().split(/\s+/).join(" ").toLocaleLowerCase();

export function CreatePollDialog({ onCreate, onClose }: Props) {
  // One id for this draft: if the first Create reached the server but its answer
  // got lost, pressing Create again returns that poll rather than a second one.
  const [pollId] = useState(newId);
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState<string[]>(() => Array(POLL_OPTIONS_MIN).fill(""));
  const [multiple, setMultiple] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [questionError, setQuestionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inputs = useRef<(HTMLInputElement | null)[]>([]);
  // An option field to focus once the options re-render (it was just added or moved).
  const focusAt = useRef<number | null>(null);

  // Layout effect: runs before the browser handles the next key, so nothing
  // typed straight after Enter lands in the wrong field or gets lost.
  useLayoutEffect(() => {
    if (focusAt.current === null) return;
    inputs.current[focusAt.current]?.focus();
    focusAt.current = null;
  }, [options]);

  const filled = options.map((o) => o.trim()).filter(Boolean);
  // Index of an earlier option with the same text, for each option (or -1).
  const duplicateOf = options.map((o, n) =>
    o.trim() ? options.findIndex((other, m) => m < n && sameText(other) === sameText(o)) : -1,
  );
  const hasDuplicates = duplicateOf.some((d) => d !== -1);
  const canAdd = options.length < POLL_OPTIONS_MAX;

  /** Focus option n now if its field exists, else as soon as it renders. */
  function focusOption(n: number, rendered = true) {
    const input = rendered ? inputs.current[n] : null;
    if (input) input.focus();
    else focusAt.current = n;
  }

  function setOption(n: number, value: string) {
    setOptions((all) => all.map((o, m) => (m === n ? value : o)));
    setError(null);
  }

  function addOption(after = options.length - 1) {
    if (!canAdd) return;
    setOptions((all) => [...all.slice(0, after + 1), "", ...all.slice(after + 1)]);
    focusOption(after + 1, false);
  }

  function removeOption(n: number) {
    if (options.length <= POLL_OPTIONS_MIN) return;
    setOptions((all) => all.filter((_, m) => m !== n));
    setError(null);
    focusOption(Math.max(0, n - 1), false);
  }

  async function submit() {
    if (busy) return;
    if (!question.trim()) {
      setQuestionError("Ask a question.");
      return;
    }
    if (filled.length < POLL_OPTIONS_MIN) {
      setError(`Add at least ${POLL_OPTIONS_MIN} options.`);
      focusOption(options.findIndex((o) => !o.trim()));
      return;
    }
    if (hasDuplicates) {
      setError("Each option must be different.");
      return;
    }
    setBusy(true);
    const problem = await onCreate({ id: pollId, question: question.trim(), options: filled, multiple });
    setBusy(false);
    if (problem) setError(problem);
    else onClose();
  }

  return (
    <Modal title="New Poll" description="Everyone in the room can vote. Only you can close it." onClose={onClose}>
      <form
        noValidate
        className="flex flex-col gap-5"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <Field id="poll-question" label="Question" error={questionError ?? undefined}>
          <input
            id="poll-question"
            autoFocus
            value={question}
            maxLength={POLL_QUESTION_MAX}
            placeholder="e.g. Where should we eat?"
            autoComplete="off"
            onChange={(e) => {
              setQuestion(e.target.value);
              setQuestionError(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                focusOption(0);
              }
            }}
            aria-invalid={Boolean(questionError)}
            aria-describedby="poll-question-msg"
            className={field}
          />
        </Field>

        <fieldset>
          <legend className="flex w-full items-baseline justify-between text-sm font-semibold">
            Options
            <span className="text-xs font-normal tabular-nums text-muted">
              {options.length} / {POLL_OPTIONS_MAX}
            </span>
          </legend>
          <ol className="mt-2 flex flex-col gap-2">
            {options.map((value, n) => {
              const dup = duplicateOf[n];
              return (
                <li key={n}>
                  <div className="relative">
                    <span
                      aria-hidden="true"
                      className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-sm tabular-nums text-muted"
                    >
                      {n + 1}.
                    </span>
                    <input
                      ref={(el) => {
                        inputs.current[n] = el;
                      }}
                      value={value}
                      maxLength={POLL_OPTION_MAX}
                      autoComplete="off"
                      aria-label={`Option ${n + 1}`}
                      placeholder={n < POLL_OPTIONS_MIN ? `Option ${n + 1}` : "Another option"}
                      onChange={(e) => setOption(n, e.target.value)}
                      onKeyDown={(e) => {
                        // Enter: next option, or a new one after the last. Backspace on
                        // an empty option removes it. Lists come out quick to type.
                        if (e.key === "Enter") {
                          e.preventDefault();
                          if (n === options.length - 1) {
                            if (value.trim() && canAdd) addOption(n);
                            else if (!canAdd || filled.length >= POLL_OPTIONS_MIN) void submit();
                          } else focusOption(n + 1);
                        } else if (e.key === "Backspace" && value === "" && options.length > POLL_OPTIONS_MIN) {
                          e.preventDefault();
                          removeOption(n);
                        }
                      }}
                      aria-invalid={dup !== -1}
                      className={`${field} pl-10 ${options.length > POLL_OPTIONS_MIN ? "pr-12" : ""}`}
                    />
                    {options.length > POLL_OPTIONS_MIN && (
                      <button
                        type="button"
                        onClick={() => removeOption(n)}
                        aria-label={`Remove Option ${n + 1}`}
                        title="Remove"
                        className="absolute right-2 top-1/2 inline-flex size-9 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full text-muted transition hover:bg-ink/5 hover:text-ink"
                      >
                        <CloseIcon className="size-3.5" />
                      </button>
                    )}
                  </div>
                  {dup !== -1 && (
                    <p className="mt-1 pl-1 text-xs font-medium text-red-600 dark:text-red-400">
                      Same as option {dup + 1}.
                    </p>
                  )}
                </li>
              );
            })}
          </ol>
          {canAdd && (
            <button
              type="button"
              onClick={() => addOption()}
              className="mt-2 inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium text-accent-text transition hover:bg-accent/10"
            >
              <PlusIcon /> Add Option
            </button>
          )}
        </fieldset>

        <Switch
          id="poll-multiple"
          label="Allow Multiple Answers"
          description="People can pick more than one option."
          checked={multiple}
          onChange={setMultiple}
        />

        {error && (
          <p role="alert" className="rounded-xl bg-red-500/10 px-4 py-3 text-sm font-medium text-red-700 dark:text-red-300">
            {error}
          </p>
        )}

        <button type="submit" disabled={busy} className={`${btnPrimary} py-3`}>
          {busy ? "Creating…" : "Create Poll"}
        </button>
      </form>
    </Modal>
  );
}
