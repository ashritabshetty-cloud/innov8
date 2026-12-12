import { useCallback, useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, TileLayer, Tooltip, useMap } from "react-leaflet";
import { useNavigate } from "react-router-dom";
import { Activity, ArrowUpRight, Battery, Clock3, GitCompareArrows, Layers3, MapPin, RefreshCw, Search, Server, Zap } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { ChartSkeleton } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { formatIST, getCarbonBadgeStyle } from "@/lib/utils";
import { useAppContext } from "@/lib/settingsStore";
import type { DataCenter, ForecastPoint, GridTelemetryPoint, RegionSnapshot } from "@/types/greensched";

type City = { name: string; state: string; coords: [number, number]; zone: string };
const CITIES: City[] = [
  { name: "Bengaluru", state: "Karnataka", coords: [12.9716, 77.5946], zone: "IN-SO" },
  { name: "Mumbai", state: "Maharashtra", coords: [19.076, 72.8777], zone: "IN-WE" },
  { name: "Hyderabad", state: "Telangana", coords: [17.385, 78.4867], zone: "IN-SO" },
  { name: "Chennai", state: "Tamil Nadu", coords: [13.0827, 80.2707], zone: "IN-SO" },
  { name: "Delhi", state: "Delhi", coords: [28.6139, 77.209], zone: "IN-NO" },
  { name: "Pune", state: "Maharashtra", coords: [18.5204, 73.8567], zone: "IN-WE" },
  { name: "Ahmedabad", state: "Gujarat", coords: [23.0225, 72.5714], zone: "IN-WE" },
  { name: "Kolkata", state: "West Bengal", coords: [22.5726, 88.3639], zone: "IN-EA" },
];
type SortMode = "carbon" | "renewable" | "capacity" | "freshness";
const citiesByName = Object.fromEntries(CITIES.map((city) => [city.name.toLowerCase(), city]));
const carbonColor = (value?: number) => value == null ? "#64748b" : value < 360 ? "#34d399" : value < 500 ? "#a3e635" : value < 660 ? "#fbbf24" : "#fb7185";
const fmt = (value?: number | null, digits = 0) => value == null ? "Unavailable" : value.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

function MapViewport({ point }: { point: City }) {
  const map = useMap();
  useEffect(() => { map.flyTo(point.coords, 5.5, { duration: 0.65 }); }, [map, point]);
  return null;
}

export function MapPage() {
  const navigate = useNavigate();
  const { settings } = useAppContext();
  const [regions, setRegions] = useState<RegionSnapshot[]>([]);
  const [centres, setCentres] = useState<DataCenter[]>([]);
  const [history, setHistory] = useState<GridTelemetryPoint[]>([]);
  const [forecast, setForecast] = useState<ForecastPoint[]>([]);
  const [selected, setSelected] = useState("Bengaluru");
  const [compare, setCompare] = useState<string[]>(["Bengaluru", "Mumbai"]);
  const [query, setQuery] = useState("");
  const [sortMode, setSortMode] = useState<SortMode>("carbon");
  const [freshOnly, setFreshOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState("");

  const loadOverview = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const [grid, configured] = await Promise.all([api.getGridStatusFromBackend(), api.getDataCentersFromBackend()]);
      setRegions(grid.regions); setCentres(configured);
    } catch (err) { setError(err instanceof Error ? err.message : "Electricity intelligence API is unavailable."); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void loadOverview(); }, [loadOverview]);

  const city = citiesByName[selected] ?? CITIES[0];
  const selectedRegion = regions.find((region) => region.grid_zone === city.zone);
  useEffect(() => {
    let alive = true;
    setDetailLoading(true);
    Promise.all([
      api.getGridHistoryFromBackend(city.zone, 72).catch(() => null),
      api.getForecastFromBackend(city.zone, 48).catch(() => null),
    ]).then(([historic, future]) => {
      if (!alive) return;
      setHistory(historic?.points ?? []);
      setForecast(future?.points ?? []);
    }).finally(() => { if (alive) setDetailLoading(false); });
    return () => { alive = false; };
  }, [city.zone]);

  const capacityFor = (name: string) => {
    const matching = centres.filter((dc) => dc.city.toLowerCase() === name.toLowerCase() && dc.is_active);
    if (!matching.length) return null;
    return matching.reduce((sum, dc) => sum + dc.available_compute_units, 0);
  };
  const regionFor = (candidate: City) => regions.find((region) => region.grid_zone === candidate.zone);
  const freshnessMs = (snapshot?: RegionSnapshot) => snapshot ? Date.now() - new Date(snapshot.source_timestamp).getTime() : Infinity;
  const ranked = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const items = CITIES.filter((candidate) => candidate.name.toLowerCase().includes(needle) || candidate.state.toLowerCase().includes(needle));
    return items.sort((a, b) => {
      const ra = regions.find((r) => r.grid_zone === a.zone), rb = regions.find((r) => r.grid_zone === b.zone);
      if (sortMode === "carbon") return (ra?.carbon_intensity_gco2_kwh ?? Infinity) - (rb?.carbon_intensity_gco2_kwh ?? Infinity);
      if (sortMode === "renewable") return (rb?.renewable_pct ?? -1) - (ra?.renewable_pct ?? -1);
      if (sortMode === "capacity") return (capacityFor(b.name) ?? -1) - (capacityFor(a.name) ?? -1);
      return freshnessMs(ra) - freshnessMs(rb);
    });
  }, [query, regions, centres, sortMode]);
  const freshCandidates = freshOnly ? ranked.filter((candidate) => freshnessMs(regionFor(candidate)) <= 6 * 60 * 60 * 1000) : ranked;

  const historyChart = history.map((point) => ({
    time: new Date(point.recorded_at).toLocaleString("en-IN", { hour: "2-digit", day: "2-digit", month: "short" }),
    carbon: point.carbon_intensity_gco2_kwh, renewable: point.renewable_pct,
    kind: "Historical",
  }));
  const forecastChart = forecast.map((point) => ({
    time: point.ist_label, forecastCarbon: point.predicted_carbon_gco2_kwh,
    forecastRenewable: point.estimated_renewable_pct, kind: "Forecast",
  }));
  const chartData = [...historyChart, ...forecastChart];
  const cityCapacity = capacityFor(city.name);
  const sourceIsActual = selectedRegion?.source_name.toLowerCase().includes("actual") ?? false;
  const selectedCitySet = new Set(compare);
  const applyEligible = () => {
    const zones = [...new Set(CITIES.filter((candidate) => selectedCitySet.has(candidate.name)).map((candidate) => candidate.zone))];
    if (!zones.length) return;
    localStorage.setItem("greensched_eligible_grid_zones", JSON.stringify(zones));
    navigate("/scheduler");
  };
  const toggleCompare = (name: string) => setCompare((old) => old.includes(name) ? old.filter((item) => item !== name) : [...old, name]);

  return <div className="space-y-5 pb-8">
    <header className="flex flex-wrap items-end justify-between gap-4"><div><div className="flex items-center gap-2"><span className="grid h-10 w-10 place-items-center rounded-xl border border-cyan-400/20 bg-cyan-400/10"><Zap className="h-5 w-5 text-cyan-300"/></span><div><p className="text-[10px] font-bold uppercase tracking-[.23em] text-cyan-300">Grid intelligence / India</p><h1 className="text-2xl font-extrabold tracking-tight text-white">Electricity Intelligence Map</h1></div></div><p className="mt-3 max-w-3xl text-xs text-slate-400">Regional grid signals at eight candidate city locations. These markers do not assert that operating data centres exist there.</p></div><Button variant="outline" size="sm" onClick={() => void loadOverview()} disabled={loading}><RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}/>Refresh backend data</Button></header>
    {error && <ErrorState message={error} onRetry={() => void loadOverview()}/>}
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{[
      { label: "Grid signal", value: selectedRegion ? `${fmt(selectedRegion.carbon_intensity_gco2_kwh)} gCO₂e/kWh` : "Unavailable", icon: Activity },
      { label: "Renewable share", value: selectedRegion ? `${fmt(selectedRegion.renewable_pct, 1)}%` : "Unavailable", icon: Zap },
      { label: "Electricity demand", value: selectedRegion ? `${fmt(selectedRegion.demand_mw)} MW` : "Unavailable", icon: Battery },
      { label: "Configured available compute", value: cityCapacity == null ? "Unavailable" : `${fmt(cityCapacity)} units`, icon: Server },
    ].map((item) => <Card key={item.label}><CardContent className="flex items-center gap-3 p-4"><item.icon className="h-4 w-4 text-cyan-300"/><div><p className="text-[10px] text-slate-500">{item.label}</p><p className="mt-1 text-base font-bold tabular-nums text-white">{item.value}</p></div></CardContent></Card>)}</div>

    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.55fr)_minmax(340px,.9fr)]">
      <Card className="overflow-hidden"><CardHeader className="gap-3 border-b border-white/[.07] bg-slate-950/35 sm:flex-row sm:items-end sm:justify-between"><div><CardTitle className="flex items-center gap-2"><MapPin className="h-4 w-4 text-cyan-300"/>Regional carbon map</CardTitle><CardDescription>OSM city markers are colored using their mapped regional grid signal.</CardDescription></div><div className="grid grid-cols-2 gap-2 sm:flex"><div className="relative"><Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500"/><Input className="h-8 w-full pl-8 text-[11px] sm:w-40" placeholder="Find a candidate city" value={query} onChange={(e) => setQuery(e.target.value)}/></div><Select aria-label="Rank candidate locations" className="h-8 text-[11px]" value={sortMode} onChange={(e) => setSortMode(e.target.value as SortMode)}><option value="carbon">Lowest carbon first</option><option value="renewable">Highest renewable first</option><option value="capacity">Available compute first</option><option value="freshness">Freshest data first</option></Select></div></CardHeader>
        <CardContent className="space-y-3 p-3 sm:p-4"><div className="flex flex-wrap items-center justify-between gap-2"><label className="flex cursor-pointer items-center gap-2 text-[11px] text-slate-400"><input type="checkbox" checked={freshOnly} onChange={(e) => setFreshOnly(e.target.checked)} className="accent-emerald-400"/>Show data updated within 6h</label><div className="flex items-center gap-3 text-[10px] text-slate-400"><span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-full bg-emerald-400"/>Lower</span><span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-full bg-amber-400"/>Mid</span><span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-full bg-rose-400"/>Higher</span><span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-full bg-slate-500"/>Unavailable</span></div></div>
          <div className="h-[420px] overflow-hidden rounded-xl border border-white/[.07] sm:h-[530px]"><MapContainer center={[21, 79]} zoom={5} minZoom={4} maxZoom={9} scrollWheelZoom className="h-full w-full"><TileLayer className="india-dark-tiles" attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/><MapViewport point={city}/>{freshCandidates.map((candidate) => { const region = regionFor(candidate); const chosen = candidate.name === selected; const color = carbonColor(region?.carbon_intensity_gco2_kwh); return <CircleMarker key={candidate.name} center={candidate.coords} radius={chosen ? 12 : 9} eventHandlers={{ click: () => setSelected(candidate.name) }} pathOptions={{ color: chosen ? "#f8fafc" : color, weight: chosen ? 3 : 2, fillColor: color, fillOpacity: .9 }}><Tooltip direction="top" offset={[0, -7]}>{candidate.name} · {region ? `${fmt(region.carbon_intensity_gco2_kwh)} gCO₂e/kWh (${candidate.zone})` : "Grid data unavailable"}</Tooltip></CircleMarker>; })}</MapContainer></div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500"><span>OpenStreetMap © contributors · Candidate city coordinates</span><span>Location marker color scale: regional carbon intensity</span></div>
        </CardContent>
      </Card>

      <div className="space-y-5"><Card><CardHeader className="flex-row items-start justify-between"><div><Badge variant="info" className="font-mono">{city.zone}</Badge><CardTitle className="mt-2">{city.name}, {city.state}</CardTitle><CardDescription>Candidate location · regional electricity data</CardDescription></div><div className="text-right"><span className="block text-2xl font-extrabold" style={{ color: carbonColor(selectedRegion?.carbon_intensity_gco2_kwh) }}>{fmt(selectedRegion?.carbon_intensity_gco2_kwh)}</span><span className="text-[10px] text-slate-500">gCO₂e/kWh</span></div></CardHeader><CardContent className="space-y-3"><div className="grid grid-cols-2 gap-2"><Metric label="Renewable energy share" value={selectedRegion ? `${fmt(selectedRegion.renewable_pct, 1)}%` : null}/><Metric label="Regional demand" value={selectedRegion ? `${fmt(selectedRegion.demand_mw)} MW` : null}/><Metric label="Available configured compute" value={cityCapacity == null ? null : `${fmt(cityCapacity)} units`}/><Metric label="Data status" value={!selectedRegion ? null : sourceIsActual ? "Actual reading" : selectedRegion.is_fallback ? "Fallback / stale" : "Estimated reading"}/></div><div className="rounded-xl border border-white/[.07] bg-slate-950/50 p-3 text-[11px]"><div className="mb-2 flex items-center gap-2 text-slate-300"><Clock3 className="h-3.5 w-3.5 text-cyan-300"/>Data provenance</div><div className="grid gap-1.5 text-slate-500 sm:grid-cols-2"><span>Updated: <b className="text-slate-300">{selectedRegion ? formatIST(selectedRegion.source_timestamp, settings.timezone) : "Unavailable"}</b></span><span>Source: <b className="text-slate-300">{selectedRegion?.source_name ?? "Unavailable"}</b></span><span>Signal status: <b className="text-slate-300">{selectedRegion ? (sourceIsActual ? "Actual" : selectedRegion.is_fallback ? "Historical fallback" : "Estimated") : "Unavailable"}</b></span><span>Scope: <b className="text-slate-300">{selectedRegion?.region_name ?? "No regional signal"}</b></span></div><p className="mt-2 text-[10px] leading-relaxed text-slate-500">Regional grid measurements are shared across candidate cities mapped to the same grid zone. City-specific electricity readings are not supplied by this API. Configured compute is backend configuration and does not verify an operating site.</p></div></CardContent></Card>

        <Card><CardHeader className="pb-2"><div className="flex items-center justify-between gap-2"><div><CardTitle className="flex items-center gap-2"><Layers3 className="h-4 w-4 text-emerald-300"/>Regional energy trends</CardTitle><CardDescription>{city.zone} · historical and forecast series</CardDescription></div>{detailLoading && <RefreshCw className="h-4 w-4 animate-spin text-slate-500"/>}</div></CardHeader><CardContent><div className="h-[230px]">{chartData.length ? <ResponsiveContainer width="100%" height="100%"><LineChart data={chartData}><CartesianGrid stroke="rgba(148,163,184,.12)" vertical={false}/><XAxis dataKey="time" tick={{ fill: "#64748b", fontSize: 9 }} interval="preserveStartEnd"/><YAxis yAxisId="carbon" tick={{ fill: "#94a3b8", fontSize: 9 }} width={42}/><YAxis yAxisId="renewable" orientation="right" tick={{ fill: "#94a3b8", fontSize: 9 }} width={32} unit="%"/><ChartTooltip contentStyle={{ background: "#08111e", border: "1px solid #253346", borderRadius: 10, fontSize: 11 }}/><Legend wrapperStyle={{ fontSize: 10 }}/><Line yAxisId="carbon" type="monotone" dataKey="carbon" name="Historical carbon · gCO₂e/kWh" stroke="#38bdf8" dot={false} connectNulls/><Line yAxisId="carbon" type="monotone" dataKey="forecastCarbon" name="Forecast carbon · gCO₂e/kWh" stroke="#a78bfa" strokeDasharray="5 4" dot={false} connectNulls/><Line yAxisId="renewable" type="monotone" dataKey="renewable" name="Historical renewables · %" stroke="#34d399" dot={false} connectNulls/><Line yAxisId="renewable" type="monotone" dataKey="forecastRenewable" name="Forecast renewables · %" stroke="#fbbf24" strokeDasharray="5 4" dot={false} connectNulls/></LineChart></ResponsiveContainer> : <div className="grid h-full place-items-center text-xs text-slate-500">{detailLoading ? "Loading backend history and forecast…" : "Historical or forecast series unavailable"}</div>}</div><div className="mt-2 text-[10px] text-slate-500">Predictions are model outputs, not measured grid readings. Forecast source: {forecast[0]?.source_name ?? "Unavailable"}</div></CardContent></Card>

      </div>
    </div>

    <Card><CardHeader className="flex flex-wrap flex-row items-center justify-between gap-3"><div><CardTitle className="flex items-center gap-2"><GitCompareArrows className="h-4 w-4 text-cyan-300"/>Compare candidate regions</CardTitle><CardDescription>Grid metrics are zone-level; choose two or more cities to compare mapped regions.</CardDescription></div><Button onClick={applyEligible} disabled={compare.length === 0}><ArrowUpRight className="h-4 w-4"/>Use selected regions in scheduler</Button></CardHeader><CardContent className="space-y-3"><div className="flex flex-wrap gap-2">{CITIES.map((candidate) => <label key={candidate.name} className={`flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 text-[11px] ${compare.includes(candidate.name) ? "border-cyan-400/30 bg-cyan-400/10 text-white" : "border-white/[.08] text-slate-400"}`}><input type="checkbox" checked={compare.includes(candidate.name)} onChange={() => toggleCompare(candidate.name)} className="accent-cyan-400"/>{candidate.name}<span className="font-mono text-[9px] text-slate-500">{candidate.zone}</span></label>)}</div><div className="overflow-x-auto"><table className="w-full min-w-[720px] text-left text-xs"><thead><tr className="border-b border-white/10 text-[10px] uppercase tracking-wider text-slate-500"><th className="py-2 pr-4">Candidate region</th><th className="py-2 pr-4">Carbon gCO₂e/kWh</th><th className="py-2 pr-4">Renewable %</th><th className="py-2 pr-4">Demand MW</th><th className="py-2 pr-4">Available compute</th><th className="py-2">Updated · source</th></tr></thead><tbody className="divide-y divide-white/[.06]">{CITIES.filter((candidate) => compare.includes(candidate.name)).map((candidate) => { const region = regionFor(candidate); const capacity = capacityFor(candidate.name); return <tr key={candidate.name} className="cursor-pointer hover:bg-white/[.025]" onClick={() => setSelected(candidate.name)}><td className="py-2.5 pr-4 font-semibold text-white">{candidate.name} <span className="ml-1 font-mono text-[10px] text-slate-500">{candidate.zone}</span></td><td className="py-2.5 pr-4 tabular-nums" style={{ color: carbonColor(region?.carbon_intensity_gco2_kwh) }}>{fmt(region?.carbon_intensity_gco2_kwh, 1)}</td><td className="py-2.5 pr-4 tabular-nums text-emerald-300">{region ? `${fmt(region.renewable_pct, 1)}%` : "Unavailable"}</td><td className="py-2.5 pr-4 tabular-nums text-slate-300">{region ? fmt(region.demand_mw) : "Unavailable"}</td><td className="py-2.5 pr-4 tabular-nums text-slate-300">{capacity == null ? "Unavailable" : fmt(capacity)}</td><td className="py-2.5 text-slate-400">{region ? `${formatIST(region.source_timestamp, settings.timezone)} · ${region.source_name}` : "Unavailable"}</td></tr>; })}</tbody></table></div></CardContent></Card>

    {loading && <ChartSkeleton height="h-1"/>}
    <div className="text-center text-[10px] text-slate-600">City coordinates are candidate-location markers. Electricity figures are regional backend records; missing city-specific values remain unavailable.</div>
  </div>;
}

function Metric({ label, value }: { label: string; value: string | null }) {
  return <div className="rounded-lg border border-white/[.06] bg-slate-950/50 p-2.5"><p className="text-[10px] text-slate-500">{label}</p><p className="mt-1 text-sm font-bold tabular-nums text-white">{value ?? "Unavailable"}</p></div>;
}
