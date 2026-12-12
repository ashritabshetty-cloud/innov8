import { useCallback, useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { Activity, ArrowDownRight, ArrowUpRight, BarChart3, Clock3, Database, Leaf, LoaderCircle, Play, RotateCcw, ShieldCheck, Zap } from "lucide-react";
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import type { SimulationRun } from "@/types/greensched";

const SCENARIOS = [
  { key: "traditional", title: "Traditional scheduling", caption: "Run at arrival · baseline allocation", color: "#94a3b8", Icon: Clock3 },
  { key: "carbon", title: "Carbon-aware scheduling", caption: "Shift flexible jobs into cleaner hours", color: "#34d399", Icon: Leaf },
  { key: "multi_region", title: "Multi-region intelligent", caption: "Choose a cleaner eligible virtual region", color: "#38bdf8", Icon: Activity },
] as const;

const isDemoRun = (run: SimulationRun) => run.config_json.demo_mode === true;
const scenarioKey = (run: SimulationRun) => String(run.config_json.scheduler_mode ?? "");
const format = (value: number | undefined, digits = 1) => value == null || !Number.isFinite(value) ? "—" : value.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

export function DemoModePage() {
  const [runs, setRuns] = useState<SimulationRun[]>([]);
  const [selected, setSelected] = useState("multi_region");
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  const loadSaved = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setRuns((await api.getSimulations(100)).filter(isDemoRun));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load saved demo runs.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void loadSaved(); }, [loadSaved]);

  const runDemo = async () => {
    setRunning(true);
    setError("");
    try {
      const nextRuns = await api.runDemoComparison();
      setRuns(nextRuns);
      setSelected("multi_region");
    } catch (e) {
      setError(e instanceof Error ? e.message : "The demonstration run failed.");
    } finally {
      setRunning(false);
    }
  };

  const latestByScenario = useMemo(() => {
    const latest = new Map<string, SimulationRun>();
    for (const run of runs) {
      const key = scenarioKey(run);
      if (!latest.has(key)) latest.set(key, run);
    }
    return latest;
  }, [runs]);
  const chartData = useMemo(() => {
    const rows = [...latestByScenario.values()];
    const maxHours = Math.max(0, ...rows.map((run) => run.timeline_json.length));
    return Array.from({ length: maxHours }, (_, hour) => {
      const point: Record<string, number> = { hour };
      for (const scenario of SCENARIOS) {
        const run = latestByScenario.get(scenario.key);
        const metric = run?.timeline_json[hour];
        if (metric) point[scenario.key] = metric.optimized_emissions_kg;
      }
      return point;
    });
  }, [latestByScenario]);
  const chosenRun = latestByScenario.get(selected);
  const hasAll = SCENARIOS.every((scenario) => latestByScenario.has(scenario.key));

  return <div className="space-y-6 pb-8">
    <motion.header initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .35 }} className="relative overflow-hidden rounded-3xl border border-cyan-300/15 bg-gradient-to-br from-cyan-950/55 via-slate-950/80 to-emerald-950/35 p-6 shadow-[0_28px_80px_-46px_rgba(34,211,238,.4)] sm:p-8">
      <div className="pointer-events-none absolute -right-12 -top-24 h-72 w-72 rounded-full bg-cyan-400/10 blur-3xl" />
      <div className="relative flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
        <div className="max-w-2xl">
          <div className="mb-4 flex flex-wrap items-center gap-2"><Badge variant="info">PRESENTATION MODE</Badge><Badge variant="warning">SIMULATED · NOT MEASURED</Badge></div>
          <p className="text-[10px] font-bold uppercase tracking-[.28em] text-cyan-300">GreenSched AI · Reproducible benchmark</p>
          <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-white sm:text-4xl">Show the scheduling trade-off.</h2>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-slate-300">Run the same seeded workload mix through three policies. Each result comes from the SimPy engine and is saved with its configuration for review.</p>
        </div>
        <Button size="lg" onClick={() => void runDemo()} disabled={running} className="min-w-52 shadow-lg shadow-emerald-950/40">
          {running ? <LoaderCircle className="h-4 w-4 animate-spin" /> : runs.length ? <RotateCcw className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          {running ? "Running 3 scenarios…" : "Run all 3 scenarios"}
        </Button>
      </div>
      <div className="relative mt-7 grid gap-2 border-t border-white/[.08] pt-4 text-[11px] text-slate-400 sm:grid-cols-3">
        <span className="flex items-center gap-2"><Database className="h-3.5 w-3.5 text-cyan-300"/>Dataset: greensched-india-grid-demo-v1</span>
        <span className="flex items-center gap-2"><ShieldCheck className="h-3.5 w-3.5 text-emerald-300"/>Fixed random seed: 42 · deterministic workload arrivals</span>
        <span className="flex items-center gap-2"><Zap className="h-3.5 w-3.5 text-amber-300"/>48-hour horizon · 32 workloads · four virtual nodes</span>
      </div>
    </motion.header>

    {error && <ErrorState title="Demo Mode could not load" message={error} onRetry={() => void loadSaved()} />}

    <section aria-label="Demonstration scenarios" className="grid gap-3 lg:grid-cols-3">
      {SCENARIOS.map((scenario, index) => {
        const run = latestByScenario.get(scenario.key);
        const active = selected === scenario.key;
        const Icon = scenario.Icon;
        return <motion.button key={scenario.key} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * .07, duration: .3 }} type="button" onClick={() => setSelected(scenario.key)} className={`group rounded-2xl border p-4 text-left transition duration-200 hover:-translate-y-0.5 hover:bg-white/[.04] ${active ? "border-cyan-300/30 bg-cyan-400/[.07] shadow-[0_12px_40px_-25px_rgba(34,211,238,.5)]" : "border-white/[.08] bg-slate-950/55"}`}>
          <div className="flex items-start justify-between gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl border border-white/[.08] bg-white/[.035]" style={{ color: scenario.color }}><Icon className="h-5 w-5"/></span>{run ? <Badge variant="default">Persisted</Badge> : <Badge variant="secondary">Ready</Badge>}</div>
          <h3 className="mt-4 text-sm font-bold text-white">{scenario.title}</h3><p className="mt-1 text-xs text-slate-400">{scenario.caption}</p>
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-white/[.07] pt-3"><div><p className="text-[10px] text-slate-500">Scenario emissions</p><p className="mt-1 font-mono text-sm font-semibold text-white">{run ? `${format(run.optimized_emissions_kg)} kg` : "Awaiting run"}</p></div><div><p className="text-[10px] text-slate-500">Avoided vs baseline</p><p className={`mt-1 font-mono text-sm font-semibold ${run && run.carbon_savings_kg < 0 ? "text-rose-300" : "text-emerald-300"}`}>{run ? `${format(run.carbon_savings_kg)} kg` : "Awaiting run"}</p></div></div>
        </motion.button>;
      })}
    </section>

    {loading && !runs.length ? <div className="grid gap-3 lg:grid-cols-3">{[0, 1, 2].map((i) => <div key={i} className="skeleton-shimmer h-36 rounded-2xl" />)}</div> : null}

    {hasAll ? <>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(290px,.8fr)]">
        <Card className="overflow-hidden"><CardHeader className="border-b border-white/[.06] bg-white/[.015]"><div className="flex items-center justify-between gap-3"><div><CardTitle className="flex items-center gap-2"><BarChart3 className="h-4 w-4 text-cyan-300"/>Hourly emissions by policy</CardTitle><CardDescription>Persisted SimPy replay · kg CO₂e per hour</CardDescription></div><Badge variant="warning">48H SAMPLE</Badge></div></CardHeader><CardContent><div className="h-[300px] pt-3"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData}><defs><linearGradient id="demoMulti" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#38bdf8" stopOpacity={.25}/><stop offset="100%" stopColor="#38bdf8" stopOpacity={0}/></linearGradient><linearGradient id="demoCarbon" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#34d399" stopOpacity={.2}/><stop offset="100%" stopColor="#34d399" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="rgba(148,163,184,.1)" vertical={false}/><XAxis dataKey="hour" tick={{ fill: "#64748b", fontSize: 10 }} tickFormatter={(v) => `H${v}`}/><YAxis tick={{ fill: "#64748b", fontSize: 10 }} width={44}/><Tooltip contentStyle={{ background: "#08111e", border: "1px solid #243244", borderRadius: 12, fontSize: 11 }} labelFormatter={(v) => `Hour ${v}`}/><Legend wrapperStyle={{ fontSize: 10 }}/><Area type="monotone" dataKey="traditional" stroke="#94a3b8" fill="#94a3b8" fillOpacity={.08} name="Traditional"/><Area type="monotone" dataKey="carbon" stroke="#34d399" fill="url(#demoCarbon)" name="Carbon-aware"/><Area type="monotone" dataKey="multi_region" stroke="#38bdf8" fill="url(#demoMulti)" name="Multi-region"/></AreaChart></ResponsiveContainer></div></CardContent></Card>

        <Card><CardHeader><CardTitle>Selected scenario</CardTitle><CardDescription>{SCENARIOS.find((item) => item.key === selected)?.title}</CardDescription></CardHeader><CardContent>{chosenRun ? <div className="space-y-4"><div className="rounded-xl border border-emerald-400/15 bg-emerald-400/[.045] p-4"><p className="text-[10px] uppercase tracking-widest text-slate-400">Carbon avoided vs immediate baseline</p><p className={`mt-1 text-3xl font-extrabold tabular-nums ${chosenRun.carbon_savings_kg < 0 ? "text-rose-300" : "text-emerald-300"}`}>{format(chosenRun.carbon_savings_kg)} <span className="text-sm font-medium">kg CO₂e</span></p><p className="mt-1 text-xs text-slate-400">{format(chosenRun.savings_pct)}% change · negative values indicate increased emissions</p></div><div className="grid grid-cols-2 gap-3"><Metric label="Energy consumed" value={`${format(Number(chosenRun.summary_json.optimized_energy_kwh))} kWh`}/><Metric label="Deadline success" value={`${format(chosenRun.optimized_sla_met_pct)}%`}/><Metric label="Completed workloads" value={`${Number(chosenRun.summary_json.optimized_completed ?? 0)} / ${chosenRun.workload_count}`}/><Metric label="Average wait" value={`${format(chosenRun.avg_wait_hours)} h`}/></div><div className="rounded-xl border border-white/[.07] bg-slate-950/45 p-3 text-[10px] leading-relaxed text-slate-400"><p className="font-semibold text-slate-200">Source & assumptions</p><p className="mt-1">{chosenRun.data_source}</p><p className="mt-1">Sample grid profiles are illustrative diurnal curves. Capacity, PUE, renewable availability (48%) and latency are assumed. No measured electricity records are used in this demo.</p></div></div> : <EmptyState title="Choose a scenario" description="Run the reproducible demo to generate and persist all three scenarios." />}</CardContent></Card>
      </div>

      <Card><CardHeader><CardTitle>Three-policy results</CardTitle><CardDescription>Every value below comes from the persisted simulation run records.</CardDescription></CardHeader><CardContent className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-xs"><thead><tr className="border-b border-white/10 text-[10px] uppercase tracking-wider text-slate-500"><th className="py-3 pr-4">Scheduling policy</th><th className="py-3 pr-4">Energy · kWh</th><th className="py-3 pr-4">Emissions · kg CO₂e</th><th className="py-3 pr-4">Avoided · kg</th><th className="py-3 pr-4">Completed jobs</th><th className="py-3">Deadline success</th></tr></thead><tbody className="divide-y divide-white/[.06]">{SCENARIOS.map((scenario) => { const run = latestByScenario.get(scenario.key); return <tr key={scenario.key} onClick={() => setSelected(scenario.key)} className={`cursor-pointer transition-colors hover:bg-white/[.025] ${selected === scenario.key ? "bg-cyan-400/[.035]" : ""}`}><td className="py-3 pr-4 font-semibold text-white">{scenario.title}</td><td className="py-3 pr-4 tabular-nums text-slate-300">{format(Number(run?.summary_json.optimized_energy_kwh))}</td><td className="py-3 pr-4 tabular-nums text-slate-300">{format(run?.optimized_emissions_kg)}</td><td className={`py-3 pr-4 tabular-nums ${run && run.carbon_savings_kg < 0 ? "text-rose-300" : "text-emerald-300"}`}>{format(run?.carbon_savings_kg)}</td><td className="py-3 pr-4 tabular-nums text-slate-300">{Number(run?.summary_json.optimized_completed ?? 0)} / {run?.workload_count ?? 0}</td><td className="py-3 tabular-nums text-slate-300">{format(run?.optimized_sla_met_pct)}%</td></tr>; })}</tbody></table><div className="mt-3 flex flex-wrap gap-3 text-[10px] text-slate-500"><span className="flex items-center gap-1"><ArrowDownRight className="h-3 w-3 text-emerald-300"/>Lower emissions than traditional</span><span className="flex items-center gap-1"><ArrowUpRight className="h-3 w-3 text-rose-300"/>Higher emissions than traditional</span></div></CardContent></Card>
    </> : !loading && !error ? <EmptyState icon={<Activity className="h-6 w-6"/>} title="Demo scenarios are ready" description="Run all three scenarios to compare traditional, carbon-aware and multi-region scheduling using the reproducible sample dataset." action={<Button onClick={() => void runDemo()} disabled={running}><Play className="h-4 w-4"/>Run demo comparison</Button>} /> : null}

    <div className="text-center text-[10px] text-slate-600">All demo results are simulated, reproducible with seed 42 and persisted as separate simulation runs. They are not measured electricity or production data.</div>
  </div>;
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl border border-white/[.06] bg-slate-950/40 p-3"><p className="text-[10px] text-slate-500">{label}</p><p className="mt-1 text-sm font-bold tabular-nums text-slate-100">{value}</p></div>;
}
