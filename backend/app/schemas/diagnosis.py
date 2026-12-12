"""AI 结构化结果与诊断 API 响应模型。"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DiagnosisResult(BaseModel):
    # 防止模型在缺少字段或添加未定义字段时仍被误判为成功。
    model_config = ConfigDict(extra="forbid")

    diagnosis: str = Field(min_length=1)
    possible_causes: list[str]
    evidence: list[str]
    impact: str = Field(min_length=1)
    recommendations: list[str]
    confidence: float = Field(ge=0, le=1)
    limitations: list[str]


class DiagnosisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alert_id: int
    occurrence_key: str
    status: Literal["pending", "running", "completed", "failed"]
    model_name: str | None
    finish_reason: str | None
    context: dict[str, Any] | None
    result: DiagnosisResult | None
    error_code: str | None
    error_message: str | None
    attempt_count: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime


class DiagnosisListOut(BaseModel):
    items: list[DiagnosisOut]
    total: int
    page: int
    page_size: int
