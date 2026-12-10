"""Alertmanager 输入与 REST API 输出结构。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AlertmanagerAlert(BaseModel):
    status: Literal["firing", "resolved"]
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: datetime
    endsAt: datetime | None = None
    fingerprint: str = Field(min_length=1, max_length=128)


class AlertmanagerWebhook(BaseModel):
    status: Literal["firing", "resolved"]
    receiver: str = "unknown"
    groupLabels: dict[str, str] = Field(default_factory=dict)
    commonLabels: dict[str, str] = Field(default_factory=dict)
    commonAnnotations: dict[str, str] = Field(default_factory=dict)
    alerts: list[AlertmanagerAlert] = Field(default_factory=list)


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fingerprint: str
    alertname: str
    status: str
    severity: str
    instance: str
    summary: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    received_at: datetime


class AlertListOut(BaseModel):
    items: list[AlertOut]
    total: int
    page: int
    page_size: int


class WebhookResult(BaseModel):
    received: int
    created: int
    updated: int
    ids: list[int]
