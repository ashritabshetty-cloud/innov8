import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton-shimmer rounded-xl", className)} />;
}

export function KpiSkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="glass-panel rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <Skeleton className="h-3.5 w-28" />
            <Skeleton className="h-7 w-7 rounded-lg" />
          </div>
          <Skeleton className="h-8 w-32" />
          <Skeleton className="h-3 w-40" />
        </div>
      ))}
    </div>
  );
}

export function ChartSkeleton({ height = "h-[300px]" }: { height?: string }) {
  return (
    <div className="glass-panel rounded-2xl p-5 space-y-4">
      <div className="space-y-2">
        <Skeleton className="h-4 w-52" />
        <Skeleton className="h-3 w-72" />
      </div>
      <Skeleton className={cn("w-full rounded-xl", height)} />
    </div>
  );
}
