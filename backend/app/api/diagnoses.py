"""手动诊断与诊断历史查询接口。"""

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.alert import AlertRecord
from app.models.diagnosis import DiagnosisRecord
from app.schemas.diagnosis import DiagnosisListOut, DiagnosisOut
from app.services.diagnosis_service import request_diagnosis

router = APIRouter(prefix="/api/v1", tags=["diagnoses"])


@router.post("/alerts/{alert_id}/diagnose", response_model=DiagnosisOut)
def diagnose_alert(
    alert_id: int,
    background_tasks: BackgroundTasks,
    response: Response,
    db: Session = Depends(get_db),
):
    alert = db.get(AlertRecord, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    if alert.status != "firing":
        raise HTTPException(status_code=409, detail="resolved 告警不创建新的诊断任务")

    try:
        record, scheduled = request_diagnosis(db, alert, background_tasks, manual=True)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="诊断任务写入 SQLite 失败") from exc

    response.status_code = 202 if scheduled or record.status in {"pending", "running"} else 200
    return record


@router.get("/alerts/{alert_id}/diagnosis", response_model=DiagnosisOut)
def get_latest_diagnosis(alert_id: int, db: Session = Depends(get_db)):
    if db.get(AlertRecord, alert_id) is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    record = db.scalars(
        select(DiagnosisRecord)
        .where(DiagnosisRecord.alert_id == alert_id)
        .order_by(DiagnosisRecord.created_at.desc(), DiagnosisRecord.id.desc())
    ).first()
    if record is None:
        raise HTTPException(status_code=404, detail="该告警尚无诊断记录")
    return record


@router.get("/diagnoses", response_model=DiagnosisListOut)
def list_diagnoses(
    task_status: Literal["pending", "running", "completed", "failed"] | None = Query(
        default=None, alias="status"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    filters = []
    if task_status is not None:
        filters.append(DiagnosisRecord.status == task_status)
    total = db.scalar(select(func.count(DiagnosisRecord.id)).where(*filters)) or 0
    records = db.scalars(
        select(DiagnosisRecord)
        .where(*filters)
        .order_by(DiagnosisRecord.created_at.desc(), DiagnosisRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": records, "total": total, "page": page, "page_size": page_size}
