import type {
  AnalyticsOverview,
  AnalyticsReport,
  AuditLog,
  BatchSimulateRequest,
  BatchSimulateResponse,
  DataCenter,
  DataSourceRecord,
  ElectricityIngestionResponse,
  ForecastResponse,
  GridHistoryResponse,
  GridStatusResponse,
  HealthResponse,
  IndiaCoverageResponse,
  IngestionSyncResponse,
  ModelPerformanceResponse,
  RegionForecastDetail,
  RegionPredictionSummary,
  SchedulerHistoryRead,
  SchedulerOptimizeResponse,
  SchedulerRecommendationItem,
  SchedulerWorkloadInput,
  SimulationCreatePayload,
  SimulationRun,
  Workload,
  WorkloadCreatePayload,
  WorkloadListResponse,
} from "@/types/greensched";

export const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";
export const API_ROOT = API_BASE.replace(/\/v1\/?$/, "");

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "API_ERROR") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit, base = API_BASE): Promise<T> {
  const res = await fetch(`${base}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    ...init,
  });

  if (res.status === 204) {
    return undefined as T;
  }

  const text = await res.text();
  let data: Record<string, unknown> | null = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    const errObj = data?.error as { message?: string; code?: string } | undefined;
    const errMsg =
      errObj?.message ||
      (typeof data?.detail === "string" ? data.detail : null) ||
      `Backend HTTP ${res.status}`;
    const errCode = errObj?.code || "HTTP_ERROR";
    throw new ApiError(errMsg, res.status, errCode);
  }

  return data as T;
}

export const api = {
  getHealth: async (): Promise<HealthResponse> => {
    return request<HealthResponse>("/health");
  },

  getAnalyticsOverview: async (): Promise<AnalyticsOverview> => {
    return request<AnalyticsOverview>("/analytics/overview");
  },

  getAnalyticsReport: async (filters: { start_date: string; end_date: string; grid_zone: string; workload_type: string; workload_status: string }): Promise<AnalyticsReport> => {
    const params = new URLSearchParams(filters);
    return request<AnalyticsReport>(`/analytics/report?${params.toString()}`);
  },

  downloadAnalyticsReport: async (format: "csv" | "pdf", filters: { start_date: string; end_date: string; grid_zone: string; workload_type: string; workload_status: string }): Promise<Blob> => {
    const params = new URLSearchParams(filters);
    const response = await fetch(`${API_BASE}/analytics/report.${format}?${params.toString()}`);
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new ApiError(typeof body.detail === "string" ? body.detail : `Report download failed (${response.status})`, response.status);
    }
    return response.blob();
  },

  getAuditLogs: async (limit = 50): Promise<AuditLog[]> => {
    return request<AuditLog[]>(`/analytics/audit-logs?limit=${limit}`);
  },

  getGridStatus: async (): Promise<GridStatusResponse> => {
    return request<GridStatusResponse>("/grid/status");
  },

  getGridStatusFromBackend: async (): Promise<GridStatusResponse> =>
    request<GridStatusResponse>("/grid/status"),

  getGridHistory: async (gridZone: string, hours = 48): Promise<GridHistoryResponse> => {
    return request<GridHistoryResponse>(
      `/grid/history?grid_zone=${encodeURIComponent(gridZone)}&hours=${hours}`
    );
  },

  getGridHistoryFromBackend: async (gridZone: string, hours = 48): Promise<GridHistoryResponse> =>
    request<GridHistoryResponse>(`/grid/history?grid_zone=${encodeURIComponent(gridZone)}&hours=${hours}`),

  getForecast: async (
    gridZone: string,
    horizonHours = 48,
    windowHours = 4
  ): Promise<ForecastResponse> => {
    return request<ForecastResponse>(
      `/forecasts?grid_zone=${encodeURIComponent(gridZone)}&horizon_hours=${horizonHours}&window_hours=${windowHours}`
    );
  },

  getForecastFromBackend: async (gridZone: string, horizonHours = 48): Promise<ForecastResponse> =>
    request<ForecastResponse>(`/forecasts?grid_zone=${encodeURIComponent(gridZone)}&horizon_hours=${horizonHours}&window_hours=4`),

  getDataCenters: async (gridZone?: string): Promise<DataCenter[]> => {
    const qs =
      gridZone && gridZone !== "ALL" ? `?grid_zone=${encodeURIComponent(gridZone)}` : "";
    return request<DataCenter[]>(`/datacenters${qs}`);
  },

  getDataCentersFromBackend: async (): Promise<DataCenter[]> => request<DataCenter[]>("/datacenters"),

  updateDataCenter: async (
    id: number,
    payload: Partial<
      Pick<DataCenter, "is_active" | "total_compute_units" | "renewable_ppa_pct">
    >
  ): Promise<DataCenter> => {
    return request<DataCenter>(`/datacenters/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  getWorkloads: async (
    statusFilter?: string,
    zoneFilter?: string
  ): Promise<WorkloadListResponse> => {
    const params = new URLSearchParams();
    if (statusFilter && statusFilter !== "ALL") params.set("status", statusFilter);
    if (zoneFilter && zoneFilter !== "ALL") params.set("grid_zone", zoneFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";
    return request<WorkloadListResponse>(`/workloads${qs}`);
  },

  createWorkload: async (payload: WorkloadCreatePayload): Promise<Workload> => {
    return request<Workload>("/workloads", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  replaceWorkload: async (
    existingId: number,
    payload: WorkloadCreatePayload
  ): Promise<Workload> => {
    return request<Workload>(`/workloads/${existingId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  optimizeWorkload: async (
    workloadId: number,
    recommendationId?: number
  ): Promise<Workload> => {
    return request<Workload>(`/workloads/${workloadId}/optimize`, {
      method: "POST",
      body: JSON.stringify({ recommendation_id: recommendationId }),
    });
  },

  updateWorkloadStatus: async (
    workloadId: number,
    newStatus: string
  ): Promise<Workload> => {
    return request<Workload>(
      `/workloads/${workloadId}/status?new_status=${encodeURIComponent(newStatus)}`,
      { method: "PATCH" }
    );
  },

  deleteWorkload: async (workloadId: number): Promise<void> => {
    return request<void>(`/workloads/${workloadId}`, {
      method: "DELETE",
    });
  },

  getSimulations: async (limit = 20): Promise<SimulationRun[]> => {
    return request<SimulationRun[]>(`/simulations?limit=${limit}`);
  },

  runSimulation: async (payload: SimulationCreatePayload): Promise<SimulationRun> => {
    return request<SimulationRun>("/simulations", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  runDemoComparison: async (): Promise<SimulationRun[]> => {
    return request<SimulationRun[]>("/simulations/demo", { method: "POST" });
  },

  getDataSources: async (): Promise<DataSourceRecord[]> => {
    return request<DataSourceRecord[]>("/ingestion/sources");
  },

  getIngestedElectricity: async (
    region?: string,
    limit = 100
  ): Promise<ElectricityIngestionResponse> => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (region && region !== "ALL") qs.set("region", region);
    return request<ElectricityIngestionResponse>(`/ingestion/electricity?${qs.toString()}`);
  },

  getIndiaCoverage: async (): Promise<IndiaCoverageResponse> => {
    return request<IndiaCoverageResponse>("/ingestion/coverage");
  },

  triggerIngestionSync: async (source = "ALL"): Promise<IngestionSyncResponse> => {
    return request<IngestionSyncResponse>(
      `/ingestion/sync?source=${encodeURIComponent(source)}`,
      { method: "POST" }
    );
  },

  getPredictionSummary: async (region: string, horizon = 24): Promise<RegionPredictionSummary> => {
    return request<RegionPredictionSummary>(
      `/predictions/${encodeURIComponent(region)}?horizon=${horizon}`,
      undefined,
      API_ROOT
    );
  },

  getPredictionForecast: async (
    region: string,
    horizon = 24,
    windowHours = 4
  ): Promise<RegionForecastDetail> => {
    return request<RegionForecastDetail>(
      `/predictions/${encodeURIComponent(region)}/forecast?horizon=${horizon}&window_hours=${windowHours}`,
      undefined,
      API_ROOT
    );
  },

  getModelPerformance: async (): Promise<ModelPerformanceResponse> => {
    return request<ModelPerformanceResponse>(
      `/predictions/model-performance`,
      undefined,
      API_ROOT
    );
  },

  trainPredictionModel: async (): Promise<ModelPerformanceResponse> => {
    return request<ModelPerformanceResponse>(
      `/predictions/train`,
      { method: "POST" },
      API_ROOT
    );
  },

  schedulerOptimize: async (
    payload: SchedulerWorkloadInput
  ): Promise<SchedulerOptimizeResponse> => {
    return request<SchedulerOptimizeResponse>(
      `/scheduler/optimize`,
      { method: "POST", body: JSON.stringify(payload) },
      API_ROOT
    );
  },

  schedulerSimulate: async (
    payload: BatchSimulateRequest
  ): Promise<BatchSimulateResponse> => {
    return request<BatchSimulateResponse>(
      `/scheduler/simulate`,
      { method: "POST", body: JSON.stringify(payload) },
      API_ROOT
    );
  },

  getSchedulerRecommendations: async (): Promise<SchedulerRecommendationItem[]> => {
    return request<SchedulerRecommendationItem[]>(
      `/scheduler/recommendations`,
      undefined,
      API_ROOT
    );
  },

  getSchedulerHistory: async (limit = 30): Promise<SchedulerHistoryRead[]> => {
    return request<SchedulerHistoryRead[]>(
      `/scheduler/history?limit=${limit}`,
      undefined,
      API_ROOT
    );
  },
};
