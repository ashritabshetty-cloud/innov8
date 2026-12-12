import { FormEvent, useCallback, useEffect, useState } from "react";
import {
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
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Cpu,
  History,
  Layers,
  Leaf,
  MapPin,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useAppContext } from "@/lib/settingsStore";
import { formatIST } from "@/lib/utils";
import type {
  BatchSimulateResponse,
  DataCenter,
  SchedulerHistoryRead,
  SchedulerOptimizeResponse,
  SchedulerRecommendationItem,
} from "@/types/greensched";

const LOCATION_OPTIONS = [
  "ALL",
  "IN-SO",
  "IN-WE",
  "IN-NO",
  "IN-EA",
  "IN-NE",
  "BLR-SO-03",
  "HYD-SO-04",
  "MAA-SO-05",
  "MUM-WE-01",
  "PUN-WE-02",
  "DEL-NO-06",
  "CCU-EA-07",
  "GAU-NE-08",
];

function toLocalDateTimeInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`;
}

type SchedulerTab = "optimize" | "simulate" | "recommendations" | "history";

export function SchedulerPage() {
  const { settings } = useAppContext();

  const [activeTab, setActiveTab] = useState<SchedulerTab>("optimize");
  const [datacenters, setDatacenters] = useState<DataCenter[]>([]);
  const [recommendations, setRecommendations] = useState<SchedulerRecommendationItem[]>([]);
  const [history, setHistory] = useState<SchedulerHistoryRead[]>([]);

  const [optResult, setOptResult] = useState<SchedulerOptimizeResponse | null>(null);
  const [simResult, setSimResult] = useState<BatchSimulateResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Single Workload Optimize Form State
  const nowHour = new Date();
  nowHour.setMinutes(0, 0, 0);
  const defaultDeadline = new Date(nowHour.getTime() + 24 * 3600 * 1000);

  const [workloadName, setWorkloadName] = useState("IndicLLM-7B Distributed Training");
  const [cpuCores, setCpuCores] = useState(128);
  const [ramGb, setRamGb] = useState(512);
  const [durationHours, setDurationHours] = useState(4);
  const [energyKwh, setEnergyKwh] = useState(480);
  const [earliestTime, setEarliestTime] = useState(toLocalDateTimeInput(nowHour));
  const [deadline, setDeadline] = useState(toLocalDateTimeInput(defaultDeadline));
  const [priority, setPriority] = useState<"low" | "medium" | "high">("medium");
  const [isFlexible, setIsFlexible] = useState(true);
  const [allowedLocations, setAllowedLocations] = useState<string[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem("greensched_eligible_grid_zones") || "[]");
      return Array.isArray(saved) && saved.length ? saved.filter((z) => LOCATION_OPTIONS.includes(z)) : ["ALL"];
    } catch { return ["ALL"]; }
  });
  const [originalLocation, setOriginalLocation] = useState("DEL-NO-06");
  const [saveWorkload, setSaveWorkload] = useState(true);

  // Batch Simulation Form State
  const [simName, setSimName] = useState("Multi-Objective India Fleet Schedule");
  const [usePersisted, setUsePersisted] = useState(false);
  const [batchCount, setBatchCount] = useState(10);

  const loadReferenceData = useCallback(async () => {
    setError(null);
    try {
      const [dcs, recs, hist] = await Promise.all([
        api.getDataCenters(),
        api.getSchedulerRecommendations(),
        api.getSchedulerHistory(30),
      ]);
      setDatacenters(dcs);
      setRecommendations(recs);
      setHistory(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load scheduler telemetry.");
    }
  }, []);

  useEffect(() => {
    loadReferenceData();
  }, [loadReferenceData]);

  const toggleAllowedLocation = (loc: string) => {
    if (loc === "ALL") {
      setAllowedLocations(["ALL"]);
      return;
    }
    const withoutAll = allowedLocations.filter((x) => x !== "ALL");
    if (withoutAll.includes(loc)) {
      const next = withoutAll.filter((x) => x !== loc);
      setAllowedLocations(next.length > 0 ? next : ["ALL"]);
    } else {
      setAllowedLocations([...withoutAll, loc]);
    }
  };

  const handleOptimizeSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.schedulerOptimize({
        workload_name: workloadName,
        cpu_cores: Number(cpuCores),
        ram_gb: Number(ramGb),
        estimated_duration_hours: Number(durationHours),
        estimated_energy_kwh: Number(energyKwh),
        deadline: new Date(deadline).toISOString(),
        priority,
        is_flexible: isFlexible,
        earliest_execution_time: new Date(earliestTime).toISOString(),
        allowed_locations: allowedLocations,
        original_location: originalLocation || null,
        save_workload: saveWorkload,
      });
      setOptResult(res);
      await loadReferenceData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Optimization failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleBatchSimulate = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.schedulerSimulate({
        name: simName,
        use_persisted_workloads: usePersisted,
        workload_count: Number(batchCount),
      });
      setSimResult(res);
      await loadReferenceData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch simulation failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight text-white">
            Intelligent Workload Scheduling
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Find the cleanest feasible time and location for your computing workloads.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant={activeTab === "optimize" ? "default" : "outline"}
            onClick={() => setActiveTab("optimize")}
          >
            <Sparkles className="h-3.5 w-3.5" /> Optimize Workload
          </Button>
          <Button
            size="sm"
            variant={activeTab === "simulate" ? "default" : "outline"}
            onClick={() => setActiveTab("simulate")}
          >
            <Cpu className="h-3.5 w-3.5" /> Batch Simulate
          </Button>
          <Button
            size="sm"
            variant={activeTab === "recommendations" ? "default" : "outline"}
            onClick={() => setActiveTab("recommendations")}
          >
            <MapPin className="h-3.5 w-3.5" /> DC Windows ({recommendations.length})
          </Button>
          <Button
            size="sm"
            variant={activeTab === "history" ? "default" : "outline"}
            onClick={() => setActiveTab("history")}
          >
            <History className="h-3.5 w-3.5" /> History ({history.length})
          </Button>
          <Button size="sm" variant="ghost" onClick={loadReferenceData}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={loadReferenceData} />}

      {/* TAB 1: SINGLE WORKLOAD OPTIMIZER */}
      {activeTab === "optimize" && (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-emerald-400" />
                Workload &amp; Constraint Inputs
              </CardTitle>
              <CardDescription>
                Specify CPU, RAM, energy (kWh), deadline, flexibility, and eligible Indian regions
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleOptimizeSubmit} className="space-y-3.5">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    Workload Name
                  </label>
                  <Input
                    value={workloadName}
                    onChange={(e) => setWorkloadName(e.target.value)}
                    required
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-300">
                      CPU Cores Required
                    </label>
                    <Input
                      type="number"
                      min={1}
                      max={4096}
                      value={cpuCores}
                      onChange={(e) => setCpuCores(Number(e.target.value))}
                      required
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-300">
                      RAM Required (GB)
                    </label>
                    <Input
                      type="number"
                      min={1}
                      max={32768}
                      value={ramGb}
                      onChange={(e) => setRamGb(Number(e.target.value))}
                      required
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-300">
                      Execution Time (Hours)
                    </label>
                    <Input
                      type="number"
                      min={1}
                      max={24}
                      value={durationHours}
                      onChange={(e) => setDurationHours(Number(e.target.value))}
                      required
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-300">
                      Estimated Energy (kWh)
                    </label>
                    <Input
                      type="number"
                      min={1}
                      step="0.5"
                      value={energyKwh}
                      onChange={(e) => setEnergyKwh(Number(e.target.value))}
                      required
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-300">
                      Earliest Execution Time
                    </label>
                    <Input
                      type="datetime-local"
                      value={earliestTime}
                      onChange={(e) => setEarliestTime(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-300">
                      Hard Deadline
                    </label>
                    <Input
                      type="datetime-local"
                      value={deadline}
                      onChange={(e) => setDeadline(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-300">Priority</label>
                    <Select
                      value={priority}
                      onChange={(e) => setPriority(e.target.value as "low" | "medium" | "high")}
                    >
                      <option value="low">Low (Max Carbon Flexibility)</option>
                      <option value="medium">Medium (Balanced)</option>
                      <option value="high">High (Low Latency / Delay)</option>
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-300">
                      Original / Baseline DC
                    </label>
                    <Select
                      value={originalLocation}
                      onChange={(e) => setOriginalLocation(e.target.value)}
                    >
                      <option value="">Auto (Lowest Latency DC)</option>
                      {datacenters.map((dc) => (
                        <option key={dc.id} value={dc.code}>
                          {dc.code} ({dc.city})
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Allowed Data-Centre Locations / Zones
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    {LOCATION_OPTIONS.map((loc) => {
                      const active = allowedLocations.includes(loc);
                      return (
                        <button
                          key={loc}
                          type="button"
                          onClick={() => toggleAllowedLocation(loc)}
                          className={`rounded-lg border px-2 py-1 text-[11px] font-medium transition-colors ${
                            active
                              ? "border-emerald-500/60 bg-emerald-500/20 text-emerald-300"
                              : "border-white/10 bg-white/[0.03] text-slate-400 hover:text-white"
                          }`}
                        >
                          {loc}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-slate-300">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={isFlexible}
                      onChange={(e) => setIsFlexible(e.target.checked)}
                      className="accent-emerald-500"
                    />
                    <span>Flexible Schedule (allow time shifting)</span>
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={saveWorkload}
                      onChange={(e) => setSaveWorkload(e.target.checked)}
                      className="accent-emerald-500"
                    />
                    <span>Save workload to this local demo</span>
                  </label>
                </div>

                <Button type="submit" className="w-full" disabled={loading}>
                  <Sparkles className="h-4 w-4" />
                  {loading ? "Evaluating constraints & forecasts..." : "Optimize Schedule"}
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Optimization Result Panel */}
          <div className="space-y-6 lg:col-span-7">
            {!optResult ? (
              <Card>
                <CardContent className="p-8 text-center">
                  <Sparkles className="mx-auto h-8 w-8 text-emerald-400" />
                  <h3 className="mt-3 text-base font-bold text-white">
                    Ready to Compute Multi-Objective Schedule
                  </h3>
                  <p className="mx-auto mt-1 max-w-md text-xs text-slate-400">
                    Submit your workload parameters on the left to compare the Original Execution Plan
                    against the Optimized Execution Plan across India&apos;s data centres.
                  </p>
                </CardContent>
              </Card>
            ) : (
              <>
                {/* Status & Reason Banner */}
                <div
                  className={`rounded-2xl border p-4 ${
                    optResult.feasible
                      ? "border-emerald-500/40 bg-emerald-500/10"
                      : "border-rose-500/40 bg-rose-500/10"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {optResult.feasible ? (
                        <ShieldCheck className="h-5 w-5 text-emerald-400" />
                      ) : (
                        <ShieldAlert className="h-5 w-5 text-rose-400" />
                      )}
                      <span className="text-sm font-bold text-white">
                        {optResult.feasible
                          ? `Optimized Plan Found · ${optResult.selected_location} (${optResult.selected_grid_zone})`
                          : `Scheduling Infeasible · Deadline Status: ${optResult.deadline_status}`}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant={optResult.feasible ? "default" : "danger"}>
                        Deadline: {optResult.deadline_status}
                      </Badge>
                      <Badge variant={optResult.baseline_valid ? "info" : "warning"}>
                        {optResult.baseline_valid ? "Valid Baseline" : "No Valid Baseline"}
                      </Badge>
                    </div>
                  </div>
                  <p className="mt-2 text-xs text-slate-200">{optResult.reason}</p>

                  {!optResult.feasible && optResult.infeasibility_reasons.length > 0 && (
                    <div className="mt-3 rounded-xl border border-rose-500/30 bg-black/30 p-3">
                      <div className="mb-1 text-[11px] font-semibold uppercase text-rose-300">
                        Why Constraints Failed
                      </div>
                      <ul className="list-disc pl-4 space-y-1 text-xs text-rose-200">
                        {optResult.infeasibility_reasons.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                {/* Original vs Optimized Comparison */}
                {optResult.feasible && optResult.optimized_plan && (
                  <div className="grid gap-4 md:grid-cols-2">
                    {/* Original Execution Plan */}
                    <Card className="border-white/10">
                      <CardHeader className="pb-2">
                        <CardDescription>Original Execution Plan (Baseline)</CardDescription>
                        <CardTitle className="text-base text-slate-200">
                          {optResult.original_plan
                            ? `${optResult.original_plan.location_code} · ${optResult.original_plan.city}`
                            : "No Valid Baseline"}
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-1.5 text-xs text-slate-400 tabular-nums">
                        {optResult.original_plan ? (
                          <>
                            <div>
                              Window:{" "}
                              <strong className="text-slate-200">
                                {formatIST(optResult.original_plan.start_time, settings.timezone)}
                              </strong>{" "}
                              → {formatIST(optResult.original_plan.end_time, settings.timezone)}
                            </div>
                            <div>
                              Grid Carbon:{" "}
                              <strong className="text-amber-300">
                                {optResult.original_plan.avg_carbon_intensity_gco2_kwh.toFixed(1)} gCO2e/kWh
                              </strong>
                            </div>
                            <div>
                              Baseline Emissions:{" "}
                              <strong className="text-rose-300">
                                {optResult.original_plan.estimated_emissions_kg.toFixed(2)} kg CO2e
                              </strong>
                            </div>
                            <div>
                              Post-Alloc Util: CPU {optResult.original_plan.cpu_utilization_after_pct}% · RAM{" "}
                              {optResult.original_plan.ram_utilization_after_pct}% · Power{" "}
                              {optResult.original_plan.power_utilization_after_pct}%
                            </div>
                            {optResult.original_plan.notes && (
                              <div className="text-amber-300">{optResult.original_plan.notes}</div>
                            )}
                          </>
                        ) : (
                          <p>Baseline could not be validated for comparison.</p>
                        )}
                      </CardContent>
                    </Card>

                    {/* Optimized Execution Plan */}
                    <Card className="border-emerald-500/40 bg-emerald-500/5">
                      <CardHeader className="pb-2">
                        <CardDescription className="text-emerald-300">
                          Optimized Execution Plan (Selected)
                        </CardDescription>
                        <CardTitle className="text-base text-white flex items-center justify-between">
                          <span>
                            {optResult.optimized_plan.location_code} · {optResult.optimized_plan.city}
                          </span>
                          <Badge variant="default">
                            {optResult.baseline_valid
                              ? `-${optResult.carbon_savings_kg.toFixed(2)} kg (${optResult.savings_pct.toFixed(1)}%)`
                              : "0 kg claimed"}
                          </Badge>
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-1.5 text-xs text-slate-300 tabular-nums">
                        <div>
                          Window:{" "}
                          <strong className="text-white">
                            {formatIST(optResult.optimized_plan.start_time, settings.timezone)}
                          </strong>{" "}
                          → {formatIST(optResult.optimized_plan.end_time, settings.timezone)}
                        </div>
                        <div>
                          Grid Carbon:{" "}
                          <strong className="text-emerald-400">
                            {optResult.optimized_plan.avg_carbon_intensity_gco2_kwh.toFixed(1)} gCO2e/kWh
                          </strong>{" "}
                          ({optResult.optimized_plan.renewable_share_pct}% RE)
                        </div>
                        <div>
                          Expected Emissions:{" "}
                          <strong className="text-emerald-400">
                            {optResult.optimized_plan.estimated_emissions_kg.toFixed(2)} kg CO2e
                          </strong>{" "}
                          ({optResult.optimized_plan.energy_kwh} kWh)
                        </div>
                        <div>
                          Post-Alloc Util: CPU {optResult.optimized_plan.cpu_utilization_after_pct}% · RAM{" "}
                          {optResult.optimized_plan.ram_utilization_after_pct}% · Power{" "}
                          {optResult.optimized_plan.power_utilization_after_pct}%
                        </div>
                      </CardContent>
                    </Card>
                  </div>
                )}

                {/* Alternative Feasible Options */}
                {optResult.alternative_options.length > 0 && (
                  <Card>
                    <CardHeader>
                      <CardTitle>
                        Alternative Feasible Scheduling Options ({optResult.alternative_options.length})
                      </CardTitle>
                      <CardDescription>
                        Ranked runner-up locations &amp; time windows satisfying all deadline, CPU, RAM, and power constraints
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-white/10 text-[11px] uppercase text-slate-400">
                            <th className="py-2 pr-3">Rank</th>
                            <th className="py-2 pr-3">Location</th>
                            <th className="py-2 pr-3">Window</th>
                            <th className="py-2 pr-3">Carbon</th>
                            <th className="py-2 pr-3">Emissions</th>
                            <th className="py-2 pr-3">Savings</th>
                            <th className="py-2">CPU Util</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-white/[0.06] tabular-nums">
                          {optResult.alternative_options.map((alt) => (
                            <tr key={`${alt.location_code}-${alt.rank}`} className="hover:bg-white/[0.03]">
                              <td className="py-2.5 pr-3 font-mono font-bold text-slate-300">
                                #{alt.rank}
                              </td>
                              <td className="py-2.5 pr-3 font-semibold text-white">
                                {alt.location_code} ({alt.grid_zone})
                              </td>
                              <td className="py-2.5 pr-3 text-slate-300">
                                {formatIST(alt.start_time, settings.timezone)}
                              </td>
                              <td className="py-2.5 pr-3 text-cyan-300">
                                {alt.avg_carbon_intensity_gco2_kwh.toFixed(1)} g
                              </td>
                              <td className="py-2.5 pr-3 text-slate-200">
                                {alt.estimated_emissions_kg.toFixed(2)} kg
                              </td>
                              <td className="py-2.5 pr-3 text-emerald-400 font-semibold">
                                -{alt.carbon_savings_kg.toFixed(2)} kg ({alt.savings_pct.toFixed(1)}%)
                              </td>
                              <td className="py-2.5 text-slate-400">
                                {alt.cpu_utilization_after_pct.toFixed(1)}%
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </CardContent>
                  </Card>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: BATCH MULTI-OBJECTIVE SIMULATION */}
      {activeTab === "simulate" && (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Run Multi-Objective Batch Scheduling Simulation</CardTitle>
              <CardDescription>
                Evaluates cumulative CPU, RAM, Power, and Deadline constraints across a concurrent fleet batch
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleBatchSimulate} className="grid gap-4 sm:grid-cols-4 items-end">
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    Simulation Name
                  </label>
                  <Input value={simName} onChange={(e) => setSimName(e.target.value)} required />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    Batch Size ({batchCount} jobs)
                  </label>
                  <Input
                    type="number"
                    min={2}
                    max={30}
                    value={batchCount}
                    onChange={(e) => setBatchCount(Number(e.target.value))}
                    disabled={usePersisted}
                  />
                </div>
                <div className="flex flex-col gap-2">
                  <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={usePersisted}
                      onChange={(e) => setUsePersisted(e.target.checked)}
                      className="accent-emerald-500"
                    />
                    Use Persisted DB Workloads
                  </label>
                  <Button type="submit" disabled={loading}>
                    <Play className="h-4 w-4" />
                    {loading ? "Simulating..." : "Run Batch Simulation"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          {simResult && (
            <>
              <div className="grid gap-4 sm:grid-cols-4">
                <Card>
                  <CardHeader className="pb-1">
                    <CardDescription>Total Carbon Savings</CardDescription>
                    <CardTitle className="text-2xl font-extrabold text-emerald-400 tabular-nums">
                      {simResult.total_carbon_savings_kg.toFixed(1)} kg
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-slate-400 tabular-nums">
                    {simResult.savings_pct.toFixed(1)}% vs baseline ({simResult.total_baseline_emissions_kg.toFixed(1)} kg)
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="pb-1">
                    <CardDescription>Optimized Emissions</CardDescription>
                    <CardTitle className="text-2xl font-extrabold text-white tabular-nums">
                      {simResult.total_optimized_emissions_kg.toFixed(1)} kg
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-slate-400">
                    CO2e across {simResult.feasible_workloads} feasible jobs
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="pb-1">
                    <CardDescription>Deadline Compliance</CardDescription>
                    <CardTitle className="text-2xl font-extrabold text-cyan-300 tabular-nums">
                      {simResult.deadline_compliance_pct.toFixed(1)}%
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-slate-400">
                    {simResult.feasible_workloads}/{simResult.total_workloads} met SLA
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="pb-1">
                    <CardDescription>Data Source</CardDescription>
                    <CardTitle className="text-sm font-semibold text-slate-200 truncate">
                      {simResult.data_source}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-slate-400">
                    Persisted History #{simResult.history_id}
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Energy &amp; Emissions Distribution Across Indian Data Centres</CardTitle>
                </CardHeader>
                <CardContent className="h-[260px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={simResult.datacenter_load_summary}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                      <XAxis dataKey="datacenter_code" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                      <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "rgba(9, 14, 28, 0.96)",
                          border: "1px solid rgba(255,255,255,0.14)",
                          borderRadius: "10px",
                          color: "#f8fafc",
                        }}
                      />
                      <Legend />
                      <Bar dataKey="energy_kwh" fill="#06b6d4" radius={[4, 4, 0, 0]} name="Energy (kWh)" />
                      <Bar dataKey="emissions_kg" fill="#10b981" radius={[4, 4, 0, 0]} name="Emissions (kg CO2e)" />
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Simulated Workload Placement Decisions ({simResult.results.length})</CardTitle>
                </CardHeader>
                <CardContent className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-white/10 text-[11px] uppercase text-slate-400">
                        <th className="py-2 pr-3">Workload</th>
                        <th className="py-2 pr-3">Original</th>
                        <th className="py-2 pr-3">Selected</th>
                        <th className="py-2 pr-3">Scheduled Window</th>
                        <th className="py-2 pr-3">Baseline → Opt</th>
                        <th className="py-2 pr-3">Saved</th>
                        <th className="py-2">Deadline</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.06] tabular-nums">
                      {simResult.results.map((r, i) => (
                        <tr key={i} className="hover:bg-white/[0.03]">
                          <td className="py-2.5 pr-3 font-semibold text-white">{r.workload_name}</td>
                          <td className="py-2.5 pr-3 text-slate-400">{r.original_location || "—"}</td>
                          <td className="py-2.5 pr-3 font-semibold text-cyan-300">
                            {r.selected_location ? `${r.selected_location} (${r.selected_grid_zone})` : "Infeasible"}
                          </td>
                          <td className="py-2.5 pr-3 text-slate-300">
                            {r.selected_start ? formatIST(r.selected_start, settings.timezone) : "—"}
                          </td>
                          <td className="py-2.5 pr-3 text-slate-300">
                            {r.baseline_emissions_kg?.toFixed(1) ?? "—"} <ArrowRight className="inline h-3 w-3" />{" "}
                            {r.optimized_emissions_kg?.toFixed(1) ?? "—"} kg
                          </td>
                          <td className="py-2.5 pr-3 font-bold text-emerald-400">
                            -{r.carbon_savings_kg.toFixed(1)} kg ({r.savings_pct.toFixed(1)}%)
                          </td>
                          <td className="py-2.5">
                            <Badge variant={r.feasible ? "default" : "danger"}>{r.deadline_status}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </CardContent>
              </Card>
            </>
          )}
        </div>
      )}

      {/* TAB 3: ACTIVE DC RECOMMENDATIONS & LIVE CAPACITY */}
      {activeTab === "recommendations" && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {recommendations.map((rec) => (
            <Card key={rec.datacenter_code} hover>
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-base text-white">
                    {rec.datacenter_code} · {rec.city}
                  </CardTitle>
                  <Badge variant="info">{rec.grid_zone}</Badge>
                </div>
                <CardDescription>{rec.datacenter_name}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs text-slate-300 tabular-nums">
                <div className="flex justify-between">
                  <span className="text-slate-400">Cleanest Upcoming 4h Window:</span>
                  <strong className="text-emerald-400">{rec.ist_window_label}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Predicted Intensity:</span>
                  <strong className="text-white">
                    {rec.predicted_carbon_intensity.toFixed(1)} gCO2e/kWh ({rec.renewable_share_pct}% RE)
                  </strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Available CPU / RAM:</span>
                  <span>
                    {rec.available_cpu_cores} cores · {rec.available_ram_gb} GB
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Available Power / Util:</span>
                  <span>
                    {rec.available_power_kw} kW ({rec.current_utilization_pct}% used)
                  </span>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* TAB 4: PERSISTED SCHEDULER HISTORY */}
      {activeTab === "history" && (
        <Card>
          <CardHeader>
            <CardTitle>Persisted Scheduler Optimization &amp; Simulation History ({history.length})</CardTitle>
            <CardDescription>Stored in PostgreSQL `scheduler_history`</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-white/10 text-[11px] uppercase text-slate-400">
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Workload / Run</th>
                  <th className="py-2 pr-3">Location</th>
                  <th className="py-2 pr-3">Baseline → Opt</th>
                  <th className="py-2 pr-3">Savings</th>
                  <th className="py-2 pr-3">Deadline</th>
                  <th className="py-2">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06] tabular-nums">
                {history.map((h) => (
                  <tr key={h.id} className="hover:bg-white/[0.03]">
                    <td className="py-2.5 pr-3">
                      <Badge variant="secondary">{h.run_type}</Badge>
                    </td>
                    <td className="py-2.5 pr-3 font-semibold text-white">{h.workload_name}</td>
                    <td className="py-2.5 pr-3 text-cyan-300">
                      {h.selected_location ? `${h.selected_location} (${h.selected_grid_zone})` : "—"}
                    </td>
                    <td className="py-2.5 pr-3 text-slate-300">
                      {h.baseline_emissions_kg?.toFixed(2) ?? "—"} →{" "}
                      {h.expected_emissions_kg?.toFixed(2) ?? "—"} kg
                    </td>
                    <td className="py-2.5 pr-3 font-bold text-emerald-400">
                      {h.baseline_valid
                        ? `-${h.carbon_savings_kg.toFixed(2)} kg (${h.savings_pct.toFixed(1)}%)`
                        : "0 kg"}
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge variant={h.feasible ? "default" : "danger"}>{h.deadline_status}</Badge>
                    </td>
                    <td className="py-2.5 text-slate-400 max-w-md truncate" title={h.recommendation_reason}>
                      {h.recommendation_reason}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
