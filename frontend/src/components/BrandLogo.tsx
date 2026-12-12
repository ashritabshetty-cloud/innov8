import { cn } from "@/lib/utils";

interface BrandLogoProps {
  compact?: boolean;
  className?: string;
}

export function BrandLogo({ compact = false, className }: BrandLogoProps) {
  return (
    <div className={cn("flex items-center gap-3 select-none", className)}>
      <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#303a34] bg-[#151a17]">
        <svg
          viewBox="0 0 36 36"
          className="h-6 w-6"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <path
            d="M18 3L31 10.5V25.5L18 33L5 25.5V10.5L18 3Z"
            stroke="#35C98A"
            strokeWidth="2"
            strokeLinejoin="round"
          />
          <path
            d="M12 20.5C12 15.2 16.4 11 23 11C23 17.6 18.8 22 13.5 22"
            stroke="#34D399"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <path
            d="M19.5 14.5L16.5 19H20.5L17.5 23.5"
            stroke="#6DDBAE"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <defs>
            <linearGradient id="gsGrad" x1="5" y1="3" x2="31" y2="33" gradientUnits="userSpaceOnUse">
              <stop stopColor="#35C98A" />
              <stop offset="1" stopColor="#6DDBAE" />
            </linearGradient>
          </defs>
        </svg>
        <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full bg-emerald-400 ring-2 ring-[#070b14]" />
      </div>

      {!compact && (
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="text-base font-extrabold tracking-tight text-white">
              GreenSched
            </span>
            <span className="rounded-md bg-gradient-to-r from-emerald-400 to-cyan-400 px-1.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wider text-slate-950">
              AI
            </span>
          </div>
          <p className="truncate text-[10px] font-medium uppercase tracking-[0.14em] text-slate-400">
            Carbon Grid Intelligence
          </p>
        </div>
      )}
    </div>
  );
}
