"use client";

import { useId } from "react";

import type { ExpiryOption } from "@/lib/config";

/** An on/off switch. The whole row is clickable through its <label>. */
export function Switch({
  id,
  label,
  description,
  checked,
  onChange,
}: {
  id: string;
  label: string;
  description: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label
      htmlFor={id}
      className="flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-line bg-paper px-4 py-3.5"
    >
      <span>
        <span className="block text-sm font-semibold">{label}</span>
        <span id={`${id}-desc`} className="mt-0.5 block text-xs text-muted">
          {description}
        </span>
      </span>
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-describedby={`${id}-desc`}
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-7 w-12 shrink-0 items-center rounded-full transition-colors ${
          checked ? "bg-accent" : "bg-ink/20"
        }`}
      >
        <span
          className={`inline-block size-5 rounded-full bg-surface shadow-sm transition-transform ${
            checked ? "translate-x-6" : "translate-x-1"
          }`}
        />
      </button>
    </label>
  );
}

/** Pick one duration from a row of chips. Native radios underneath, so arrow keys work. */
export function ExpiryChips({
  label,
  name,
  value,
  options,
  onChange,
}: {
  label: string;
  name: string;
  value: number;
  options: readonly ExpiryOption[];
  onChange: (ms: number) => void;
}) {
  const labelId = useId();
  return (
    <div role="radiogroup" aria-labelledby={labelId}>
      <p id={labelId} className="text-sm font-semibold">
        {label}
      </p>
      <div className="mt-2 flex flex-wrap gap-2">
        {options.map((o) => {
          const selected = o.ms === value;
          return (
            <label
              key={o.ms}
              className={`cursor-pointer rounded-full border px-3.5 py-1.5 text-sm font-medium transition has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent ${
                selected ? "border-accent bg-accent text-accent-ink" : "border-line bg-paper hover:border-ink/30"
              }`}
            >
              <input
                type="radio"
                name={name}
                value={o.ms}
                checked={selected}
                onChange={() => onChange(o.ms)}
                aria-label={o.label}
                className="sr-only"
              />
              {o.short}
            </label>
          );
        })}
      </div>
    </div>
  );
}
