import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  BrainCircuit,
  CheckCircle2,
  Clock,
  Database,
  Play,
  RefreshCw,
  SunMedium,
  TrendingDown,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { ChartSkeleton, KpiSkeletonGrid } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useAppContext } from "@/lib/settingsStore";
import { formatIST } from "@/lib/utils";
import type {
  ModelPerformanceResponse,
  RegionForecastDetail,
} from "@/types/greensched";

const REGIONS = [
  { code: "IN-SO", label: "IN-SO — Southern Grid (KA / TN / TS / AP)" },
  { code: "IN-WE", label: "IN-WE — Western Grid (MH / GJ / MP)" },
  { code: "IN-NO", label: "IN-NO — Northern Grid (DL / UP / RJ / PB)" },
  { code: "IN-EA", label: "IN-EA — Eastern Grid (WB / OD / JH)" },
  { code: "IN-NE", label: "IN-NE — North-Eastern Grid (AS / ML)" },
];

export function PredictionsPage() {
  const { settings } = useAppContext();

  const [region, setRegion] = useState("IN-SO");
  const [horizon, setHorizon] = useState<6 | 12 | 24>(24);
  const [windowHours, setWindowHours] = useState(4);

  const [forecast, setForecast] = useState<RegionForecastDetail | null>(null);
  const [performance, setPerformance] = useState<ModelPerformanceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [fc, perf] = await Promise.all([
        api.getPredictionForecast(region, horizon, windowHours),
        api.getModelPerformance(),
      ]);
      setForecast(fc);
      setPerformance(perf);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load AI carbon prediction & model performance."
      );
    } finally {
      setLoading(false);
    }
  }, [region, horizon, windowHours]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleTrainModel = async () => {
    setTraining(true);
    setError(null);
    try {
      const perf = await api.trainPredictionModel();
      setPerformance(perf);
      const fc = await api.getPredictionForecast(region, horizon, windowHours);
      setForecast(fc);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Model training request failed.");
    } finally {
      setTraining(false);
    }
  };

  // Merge actual historical series & future prediction series cleanly so chart distinguishes both
  const { chartSeries, boundaryLabel } = useMemo(() => {
    if (!forecast) return { chartSeries: [], boundaryLabel: undefined as string | undefined };

    const actuals = forecast.actual_history.slice(-18).map((a) => {
      const label = formatIST(a.timestamp, settings.timezone).replace(` ${settings.timezone}`, "");
      return {
        time: label,
        actualCarbon: a.carbon_intensity,
        predictedCarbon: null as number | null,
        confidenceBand: null as [number, number] | null,
        confidenceLow: null as number | null,
        confidenceHigh: null as number | null,
        pointType: "Actual",
      };
    });

    const lastActual = actuals[actuals.length - 1];
    const boundary = lastActual?.time;

    const preds = forecast.predictions.map((p) => {
      const label = formatIST(p.prediction_timestamp, settings.timezone).replace(
        ` ${settings.timezone}`,
        ""
      );
      const low = p.confidence_interval.supported ? p.confidence_interval.lower : null;
      const high = p.confidence_interval.supported ? p.confidence_interval.upper : null;
      return {
        time: label,
        actualCarbon: null as number | null,
        predictedCarbon: p.predicted_carbon_intensity,
        confidenceBand: low !== null && high !== null ? ([low, high] as [number, number]) : null,
        confidenceLow: low,
        confidenceHigh: high,
        pointType: p.forecast_status === "ml_trained" ? "Predicted (XGBoost)" : "Baseline Forecast",
      };
    });

    // Bridge last actual point onto predicted line visually without altering actual data
    if (lastActual && preds.length > 0) {
      actuals[actuals.length - 1] = {
        ...lastActual,
        predictedCarbon: lastActual.actualCarbon,
      };
    }

    return { chartSeries: [...actuals, ...preds], boundaryLabel: boundary };
  }, [forecast, settings.timezone]);

  const nextHourPred = forecast?.predictions[0] ?? null;
  const bestModelMetrics = performance?.models.find((m) => m.is_selected) || performance?.models[0];

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight text-white">
            AI Carbon Intensity Forecasting &amp; Model Performance
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Hourly predictions (6h / 12h / 24h) across India using PostgreSQL telemetry, XGBoost &amp; Scikit-learn baselines
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Select value={region} onChange={(e) => setRegion(e.target.value)} className="w-64 text-xs">
            {REGIONS.map((r) => (
              <option key={r.code} value={r.code}>
                {r.label}
              </option>
            ))}
          </Select>

          <Select
            value={horizon}
            onChange={(e) => setHorizon(Number(e.target.value) as 6 | 12 | 24)}
            className="w-32 text-xs"
          >
            <option value={6}>Next 6 Hours</option>
            <option value={12}>Next 12 Hours</option>
            <option value={24}>Next 24 Hours</option>
          </Select>

          <Select
            value={windowHours}
            onChange={(e) => setWindowHours(Number(e.target.value))}
            className="w-32 text-xs"
          >
            <option value={2}>2h Window</option>
            <option value={4}>4h Window</option>
            <option value={6}>6h Window</option>
          </Select>

          <Button size="sm" variant="outline" onClick={loadAll} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>

          <Button size="sm" onClick={handleTrainModel} disabled={training}>
            <Play className="h-3.5 w-3.5" />
            {training ? "Training on DB..." : "Train / Evaluate ML"}
          </Button>
        </div>
      </div>

      {/* Honest Model Status Banner */}
      {performance && (
        <div
          className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 text-xs ${
            performance.model_trained
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
              : "border-amber-500/35 bg-amber-500/10 text-amber-200"
          }`}
        >
          <div className="flex items-start gap-2.5">
            {performance.model_trained ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
            ) : (
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            )}
            <div>
              <div className="font-semibold">
                {performance.model_trained
                  ? `Active ML Model: ${performance.active_model_name} (${performance.model_version})`
                  : "Model Training Pending — Insufficient Real Historical Data in PostgreSQL"}
              </div>
              <p className="mt-0.5 text-[11px] opacity-90">{performance.note}</p>
            </div>
          </div>
          <div className="flex items-center gap-3 font-mono text-[11px] tabular-nums">
            <span>
              Real DB Rows: <strong>{performance.available_real_rows}</strong> /{" "}
              {performance.min_required_rows} min
            </span>
            <Badge variant={performance.model_trained ? "default" : "warning"}>
              {forecast?.forecast_status || performance.forecast_status}
            </Badge>
          </div>
        </div>
      )}

      {error && <ErrorState message={error} onRetry={loadAll} />}

      {/* Next-Hour & Horizon KPI Row */}
      {loading && !forecast ? (
        <KpiSkeletonGrid count={4} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card hover>
            <CardHeader className="pb-1">
              <CardDescription className="flex items-center justify-between">
                <span>Next-Hour Prediction ({region})</span>
                <TrendingDown className="h-4 w-4 text-emerald-400" />
              </CardDescription>
              <CardTitle className="text-2xl font-extrabold text-emerald-400 tabular-nums">
                {nextHourPred ? `${nextHourPred.predicted_carbon_intensity.toFixed(1)} g/kWh` : "—"}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-400 tabular-nums">
              {nextHourPred ? `For ${formatIST(nextHourPred.prediction_timestamp, settings.timezone)}` : "—"}
            </CardContent>
          </Card>

          <Card hover>
            <CardHeader className="pb-1">
              <CardDescription>95% Confidence Interval</CardDescription>
              <CardTitle className="text-xl font-bold text-white tabular-nums">
                {nextHourPred?.confidence_interval.supported
                  ? `${nextHourPred.confidence_interval.lower?.toFixed(0)} – ${nextHourPred.confidence_interval.upper?.toFixed(0)} g`
                  : "Pending ML Fit"}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-400">
              {nextHourPred?.confidence_interval.supported
                ? "Calibrated from chronological holdout residuals"
                : "Requires real test residuals"}
            </CardContent>
          </Card>

          <Card hover>
            <CardHeader className="pb-1">
              <CardDescription>Model Version &amp; Horizon</CardDescription>
              <CardTitle className="text-sm font-bold text-cyan-300 truncate">
                {forecast?.model_version || "—"}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-slate-400 tabular-nums">
              Horizon: {horizon}h · Source: {forecast?.data_source || "—"}
            </CardContent>
          </Card>

          <Card hover>
            <CardHeader className="pb-1">
              <CardDescription className="flex items-center justify-between">
                <span>Cleanest {windowHours}h Window</span>
                <SunMedium className="h-4 w-4 text-emerald-400" />
              </CardDescription>
              <CardTitle className="text-xl font-bold text-white tabular-nums">
                {forecast?.cleanest_windows[0]
                  ? `${forecast.cleanest_windows[0].avg_carbon_intensity.toFixed(0)} g/kWh`
                  : "—"}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-emerald-300/90 tabular-nums">
              {forecast?.cleanest_windows[0]?.ist_range || "No window available"}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Actual vs Predicted Carbon Intensity Chart */}
      {loading && !forecast ? (
        <ChartSkeleton />
      ) : (
        <Card>
          <CardHeader className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <BrainCircuit className="h-4 w-4 text-emerald-400" />
                Actual Observed vs Predicted Carbon Intensity — {region} ({horizon}h Horizon)
              </CardTitle>
              <CardDescription>
                Solid cyan line = actual observed PostgreSQL telemetry; dashed emerald line ={" "}
                {forecast?.model_trained ? "XGBoost / ML prediction" : "baseline diurnal forecast"}
              </CardDescription>
            </div>
            <Badge variant={forecast?.model_trained ? "default" : "warning"}>
              {forecast?.forecast_status}
            </Badge>
          </CardHeader>
          <CardContent className="h-[340px]">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartSeries} margin={{ top: 12, right: 20, left: -6, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <XAxis dataKey="time" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={22} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} unit=" g" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "rgba(9, 14, 28, 0.96)",
                    border: "1px solid rgba(255,255,255,0.14)",
                    borderRadius: "12px",
                    color: "#f8fafc",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                {boundaryLabel && (
                  <ReferenceLine
                    x={boundaryLabel}
                    stroke="#f59e0b"
                    strokeDasharray="4 4"
                    label={{ value: "Forecast Start", fill: "#fbbf24", fontSize: 11, position: "top" }}
                  />
                )}
                <Area
                  type="monotone"
                  dataKey="confidenceHigh"
                  stroke="none"
                  fill="#10b981"
                  fillOpacity={0.14}
                  name="Upper 95% CI"
                />
                <Area
                  type="monotone"
                  dataKey="confidenceLow"
                  stroke="none"
                  fill="#04070d"
                  fillOpacity={0.65}
                  name="Lower 95% CI"
                />
                <Line
                  type="monotone"
                  dataKey="actualCarbon"
                  stroke="#06b6d4"
                  strokeWidth={2.5}
                  dot={false}
                  connectNulls={false}
                  name="Actual Observed (gCO2/kWh)"
                />
                <Line
                  type="monotone"
                  dataKey="predictedCarbon"
                  stroke="#10b981"
                  strokeWidth={2.5}
                  strokeDasharray="6 4"
                  dot={{ r: 2.5, fill: "#10b981" }}
                  connectNulls={false}
                  name="Predicted Forecast (gCO2/kWh)"
                />
              </ComposedChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}

      {/* Cleanest Windows + Hourly Prediction Table */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Clock className="h-4 w-4 text-emerald-400" />
              Cleaner Electricity Windows ({horizon}h)
            </CardTitle>
            <CardDescription>
              Lowest-carbon {windowHours}-hour execution slots in {region}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {forecast?.cleanest_windows.map((w, idx) => (
              <div
                key={w.start_at}
                className="flex items-center justify-between rounded-xl border border-emerald-500/25 bg-emerald-500/10 px-4 py-3"
              >
                <div>
                  <div className="text-xs font-bold text-emerald-300">
                    Rank #{idx + 1} · {w.ist_range}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-400">
                    Min {w.min_carbon_intensity.toFixed(1)} g/kWh · ~{w.avg_renewable_pct.toFixed(1)}% RE
                  </div>
                </div>
                <div className="text-right font-mono text-base font-extrabold text-emerald-400 tabular-nums">
                  {w.avg_carbon_intensity.toFixed(1)} g
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>Hourly Prediction Breakdown ({forecast?.predictions.length || 0}h)</CardTitle>
            <CardDescription>
              Per-hour forecast values, 95% confidence bounds, and data provenance
            </CardDescription>
          </CardHeader>
          <CardContent className="max-h-72 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-white/10 text-[11px] uppercase text-slate-400">
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">Predicted</th>
                  <th className="py-2 pr-3">95% CI</th>
                  <th className="py-2 pr-3">Est. RE %</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06] tabular-nums">
                {forecast?.predictions.map((p) => (
                  <tr key={p.prediction_timestamp} className="hover:bg-white/[0.03]">
                    <td className="py-2 pr-3 text-slate-200">{p.ist_label}</td>
                    <td className="py-2 pr-3 font-semibold text-emerald-400">
                      {p.predicted_carbon_intensity.toFixed(1)} g/kWh
                    </td>
                    <td className="py-2 pr-3 text-slate-400">
                      {p.confidence_interval.supported
                        ? `${p.confidence_interval.lower?.toFixed(0)}–${p.confidence_interval.upper?.toFixed(0)}`
                        : "N/A (Pending)"}
                    </td>
                    <td className="py-2 pr-3 text-cyan-300">{p.estimated_renewable_pct.toFixed(1)}%</td>
                    <td className="py-2">
                      <Badge variant={p.forecast_status === "ml_trained" ? "default" : "warning"}>
                        {p.forecast_status === "ml_trained" ? "ML" : "Baseline"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>

      {/* Model Performance Dashboard */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Database className="h-4 w-4 text-cyan-400" />
                Model Performance Dashboard (PostgreSQL Chronological Evaluation)
              </CardTitle>
              <CardDescription>
                Compares Persistence, Ridge Regression, Random Forest, and XGBoost on held-out real observations
              </CardDescription>
            </div>
            {bestModelMetrics && (
              <div className="flex items-center gap-2 text-xs font-mono">
                <Badge variant="default">RMSE: {bestModelMetrics.rmse}</Badge>
                <Badge variant="info">MAE: {bestModelMetrics.mae}</Badge>
                <Badge variant="secondary">R²: {bestModelMetrics.r2}</Badge>
              </div>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {!performance || !performance.model_trained ? (
            <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-6 text-center">
              <AlertTriangle className="mx-auto h-8 w-8 text-amber-400" />
              <h4 className="mt-2 text-sm font-bold text-white">
                Model Training Pending — Waiting for Sufficient Real Historical Data
              </h4>
              <p className="mx-auto mt-1 max-w-xl text-xs text-slate-400">
                GreenSched AI refuses to train on random synthetic data or report fabricated accuracy.
                Currently PostgreSQL holds{" "}
                <strong className="text-slate-200">{performance?.available_real_rows ?? 0}</strong> real
                ingested rows (minimum{" "}
                <strong className="text-slate-200">{performance?.min_required_rows ?? 120}</strong>{" "}
                feature rows required). Sync real telemetry on Settings or ingest CEA CSV data, then
                click <strong>Train / Evaluate ML</strong>.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-4 text-xs">
                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-3">
                  <div className="text-slate-400">Train / Test Split (Chronological)</div>
                  <div className="mt-1 text-base font-bold text-white tabular-nums">
                    {performance.train_rows} / {performance.test_rows} rows
                  </div>
                </div>
                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-3">
                  <div className="text-slate-400">Selected Champion Model</div>
                  <div className="mt-1 text-base font-bold text-emerald-400">
                    {performance.active_model_name}
                  </div>
                </div>
                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-3">
                  <div className="text-slate-400">Training Data Source</div>
                  <div className="mt-1 text-sm font-semibold text-cyan-300 truncate">
                    {performance.data_source}
                  </div>
                </div>
                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-3">
                  <div className="text-slate-400">Last Trained (UTC)</div>
                  <div className="mt-1 text-sm font-semibold text-slate-200 tabular-nums">
                    {performance.trained_at
                      ? formatIST(performance.trained_at, settings.timezone)
                      : "—"}
                  </div>
                </div>
              </div>

              {/* Comparison Table */}
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-white/10 text-[11px] uppercase text-slate-400">
                      <th className="py-2 pr-4">Model</th>
                      <th className="py-2 pr-4">Category</th>
                      <th className="py-2 pr-4">MAE (g/kWh)</th>
                      <th className="py-2 pr-4">RMSE (g/kWh)</th>
                      <th className="py-2 pr-4">R² Score</th>
                      <th className="py-2 pr-4">Residual Std</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06] tabular-nums">
                    {performance.models.map((m) => (
                      <tr key={m.model_name} className="hover:bg-white/[0.03]">
                        <td className="py-2.5 pr-4 font-semibold text-white">{m.model_name}</td>
                        <td className="py-2.5 pr-4 text-slate-400">{m.category}</td>
                        <td className="py-2.5 pr-4 text-slate-200">{m.mae.toFixed(3)}</td>
                        <td className="py-2.5 pr-4 text-slate-200">{m.rmse.toFixed(3)}</td>
                        <td className="py-2.5 pr-4 font-semibold text-emerald-400">
                          {m.r2.toFixed(4)}
                        </td>
                        <td className="py-2.5 pr-4 text-slate-400">{m.residual_std.toFixed(3)}</td>
                        <td className="py-2.5">
                          {m.is_selected ? (
                            <Badge variant="default">Selected</Badge>
                          ) : (
                            <Badge variant="secondary">Benchmark</Badge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Per-Region Metrics + Feature Importance */}
              <div className="grid gap-6 lg:grid-cols-12">
                <div className="lg:col-span-6">
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Test RMSE by Indian Region
                  </h4>
                  <div className="h-[220px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={performance.region_metrics}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                        <XAxis dataKey="region" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                        <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "rgba(9, 14, 28, 0.96)",
                            border: "1px solid rgba(255,255,255,0.14)",
                            borderRadius: "10px",
                            color: "#f8fafc",
                          }}
                        />
                        <Bar dataKey="rmse" fill="#10b981" radius={[4, 4, 0, 0]} name="RMSE (g/kWh)" />
                        <Bar dataKey="mae" fill="#06b6d4" radius={[4, 4, 0, 0]} name="MAE (g/kWh)" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="lg:col-span-6">
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Top XGBoost Feature Importances
                  </h4>
                  <div className="h-[220px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={performance.feature_importance.slice(0, 8)}
                        layout="vertical"
                        margin={{ left: 30, right: 16 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                        <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                        <YAxis
                          dataKey="feature"
                          type="category"
                          width={125}
                          tick={{ fill: "#cbd5e1", fontSize: 10 }}
                        />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "rgba(9, 14, 28, 0.96)",
                            border: "1px solid rgba(255,255,255,0.14)",
                            borderRadius: "10px",
                            color: "#f8fafc",
                          }}
                        />
                        <Bar dataKey="importance" fill="#34d399" radius={[0, 4, 4, 0]} name="Importance" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
