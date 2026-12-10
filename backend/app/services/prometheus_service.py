"""Prometheus 即时查询。任何网络、响应或数据错误都明确抛出，不生成假数据。"""

import math

import httpx

from app.core.config import PROMETHEUS_TIMEOUT_SECONDS, PROMETHEUS_URL

CPU_QUERY = '100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)'
MEMORY_QUERY = "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)"
ROOT_DISK_QUERY = '100 * (1 - node_filesystem_avail_bytes{job="node-exporter",mountpoint="/",fstype!~"tmpfs|overlay|squashfs|devtmpfs"} / node_filesystem_size_bytes{job="node-exporter",mountpoint="/",fstype!~"tmpfs|overlay|squashfs|devtmpfs"})'


class PrometheusQueryError(RuntimeError):
    pass


async def query_value(client: httpx.AsyncClient, name: str, query: str) -> float:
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
        value = float(results[0]["value"][1])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise PrometheusQueryError(f"{name} 查询失败：指标响应格式无效") from exc
    if not math.isfinite(value):
        raise PrometheusQueryError(f"{name} 查询失败：指标值不是有限数值")
    return value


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
