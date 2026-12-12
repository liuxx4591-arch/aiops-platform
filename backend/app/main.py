"""FastAPI 应用入口：建表、注册路由、恢复中断任务、检查 SQLite 健康、托管静态页。"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api import alerts, diagnoses, metrics
from app.core.database import Base, engine
from app.models.alert import AlertRecord  # 导入模型以注册 alerts 表。
from app.models.diagnosis import DiagnosisRecord  # 导入模型以注册 diagnoses 表。
from app.services.diagnosis_service import recover_interrupted_diagnoses


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    # pending/running 不具备持久化队列语义，重启后只标记失败，不自动重试付费 API。
    recover_interrupted_diagnoses()
    yield


app = FastAPI(title="AIops Alert API", version="0.4.0", lifespan=lifespan)
app.include_router(alerts.router)
app.include_router(metrics.router)
app.include_router(diagnoses.router)


@app.get("/api/v1/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "database": "error",
                "detail": type(exc).__name__,
            },
        )
    return {"status": "ok", "database": "ok"}


# 静态展示页：最后挂载到 "/"，前面的 /api 路由优先匹配。
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
