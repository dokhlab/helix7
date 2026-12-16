"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

/** Switches between the dark (default) and light themes and remembers the choice. */
export function ThemeToggle() {
  const [light, setLight] = useState(false);
  useEffect(() => {
    setLight(document.documentElement.dataset.theme === "light");
  }, []);
  const toggle = () => {
    const next = !light;
    setLight(next);
    if (next) document.documentElement.dataset.theme = "light";
    else delete document.documentElement.dataset.theme;
    try {
      localStorage.setItem("helix7-theme", next ? "light" : "dark");
    } catch {
      /* storage unavailable: the choice lasts for this page only */
    }
  };
  return (
    <button
      onClick={toggle}
      aria-label={light ? "Switch to dark theme" : "Switch to light theme"}
      title={light ? "Dark theme" : "Light theme"}
      className="rounded-lg border border-[var(--color-line)] p-2 text-[var(--color-ink-muted)] transition-colors hover:border-[var(--color-line-bright)] hover:text-[var(--color-ink)]"
    >
      {light ? <Moon size={15} /> : <Sun size={15} />}
    </button>
  );
}
