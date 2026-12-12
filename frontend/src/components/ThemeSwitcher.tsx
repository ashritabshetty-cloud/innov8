import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, Monitor, Moon, Sun } from "lucide-react";
import { useTheme, type ThemePreference } from "@/lib/theme";

const OPTIONS: { value: ThemePreference; label: string; Icon: typeof Sun }[] = [
  { value: "light", label: "Light mode", Icon: Sun },
  { value: "dark", label: "Dark mode", Icon: Moon },
  { value: "system", label: "System default", Icon: Monitor },
];

export function ThemeSwitcher() {
  const { preference, resolvedTheme, setPreference } = useTheme();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const selected = OPTIONS.find((option) => option.value === preference) ?? OPTIONS[1];
  const SelectedIcon = selected.Icon;

  useEffect(() => {
    if (!open) return;
    const closeOnPointer = (event: PointerEvent) => {
      if (event.target instanceof Node && !rootRef.current?.contains(event.target)) setOpen(false);
    };
    const closeOnKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", closeOnPointer);
    document.addEventListener("keydown", closeOnKey);
    return () => {
      document.removeEventListener("pointerdown", closeOnPointer);
      document.removeEventListener("keydown", closeOnKey);
    };
  }, [open]);

  return (
    <div className="theme-switcher relative" ref={rootRef}>
      <button
        type="button"
        aria-label={`Theme: ${selected.label}. Change theme`}
        aria-haspopup="menu"
        aria-expanded={open}
        title={`${selected.label} (${resolvedTheme})`}
        onClick={() => setOpen((value) => !value)}
        className="inline-flex h-9 items-center gap-2 rounded-lg border border-[var(--app-border)] bg-[var(--surface-1)] px-2.5 text-sm text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]"
      >
        <SelectedIcon className="h-4 w-4" aria-hidden="true" />
        <span className="hidden sm:inline">Theme</span>
        <ChevronDown className="h-3.5 w-3.5 text-[var(--text-secondary)]" aria-hidden="true" />
      </button>
      {open && (
        <div role="menu" aria-label="Choose color theme" className="theme-menu absolute right-0 top-full z-[80] mt-2 w-48 overflow-hidden rounded-xl border border-[var(--app-border)] bg-[var(--surface-2)] p-1.5 shadow-xl">
          {OPTIONS.map(({ value, label, Icon }) => (
            <button
              key={value}
              type="button"
              role="menuitemradio"
              aria-checked={preference === value}
              onClick={() => { setPreference(value); setOpen(false); }}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] ${preference === value ? "bg-[var(--accent-soft)] text-[var(--text-primary)]" : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text-primary)]"}`}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span className="flex-1">{label}</span>
              {preference === value && <Check className="h-3.5 w-3.5 text-[var(--accent)]" aria-hidden="true" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
