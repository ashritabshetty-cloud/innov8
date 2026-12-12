import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatIST(
  iso: string | null | undefined,
  timezone: "IST" | "UTC" = "IST"
): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const tz = timezone === "UTC" ? "UTC" : "Asia/Kolkata";
  const formatted = new Intl.DateTimeFormat("en-IN", {
    timeZone: tz,
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
  return `${formatted} ${timezone}`;
}

export function getCarbonBadgeStyle(
  carbon: number,
  cleanMax = 360,
  moderateMax = 500,
  elevatedMax = 660
): {
  label: string;
  className: string;
  color: string;
  glow: string;
} {
  if (carbon < cleanMax) {
    return {
      label: "Very Clean",
      className: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
      color: "#10b981",
      glow: "rgba(16, 185, 129, 0.35)",
    };
  }
  if (carbon < moderateMax) {
    return {
      label: "Moderate",
      className: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
      color: "#06b6d4",
      glow: "rgba(6, 182, 212, 0.35)",
    };
  }
  if (carbon < elevatedMax) {
    return {
      label: "Elevated",
      className: "bg-amber-500/15 text-amber-300 border-amber-500/30",
      color: "#f59e0b",
      glow: "rgba(245, 158, 11, 0.35)",
    };
  }
  return {
    label: "Carbon Heavy",
    className: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    color: "#f43f5e",
    glow: "rgba(244, 63, 94, 0.35)",
  };
}

export function formatNumber(value: number, digits = 1): string {
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(value);
}
