#!/usr/bin/env python3
"""端到端自检脚本：仅使用标准库，不写数据库以外的任何内容。

用法：
    python3 scripts/smoke_test.py --base-url http://127.0.0.1:8000
    BASE_URL=http://127.0.0.1:8000 python3 scripts/smoke_test.py
    python3 scripts/smoke_test.py        # 默认 http://127.0.0.1:8000
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
BASE = DEFAULT_BASE_URL
passed = 0
failed = 0


def call(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read().decode()
            return response.status, json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()
        return exc.code, json.loads(body) if body else None


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"PASS  {name}" + (f"  ({detail})" if detail else ""))
    else:
        failed += 1
        print(f"FAIL  {name}" + (f"  ({detail})" if detail else ""))


def iso(value):
    return value.isoformat().replace("+00:00", "Z")


def main():
    global BASE
    parser = argparse.ArgumentParser(description="AIOps 平台端到端自检")
    parser.add_argument(
        "--base-url",
        help="测试目标地址，例如 http://YOUR_HOST_IP:8000（也可用 BASE_URL 环境变量）",
    )
    args = parser.parse_args()
    BASE = (args.base_url or os.getenv("BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    print(f"测试目标：{BASE}\n")

    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%d%H%M%S")
    fingerprint = f"smoke-{run_id}"

    status, body = call("GET", "/api/v1/health")
    check("健康检查", status == 200 and body.get("database") == "ok", str(body))

    firing = {
        "status": "firing",
        "receiver": "smoke-test",
        "groupLabels": {"alertname": "SmokeTest"},
        "commonLabels": {"severity": "warning", "instance": "aiops-host"},
        "commonAnnotations": {},
        "alerts": [
            {
                "status": "firing",
                "labels": {"alertname": "SmokeTest", "instance": "aiops-host"},
                "annotations": {"summary": "自检告警"},
                "startsAt": iso(now),
                "endsAt": iso(now + timedelta(minutes=10)),
                "fingerprint": fingerprint,
            }
        ],
    }
    status, body = call("POST", "/api/v1/alerts/webhook", firing)
    check("Webhook 写入", status == 200 and body["created"] == 1, str(body))
    alert_id = body["ids"][0]

    status, body = call("POST", "/api/v1/alerts/webhook", firing)
    check("重复 Webhook 去重", status == 200 and body["created"] == 0 and body["updated"] == 1, str(body))

    resolved = json.loads(json.dumps(firing))
    resolved["status"] = "resolved"
    resolved["alerts"][0]["status"] = "resolved"
    resolved["alerts"][0]["endsAt"] = iso(datetime.now(timezone.utc))
    status, body = call("POST", "/api/v1/alerts/webhook", resolved)
    check("resolved 更新同一条", status == 200 and body["ids"] == [alert_id] and body["created"] == 0, str(body))

    status, body = call("GET", f"/api/v1/alerts/{alert_id}")
    check("单条查询状态为 resolved", status == 200 and body["status"] == "resolved", str(body.get("status")))

    query = urllib.parse.urlencode({"alertname": "SmokeTest", "page": 1, "page_size": 5})
    status, body = call("GET", f"/api/v1/alerts?{query}")
    check("按 alertname 筛选", status == 200 and body["total"] >= 1, f"total={body.get('total')}")

    status, body = call("GET", "/api/v1/alerts?page=1&page_size=1")
    check("分页生效", status == 200 and len(body["items"]) == 1, str(body.get("page_size")))

    status, body = call("GET", "/api/v1/alerts/999999999")
    check("不存在的 ID 返回 404", status == 404)

    status, body = call("GET", "/api/v1/metrics/current")
    keys = {"cpu_usage_percent", "memory_usage_percent", "root_disk_usage_percent"}
    check("当前指标为真实数值", status == 200 and set(body) == keys, str(body))

    status, body = call("GET", "/api/v1/diagnoses?page=1&page_size=5")
    check("诊断历史可查询", status == 200 and "items" in body, f"total={body.get('total')}")

    status, body = call("POST", f"/api/v1/alerts/{alert_id}/diagnose")
    check("resolved 告警拒绝诊断", status == 409)

    print(f"\n结果：{passed} 通过，{failed} 失败")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
