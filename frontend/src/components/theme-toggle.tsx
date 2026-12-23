"use client";

import { useSyncExternalStore } from "react";

import { MoonIcon, SunIcon } from "./icons";
import { btnIcon } from "./ui";

const STORAGE_KEY = "pasteroom.theme";

// The "dark" class on <html> is the single source of truth. The inline script in
// layout.tsx sets it before first paint; this button flips it and remembers the choice.
function subscribe(onChange: () => void): () => void {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}
const isDark = () => document.documentElement.classList.contains("dark");
// The server can't know the theme; React swaps in the real value right after hydration.
const serverIsDark = () => false;

export function ThemeToggle() {
  const dark = useSyncExternalStore(subscribe, isDark, serverIsDark);

  function toggle() {
    const next = !dark;
    document.documentElement.classList.toggle("dark", next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next ? "dark" : "light");
    } catch {
      /* storage blocked: the theme still changes, it just isn't remembered */
    }
  }

  const label = dark ? "Switch to Light Theme" : "Switch to Dark Theme";
  return (
    <button type="button" onClick={toggle} aria-label={label} title={label} className={btnIcon}>
      {dark ? <SunIcon /> : <MoonIcon />}
    </button>
  );
}
