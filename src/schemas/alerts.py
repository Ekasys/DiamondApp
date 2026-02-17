from datetime import datetime

from pydantic import BaseModel


class RegressionAlertResponse(BaseModel):
    player_id: int
    player_name: str
    position: str
    team_name: str | None = None
    category: str
    severity: str
    direction: str
    actual_value: float
    expected_value: float
    delta: float
    pa_or_ip: float
    message: str
    generated_at: datetime


class AlertsSummaryResponse(BaseModel):
    season_year: int
    total_alerts: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    alerts: list[RegressionAlertResponse]
