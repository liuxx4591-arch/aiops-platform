"""告警 Webhook 与历史查询接口。"""

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.alert import AlertRecord
from app.schemas.alert import AlertListOut, AlertmanagerWebhook, AlertOut, WebhookResult
from app.services.alert_service import process_webhook
from app.services.diagnosis_service import schedule_auto_diagnoses

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


@router.post("/webhook", response_model=WebhookResult)
def receive_webhook(
    payload: AlertmanagerWebhook,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        result = process_webhook(db, payload)
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=500, detail="告警写入 SQLite 失败") from exc

    # 默认 false；只有用户明确开启后，符合条件的 firing 才会后台调度。
    schedule_auto_diagnoses(db, result["ids"], background_tasks)
    return result


@router.get("", response_model=AlertListOut)
def list_alerts(
    status: Literal["firing", "resolved"] | None = Query(default=None),
    alertname: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    filters = []
    if status is not None:
        filters.append(AlertRecord.status == status)
    if alertname is not None:
        filters.append(AlertRecord.alertname == alertname)

    total = db.scalar(select(func.count(AlertRecord.id)).where(*filters)) or 0
    records = db.scalars(
        select(AlertRecord)
        .where(*filters)
        .order_by(AlertRecord.received_at.desc(), AlertRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": records, "total": total, "page": page, "page_size": page_size}


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(alert_id: int, db: Session = Depends(get_db)):
    record = db.get(AlertRecord, alert_id)
    if record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return record
