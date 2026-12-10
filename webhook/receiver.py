#!/usr/bin/env python3
"""仅用于阶段二的轻量 Webhook 接收端，不依赖 FastAPI 或第三方库。"""

import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class WebhookHandler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send_json(200, {"status": "ok", "service": "aiops-webhook-receiver"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})
            return

        alerts = payload.get("alerts", [])
        event = {
            "received_at": datetime.now(timezone.utc).isoformat(),
            "status": payload.get("status"),
            "alert_count": len(alerts),
            "alerts": [
                {
                    "name": alert.get("labels", {}).get("alertname"),
                    "status": alert.get("status"),
                    "labels": alert.get("labels", {}),
                    "annotations": alert.get("annotations", {}),
                }
                for alert in alerts
            ],
        }
        print("ALERTMANAGER_WEBHOOK " + json.dumps(event, ensure_ascii=False), flush=True)
        self.send_json(200, {"status": "ok", "received": len(alerts)})

    def log_message(self, message_format, *args):
        print("HTTP " + message_format % args, flush=True)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 5001), WebhookHandler).serve_forever()
