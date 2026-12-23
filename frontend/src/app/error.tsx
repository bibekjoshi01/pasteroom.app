"use client";

import Link from "next/link";
import { useEffect } from "react";

import { RefreshIcon } from "@/components/icons";
import { btnGhost, btnPrimary } from "@/components/ui";

/** Shown if a page crashes while rendering. Your rooms are safe: they live on the server. */
export default function Error({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="mx-auto flex min-h-[80svh] w-full max-w-xl flex-1 flex-col items-center justify-center px-5 text-center">
      <h1 className="font-display text-3xl font-bold tracking-tight sm:text-4xl">Something Went Wrong</h1>
      <p className="mt-4 text-muted">
        This page hit an unexpected error. Your rooms and what you shared are safe. Try again, or go back to the
        home page.
      </p>
      {error.digest && <p className="mt-3 font-mono text-xs text-muted">Ref: {error.digest}</p>}
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <button type="button" onClick={reset} className={`${btnPrimary} cursor-pointer`}>
          <RefreshIcon /> Try Again
        </button>
        <Link href="/" className={btnGhost}>
          Home
        </Link>
      </div>
    </main>
  );
}
