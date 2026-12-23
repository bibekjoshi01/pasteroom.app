"use client";

import dynamic from "next/dynamic";

// The app reads browser-only state (localStorage, the URL) on its first render,
// so it is loaded in the browser only. The skeleton below is what the server sends.
const ShareApp = dynamic(() => import("./share-app"), {
  ssr: false,
  loading: () => <Skeleton />,
});

function Skeleton() {
  // Mirrors the home screen layout so nothing jumps when the app appears.
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col px-5 py-5" aria-busy="true">
      <div className="h-8 w-36 animate-pulse rounded-lg bg-line" />
      <div className="mt-24 h-36 w-full max-w-lg animate-pulse rounded-2xl bg-line" />
      <div className="mt-10 grid gap-4 sm:grid-cols-2">
        <div className="h-48 animate-pulse rounded-2xl bg-line" />
        <div className="h-48 animate-pulse rounded-2xl bg-line" />
      </div>
    </div>
  );
}

export function ShareAppLoader() {
  return <ShareApp />;
}
