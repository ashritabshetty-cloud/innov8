import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  ArrowRight,
  BatteryCharging,
  CheckCircle2,
  Clock,
  Cpu,
  Gauge,
  Layers,
  Leaf,
  RefreshCw,
  Sparkles,
  Wind,
  Zap,
} from "lucide-react";
import { FallbackBanner } from "@/components/FallbackBanner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { ChartSkeleton, KpiSkeletonGrid } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useAppContext } from "@/lib/settingsStore";
import { formatIST, getCarbonBadgeStyle } from "@/lib/utils";
import type {
  AnalyticsOverview,
  AuditLog,
  GridHistoryResponse,
  GridStatusResponse,
  Workload,
} from "@/types/greensched";

const ZONES = ["IN-SO", "IN-WE", "IN-NO", "IN-EA", "IN-NE"];

export function DashboardPage() {
  const { settings } = useAppContext();

  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [gridStatus, setGridStatus] = useState<GridStatusResponse | null>(null);
  const [gridHistory, setGridHistory] = useState<GridHistoryResponse | null>(null);
  const [workloads, setWorkloads] = useState<Workload[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);

  const [selectedZone, setSelectedZone] = useState("IN-SO");
  const [historyHours, setHistoryHours] = useState(24);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<string>(new Date().toISOString());

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, gs, gh, wl, logs] = await Promise.all([
        api.getAnalyticsOverview(),
        api.getGridStatus(),
        api.getGridHistory(selectedZone, historyHours),
        api.getWorkloads(),
        api.getAuditLogs(10),
      ]);
      setOverview(ov);
      setGridStatus(gs);
      setGridHistory(gh);
      setWorkloads(wl.items);
      setAuditLogs(logs);
      setLastSyncedAt(new Date().toISOString());
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to connect to GreenSched AI backend API at localhost:8000."
      );
    } finally {
      setLoading(false);
    }
  }, [selectedZone, historyHours]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    const intervalSec = settings.autoRefreshSeconds;
    if (!intervalSec || intervalSec <= 0) return;
    const id = setInterval(loadDashboard, intervalSec * 1000);
    return () => clearInterval(id);
  }, [settings.autoRefreshSeconds, loadDashboard]);

  const metrics = useMemo(() => {
    const total = workloads.length;
    const completed = workloads.filter((w) => w.status === "completed").length;
    const pending = workloads.filter(
      (w) => w.status === "pending" || w.status === "scheduled"
    ).length;
    const activeRunning = workloads.filter((w) => w.status === "running").length;
    const totalEnergyKwh = workloads
      .filter((w) => w.status !== "cancelled")
      .reduce((sum, w) => sum + w.estimated_power_kw * w.duration_hours, 0);

    const regions = gridStatus?.regions || [];
    const avgCarbon =
      regions.length > 0
        ? regions.reduce((s, r) => s + r.carbon_intensity_gco2_kwh, 0) / regions.length
        : 0;
    const avgRenewable =
      regions.length > 0
        ? regions.reduce((s, r) => s + r.renewable_pct, 0) / regions.length
        : 0;

    return {
      total,
      completed,
      pending,
      activeRunning,
      totalEnergyKwh,
      avgCarbon,
      avgRenewable,
    };
  }, [workloads, gridStatus]);

  const historyChartData = useMemo(
    () =>
      (gridHistory?.points || []).map((pt) => ({
        label: formatIST(pt.recorded_at, settings.timezone).replace(` ${settings.timezone}`, ""),
        carbon: pt.carbon_intensity_gco2_kwh,
        renewable: pt.renewable_pct,
      })),
    [gridHistory, settings.timezone]
  );

  const generationMixData = useMemo(
    () =>
      (gridStatus?.regions || []).map((r) => ({
        zone: r.grid_zone,
        Solar: Math.round(r.solar_mw / 100) / 10,
        Wind: Math.round(r.wind_mw / 100) / 10,
        Hydro: Math.round(r.hydro_mw / 100) / 10,
        Nuclear: Math.round(r.nuclear_mw / 100) / 10,
        Thermal: Math.round(r.thermal_mw / 100) / 10,
      })),
    [gridStatus]
  );

  const timelineWorkloads = useMemo(
    () =>
      workloads
        .filter((w) => w.status !== "cancelled")
        .slice(0, 6)
        .map((w, idx) => {
          const startMs = w.scheduled_start
            ? new Date(w.scheduled_start).getTime()
            : new Date(w.earliest_start).getTime();
          const baseMs = Date.now() - 2 * 3600 * 1000;
          const offsetHrs = Math.max(0, Math.min(20, (startMs - baseMs) / 3600000));
          const widthPct = Math.max(12, Math.min(48, (w.duration_hours / 24) * 100));
          const leftPct = Math.max(2, Math.min(96 - widthPct, (offsetHrs / 24) * 100));
          return { ...w, leftPct, widthPct, row: idx };
        }),
    [workloads]
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-extrabold tracking-tight text-white">
              Operations overview
            </h2>
            
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Grid operations across configured regions. Updated: <span className="text-slate-200 tabular-nums">{formatIST(lastSyncedAt, settings.timezone)}</span>
            {" · "}Auto-refresh every {settings.autoRefreshSeconds}s
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="outline" size="sm" onClick={loadDashboard} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Link to="/workloads">
            <Button variant="outline" size="sm">
              <Layers className="h-3.5 w-3.5 text-cyan-400" />
              Manage Workloads
            </Button>
          </Link>
          <Link to="/scheduler">
            <Button size="sm">
              <Sparkles className="h-3.5 w-3.5" />
              AI Scheduler
            </Button>
          </Link>
        </div>
      </div>

      <FallbackBanner meta={gridStatus?.source_meta || overview?.source_meta} />

      {error && (
        <ErrorState
          message={error}
          onRetry={loadDashboard}
        />
      )}

      {/* Portfolio summary */}
      {loading && !overview ? (
        <KpiSkeletonGrid count={4} />
      ) : (
        <div className="metric-strip grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardHeader className="pb-1"><CardDescription className="flex items-center justify-between"><span>Carbon emissions avoided</span><Leaf className="h-4 w-4 text-emerald-400" /></CardDescription><CardTitle className="text-2xl font-bold text-emerald-300 tabular-nums">{overview ? overview.total_carbon_savings_kg.toFixed(1) + " kg" : "—"}</CardTitle></CardHeader>
            <CardContent className="text-xs text-slate-400 tabular-nums">{overview ? overview.average_savings_pct.toFixed(1) + "% below the immediate-run baseline" : "Persisted workload estimate"}</CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-1"><CardDescription className="flex items-center justify-between"><span>Workloads scheduled</span><Layers className="h-4 w-4 text-slate-400" /></CardDescription><CardTitle className="text-2xl font-bold text-white tabular-nums">{overview ? metrics.total : "—"}</CardTitle></CardHeader>
            <CardContent className="text-xs text-slate-400 tabular-nums">{metrics.completed} complete · {metrics.pending} queued · {metrics.activeRunning} running</CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-1"><CardDescription className="flex items-center justify-between"><span>Renewable energy share</span><Wind className="h-4 w-4 text-emerald-400" /></CardDescription><CardTitle className="text-2xl font-bold text-white tabular-nums">{gridStatus ? metrics.avgRenewable.toFixed(1) + "%" : "—"}</CardTitle></CardHeader>
            <CardContent className="text-xs text-slate-400 tabular-nums">{(metrics.totalEnergyKwh / 1000).toFixed(2)} MWh estimated portfolio energy</CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-1"><CardDescription className="flex items-center justify-between"><span>Average carbon intensity</span><Activity className="h-4 w-4 text-slate-400" /></CardDescription><CardTitle className="text-2xl font-bold text-white tabular-nums">{gridStatus ? metrics.avgCarbon.toFixed(0) + " g/kWh" : "—"}</CardTitle></CardHeader>
            <CardContent className="text-xs text-slate-400 tabular-nums">Cleanest region now: <strong className="font-semibold text-slate-200">{overview?.cleanest_zone_now || "—"}</strong></CardContent>
          </Card>
        </div>
      )}
      {/* Primary Charts Row */}
      {loading && !gridHistory ? (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-7"><ChartSkeleton /></div>
          <div className="lg:col-span-5"><ChartSkeleton /></div>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Electricity Carbon Intensity Graph */}
          <Card className="lg:col-span-7">
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>Electricity Carbon Intensity Trend ({selectedZone})</CardTitle>
                <CardDescription>
                  Hourly gCO2eq/kWh profile showing daytime solar clean dips
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Select
                  value={selectedZone}
                  onChange={(e) => setSelectedZone(e.target.value)}
                  className="h-8 w-28 text-xs"
                >
                  {ZONES.map((z) => (
                    <option key={z} value={z}>{z}</option>
                  ))}
                </Select>
                <Select
                  value={historyHours}
                  onChange={(e) => setHistoryHours(Number(e.target.value))}
                  className="h-8 w-24 text-xs"
                >
                  <option value={24}>24h</option>
                  <option value={48}>48h</option>
                  <option value={72}>72h</option>
                </Select>
              </div>
            </CardHeader>
            <CardContent className="h-[310px]">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={historyChartData} margin={{ top: 10, right: 14, left: -8, bottom: 0 }}>
                  <defs>
                    <linearGradient id="carbonArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10b981" stopOpacity={0.45} />
                      <stop offset="95%" stopColor="#06b6d4" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={24} />
                  <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} unit=" g" />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "rgba(9, 14, 28, 0.95)",
                      border: "1px solid rgba(255,255,255,0.12)",
                      borderRadius: "12px",
                      color: "#f8fafc",
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="carbon"
                    name="Carbon Intensity (gCO2eq/kWh)"
                    stroke="#10b981"
                    strokeWidth={2.5}
                    fill="url(#carbonArea)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          {/* Energy Generation Mix Chart */}
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle>Energy Generation Mix (GW)</CardTitle>
              <CardDescription>
                Live regional dispatch by source across India&apos;s 5 synchronous grids
              </CardDescription>
            </CardHeader>
            <CardContent className="h-[310px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={generationMixData} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <XAxis dataKey="zone" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                  <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} unit=" GW" />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "rgba(9, 14, 28, 0.95)",
                      border: "1px solid rgba(255,255,255,0.12)",
                      borderRadius: "12px",
                      color: "#f8fafc",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Bar dataKey="Solar" stackId="a" fill="#f59e0b" />
                  <Bar dataKey="Wind" stackId="a" fill="#06b6d4" />
                  <Bar dataKey="Hydro" stackId="a" fill="#10b981" />
                  <Bar dataKey="Nuclear" stackId="a" fill="#6366f1" />
                  <Bar dataKey="Thermal" stackId="a" fill="#475569" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Workload Scheduling Timeline + Regional Comparison */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Workload Scheduling Timeline */}
        <Card className="lg:col-span-7">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Workload Scheduling Timeline (24h Window)</CardTitle>
              <CardDescription>
                AI-slotted execution blocks mapped to clean-energy windows
              </CardDescription>
            </div>
            <Link to="/scheduler" className="text-xs font-semibold text-emerald-400 hover:underline flex items-center gap-1">
              Optimize Queue <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent>
            {timelineWorkloads.length === 0 ? (
              <EmptyState
                icon={<Cpu className="h-5 w-5" />}
                title="No Scheduled Workloads"
                description="Create a compute workload to see its carbon-aware execution window on the timeline."
                action={
                  <Link to="/workloads">
                    <Button size="sm">Add Workload</Button>
                  </Link>
                }
              />
            ) : (
              <div className="space-y-3">
                <div className="flex justify-between text-[10px] font-mono text-slate-500 px-1">
                  <span>NOW</span>
                  <span>+6h</span>
                  <span>+12h</span>
                  <span>+18h</span>
                  <span>+24h</span>
                </div>
                {timelineWorkloads.map((w) => (
                  <div
                    key={w.id}
                    className="rounded-xl border border-white/[0.06] bg-slate-950/60 p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-white">{w.name}</span>
                        <Badge variant={w.status === "completed" ? "default" : "info"}>
                          {w.assigned_datacenter_code || "Pending"}
                        </Badge>
                      </div>
                      <span className="font-mono text-[11px] text-emerald-400 tabular-nums">
                        -{w.carbon_savings_kg.toFixed(1)} kg CO2 ({w.savings_pct.toFixed(0)}%)
                      </span>
                    </div>
                    <div className="relative mt-2.5 h-5 rounded-lg bg-slate-900/90 overflow-hidden border border-white/5">
                      <div
                        className="absolute top-0.5 bottom-0.5 rounded-md bg-gradient-to-r from-emerald-500/80 to-cyan-500/80 px-2 flex items-center text-[10px] font-bold text-slate-950 truncate"
                        style={{ left: `${w.leftPct}%`, width: `${w.widthPct}%` }}
                      >
                        {w.duration_hours}h · {w.required_compute_units}u
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Regional Comparison */}
        <Card className="lg:col-span-5">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Regional Comparison</CardTitle>
              <CardDescription>Live carbon intensity &amp; renewable penetration</CardDescription>
            </div>
            <Link to="/map" className="text-xs font-semibold text-cyan-300 hover:underline">
              Open Map →
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {(gridStatus?.regions || []).map((r) => {
              const band = getCarbonBadgeStyle(
                r.carbon_intensity_gco2_kwh,
                settings.cleanThresholdGco2,
                settings.moderateThresholdGco2,
                settings.alertThresholdGco2
              );
              return (
                <div
                  key={r.grid_zone}
                  onClick={() => setSelectedZone(r.grid_zone)}
                  className={`cursor-pointer rounded-xl border p-3 transition-all ${
                    selectedZone === r.grid_zone
                      ? "border-emerald-500/50 bg-emerald-500/10"
                      : "border-white/[0.06] bg-white/[0.02] hover:bg-white/[0.05]"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-bold text-white">{r.grid_zone}</span>
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${band.className}`}>
                        {band.label}
                      </span>
                    </div>
                    <span className="text-sm font-bold text-white tabular-nums">
                      {r.carbon_intensity_gco2_kwh.toFixed(0)}{" "}
                      <span className="text-xs font-normal text-slate-400">g/kWh</span>
                    </span>
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-slate-400">
                    <span>{r.region_name}</span>
                    <span className="text-emerald-400 font-medium tabular-nums">
                      {r.renewable_pct.toFixed(1)}% RE · {(r.demand_mw / 1000).toFixed(1)} GW load
                    </span>
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      </div>

      {/* Recent Scheduling Activities */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>Recent Scheduling Activities</CardTitle>
            <CardDescription>Live audit stream of workload placements, optimizations, and simulations</CardDescription>
          </div>
          <Link to="/analytics" className="text-xs font-semibold text-emerald-400 hover:underline flex items-center gap-1">
            View Full Analytics <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </CardHeader>
        <CardContent>
          {auditLogs.length === 0 ? (
            <EmptyState
              icon={<Zap className="h-5 w-5" />}
              title="No Recent Activities"
              description="Submit or optimize a workload to populate the scheduling activity log."
            />
          ) : (
            <div className="divide-y divide-white/[0.06]">
              {auditLogs.map((log) => (
                <div
                  key={log.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <Badge variant="secondary" className="font-mono text-[10px] shrink-0">
                      {log.event_type}
                    </Badge>
                    <p className="truncate text-slate-200">{log.message}</p>
                  </div>
                  <span className="text-xs font-mono text-slate-500 tabular-nums shrink-0">
                    {formatIST(log.created_at, settings.timezone)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
