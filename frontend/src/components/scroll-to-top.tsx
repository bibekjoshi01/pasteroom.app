"use client";

import { useEffect, useState } from "react";

import { ArrowUpIcon } from "./icons";

/** Floating button in the bottom-right corner; appears once you've scrolled down. */
export function ScrollToTop({ threshold = 400 }: { threshold?: number }) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const update = () => setVisible(window.scrollY > threshold);
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, [threshold]);

  function scrollUp() {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
  }

  return (
    <button
      type="button"
      onClick={scrollUp}
      aria-label="Scroll to Top"
      title="Scroll to Top"
      // Stays in the DOM so it can fade; hidden from keyboard and screen readers until shown.
      tabIndex={visible ? 0 : -1}
      aria-hidden={!visible}
      className={`fixed bottom-6 right-6 z-20 flex size-12 items-center justify-center rounded-full bg-accent text-accent-ink shadow-lg shadow-accent/30 transition duration-200 hover:-translate-y-0.5 hover:brightness-110 active:scale-95 ${
        visible ? "opacity-100" : "pointer-events-none translate-y-3 opacity-0"
      }`}
    >
      <ArrowUpIcon className="size-5" />
    </button>
  );
}
