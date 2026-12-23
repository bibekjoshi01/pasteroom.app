"use client";

import { useState } from "react";

import { MoonIcon, SunIcon } from "./icons";
import { btnIcon } from "./ui";

const STORAGE_KEY = "localshare.theme";

/**
 * The "dark" class on <html> is the single source of truth. The inline script in
 * layout.tsx sets it before first paint; this button flips it and remembers the choice.
 * Only rendered in the browser (the app is loaded with ssr: false), so reading
 * `document` during the first render is safe.
 */
export function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));

  function toggle() {
    const next = !dark;
    document.documentElement.classList.toggle("dark", next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next ? "dark" : "light");
    } catch {
      /* storage blocked: the theme still changes, it just isn't remembered */
    }
    setDark(next);
  }

  const label = dark ? "Switch to Light Theme" : "Switch to Dark Theme";
  return (
    <button type="button" onClick={toggle} aria-label={label} title={label} className={btnIcon}>
      {dark ? <SunIcon /> : <MoonIcon />}
    </button>
  );
}
