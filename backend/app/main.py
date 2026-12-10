"""FastAPI 应用入口：建表、注册路由、检查 SQLite 健康。"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api import alerts, metrics
from app.core.database import Base, engine
from app.models.alert import AlertRecord  # 导入模型以注册 alerts 表。


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="AIops Alert API", version="0.3.0", lifespan=lifespan)
app.include_router(alerts.router)
app.include_router(metrics.router)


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
