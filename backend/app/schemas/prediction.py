from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class ConfidenceInterval(BaseModel):
    lower: Optional[float] = None
    upper: Optional[float] = None
    confidence_level: Optional[float] = None
    supported: bool = False
    note: Optional[str] = None


class ActualHistoryPoint(BaseModel):
    region: str
    timestamp: datetime
    ist_label: str
    carbon_intensity: float
    demand_mw: float
    renewable_pct: float
    data_source: str
    point_type: str = "actual"


class PredictionHourlyPoint(BaseModel):
    region: str
    prediction_timestamp: datetime
    ist_label: str
    predicted_carbon_intensity: float
    confidence_interval: ConfidenceInterval
    estimated_renewable_pct: float
    forecast_horizon: int
    model_version: str
    data_source: str
    forecast_status: str
    point_type: str = "predicted"


class CleanWindowRecommendation(BaseModel):
    region: str
    start_at: datetime
    end_at: datetime
    ist_range: str
    avg_carbon_intensity: float
    min_carbon_intensity: float
    avg_renewable_pct: float


class RegionPredictionSummary(BaseModel):
    region: str
    prediction_timestamp: datetime
    predicted_carbon_intensity: float
    confidence_interval: ConfidenceInterval
    forecast_horizon: int
    model_version: str
    data_source: str
    forecast_status: str
    training_status: str
    model_trained: bool
    cleanest_window: Optional[CleanWindowRecommendation] = None
    upcoming_predictions: List[PredictionHourlyPoint] = []


class RegionForecastDetail(BaseModel):
    region: str
    forecast_horizon: int
    model_version: str
    data_source: str
    forecast_status: str
    training_status: str
    model_trained: bool
    generated_at: datetime
    actual_history: List[ActualHistoryPoint]
    predictions: List[PredictionHourlyPoint]
    cleanest_windows: List[CleanWindowRecommendation]


class ModelBenchmarkEntry(BaseModel):
    model_name: str
    category: str
    is_selected: bool
    mae: float
    rmse: float
    r2: float
    residual_std: float


class RegionMetricEntry(BaseModel):
    region: str
    sample_count: int
    mae: float
    rmse: float
    r2: float
    mean_actual_carbon: float
    mean_predicted_carbon: float


class FeatureImportanceEntry(BaseModel):
    feature: str
    importance: float


class ModelPerformanceResponse(BaseModel):
    training_status: str
    forecast_status: str
    model_trained: bool
    model_version: str
    active_model_name: str
    trained_at: Optional[datetime] = None
    min_required_rows: int
    available_real_rows: int
    cleaned_rows: int
    feature_rows: int
    train_rows: int
    test_rows: int
    data_source: str
    regions_covered: List[str]
    models: List[ModelBenchmarkEntry]
    region_metrics: List[RegionMetricEntry]
    feature_importance: List[FeatureImportanceEntry]
    note: str
