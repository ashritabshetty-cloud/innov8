import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Database,
  ExternalLink,
  Gauge,
  RefreshCw,
  RotateCcw,
  Save,
  Server,
  Sliders,
  User,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { API_BASE, api } from "@/lib/api";
import { useAppContext } from "@/lib/settingsStore";
import { formatIST } from "@/lib/utils";
import type {
  DataSourceRecord,
  HealthResponse,
  IndiaCoverageResponse,
  UserSettings,
} from "@/types/greensched";

const ALL_ZONES = ["IN-SO", "IN-NE", "IN-WE", "IN-NO", "IN-EA"];

export function SettingsPage() {
  const { settings, updateSettings, resetSettings } = useAppContext();

  const [draft, setDraft] = useState<UserSettings>(settings);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [dataSources, setDataSources] = useState<DataSourceRecord[]>([]);
  const [coverage, setCoverage] = useState<IndiaCoverageResponse | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [syncSummary, setSyncSummary] = useState<string | null>(null);
  const [checkingHealth, setCheckingHealth] = useState(false);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [savedToast, setSavedToast] = useState<string | null>(null);

  useEffect(() => {
    setDraft(settings);
  }, [settings]);

  const checkHealth = useCallback(async () => {
    setCheckingHealth(true);
    setHealthError(null);
    try {
      const [h, dsList, cov] = await Promise.all([
        api.getHealth(),
        api.getDataSources().catch(() => []),
        api.getIndiaCoverage().catch(() => null),
      ]);
      setHealth(h);
      setDataSources(dsList);
      setCoverage(cov);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Backend API unreachable.");
    } finally {
      setCheckingHealth(false);
    }
  }, []);

  const handleManualSync = async () => {
    setSyncing(true);
    setSyncSummary(null);
    try {
      const res = await api.triggerIngestionSync("ALL");
      setSyncSummary(
        `Synced ${res.total_electricity_records} electricity rows & ${res.total_energy_mix_records} energy mix rows at ${res.synced_at_ist || res.synced_at}`
      );
      await checkHealth();
    } catch (err) {
      setSyncSummary(err instanceof Error ? err.message : "Ingestion sync failed.");
    } finally {
      setSyncing(false);
    }
  };

  useEffect(() => {
    checkHealth();
  }, [checkHealth]);

  const handleSave = (e: FormEvent) => {
    e.preventDefault();
    updateSettings(draft);
    setSavedToast("Settings saved to browser profile and applied across GreenSched AI.");
    setTimeout(() => setSavedToast(null), 4000);
  };

  const handleReset = () => {
    resetSettings();
    setSavedToast("Restored default GreenSched AI configuration.");
    setTimeout(() => setSavedToast(null), 4000);
  };

  const togglePreferredZone = (zone: string) => {
    const exists = draft.preferredZones.includes(zone);
    const next = exists
      ? draft.preferredZones.filter((z) => z !== zone)
      : [...draft.preferredZones, zone];
    setDraft({ ...draft, preferredZones: next.length ? next : [zone] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight text-white">
            Platform Settings &amp; System Configuration
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Configure telemetry data sources, API connection diagnostics, scheduling defaults, and carbon thresholds
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button type="button" variant="outline" size="sm" onClick={handleReset}>
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Defaults
          </Button>
          <Button type="button" size="sm" onClick={handleSave}>
            <Save className="h-3.5 w-3.5" />
            Save Settings
          </Button>
        </div>
      </div>

      {savedToast && (
        <div className="flex items-center gap-2 rounded-2xl border border-emerald-500/30 bg-emerald-500/15 px-4 py-3 text-xs font-medium text-emerald-200">
          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          {savedToast}
        </div>
      )}

      {/* API Connection Status Card */}
      <Card className="border-cyan-500/25">
        <CardHeader className="flex flex-wrap flex-row items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-cyan-400" />
              API Connection Status
            </CardTitle>
            <CardDescription>
              Endpoint: <span className="font-mono text-slate-300">{API_BASE}</span>
            </CardDescription>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={checkHealth}
              disabled={checkingHealth}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${checkingHealth ? "animate-spin" : ""}`} />
              Test Connection
            </Button>
            <a href="http://localhost:8000/docs" target="_blank" rel="noreferrer">
              <Button type="button" size="sm" variant="ghost">
                Swagger <ExternalLink className="h-3.5 w-3.5" />
              </Button>
            </a>
          </div>
        </CardHeader>

        <CardContent>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 text-xs">
            <div className="rounded-xl border border-white/[0.08] bg-slate-950/60 p-3.5">
              <span className="text-slate-400">Backend Status</span>
              <div className="mt-1.5 flex items-center gap-2">
                <Badge
                  variant={health?.status === "ok" ? "default" : "danger"}
                >
                  {health
                    ? health.status.toUpperCase()
                    : "UNREACHABLE"}
                </Badge>
              </div>
              {healthError && (
                <p className="mt-1.5 text-[11px] text-rose-300">{healthError}</p>
              )}
            </div>

            <div className="rounded-xl border border-white/[0.08] bg-slate-950/60 p-3.5">
              <span className="text-slate-400 flex items-center gap-1.5">
                <Database className="h-3.5 w-3.5 text-emerald-400" /> PostgreSQL DB
              </span>
              <p className="mt-1.5 font-bold text-white">
                {health?.database_connected ? "Connected & Healthy" : "Disconnected"}
              </p>
              <p className="text-[11px] text-slate-500">SQLAlchemy 2.0 + Alembic</p>
            </div>

            <div className="rounded-xl border border-white/[0.08] bg-slate-950/60 p-3.5">
              <span className="text-slate-400 flex items-center gap-1.5">
                <Server className="h-3.5 w-3.5 text-cyan-400" /> ML Forecaster
              </span>
              <p className="mt-1.5 font-bold text-white">
                {health?.ml_model_ready ? "XGBoost Model Loaded" : "Standby"}
              </p>
              <p className="text-[11px] text-slate-500">
                Mode: {health?.grid_api_mode || "offline_preview"}
              </p>
            </div>

            <div className="rounded-xl border border-white/[0.08] bg-slate-950/60 p-3.5">
              <span className="text-slate-400">Last Health Check</span>
              <p className="mt-1.5 font-bold text-slate-200 tabular-nums">
                {health ? formatIST(health.timestamp, draft.timezone) : "Not connected"}
              </p>
              <p className="text-[11px] text-slate-500">v{health?.version || "1.0.0"}</p>
            </div>
          </div>
        </CardContent>
      </Card>

      <form onSubmit={handleSave} className="grid gap-6 lg:grid-cols-2">
        {/* Data Source Settings */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Database className="h-4 w-4 text-emerald-400" />
              Data Source Settings
            </CardTitle>
            <CardDescription>
              Grid telemetry feed behavior, ML forecast horizon, and polling cadence
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Grid Telemetry Source Mode
              </label>
              <Select
                value={draft.dataSourceMode}
                onChange={(e) =>
                  setDraft({ ...draft, dataSourceMode: e.target.value as "auto" | "fallback" })
                }
              >
                <option value="auto">Auto (Live Electricity Maps when API key present, else CEA Fallback)</option>
                <option value="fallback">CEA CO2 Baseline v19.0 &amp; POSOCO Regional Dataset</option>
              </Select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Default ML Forecast Horizon
                </label>
                <Select
                  value={draft.defaultHorizonHours}
                  onChange={(e) =>
                    setDraft({ ...draft, defaultHorizonHours: Number(e.target.value) })
                  }
                >
                  <option value={24}>24 Hours</option>
                  <option value={48}>48 Hours (Recommended)</option>
                  <option value={72}>72 Hours</option>
                </Select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Dashboard Auto-Refresh
                </label>
                <Select
                  value={draft.autoRefreshSeconds}
                  onChange={(e) =>
                    setDraft({ ...draft, autoRefreshSeconds: Number(e.target.value) })
                  }
                >
                  <option value={15}>Every 15 seconds</option>
                  <option value={30}>Every 30 seconds</option>
                  <option value={60}>Every 60 seconds</option>
                  <option value={0}>Manual Refresh Only</option>
                </Select>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Scheduling Preferences */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sliders className="h-4 w-4 text-cyan-400" />
              Scheduling Preferences
            </CardTitle>
            <CardDescription>
              Default optimizer strategy and workload constraints for new jobs
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Optimization Objective
                </label>
                <Select
                  value={draft.optimizationObjective}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      optimizationObjective: e.target.value as
                        | "balanced"
                        | "max_carbon"
                        | "min_latency",
                    })
                  }
                >
                  <option value="balanced">Balanced (Carbon + Latency + PUE)</option>
                  <option value="max_carbon">Maximum Carbon Savings</option>
                  <option value="min_latency">Lowest Network Latency</option>
                </Select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Default Priority
                </label>
                <Select
                  value={draft.defaultPriority}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      defaultPriority: e.target.value as "low" | "medium" | "high",
                    })
                  }
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </Select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Default Max Latency (ms)
                </label>
                <Input
                  type="number"
                  min={10}
                  max={200}
                  value={draft.defaultMaxLatencyMs}
                  onChange={(e) =>
                    setDraft({ ...draft, defaultMaxLatencyMs: Number(e.target.value) })
                  }
                />
              </div>

              <div className="flex items-end">
                <button
                  type="button"
                  onClick={() => setDraft({ ...draft, defaultFlexible: !draft.defaultFlexible })}
                  className={`h-10 w-full rounded-xl border px-3 text-xs font-semibold transition-all ${
                    draft.defaultFlexible
                      ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                      : "border-white/10 bg-slate-900 text-slate-300"
                  }`}
                >
                  Default: {draft.defaultFlexible ? "Flexible (Shiftable)" : "Non-Flexible"}
                </button>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Carbon Intensity Preferences */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Gauge className="h-4 w-4 text-emerald-400" />
              Carbon Intensity Preferences
            </CardTitle>
            <CardDescription>
              Custom gCO2eq/kWh classification thresholds and preferred regional grids
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-emerald-300">
                  Clean (&lt; g/kWh)
                </label>
                <Input
                  type="number"
                  min={100}
                  max={500}
                  value={draft.cleanThresholdGco2}
                  onChange={(e) =>
                    setDraft({ ...draft, cleanThresholdGco2: Number(e.target.value) })
                  }
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-cyan-300">
                  Moderate (&lt; g/kWh)
                </label>
                <Input
                  type="number"
                  min={250}
                  max={700}
                  value={draft.moderateThresholdGco2}
                  onChange={(e) =>
                    setDraft({ ...draft, moderateThresholdGco2: Number(e.target.value) })
                  }
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-rose-300">
                  Heavy Alert (&ge; g/kWh)
                </label>
                <Input
                  type="number"
                  min={400}
                  max={950}
                  value={draft.alertThresholdGco2}
                  onChange={(e) =>
                    setDraft({ ...draft, alertThresholdGco2: Number(e.target.value) })
                  }
                />
              </div>
            </div>

            <div>
              <label className="mb-2 block text-xs font-medium text-slate-300">
                Preferred India Grid Zones
              </label>
              <div className="flex flex-wrap gap-2">
                {ALL_ZONES.map((z) => {
                  const active = draft.preferredZones.includes(z);
                  return (
                    <button
                      key={z}
                      type="button"
                      onClick={() => togglePreferredZone(z)}
                      className={`rounded-xl border px-3 py-1.5 font-mono text-xs font-semibold transition-all ${
                        active
                          ? "border-emerald-500/50 bg-emerald-500/20 text-emerald-300"
                          : "border-white/10 bg-white/[0.03] text-slate-400 hover:text-white"
                      }`}
                    >
                      {z}
                    </button>
                  );
                })}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* User Configuration */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <User className="h-4 w-4 text-cyan-400" />
              User &amp; Workspace Configuration
            </CardTitle>
            <CardDescription>
              Operator identity, display timezone, and operational alert preferences
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Operator Name
                </label>
                <Input
                  value={draft.operatorName}
                  onChange={(e) => setDraft({ ...draft, operatorName: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Organization
                </label>
                <Input
                  value={draft.organization}
                  onChange={(e) => setDraft({ ...draft, organization: e.target.value })}
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Display Timezone
              </label>
              <Select
                value={draft.timezone}
                onChange={(e) =>
                  setDraft({ ...draft, timezone: e.target.value as "IST" | "UTC" })
                }
              >
                <option value="IST">India Standard Time (IST / UTC+05:30)</option>
                <option value="UTC">Coordinated Universal Time (UTC)</option>
              </Select>
            </div>

            <div className="flex flex-wrap gap-3 pt-1">
              <button
                type="button"
                onClick={() => setDraft({ ...draft, slaGuardAlerts: !draft.slaGuardAlerts })}
                className={`rounded-xl border px-3.5 py-2 text-xs font-medium transition-all ${
                  draft.slaGuardAlerts
                    ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                    : "border-white/10 bg-slate-900 text-slate-400"
                }`}
              >
                SLA Guard Alerts: {draft.slaGuardAlerts ? "Enabled" : "Muted"}
              </button>
              <button
                type="button"
                onClick={() => setDraft({ ...draft, emailAlerts: !draft.emailAlerts })}
                className={`rounded-xl border px-3.5 py-2 text-xs font-medium transition-all ${
                  draft.emailAlerts
                    ? "border-cyan-500/40 bg-cyan-500/15 text-cyan-300"
                    : "border-white/10 bg-slate-900 text-slate-400"
                }`}
              >
                Carbon Spike Notifications: {draft.emailAlerts ? "Enabled" : "Muted"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>

      {/* Real Electricity Data Sources & Coverage Matrix */}
      <Card>
        <CardHeader className="flex flex-wrap flex-row items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Database className="h-4 w-4 text-emerald-400" />
              Real Electricity Data Sources &amp; Sync Registry
            </CardTitle>
            <CardDescription>
              Live status, last successful sync, attribution, and error telemetry for configured Indian data feeds
            </CardDescription>
          </div>
          <Button
            type="button"
            size="sm"
            onClick={handleManualSync}
            disabled={syncing}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
            {syncing ? "Syncing Sources..." : "Sync Real Data Now"}
          </Button>
        </CardHeader>

        <CardContent className="space-y-5">
          {syncSummary && (
            <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-2.5 text-xs text-cyan-200">
              {syncSummary}
            </div>
          )}

          {dataSources.length === 0 ? (
            <p className="text-xs text-slate-400">
              Connect to the backend API to inspect persisted `DataSource` health records.
            </p>
          ) : (
            <div className="grid gap-4 md:grid-cols-3">
              {dataSources.map((ds) => (
                <div
                  key={ds.id}
                  className="rounded-2xl border border-white/[0.08] bg-slate-950/60 p-4 text-xs space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-white">{ds.name}</span>
                    <Badge
                      variant={
                        ds.status === "active"
                          ? "default"
                          : ds.status === "error"
                          ? "danger"
                          : ds.status === "degraded"
                          ? "warning"
                          : "secondary"
                      }
                    >
                      {ds.status}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-slate-400 break-all">{ds.endpoint}</p>
                  <div className="pt-1 space-y-1 text-[11px] text-slate-300">
                    <div>
                      Frequency: <span className="text-cyan-300">{ds.update_frequency}</span>
                    </div>
                    <div>
                      Last Sync:{" "}
                      <span className="tabular-nums text-white">
                        {ds.last_successful_sync
                          ? formatIST(ds.last_successful_sync, draft.timezone)
                          : "Never synced"}
                      </span>
                    </div>
                    <div className="text-slate-400">Attribution: {ds.attribution}</div>
                    {ds.last_error && (
                      <div className="rounded-lg border border-amber-500/20 bg-amber-950/20 p-2 text-[10px] text-amber-200">
                        {ds.last_error}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {coverage && coverage.states.length > 0 && (
            <div className="border-t border-white/10 pt-4">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                Supported Indian States Coverage Matrix
              </h4>
              <p className="mt-1 text-[11px] text-slate-400">{coverage.note}</p>
              <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5 text-xs">
                {coverage.states.map((st) => (
                  <div
                    key={st.state}
                    className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-2.5"
                  >
                    <div className="flex items-center justify-between font-semibold text-white">
                      <span>{st.state}</span>
                      <span className="font-mono text-[10px] text-cyan-300">{st.rldc_zone}</span>
                    </div>
                    <div className="mt-1 text-[10px] text-slate-400">
                      CEA Monthly: {st.cea_monthly_supported ? "Yes" : "No"} · Atlas: {st.india_energy_atlas_tier.replace(/_/g, " ")}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
