"""告警写入逻辑：按 fingerprint 做新增或更新，并保证一批告警只提交一次事务。"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.alert import AlertRecord
from app.schemas.alert import AlertmanagerWebhook


def process_webhook(db: Session, payload: AlertmanagerWebhook) -> dict:
    created = 0
    updated = 0
    ids = []
    received_at = datetime.now(timezone.utc)

    try:
        for alert in payload.alerts:
            # 单条告警的 labels/annotations 优先于 common* 中的默认值。
            labels = {**payload.commonLabels, **alert.labels}
            annotations = {**payload.commonAnnotations, **alert.annotations}
            ends_at = alert.endsAt
            if ends_at is not None and ends_at.year == 1:
                ends_at = None
            if alert.status == "resolved" and ends_at is None:
                ends_at = received_at

            values = {
                "alertname": labels.get("alertname", "unknown"),
                "status": alert.status,
                "severity": labels.get("severity", ""),
                "instance": labels.get("instance", ""),
                "summary": annotations.get("summary", ""),
                "description": annotations.get("description", ""),
                "starts_at": alert.startsAt,
                "ends_at": ends_at,
                "received_at": received_at,
            }
            record = db.scalar(
                select(AlertRecord).where(AlertRecord.fingerprint == alert.fingerprint)
            )

            if record is None:
                record = AlertRecord(fingerprint=alert.fingerprint, **values)
                db.add(record)
                db.flush()  # 获取 ID，并让同批次后续相同 fingerprint 命中此记录。
                created += 1
            else:
                for key, value in values.items():
                    setattr(record, key, value)
                updated += 1
            ids.append(record.id)

        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise

    return {
        "received": len(payload.alerts),
        "created": created,
        "updated": updated,
        "ids": ids,
    }
