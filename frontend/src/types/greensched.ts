export interface DataSourceMeta {
  is_fallback: boolean;
  source_name: string;
  source_timestamp: string;
  note?: string | null;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  database_connected: boolean;
  ml_model_ready: boolean;
  grid_api_mode: string;
  timestamp: string;
}

export interface DataCenter {
  id: number;
  code: string;
  name: string;
  city: string;
  state: string;
  grid_zone: string;
  latitude: number;
  longitude: number;
  total_compute_units: number;
  max_power_kw: number;
  pue: number;
  base_latency_ms: number;
  renewable_ppa_pct: number;
  tier: string;
  data_residency_zone: string;
  is_active: boolean;
  created_at: string;
  allocated_compute_units: number;
  available_compute_units: number;
  utilization_pct: number;
  current_carbon_intensity_gco2_kwh: number | null;
  current_renewable_pct: number | null;
}

export interface RegionSnapshot {
  grid_zone: string;
  region_name: string;
  carbon_intensity_gco2_kwh: number;
  renewable_pct: number;
  solar_mw: number;
  wind_mw: number;
  hydro_mw: number;
  thermal_mw: number;
  nuclear_mw: number;
  demand_mw: number;
  temperature_c: number;
  recorded_at: string;
  status_band: string;
  is_fallback: boolean;
  source_name: string;
  source_timestamp: string;
}

export interface GridStatusResponse {
  regions: RegionSnapshot[];
  source_meta: DataSourceMeta;
}

export interface GridTelemetryPoint {
  id: number;
  grid_zone: string;
  recorded_at: string;
  carbon_intensity_gco2_kwh: number;
  renewable_pct: number;
  solar_mw: number;
  wind_mw: number;
  hydro_mw: number;
  thermal_mw: number;
  nuclear_mw: number;
  demand_mw: number;
  temperature_c: number;
  is_fallback: boolean;
  source_name: string;
  source_timestamp: string;
}

export interface GridHistoryResponse {
  grid_zone: string;
  points: GridTelemetryPoint[];
  source_meta: DataSourceMeta;
}

export interface ForecastPoint {
  grid_zone: string;
  forecast_at: string;
  ist_label: string;
  predicted_carbon_gco2_kwh: number;
  confidence_low: number;
  confidence_high: number;
  estimated_renewable_pct: number;
  solar_window_proxy: number;
  model_name: string;
  source_name: string;
  source_timestamp: string;
}

export interface CleanWindowSlot {
  grid_zone: string;
  start_at: string;
  end_at: string;
  ist_range: string;
  avg_carbon_gco2_kwh: number;
  min_carbon_gco2_kwh: number;
  avg_renewable_pct: number;
}

export interface ForecastResponse {
  grid_zone: string;
  horizon_hours: number;
  points: ForecastPoint[];
  cleanest_windows: CleanWindowSlot[];
  model_metadata: {
    selected_model?: string;
    trained_at?: string;
    dataset_rows?: number;
    benchmarks?: Record<string, { mae: number; rmse: number; r2: number }>;
  };
  source_meta: DataSourceMeta;
}

export interface ScheduleRecommendation {
  id: number;
  workload_id: number;
  datacenter_id: number;
  datacenter_code: string | null;
  datacenter_name: string | null;
  datacenter_city: string | null;
  grid_zone: string | null;
  recommended_start: string;
  recommended_end: string;
  predicted_avg_carbon_gco2_kwh: number;
  expected_emissions_kg: number;
  baseline_emissions_kg: number;
  carbon_savings_kg: number;
  savings_pct: number;
  capacity_headroom_units: number;
  latency_ms: number;
  score: number;
  is_selected: boolean;
  rationale: string;
  forecast_source: string;
  forecast_timestamp: string;
}

export interface Workload {
  id: number;
  name: string;
  workload_type: string;
  priority: string;
  required_compute_units: number;
  ram_gb_required: number;
  estimated_power_kw: number;
  duration_hours: number;
  earliest_start: string;
  deadline: string;
  max_latency_ms: number;
  eligible_zones: string[];
  preferred_datacenter_id: number | null;
  assigned_datacenter_id: number | null;
  assigned_datacenter_code: string | null;
  assigned_datacenter_city: string | null;
  assigned_grid_zone: string | null;
  scheduled_start: string | null;
  scheduled_end: string | null;
  status: string;
  baseline_emissions_kg: number;
  optimized_emissions_kg: number;
  carbon_savings_kg: number;
  savings_pct: number;
  is_interruptible: boolean;
  created_at: string;
  updated_at: string;
  recommendations: ScheduleRecommendation[];
}

export interface WorkloadCreatePayload {
  name: string;
  workload_type: string;
  priority: string;
  required_compute_units: number;
  ram_gb_required: number;
  estimated_power_kw: number;
  duration_hours: number;
  earliest_start: string;
  deadline: string;
  max_latency_ms: number;
  eligible_zones: string[];
  preferred_datacenter_id: number | null;
  is_interruptible: boolean;
  auto_schedule: boolean;
}

export interface WorkloadListResponse {
  items: Workload[];
  total: number;
  source_meta: DataSourceMeta;
}

export interface SimulationTimelinePoint {
  hour_offset: number;
  timestamp: string;
  ist_label: string;
  baseline_emissions_kg: number;
  optimized_emissions_kg: number;
  baseline_power_kw: number;
  optimized_power_kw: number;
  baseline_active_jobs: number;
  optimized_active_jobs: number;
  avg_grid_carbon_gco2_kwh: number;
}

export interface SimulationDCUtilization {
  datacenter_id: number;
  code: string;
  name: string;
  city: string;
  grid_zone: string;
  baseline_utilization_pct: number;
  optimized_utilization_pct: number;
  baseline_emissions_kg: number;
  optimized_emissions_kg: number;
  baseline_jobs: number;
  optimized_jobs: number;
}

export interface SimulationRun {
  id: number;
  name: string;
  scenario_type: string;
  duration_hours: number;
  workload_count: number;
  grid_zone_filter: string;
  baseline_emissions_kg: number;
  optimized_emissions_kg: number;
  carbon_savings_kg: number;
  savings_pct: number;
  baseline_sla_met_pct: number;
  optimized_sla_met_pct: number;
  avg_wait_hours: number;
  peak_power_kw: number;
  config_json: Record<string, unknown>;
  summary_json: Record<string, unknown> & {
    optimized_energy_kwh?: number;
    optimized_completed?: number;
    optimized_deadline_violations?: number;
    optimized_workload_outcomes?: Array<{ name: string; workload_id: number; datacenter_code: string; arrival_hour: number; start_hour: number; finish_hour: number; sla_met: boolean; emissions_kg: number }>;
  };
  timeline_json: SimulationTimelinePoint[];
  datacenter_utilization_json: SimulationDCUtilization[];
  data_source: string;
  created_at: string;
}

export interface SimulationCreatePayload {
  name: string;
  scenario_type: string;
  duration_hours: number;
  workload_count: number;
  grid_zone_filter: string;
  scheduler_mode: "traditional" | "carbon" | "multi_region";
  arrival_rate_per_hour: number;
  flexibility_pct: number;
  renewable_availability_pct: number;
  deadline_slack_hours: number;
  random_seed: number;
}

export interface ZoneDistributionItem {
  grid_zone: string;
  workload_count: number;
  optimized_emissions_kg: number;
  carbon_savings_kg: number;
  avg_carbon_intensity: number;
}

export interface AnalyticsOverview {
  total_datacenters: number;
  active_datacenters: number;
  total_compute_units: number;
  allocated_compute_units: number;
  fleet_utilization_pct: number;
  total_workloads: number;
  scheduled_workloads: number;
  completed_workloads: number;
  total_baseline_emissions_kg: number;
  total_optimized_emissions_kg: number;
  total_carbon_savings_kg: number;
  average_savings_pct: number;
  cleanest_zone_now: string;
  cleanest_zone_carbon: number;
  highest_carbon_zone_now: string;
  highest_carbon_zone_carbon: number;
  zone_breakdown: ZoneDistributionItem[];
  source_meta: DataSourceMeta;
}

export interface AnalyticsReport {
  project_name: string;
  filters: { start_date: string; end_date: string; grid_zone: string; workload_type: string; workload_status: string };
  workload_types: string[];
  measured_electricity: {
    energy_kwh: number | null; emissions_kg: number | null; energy_records: number; emissions_records: number; average_carbon_intensity_gco2_kwh: number | null;
    renewable_share_pct: number | null; records: number; data_source: string[];
    daily: Array<{ period: string; emissions_kg: number; energy_kwh: number }>;
    weekly: Array<{ period: string; emissions_kg: number; energy_kwh: number }>;
    monthly: Array<{ period: string; emissions_kg: number; energy_kwh: number }>;
    regional: Array<{ region: string; energy_kwh: number; emissions_kg: number; average_carbon_intensity_gco2_kwh: number | null; renewable_share_pct: number | null }>;
  };
  persisted_workloads: {
    processed: number; completed: number; workload_energy_estimate_kwh: number;
    baseline_emissions_estimate_kg: number; optimized_emissions_estimate_kg: number;
    carbon_savings_estimate_kg: number; carbon_reduction_pct: number | null;
    deadline_success_pct: number | null; average_resource_utilization_pct: number | null;
    deadline_evaluated_count: number;
    completion_trend: Array<{ period: string; workloads: number; completed: number }>;
    datacenter_utilization: Array<{ code: string; city: string; grid_zone: string; utilization_pct: number | null; allocated_compute_units: number; total_compute_units: number }>;
  };
  simulated: {
    run_count: number; workloads: number; baseline_emissions_kg: number;
    optimized_emissions_kg: number; carbon_avoided_kg: number; carbon_reduction_pct: number | null;
    optimized_energy_kwh: number | null;
    runs: Array<{ id: number; name: string; created_at: string; workloads: number; duration_hours: number; baseline_emissions_kg: number; optimized_emissions_kg: number; carbon_avoided_kg: number; carbon_reduction_pct: number; energy_kwh: number | null; data_source: string; config: Record<string, unknown> }>;
  };
  methodology: string;
  limitations: string[];
}

export interface AuditLog {
  id: number;
  event_type: string;
  entity_type: string;
  entity_id: string | null;
  message: string;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface UserSettings {
  operatorName: string;
  organization: string;
  timezone: "IST" | "UTC";
  dataSourceMode: "auto" | "fallback";
  defaultHorizonHours: number;
  autoRefreshSeconds: number;
  optimizationObjective: "balanced" | "max_carbon" | "min_latency";
  defaultFlexible: boolean;
  defaultPriority: "low" | "medium" | "high";
  defaultMaxLatencyMs: number;
  preferredZones: string[];
  cleanThresholdGco2: number;
  moderateThresholdGco2: number;
  alertThresholdGco2: number;
  emailAlerts: boolean;
  slaGuardAlerts: boolean;
}

export interface DataSourceRecord {
  id: number;
  name: string;
  endpoint: string;
  status: string;
  last_successful_sync: string | null;
  last_error: string | null;
  attribution: string;
  update_frequency: string;
}

export interface ElectricityDataRecord {
  id: number;
  region: string;
  timestamp: string;
  demand_mw: number | null;
  generation_mw: number | null;
  renewable_generation_mw: number | null;
  carbon_intensity: number | null;
  source: string;
  is_estimated: boolean;
  data_type: "actual" | "estimated" | "forecast" | string;
  granularity: string;
}

export interface EnergyMixRecord {
  id: number;
  region: string;
  timestamp: string;
  coal_mw: number | null;
  gas_mw: number | null;
  hydro_mw: number | null;
  solar_mw: number | null;
  wind_mw: number | null;
  nuclear_mw: number | null;
  other_mw: number | null;
  source: string;
  is_estimated: boolean;
}

export interface ElectricityIngestionResponse {
  mode: "live" | "stale_cache" | "demo" | string;
  is_stale: boolean;
  stale_reason: string | null;
  last_updated: string | null;
  last_updated_ist: string | null;
  records: ElectricityDataRecord[];
  energy_mix: EnergyMixRecord[];
  sources: DataSourceRecord[];
}

export interface StateCoverageItem {
  state: string;
  slug: string;
  rldc_zone: string;
  electricity_maps_direct: boolean;
  india_energy_atlas_tier: string;
  cea_monthly_supported: boolean;
}

export interface IndiaCoverageResponse {
  states: StateCoverageItem[];
  rldc_zones: string[];
  note: string;
}

export interface IngestionSyncResponse {
  synced_at: string;
  synced_at_ist: string | null;
  sources: Record<string, { status: string; electricity_records: number; energy_mix_records: number; errors: string[] }>;
  total_electricity_records: number;
  total_energy_mix_records: number;
}

export interface ConfidenceInterval {
  lower: number | null;
  upper: number | null;
  confidence_level: number | null;
  supported: boolean;
  note?: string | null;
}

export interface ActualHistoryPoint {
  region: string;
  timestamp: string;
  ist_label: string;
  carbon_intensity: number;
  demand_mw: number;
  renewable_pct: number;
  data_source: string;
  point_type: "actual" | string;
}

export interface PredictionHourlyPoint {
  region: string;
  prediction_timestamp: string;
  ist_label: string;
  predicted_carbon_intensity: number;
  confidence_interval: ConfidenceInterval;
  estimated_renewable_pct: number;
  forecast_horizon: number;
  model_version: string;
  data_source: string;
  forecast_status: string;
  point_type: "predicted" | string;
}

export interface CleanWindowRecommendation {
  region: string;
  start_at: string;
  end_at: string;
  ist_range: string;
  avg_carbon_intensity: number;
  min_carbon_intensity: number;
  avg_renewable_pct: number;
}

export interface RegionPredictionSummary {
  region: string;
  prediction_timestamp: string;
  predicted_carbon_intensity: number;
  confidence_interval: ConfidenceInterval;
  forecast_horizon: number;
  model_version: string;
  data_source: string;
  forecast_status: string;
  training_status: string;
  model_trained: boolean;
  cleanest_window: CleanWindowRecommendation | null;
  upcoming_predictions: PredictionHourlyPoint[];
}

export interface RegionForecastDetail {
  region: string;
  forecast_horizon: number;
  model_version: string;
  data_source: string;
  forecast_status: string;
  training_status: string;
  model_trained: boolean;
  generated_at: string;
  actual_history: ActualHistoryPoint[];
  predictions: PredictionHourlyPoint[];
  cleanest_windows: CleanWindowRecommendation[];
}

export interface ModelBenchmarkEntry {
  model_name: string;
  category: string;
  is_selected: boolean;
  mae: number;
  rmse: number;
  r2: number;
  residual_std: number;
}

export interface RegionMetricEntry {
  region: string;
  sample_count: number;
  mae: number;
  rmse: number;
  r2: number;
  mean_actual_carbon: number;
  mean_predicted_carbon: number;
}

export interface FeatureImportanceEntry {
  feature: string;
  importance: number;
}

export interface ModelPerformanceResponse {
  training_status: string;
  forecast_status: string;
  model_trained: boolean;
  model_version: string;
  active_model_name: string;
  trained_at: string | null;
  min_required_rows: number;
  available_real_rows: number;
  cleaned_rows: number;
  feature_rows: number;
  train_rows: number;
  test_rows: number;
  data_source: string;
  regions_covered: string[];
  models: ModelBenchmarkEntry[];
  region_metrics: RegionMetricEntry[];
  feature_importance: FeatureImportanceEntry[];
  note: string;
}

export interface SchedulerWorkloadInput {
  workload_name: string;
  cpu_cores: number;
  ram_gb: number;
  estimated_duration_hours: number;
  estimated_energy_kwh: number;
  deadline: string;
  priority: "low" | "medium" | "high";
  is_flexible: boolean;
  earliest_execution_time: string;
  allowed_locations: string[];
  original_location: string | null;
  save_workload: boolean;
}

export interface ExecutionPlanSummary {
  location_code: string;
  location_name: string;
  city: string;
  grid_zone: string;
  start_time: string;
  end_time: string;
  avg_carbon_intensity_gco2_kwh: number;
  energy_kwh: number;
  estimated_emissions_kg: number;
  cpu_utilization_after_pct: number;
  ram_utilization_after_pct: number;
  power_utilization_after_pct: number;
  renewable_share_pct: number;
  meets_deadline: boolean;
  is_feasible: boolean;
  notes?: string | null;
}

export interface AlternativeScheduleOption {
  rank: number;
  location_code: string;
  location_name: string;
  city: string;
  grid_zone: string;
  start_time: string;
  end_time: string;
  avg_carbon_intensity_gco2_kwh: number;
  estimated_emissions_kg: number;
  carbon_savings_kg: number;
  savings_pct: number;
  cpu_utilization_after_pct: number;
  ram_utilization_after_pct: number;
  power_utilization_after_pct: number;
  objective_score: number;
  reason: string;
}

export interface SchedulerOptimizeResponse {
  history_id: number | null;
  workload_id: number | null;
  workload_name: string;
  feasible: boolean;
  deadline_status: string;
  is_flexible: boolean;
  priority: string;
  selected_location: string | null;
  selected_grid_zone: string | null;
  selected_time_window_start: string | null;
  selected_time_window_end: string | null;
  expected_carbon_emissions_kg: number | null;
  baseline_carbon_emissions_kg: number | null;
  carbon_savings_kg: number;
  savings_pct: number;
  baseline_valid: boolean;
  reason: string;
  infeasibility_reasons: string[];
  original_plan: ExecutionPlanSummary | null;
  optimized_plan: ExecutionPlanSummary | null;
  alternative_options: AlternativeScheduleOption[];
  data_source: string;
  forecast_status: string;
}

export interface BatchSimulateRequest {
  name: string;
  use_persisted_workloads: boolean;
  workload_count: number;
}

export interface BatchWorkloadResult {
  workload_name: string;
  feasible: boolean;
  deadline_status: string;
  original_location: string | null;
  original_start: string | null;
  baseline_emissions_kg: number | null;
  selected_location: string | null;
  selected_grid_zone: string | null;
  selected_start: string | null;
  selected_end: string | null;
  optimized_emissions_kg: number | null;
  carbon_savings_kg: number;
  savings_pct: number;
  baseline_valid: boolean;
  reason: string;
}

export interface BatchSimulateResponse {
  history_id: number | null;
  name: string;
  total_workloads: number;
  feasible_workloads: number;
  infeasible_workloads: number;
  deadline_compliance_pct: number;
  total_baseline_emissions_kg: number;
  total_optimized_emissions_kg: number;
  total_carbon_savings_kg: number;
  savings_pct: number;
  baseline_valid: boolean;
  data_source: string;
  results: BatchWorkloadResult[];
  datacenter_load_summary: Array<{
    datacenter_code: string;
    city: string;
    grid_zone: string;
    assigned_workloads: number;
    energy_kwh: number;
    emissions_kg: number;
  }>;
}

export interface SchedulerRecommendationItem {
  datacenter_code: string;
  datacenter_name: string;
  city: string;
  grid_zone: string;
  available_cpu_cores: number;
  available_ram_gb: number;
  available_power_kw: number;
  current_utilization_pct: number;
  predicted_carbon_intensity: number;
  renewable_share_pct: number;
  recommended_window_start: string;
  recommended_window_end: string;
  ist_window_label: string;
  forecast_status: string;
  data_source: string;
}

export interface SchedulerHistoryRead {
  id: number;
  run_type: string;
  workload_name: string;
  feasible: boolean;
  deadline_status: string;
  selected_location: string | null;
  selected_grid_zone: string | null;
  selected_window_start: string | null;
  selected_window_end: string | null;
  expected_emissions_kg: number | null;
  baseline_emissions_kg: number | null;
  carbon_savings_kg: number;
  savings_pct: number;
  baseline_valid: boolean;
  recommendation_reason: string;
  data_source: string;
  created_at: string;
}
