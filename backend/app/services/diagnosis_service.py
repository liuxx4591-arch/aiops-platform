"""诊断任务生命周期、occurrence 去重和 BackgroundTasks 执行。"""

import logging
from datetime import datetime, timezone

from fastapi import BackgroundTasks
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import AI_AUTO_DIAGNOSE, AI_MAX_ALERT_TEXT_CHARS, DEEPSEEK_MODEL
from app.core.database import SessionLocal
from app.models.alert import AlertRecord
from app.models.diagnosis import DiagnosisRecord, utcnow
from app.services.deepseek_service import DeepSeekError, call_deepseek
from app.services.prometheus_service import collect_diagnostic_metrics

logger = logging.getLogger(__name__)

AUTO_DIAGNOSTIC_ALERT_NAMES = {
    "HostHighCpuUsage",
    "HostMemoryAvailableLow",
    "HostRootFilesystemLowSpace",
}


class DiagnosisTaskError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def build_occurrence_key(alert: AlertRecord) -> str:
    return f"{alert.fingerprint}:{utc_iso(alert.starts_at)}"


def auto_eligible(alert: AlertRecord) -> bool:
    return (
        AI_AUTO_DIAGNOSE
        and alert.status == "firing"
        and alert.severity in {"warning", "critical"}
        and alert.alertname in AUTO_DIAGNOSTIC_ALERT_NAMES
        and "test" not in alert.alertname.lower()
    )


def request_diagnosis(
    db: Session,
    alert: AlertRecord,
    background_tasks: BackgroundTasks,
    *,
    manual: bool,
) -> tuple[DiagnosisRecord, bool]:
    """原子创建 occurrence 任务；只有胜出的请求会获得一次后台调度。"""
    occurrence_key = build_occurrence_key(alert)
    now = utcnow()
    result = db.execute(
        sqlite_insert(DiagnosisRecord)
        .values(
            alert_id=alert.id,
            occurrence_key=occurrence_key,
            status="pending",
            model_name=DEEPSEEK_MODEL,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(index_elements=["occurrence_key"])
    )
    db.commit()
    record = db.scalar(
        select(DiagnosisRecord).where(DiagnosisRecord.occurrence_key == occurrence_key)
    )
    assert record is not None

    if result.rowcount == 1:
        background_tasks.add_task(run_diagnosis_task, record.id)
        return record, True

    # 自动 Webhook 永不重试失败任务；只有手动请求可以明确重试。
    if manual and record.status == "failed":
        retry = db.execute(
            update(DiagnosisRecord)
            .where(DiagnosisRecord.id == record.id, DiagnosisRecord.status == "failed")
            .values(
                status="pending",
                model_name=DEEPSEEK_MODEL,
                finish_reason=None,
                context=None,
                result=None,
                error_code=None,
                error_message=None,
                started_at=None,
                finished_at=None,
                updated_at=utcnow(),
            )
        )
        db.commit()
        if retry.rowcount == 1:
            db.refresh(record)
            background_tasks.add_task(run_diagnosis_task, record.id)
            return record, True

    return record, False


def schedule_auto_diagnoses(
    db: Session, alert_ids: list[int], background_tasks: BackgroundTasks
) -> None:
    if not AI_AUTO_DIAGNOSE:
        return
    for alert_id in alert_ids:
        try:
            alert = db.get(AlertRecord, alert_id)
            if alert is not None and auto_eligible(alert):
                request_diagnosis(db, alert, background_tasks, manual=False)
        except Exception:
            # 诊断调度失败不能改变 P3 告警保存结果或 Webhook 响应。
            db.rollback()
            logger.exception("自动诊断调度失败，alert_id=%s", alert_id)


def recover_interrupted_diagnoses() -> None:
    """重启后保守标记中断任务，避免不知情地重复调用付费 API。"""
    now = utcnow()
    with SessionLocal() as db:
        db.execute(
            update(DiagnosisRecord)
            .where(DiagnosisRecord.status.in_(["pending", "running"]))
            .values(
                status="failed",
                error_code="TASK_INTERRUPTED",
                error_message="服务重启导致任务状态未确认，请人工检查后手动重试",
                finished_at=now,
                updated_at=now,
            )
        )
        db.commit()


def mark_failed(
    db: Session,
    report_id: int,
    code: str,
    message: str,
    finish_reason: str | None = None,
) -> None:
    try:
        db.rollback()
        record = db.get(DiagnosisRecord, report_id)
        if record is not None:
            record.status = "failed"
            record.error_code = code
            record.error_message = message[:1000]
            record.finish_reason = finish_reason
            record.finished_at = utcnow()
            record.updated_at = utcnow()
            db.commit()
    except Exception:
        db.rollback()
        logger.exception("诊断失败状态写库失败，report_id=%s", report_id)


async def run_diagnosis_task(report_id: int) -> None:
    """独立 Session 后台任务；不共享请求 Session，不执行任何系统命令。"""
    db = SessionLocal()
    try:
        record = db.get(DiagnosisRecord, report_id)
        if record is None or record.status != "pending":
            return

        now = utcnow()
        running = db.execute(
            update(DiagnosisRecord)
            .where(DiagnosisRecord.id == report_id, DiagnosisRecord.status == "pending")
            .values(
                status="running",
                started_at=now,
                updated_at=now,
                attempt_count=DiagnosisRecord.attempt_count + 1,
            )
        )
        db.commit()
        if running.rowcount != 1:
            return
        db.refresh(record)

        alert = db.get(AlertRecord, record.alert_id)
        if alert is None:
            raise DiagnosisTaskError("ALERT_NOT_FOUND", "关联告警不存在")
        if alert.status != "firing":
            raise DiagnosisTaskError("ALERT_RESOLVED", "告警已恢复，不再进行诊断")
        if build_occurrence_key(alert) != record.occurrence_key:
            raise DiagnosisTaskError(
                "ALERT_OCCURRENCE_SUPERSEDED", "告警已进入新的生命周期，本任务不再执行"
            )

        snapshot = await collect_diagnostic_metrics()
        if snapshot["available_count"] == 0:
            raise DiagnosisTaskError(
                "METRICS_UNAVAILABLE", "所有 Prometheus 指标均不可用，拒绝无依据 AI 诊断"
            )

        context = {
            "alert": {
                "alertname": alert.alertname[:255],
                "severity": alert.severity[:32],
                "instance": alert.instance[:255],
                "summary": alert.summary[:500],
                "description": alert.description[:AI_MAX_ALERT_TEXT_CHARS],
                "starts_at": utc_iso(alert.starts_at),
                "occurrence_key": record.occurrence_key,
            },
            "metrics_snapshot": snapshot,
        }
        record.context = context
        record.updated_at = utcnow()
        db.commit()

        diagnosis = await call_deepseek(context)
        record.status = "completed"
        record.model_name = diagnosis["model_name"]
        record.finish_reason = diagnosis["finish_reason"]
        record.result = diagnosis["result"]
        record.error_code = None
        record.error_message = None
        record.finished_at = utcnow()
        record.updated_at = utcnow()
        db.commit()
    except DeepSeekError as exc:
        mark_failed(db, report_id, exc.code, str(exc), exc.finish_reason)
    except DiagnosisTaskError as exc:
        mark_failed(db, report_id, exc.code, str(exc))
    except Exception as exc:
        logger.exception("诊断后台任务异常，report_id=%s", report_id)
        mark_failed(
            db,
            report_id,
            "DIAGNOSIS_INTERNAL_ERROR",
            f"{type(exc).__name__}: {str(exc)[:500]}",
        )
    finally:
        db.close()
