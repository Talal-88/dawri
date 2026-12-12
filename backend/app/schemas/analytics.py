"""Admin analytics: summary, heatmap and staff performance for a range of days."""

from datetime import date

from pydantic import BaseModel


class ServiceStats(BaseModel):
    service_id: int
    name_en: str
    prefix: str
    total: int
    served: int
    avg_wait_min: float | None
    avg_service_min: float | None


class DayStats(BaseModel):
    day: date
    total: int
    served: int


class AnalyticsSummary(BaseModel):
    branch_id: int
    date_from: date
    date_to: date
    total: int
    served: int
    no_show: int
    left: int
    transferred: int
    avg_wait_min: float | None
    p90_wait_min: float | None
    avg_service_min: float | None
    by_service: list[ServiceStats]
    by_day: list[DayStats]


class HeatmapCell(BaseModel):
    weekday: int  # 1 = Monday ... 7 = Sunday (ISO)
    hour: int  # 0-23 in the branch's time zone
    count: int


class Heatmap(BaseModel):
    branch_id: int
    date_from: date
    date_to: date
    cells: list[HeatmapCell]


class StaffStats(BaseModel):
    user_id: int
    full_name: str
    called: int
    served: int
    no_show: int
    avg_service_min: float | None
