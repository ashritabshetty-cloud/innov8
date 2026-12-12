import { AlertTriangle, Database, Radio } from "lucide-react";
import { useAppContext } from "@/lib/settingsStore";
import { formatIST } from "@/lib/utils";
import type { DataSourceMeta } from "@/types/greensched";

interface FallbackBannerProps {
  meta?: DataSourceMeta | null;
}

export function FallbackBanner({ meta }: FallbackBannerProps) {
  const { settings } = useAppContext();

  if (!meta) return null;

  const isStaleWarning = Boolean(
    meta.note && meta.note.toLowerCase().includes("stale-data warning")
  );

  if (isStaleWarning) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-rose-500/35 bg-rose-950/25 px-4 py-2.5 text-xs text-rose-200">
        <div className="flex items-center gap-2.5">
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
          <span>
            <strong className="font-semibold text-white">Stale-Data Warning:</strong>{" "}
            {meta.note} (Source: {meta.source_name})
          </span>
        </div>
        <span className="tabular-nums text-rose-200">
          Last Valid Sync: <strong>{formatIST(meta.source_timestamp, settings.timezone)}</strong>
        </span>
      </div>
    );
  }

  if (meta.is_fallback) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-amber-500/25 bg-amber-950/20 px-4 py-2.5 text-xs text-amber-200">
        <div className="flex items-center gap-2.5">
          <Database className="h-4 w-4 shrink-0 text-amber-400" />
          <span>
            <strong className="font-semibold text-amber-100">Fallback / Baseline Data:</strong>{" "}
            {meta.source_name}
            {meta.note ? ` — ${meta.note}` : ""}
          </span>
        </div>
        <span className="tabular-nums text-amber-300/90">
          Last Updated: <strong>{formatIST(meta.source_timestamp, settings.timezone)}</strong>
        </span>
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-500/25 bg-emerald-950/20 px-4 py-2.5 text-xs text-emerald-200">
      <div className="flex items-center gap-2.5">
        <Radio className="h-4 w-4 shrink-0 text-emerald-400 animate-pulse" />
        <span>
          <strong className="font-semibold text-white">Verified Data Source:</strong>{" "}
          {meta.source_name}
        </span>
      </div>
      <span className="tabular-nums text-emerald-300/90">
        Last Updated: {formatIST(meta.source_timestamp, settings.timezone)}
      </span>
    </div>
  );
}
