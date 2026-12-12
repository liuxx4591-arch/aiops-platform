"""Prometheus 查询。指标失败明确报错或标记 unavailable，不生成假数据。"""

import math
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import PROMETHEUS_TIMEOUT_SECONDS, PROMETHEUS_URL

CPU_QUERY = '100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)'
MEMORY_QUERY = "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)"
SWAP_QUERY = "100 * (1 - node_memory_SwapFree_bytes / node_memory_SwapTotal_bytes)"
ROOT_DISK_QUERY = '100 * (1 - node_filesystem_avail_bytes{job="node-exporter",mountpoint="/",fstype!~"tmpfs|overlay|squashfs|devtmpfs"} / node_filesystem_size_bytes{job="node-exporter",mountpoint="/",fstype!~"tmpfs|overlay|squashfs|devtmpfs"})'

DIAGNOSTIC_QUERIES = {
    "cpu_usage_percent": ("CPU 使用率", CPU_QUERY, "percent", "5m"),
    "memory_usage_percent": ("内存使用率", MEMORY_QUERY, "percent", "instant"),
    "swap_usage_percent": ("Swap 使用率", SWAP_QUERY, "percent", "instant"),
    "root_disk_usage_percent": ("根分区磁盘使用率", ROOT_DISK_QUERY, "percent", "instant"),
    "load1": ("1 分钟系统负载", "node_load1", "load", "instant"),
    "load5": ("5 分钟系统负载", "node_load5", "load", "instant"),
    "load15": ("15 分钟系统负载", "node_load15", "load", "instant"),
}


class PrometheusQueryError(RuntimeError):
    pass


async def query_sample(client: httpx.AsyncClient, name: str, query: str) -> dict[str, Any]:
    try:
        response = await client.get(
            f"{PROMETHEUS_URL}/api/v1/query", params={"query": query}
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise PrometheusQueryError(f"{name} 查询失败：{exc}") from exc

    if payload.get("status") != "success":
        detail = payload.get("error", "Prometheus 返回非成功状态")
        raise PrometheusQueryError(f"{name} 查询失败：{detail}")

    results = payload.get("data", {}).get("result", [])
    if not results:
        raise PrometheusQueryError(f"{name} 查询失败：Prometheus 没有返回指标数据")

    try:
        timestamp = float(results[0]["value"][0])
        value = float(results[0]["value"][1])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise PrometheusQueryError(f"{name} 查询失败：指标响应格式无效") from exc
    if not math.isfinite(value):
        raise PrometheusQueryError(f"{name} 查询失败：指标值不是有限数值")

    return {
        "value": value,
        "collected_at": datetime.fromtimestamp(timestamp, timezone.utc).isoformat(),
    }


async def query_value(client: httpx.AsyncClient, name: str, query: str) -> float:
    """保留 P3 原接口，供当前指标 API 继续使用。"""
    sample = await query_sample(client, name, query)
    return sample["value"]


async def get_current_metrics() -> dict[str, float]:
    async with httpx.AsyncClient(timeout=PROMETHEUS_TIMEOUT_SECONDS) as client:
        cpu = await query_value(client, "CPU 使用率", CPU_QUERY)
        memory = await query_value(client, "内存使用率", MEMORY_QUERY)
        root_disk = await query_value(client, "根分区磁盘使用率", ROOT_DISK_QUERY)

    return {
        "cpu_usage_percent": round(cpu, 2),
        "memory_usage_percent": round(memory, 2),
        "root_disk_usage_percent": round(root_disk, 2),
    }


async def collect_diagnostic_metrics() -> dict[str, Any]:
    """收集固定规模的真实指标快照；单项失败不影响其他项，全部失败由调用方拒绝 AI 调用。"""
    metrics: dict[str, Any] = {}
    snapshot_time = datetime.now(timezone.utc).isoformat()

    async with httpx.AsyncClient(timeout=PROMETHEUS_TIMEOUT_SECONDS) as client:
        for metric_name, (label, query, unit, window) in DIAGNOSTIC_QUERIES.items():
            try:
                sample = await query_sample(client, label, query)
                metrics[metric_name] = {
                    "status": "ok",
                    "value": round(sample["value"], 2),
                    "unit": unit,
                    "window": window,
                    "collected_at": sample["collected_at"],
                    "error": None,
                }
            except PrometheusQueryError as exc:
                metrics[metric_name] = {
                    "status": "unavailable",
                    "value": None,
                    "unit": unit,
                    "window": window,
                    "collected_at": datetime.now(timezone.utc).isoformat(),
                    "error": str(exc),
                }

    available_count = sum(item["status"] == "ok" for item in metrics.values())
    return {
        "source": PROMETHEUS_URL,
        "snapshot_created_at": snapshot_time,
        "available_count": available_count,
        "total_count": len(metrics),
        "metrics": metrics,
    }
