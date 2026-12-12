import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  Activity,
  ArrowRight,
  BrainCircuit,
  Cpu,
  Database,
  Globe2,
  Layers,
  Leaf,
  MapPin,
  Play,
  Radio,
  Server,
  ShieldCheck,
  Sparkles,
  Sun,
  Wind,
  Zap,
} from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { ThemeSwitcher } from "@/components/ThemeSwitcher";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { getCarbonBadgeStyle } from "@/lib/utils";
import type { AnalyticsOverview, GridHistoryResponse, RegionSnapshot } from "@/types/greensched";

const HOW_IT_WORKS = [
  {
    step: "01",
    title: "Real-Time India Grid Telemetry",
    description:
      "Ingests hourly generation mix (solar, wind, hydro, nuclear, thermal) and carbon intensity across IN-SO, IN-WE, IN-NO, IN-EA, and IN-NE.",
    icon: Radio,
    accent: "text-slate-300 border-[#303a34]",
  },
  {
    step: "02",
    title: "XGBoost 48h Carbon Forecasting",
    description:
      "Predicts future grid carbon intensity with confidence bounds and pinpoints the Top-3 cleanest continuous execution windows per region.",
    icon: BrainCircuit,
    accent: "text-slate-300 border-[#303a34]",
  },
  {
    step: "03",
    title: "Multi-Constraint AI Optimization",
    description:
      "Routes flexible compute jobs across configured candidate regions while honoring SLA deadlines, network latency ceilings, PUE, and capacity.",
    icon: Sparkles,
    accent: "text-slate-300 border-[#303a34]",
  },
  {
    step: "04",
    title: "SimPy Digital Twin Verification",
    description:
      "Stress-tests scheduling strategies against finite cluster queues before deployment to guarantee SLA compliance and verifiable CO2 cuts.",
    icon: Cpu,
    accent: "text-slate-300 border-[#303a34]",
  },
];

const TECH_STACK = [
  { name: "FastAPI + Pydantic v2", role: "Async REST Core", icon: Zap },
  { name: "PostgreSQL + SQLAlchemy", role: "Persistent Fleet State", icon: Database },
  { name: "XGBoost & Scikit-learn", role: "Carbon Intensity ML", icon: BrainCircuit },
  { name: "SimPy Discrete-Event", role: "Digital Twin Engine", icon: Cpu },
  { name: "React 18 + TypeScript", role: "Cinematic SaaS UI", icon: Layers },
  { name: "Recharts + React Leaflet", role: "Live Grid Visuals", icon: Globe2 },
];

export function LandingPage() {
  const [regions, setRegions] = useState<RegionSnapshot[]>([]);
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [selectedZone, setSelectedZone] = useState<string>("IN-SO");
  const [isLiveBackend, setIsLiveBackend] = useState<boolean>(false);
  const [gridHistory, setGridHistory] = useState<GridHistoryResponse | null>(null);

  useEffect(() => {
    Promise.all([api.getGridStatus(), api.getAnalyticsOverview()])
      .then(([gs, ov]) => {
        if (gs.regions?.length) {
          setRegions(gs.regions);
          setSelectedZone(ov.cleanest_zone_now || gs.regions[0].grid_zone);
        }
        setOverview(ov);
        setIsLiveBackend(!gs.source_meta.is_fallback);
      })
      .catch(() => {
      setIsLiveBackend(false);
      });
  }, []);

  useEffect(() => {
    api.getGridHistory(selectedZone, 48).then(setGridHistory).catch(() => setGridHistory(null));
  }, [selectedZone]);

  const activeRegion = regions.find((r) => r.grid_zone === selectedZone) || regions[0] || null;

  return (
    <div className="min-h-screen bg-[#04070d] text-slate-100 overflow-x-hidden">
      {/* Top Glass Header */}
      <header className="landing-nav sticky top-0 z-40 border-b border-white/[0.08] bg-[#04070d]/80">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <Link to="/">
            <BrandLogo />
          </Link>

          <nav className="hidden items-center gap-6 text-sm font-medium text-slate-300 lg:flex">
            <Link to="/dashboard" className="hover:text-emerald-300 transition-colors">
              Dashboard
            </Link>
            <Link to="/workloads" className="hover:text-emerald-300 transition-colors">
              Workloads
            </Link>
            <Link to="/map" className="hover:text-emerald-300 transition-colors">
              India Energy Map
            </Link>
            <Link to="/scheduler" className="hover:text-emerald-300 transition-colors">
              AI Scheduler
            </Link>
            <Link to="/digital-twin" className="hover:text-emerald-300 transition-colors">
              Digital Twin
            </Link>
            <Link to="/analytics" className="hover:text-emerald-300 transition-colors">
              Analytics
            </Link>
          </nav>

          <div className="flex items-center gap-2.5">
            <ThemeSwitcher />
            <Link to="/digital-twin" className="hidden sm:block">
              <Button variant="outline" size="sm">
                <Cpu className="h-3.5 w-3.5 text-cyan-400" />
                Digital Twin
              </Button>
            </Link>
            <Link to="/dashboard">
              <Button size="sm">
                Launch Console
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Full-Screen Cinematic Hero */}
      <section className="hero-section relative flex min-h-[78vh] items-center overflow-hidden border-b border-white/[0.08] py-16 sm:py-20">
        {/* Animated Data Centre Background Visual */}
        <div className="hero-visual pointer-events-none absolute inset-0">
          <div className="hero-photo" aria-hidden="true" />
          <div
            className="absolute inset-0 opacity-25"
            style={{
              backgroundImage:
                "linear-gradient(to right, rgba(34,211,238,0.08) 1px, transparent 1px), linear-gradient(to bottom, rgba(16,185,129,0.08) 1px, transparent 1px)",
              backgroundSize: "56px 56px",
              maskImage: "radial-gradient(ellipse 75% 70% at 50% 40%, black 35%, transparent 100%)",
            }}
          />
          <div className="absolute inset-0 bg-gradient-to-r from-[#090b0a]/35 via-transparent to-[#090b0a]/20" />

          {/* Animated SVG Data Centre Topology Backdrop */}
          <svg
            viewBox="0 0 1200 700"
            className="absolute right-[-6%] top-6 h-[680px] w-[900px] opacity-35"
            fill="none"
          >
            <motion.path
              d="M150 420 C 320 260, 480 260, 650 380 S 940 460, 1080 220"
              stroke="url(#heroLine1)"
              strokeWidth="2"
              strokeDasharray="8 8"
              animate={{ strokeDashoffset: [0, -64] }}
              transition={{ repeat: Infinity, duration: 5, ease: "linear" }}
            />
            <motion.path
              d="M220 520 C 390 420, 540 160, 740 240 S 960 360, 1060 480"
              stroke="url(#heroLine2)"
              strokeWidth="1.6"
              strokeDasharray="6 10"
              animate={{ strokeDashoffset: [0, 64] }}
              transition={{ repeat: Infinity, duration: 6, ease: "linear" }}
            />
            {[
              { x: 260, y: 340, label: "Candidate region", color: "#22d3ee" },
              { x: 520, y: 270, label: "Candidate region", color: "#34d399" },
              { x: 740, y: 240, label: "Candidate region", color: "#60a5fa" },
              { x: 920, y: 340, label: "Candidate region", color: "#34d399" },
            ].map((node, i) => (
              <g key={node.label}>
                <motion.circle
                  cx={node.x}
                  cy={node.y}
                  r="22"
                  stroke={node.color}
                  strokeOpacity="0.35"
                  animate={{ r: [18, 30, 18], opacity: [0.5, 0.15, 0.5] }}
                  transition={{ repeat: Infinity, duration: 3 + i * 0.6 }}
                />
                <circle cx={node.x} cy={node.y} r="6" fill={node.color} />
                <rect
                  x={node.x + 12}
                  y={node.y - 12}
                  width="112"
                  height="22"
                  rx="6"
                  fill="rgba(7,11,20,0.85)"
                  stroke="rgba(255,255,255,0.12)"
                />
                <text
                  x={node.x + 20}
                  y={node.y + 3}
                  fill="#cbd5e1"
                  fontSize="10"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {node.label}
                </text>
              </g>
            ))}
            <defs>
              <linearGradient id="heroLine1" x1="150" y1="420" x2="1080" y2="220">
                <stop stopColor="#10b981" />
                <stop offset="1" stopColor="#22d3ee" />
              </linearGradient>
              <linearGradient id="heroLine2" x1="220" y1="520" x2="1060" y2="480">
                <stop stopColor="#3b82f6" />
                <stop offset="1" stopColor="#10b981" />
              </linearGradient>
            </defs>
          </svg>
        </div>

        <div className="relative z-10 mx-auto grid max-w-7xl gap-12 px-4 sm:px-6 lg:grid-cols-12 lg:items-center">
          {/* Left Hero Copy */}
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
            className="space-y-7 lg:col-span-7"
          >
          <div className="inline-flex items-center gap-2 border-l-2 border-emerald-400 pl-3 py-1 text-xs font-semibold text-emerald-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
              <span>India energy intelligence for compute</span>
              <span className="text-slate-500">·</span>
              <span className="text-cyan-300">5 grid regions · configurable candidate sites</span>
            </div>

            <h1 className="max-w-3xl text-4xl font-extrabold tracking-tight text-white sm:text-5xl lg:text-6xl leading-[1.08]">
              Compute when<br />
              <span className="whitespace-nowrap text-[#6ddbae]">the grid is cleaner.</span>
            </h1>

            <p className="max-w-2xl text-base leading-relaxed text-slate-300 sm:text-lg">
              GreenSched AI intelligently schedules flexible computing workloads around cleaner electricity, regional energy availability and operational deadlines.
            </p>

            <div className="flex flex-wrap items-center gap-4 pt-1">
              <Link to="/scheduler">
                <Button size="lg" className="h-12 px-7 text-base">
                  <Sparkles className="h-4 w-4" />
                  Explore GreenSched
                </Button>
              </Link>
              <Link to="/digital-twin">
                <Button variant="outline" size="lg" className="h-12 px-7 text-base border-cyan-500/30 hover:border-cyan-400/60">
                  <Play className="h-4 w-4 text-cyan-400" />
                  See how it works
                </Button>
              </Link>
              <Link to="/dashboard">
                <Button variant="ghost" size="lg" className="h-12 text-slate-300">
                Open workspace <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
            </div>

            {/* Carbon Savings Statistics Strip */}
            <div className="hero-metrics grid grid-cols-2 gap-x-6 gap-y-4 border-t border-white/15 pt-5 sm:grid-cols-4">
              <div>
                <p className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                  CO2 Avoided
                </p>
                <p className="mt-1 text-xl font-semibold text-emerald-400 tabular-nums">
                  {overview ? `${overview.total_carbon_savings_kg.toFixed(0)} kg` : "Unavailable"}
                </p>
                <p className="text-[11px] text-slate-400">Persisted workload estimate</p>
              </div>
              <div>
                <p className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                  Avg Reduction
                </p>
                <p className="mt-1 text-xl font-semibold text-cyan-400 tabular-nums">
                  {overview ? `${overview.average_savings_pct.toFixed(1)}%` : "Unavailable"}
                </p>
                <p className="text-[11px] text-slate-400">Vs immediate run</p>
              </div>
              <div>
                <p className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                  Cleanest Grid
                </p>
                <p className="mt-1 text-xl font-semibold text-white tabular-nums">
                  {overview?.cleanest_zone_now ?? "Unavailable"}
                </p>
                <p className="text-[11px] text-emerald-400 tabular-nums">
                  {overview ? `${overview.cleanest_zone_carbon.toFixed(0)} gCO2/kWh` : "Regional data unavailable"}
                </p>
              </div>
              <div>
                <p className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                  Compute Pool
                </p>
                <p className="mt-1 text-xl font-semibold text-white tabular-nums">
                  {overview ? `${overview.total_compute_units}u` : "Unavailable"}
                </p>
                <p className="text-[11px] text-slate-400">
                  {overview ? `Across ${overview.total_datacenters} configured centres` : "Backend data unavailable"}
                </p>
              </div>
            </div>
          </motion.div>

          {/* Right Live Grid Intelligence Preview */}
          <motion.div
            initial={{ opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.55, delay: 0.1 }}
            className="lg:col-span-5"
          >
            <div className="glass-panel rounded-3xl p-6 border-emerald-500/20 shadow-2xl shadow-emerald-950/50">
              <div className="flex items-center justify-between border-b border-white/10 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <Activity className="h-4 w-4 text-emerald-400" />
                    <h2 className="text-sm font-bold text-white">
                      Live Grid Intelligence Preview
                    </h2>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Click any Indian regional grid to inspect live carbon dispatch
                  </p>
                </div>
                <Badge variant={isLiveBackend ? "default" : "info"}>
                  {isLiveBackend ? "External Data" : regions.length ? "Baseline Estimate" : "Unavailable"}
                </Badge>
              </div>
              {!isLiveBackend && regions.length > 0 && (
                <p className="mt-3 text-[11px] text-amber-300/80">Fallback baseline values, not live measured telemetry.</p>
              )}

              {/* Region Selector Pills */}
              <div className="mt-4 flex flex-wrap gap-1.5">
                  {regions.map((r) => {
                  const active = r.grid_zone === activeRegion?.grid_zone;
                  return (
                    <button
                      key={r.grid_zone}
                      type="button"
                      onClick={() => setSelectedZone(r.grid_zone)}
                      className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-all ${
                        active
                          ? "bg-emerald-500 text-slate-950 shadow-md shadow-emerald-500/25"
                          : "border border-white/10 bg-white/[0.03] text-slate-300 hover:bg-white/[0.08]"
                      }`}
                    >
                      {r.grid_zone}
                    </button>
                  );
                })}
              </div>

              {/* Active Region Card */}
              {!activeRegion && <div className="py-8 text-center text-xs text-slate-500">Regional grid data is unavailable. Check the backend connection.</div>}
              {activeRegion && (
                <div className="mt-5 space-y-4">
                  <div className="rounded-2xl border border-white/10 bg-slate-950/70 p-4">
                    <div className="flex items-start justify-between">
                      <div>
                        <p className="text-xs font-medium text-slate-400">
                          {activeRegion.region_name}
                        </p>
                        <p className="mt-1 text-3xl font-extrabold text-white tabular-nums">
                          {activeRegion.carbon_intensity_gco2_kwh.toFixed(0)}{" "}
                          <span className="text-sm font-medium text-slate-400">gCO2eq/kWh</span>
                        </p>
                      </div>
                      <span
                        className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold ${
                          getCarbonBadgeStyle(activeRegion.carbon_intensity_gco2_kwh).className
                        }`}
                      >
                        {getCarbonBadgeStyle(activeRegion.carbon_intensity_gco2_kwh).label}
                      </span>
                    </div>

                    {/* Renewable Progress */}
                    <div className="mt-4">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-slate-400">Renewable Share</span>
                        <span className="font-bold text-emerald-400 tabular-nums">
                          {activeRegion.renewable_pct.toFixed(1)}%
                        </span>
                      </div>
                      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-800">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-cyan-400 transition-all duration-500"
                          style={{ width: `${Math.min(100, activeRegion.renewable_pct)}%` }}
                        />
                      </div>
                    </div>
                  </div>

                  {/* Generation Breakdown */}
                  <div className="grid grid-cols-3 gap-2.5 text-xs">
                    <div className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-3">
                      <div className="flex items-center gap-1.5 text-amber-300">
                        <Sun className="h-3.5 w-3.5" />
                        <span>Solar</span>
                      </div>
                      <p className="mt-1 font-bold text-white tabular-nums">
                        {(activeRegion.solar_mw / 1000).toFixed(1)} GW
                      </p>
                    </div>
                    <div className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-3">
                      <div className="flex items-center gap-1.5 text-cyan-300">
                        <Wind className="h-3.5 w-3.5" />
                        <span>Wind</span>
                      </div>
                      <p className="mt-1 font-bold text-white tabular-nums">
                        {(activeRegion.wind_mw / 1000).toFixed(1)} GW
                      </p>
                    </div>
                    <div className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-3">
                      <div className="flex items-center gap-1.5 text-emerald-300">
                        <Server className="h-3.5 w-3.5" />
                        <span>Demand</span>
                      </div>
                      <p className="mt-1 font-bold text-white tabular-nums">
                        {(activeRegion.demand_mw / 1000).toFixed(1)} GW
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-1">
                    <Link
                      to="/map"
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-cyan-300 hover:text-cyan-200"
                    >
                      <MapPin className="h-3.5 w-3.5" />
                      Inspect on India Energy Map
                    </Link>
                    <Link
                      to="/workloads"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 hover:text-emerald-300"
                    >
                      Manage Workloads <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </div>
              )}
            </div>
          </motion.div>
        </div>
      </section>

      <section className="problem-section mx-auto grid max-w-7xl gap-8 border-b border-[#252d28] px-4 py-14 sm:px-6 lg:grid-cols-[.8fr_1.2fr] lg:items-end">
        <div><p className="text-[10px] font-semibold uppercase tracking-[.2em] text-emerald-400">The problem</p><h2 className="mt-3 max-w-lg text-3xl font-semibold leading-tight tracking-tight text-white">When and where compute runs changes its footprint.</h2></div>
        <p className="max-w-2xl text-sm leading-7 text-slate-400">Electricity carbon intensity shifts with generation and demand. Flexible jobs can use those regional signals to find a cleaner execution window while respecting capacity, network and deadline constraints.</p>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div><p className="text-[11px] font-semibold uppercase tracking-[.18em] text-slate-500">Energy intelligence</p><h2 className="mt-2 text-2xl font-bold tracking-tight text-white">Read the grid before you schedule.</h2><p className="mt-2 max-w-xl text-sm text-slate-400">Regional carbon and renewable signals help identify cleaner operating windows.</p></div>
          <Link to="/map" className="text-sm font-medium text-slate-300 transition-colors hover:text-white">Explore all regions <ArrowRight className="ml-1 inline h-4 w-4" /></Link>
        </div>
        <div className="mt-7 flex gap-3 overflow-x-auto pb-3">
          {regions.length ? regions.map((region) => (
            <button key={region.grid_zone} type="button" onClick={() => { setSelectedZone(region.grid_zone); window.scrollTo({ top: 0, behavior: "smooth" }); }} className={"min-w-[220px] flex-1 border p-4 text-left transition-colors " + (selectedZone === region.grid_zone ? "border-[#46534b] bg-[#151a17]" : "border-[#252d28] bg-[#111512] hover:bg-[#151a17]")}>
              <span className="font-mono text-[11px] text-slate-500">{region.grid_zone}</span>
              <span className="mt-4 block text-2xl font-semibold tabular-nums text-white">{region.carbon_intensity_gco2_kwh.toFixed(0)} <span className="text-xs font-normal text-slate-400">gCO₂e/kWh</span></span>
              <span className="mt-2 block text-xs text-slate-400">{region.renewable_pct.toFixed(1)}% renewable · {(region.demand_mw / 1000).toFixed(1)} GW demand</span>
            </button>
          )) : <div className="w-full border border-[#252d28] bg-[#111512] p-5 text-sm text-slate-400">Regional grid readings are unavailable. Start the backend to load current fallback or live data.</div>}
        </div>
        <p className="mt-1 text-[10px] text-slate-500">{isLiveBackend ? "Live external source" : "Baseline estimate"} · Regional signals are grid-level data, not city-specific measurements.</p>
      </section>
      <section className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
        <div className="grid gap-8 border-y border-[#252d28] py-7 lg:grid-cols-[1.5fr_.5fr]">
          <div>
            <div className="mb-4 flex flex-wrap items-end justify-between gap-3"><div><p className="text-[10px] font-semibold uppercase tracking-[.18em] text-slate-500">Regional signal / {selectedZone}</p><h3 className="mt-1 text-lg font-semibold text-white">Carbon intensity over the last 48 hours</h3></div><p className="text-xs text-slate-500">gCO₂e per kWh</p></div>
            <div className="h-60">
              {gridHistory?.points.length ? <ResponsiveContainer width="100%" height="100%"><AreaChart data={gridHistory.points} margin={{ top: 8, right: 10, left: -16, bottom: 0 }}><defs><linearGradient id="landingCarbon" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#40c98a" stopOpacity={.22}/><stop offset="100%" stopColor="#40c98a" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="var(--chart-grid)" vertical={false}/><XAxis dataKey="recorded_at" tickFormatter={(value) => new Date(value).toLocaleTimeString([], { hour: "2-digit" })} tick={{ fill: "var(--chart-label)", fontSize: 10 }} minTickGap={35}/><YAxis tick={{ fill: "var(--chart-label)", fontSize: 10 }} width={42}/><Tooltip labelFormatter={(value) => new Date(String(value)).toLocaleString()} contentStyle={{ background: "var(--surface-1)", borderColor: "var(--app-border)", borderRadius: 6, color: "var(--text-primary)" }}/><Area type="monotone" dataKey="carbon_intensity_gco2_kwh" name="Carbon intensity" stroke="#40c98a" strokeWidth={2} fill="url(#landingCarbon)"/></AreaChart></ResponsiveContainer> : <div className="grid h-full place-items-center border border-dashed border-[#252d28] text-xs text-slate-500">Grid history is unavailable. Check the API connection.</div>}
            </div>
          </div>
          <div className="flex flex-col justify-between border-t border-[#252d28] pt-5 lg:border-l lg:border-t-0 lg:pl-7 lg:pt-0"><div><p className="text-[10px] font-semibold uppercase tracking-[.18em] text-slate-500">Selected region</p><p className="mt-2 font-mono text-xs text-emerald-400">{activeRegion?.grid_zone ?? selectedZone}</p><p className="mt-3 text-3xl font-semibold tracking-tight text-white tabular-nums">{activeRegion ? activeRegion.carbon_intensity_gco2_kwh.toFixed(0) : "—"}<span className="ml-2 text-xs font-normal text-slate-500">gCO₂e/kWh</span></p><p className="mt-3 text-xs leading-5 text-slate-400">{activeRegion ? `${activeRegion.renewable_pct.toFixed(1)}% renewable generation · ${(activeRegion.demand_mw / 1000).toFixed(1)} GW regional demand` : "Regional data unavailable"}</p></div><Link to="/map" className="mt-6 inline-flex items-center gap-2 text-xs font-semibold text-emerald-400">Explore India grid map <ArrowRight className="h-3.5 w-3.5"/></Link></div>
        </div>
      </section>
      {/* How It Works Section */}
      <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-emerald-400">
              Intelligent scheduling
            </p>
            <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
              From grid signal to a feasible execution plan.
            </h2>
          </div>
          <Link to="/scheduler">
            <Button variant="outline" size="sm">
              Try AI Scheduler <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>

        <div className="workflow-steps mt-10 grid gap-x-7 gap-y-3 sm:grid-cols-2 lg:grid-cols-4">
          {HOW_IT_WORKS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.step}
                className="glass-panel glass-card-hover flex min-w-[270px] max-w-[320px] flex-1 flex-col justify-between p-6"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <div
                      className={`flex h-11 w-11 items-center justify-center rounded-xl border bg-[#151a17] ${item.accent}`}
                    >
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="font-mono text-xs font-bold text-slate-500">
                      STEP {item.step}
                    </span>
                  </div>
                  <h3 className="mt-5 text-base font-bold text-white">{item.title}</h3>
                  <p className="mt-2 text-xs leading-relaxed text-slate-400">
                    {item.description}
                  </p>
                </div>
                <div className="mt-5 flex items-center gap-1.5 text-[11px] font-semibold text-emerald-400">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  SLA & Latency Protected
                </div>
              </div>
            );
          })}
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-12 sm:px-6">
        <div className="grid overflow-hidden border border-[#252d28] bg-[#111512] lg:grid-cols-[1.1fr_.9fr]">
          <div className="flex flex-col justify-center p-7 sm:p-10">
            <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-slate-500">Digital twin</p>
            <h2 className="mt-3 max-w-lg text-3xl font-bold tracking-tight text-white">Test the plan against a working fleet model.</h2>
            <p className="mt-4 max-w-xl text-sm leading-6 text-slate-400">Run traditional, carbon-aware, and multi-region strategies through the discrete-event simulator. Compare workload placement, wait time, SLA outcomes, and estimated emissions.</p>
            <div className="mt-7 flex flex-wrap items-center gap-5 text-xs text-slate-400"><span>{overview?.total_datacenters ?? 0} configured candidate centres</span><span>{overview?.total_workloads ?? 0} persisted workloads</span></div>
            <Link to="/digital-twin" className="mt-7 inline-flex items-center gap-2 text-sm font-semibold text-white hover:text-[#6ddbae]">Experience Digital Twin <ArrowRight className="h-4 w-4" /></Link>
          </div>
          <div className="border-t border-[#252d28] p-6 sm:p-8 lg:border-l lg:border-t-0">
            <div className="flex items-center justify-between"><div><p className="text-sm font-semibold text-white">Regional signal path</p><p className="mt-1 text-xs text-slate-500">Live view from the configured grid regions</p></div><span className={"h-2 w-2 rounded-full " + (regions.length ? "bg-[#35c98a]" : "bg-slate-600")} /></div>
            <div className="mt-6 space-y-2">
              {regions.slice(0, 4).map((region, index) => <div key={region.grid_zone} className="flex items-center gap-3 border-b border-[#252d28] py-3 last:border-0"><span className="w-7 font-mono text-[10px] text-slate-600">0{index + 1}</span><span className="flex-1 font-mono text-xs text-slate-300">{region.grid_zone}</span><span className="text-xs tabular-nums text-slate-400">{region.carbon_intensity_gco2_kwh.toFixed(0)} g/kWh</span><span className="w-14 text-right text-xs tabular-nums text-emerald-300">{region.renewable_pct.toFixed(0)}%</span></div>)}
              {!regions.length && <p className="py-6 text-sm text-slate-500">Grid region signals appear when the API is connected.</p>}
            </div>
            <Link to="/scheduler" className="mt-4 inline-flex items-center gap-2 border-t border-[#252d28] pt-4 text-xs font-semibold text-slate-300 hover:text-white">Build an optimized schedule <ArrowRight className="h-3.5 w-3.5" /></Link>
          </div>
        </div>
      </section>

      <section className="border-y border-[#252d28] bg-[#111512]">
        <div className="mx-auto grid max-w-7xl gap-8 px-4 py-12 sm:px-6 lg:grid-cols-[.7fr_1.3fr] lg:items-center">
          <div><p className="text-[11px] font-semibold uppercase tracking-[.18em] text-slate-500">Measurable impact</p><h2 className="mt-2 text-2xl font-bold tracking-tight text-white">Make efficiency visible.</h2><p className="mt-2 text-sm text-slate-400">Persisted workload estimates and simulation results are reported separately from measured grid data.</p></div>
          <div className="grid grid-cols-2 gap-y-6 sm:grid-cols-4 sm:gap-4">
            <div><p className="text-[10px] uppercase tracking-wider text-slate-500">Avoided emissions</p><p className="mt-2 text-xl font-semibold tabular-nums text-emerald-300">{overview ? overview.total_carbon_savings_kg.toFixed(0) + " kg" : "—"}</p></div>
            <div><p className="text-[10px] uppercase tracking-wider text-slate-500">Estimated reduction</p><p className="mt-2 text-xl font-semibold tabular-nums text-white">{overview ? overview.average_savings_pct.toFixed(1) + "%" : "—"}</p></div>
            <div><p className="text-[10px] uppercase tracking-wider text-slate-500">Scheduled jobs</p><p className="mt-2 text-xl font-semibold tabular-nums text-white">{overview?.total_workloads ?? "—"}</p></div>
            <div><p className="text-[10px] uppercase tracking-wider text-slate-500">Configured compute</p><p className="mt-2 text-xl font-semibold tabular-nums text-white">{overview ? overview.total_compute_units.toLocaleString() : "—"}</p></div>
          </div>
        </div>
      </section>
      {/* Footer */}
      <footer className="border-t border-white/[0.08] bg-[#03050a] py-10">
        <div className="mx-auto flex max-w-7xl flex-col gap-6 px-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="space-y-2">
            <BrandLogo />
            <p className="text-xs text-slate-500">
              Carbon-aware workload scheduling across India&apos;s 5 synchronous power grids.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-5 text-xs text-slate-400">
            <Link to="/dashboard" className="hover:text-emerald-300">
              Dashboard
            </Link>
            <Link to="/workloads" className="hover:text-emerald-300">
              Workloads
            </Link>
            <Link to="/map" className="hover:text-emerald-300">
              India Map
            </Link>
            <Link to="/scheduler" className="hover:text-emerald-300">
              AI Scheduler
            </Link>
            <Link to="/digital-twin" className="hover:text-emerald-300">
              Digital Twin
            </Link>
            <Link to="/analytics" className="hover:text-emerald-300">
              Analytics
            </Link>
            <Link to="/settings" className="hover:text-emerald-300">
              Settings
            </Link>
            <a
              href="http://localhost:8000/docs"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-emerald-400 hover:underline"
            >
              <Leaf className="h-3.5 w-3.5" />
              Swagger API
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
