import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  BarChart3,
  BrainCircuit,
  ChevronLeft,
  ChevronRight,
  Cpu,
  ExternalLink,
  FlaskConical,
  LayoutDashboard,
  Layers,
  MapPin,
  Menu,
  Settings,
  Sparkles,
  X,
  Zap,
} from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { ThemeSwitcher } from "@/components/ThemeSwitcher";
import { api } from "@/lib/api";
import { useAppContext } from "@/lib/settingsStore";
import { cn } from "@/lib/utils";
import type { HealthResponse } from "@/types/greensched";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { to: "/workloads", label: "Workloads", icon: Layers },
  { to: "/scheduler", label: "AI Scheduler", icon: Sparkles },
  { to: "/map", label: "Energy Intelligence", icon: MapPin },
  { to: "/digital-twin", label: "Digital Twin", icon: Cpu },
  { to: "/predictions", label: "Predictions", icon: BrainCircuit },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/demo", label: "Demo Mode", icon: FlaskConical },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [clock, setClock] = useState<string>("");
  const { settings } = useAppContext();
  const location = useLocation();

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    api
      .getHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    const updateClock = () => {
      const tz = settings.timezone === "UTC" ? "UTC" : "Asia/Kolkata";
      const nowStr = new Intl.DateTimeFormat("en-IN", {
        timeZone: tz,
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      }).format(new Date());
      setClock(`${nowStr} ${settings.timezone}`);
    };
    updateClock();
    const timer = setInterval(updateClock, 1000);
    return () => clearInterval(timer);
  }, [settings.timezone]);

  const currentPageTitle =
    NAV_ITEMS.find((item) => item.to === location.pathname)?.label || "Control Tower";

  return (
    <div className="app-shell flex min-h-screen bg-[#090b0a] text-slate-100">
      {/* Desktop Collapsible Sidebar */}
      <aside
        className={cn(
          "app-sidebar hidden md:flex flex-col shrink-0 border-r border-[#252d28] bg-[#090b0a] transition-all duration-200 ease-out sticky top-0 h-screen z-30",
          collapsed ? "w-[78px]" : "w-[260px]"
        )}
      >
        <div className="flex items-center justify-between border-b border-white/[0.08] px-4 py-4">
          <NavLink to="/" className="min-w-0">
            <BrandLogo compact={collapsed} />
          </NavLink>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white/[0.03] text-slate-400 transition-colors hover:border-emerald-500/40 hover:text-white"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 space-y-1.5 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              title={collapsed ? label : undefined}
              className={({ isActive }) =>
                cn(
                  "app-nav-link group relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-all duration-150",
                  collapsed && "justify-center px-2",
                  isActive
                    ? "bg-[#17211b] text-[#6ddbae] border border-[#2b3a30]"
                    : "text-slate-400 border border-transparent hover:bg-white/[0.04] hover:text-slate-100"
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0 transition-transform duration-200 group-hover:scale-110" />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        {/* System Status Footer */}
        <div className="border-t border-white/[0.08] p-3.5 text-xs">
          {!collapsed ? (
            <div className="space-y-2.5 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-slate-400">
                  <Activity className="h-3.5 w-3.5 text-emerald-400" />
                  API Engine
                </span>
                <span
                  className={cn(
                    "rounded-full px-2 py-0.5 text-[10px] font-semibold",
                    health?.database_connected
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-amber-500/15 text-amber-300"
                  )}
                >
                  {health
                    ? health.database_connected
                      ? "Connected"
                      : "Degraded"
                    : "Offline"}
                </span>
              </div>
              <div className="flex items-center justify-between text-slate-400">
                <span>XGBoost ML</span>
                <span className="font-medium text-slate-200">
                  {health?.ml_model_ready ? "Ready" : "Standby"}
                </span>
              </div>
              <a
                href="http://localhost:8000/docs"
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between border-t border-white/[0.06] pt-2 text-[11px] font-medium text-emerald-400 hover:text-emerald-300"
              >
                <span>OpenAPI Docs</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-2">
              <span
                title={health?.database_connected ? "API Connected" : "API Offline"}
                className={cn(
                  "h-2.5 w-2.5 rounded-full",
                  health?.database_connected
                    ? "bg-emerald-400"
                    : "bg-amber-400"
                )}
              />
            </div>
          )}
        </div>

        <div className="flex items-center gap-3 border-t border-[#252d28] px-4 py-3">
          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-[#303a34] bg-[#151a17] text-[10px] font-bold text-[#6ddbae]">GS</div>
          {!collapsed && <div className="min-w-0"><p className="truncate text-xs font-semibold text-slate-200">GreenSched Operator</p><p className="text-[10px] text-slate-500">Local workspace</p></div>}
        </div>
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-50 md:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 bg-black/75 backdrop-blur-sm"
              onClick={() => setMobileOpen(false)}
            />
            <motion.aside
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ type: "spring", damping: 28, stiffness: 280 }}
              className="fixed inset-y-0 left-0 flex w-72 flex-col border-r border-[#252d28] bg-[#090b0a] p-4"
            >
              <div className="flex items-center justify-between pb-4 border-b border-white/10">
                <BrandLogo />
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close menu"
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <nav className="mt-4 flex-1 space-y-1.5 overflow-y-auto">
                {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={to === "/"}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium",
                        isActive
                          ? "bg-[#17211b] text-[#6ddbae] border border-[#2b3a30]"
                          : "text-slate-300 hover:bg-white/5"
                      )
                    }
                  >
                    <Icon className="h-4 w-4" />
                    <span>{label}</span>
                  </NavLink>
                ))}
              </nav>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Main Content Area */}
      <div className="app-main-shell flex min-w-0 flex-1 flex-col">
        {/* Top Bar */}
        <header className="app-topbar sticky top-0 z-20 flex h-16 items-center justify-between border-b border-[#252d28] bg-[#090b0a]/95 px-4 md:px-7">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="flex h-9 w-9 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-slate-300 md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">
                GreenSched / Energy operations
              </p>
              <h1 className="text-sm font-bold text-white sm:text-base">{currentPageTitle}</h1>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <ThemeSwitcher />
            <div className="hidden sm:flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-slate-300">
              <Zap className="h-3.5 w-3.5 text-emerald-400" />
              <span className="text-slate-400">{settings.organization}</span>
            </div>
          {location.pathname === "/demo" && <span className="hidden rounded-full border border-cyan-300/20 bg-cyan-300/[.07] px-2.5 py-1 text-[10px] font-bold tracking-wider text-cyan-200 sm:inline-flex">DEMO MODE</span>}
          <div className="flex items-center gap-2 rounded-full border border-cyan-500/25 bg-cyan-500/10 px-3 py-1.5 text-xs font-mono text-cyan-300 tabular-nums">
              <span title={health?.database_connected ? "Database connected" : "Backend database unavailable"} className={cn("h-2 w-2 rounded-full", health?.database_connected ? "bg-emerald-400 animate-pulse" : "bg-amber-400")} />
              <span>{clock}</span>
            </div>
          </div>
        </header>

        <main className="app-main mx-auto w-full max-w-[1520px] flex-1 p-4 md:p-8">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.24, ease: "easeOut" }}
          >
            <Outlet />
          </motion.div>
        </main>
      </div>
    </div>
  );
}
