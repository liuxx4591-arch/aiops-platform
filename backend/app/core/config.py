"""运行时配置：只使用环境变量，不包含密钥或宿主机地址。"""

import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:////data/alerts.db")
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://prometheus:9090").rstrip("/")
PROMETHEUS_TIMEOUT_SECONDS = float(os.getenv("PROMETHEUS_TIMEOUT_SECONDS", "5"))

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
DEEPSEEK_TIMEOUT_SECONDS = float(os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "60"))
DEEPSEEK_MAX_TOKENS = int(os.getenv("DEEPSEEK_MAX_TOKENS", "1200"))
DEEPSEEK_MIN_INTERVAL_SECONDS = float(os.getenv("DEEPSEEK_MIN_INTERVAL_SECONDS", "5"))

AI_AUTO_DIAGNOSE = os.getenv("AI_AUTO_DIAGNOSE", "false").lower() in {"1", "true", "yes", "on"}
AI_MAX_ALERT_TEXT_CHARS = int(os.getenv("AI_MAX_ALERT_TEXT_CHARS", "2000"))
AI_MAX_CONTEXT_CHARS = int(os.getenv("AI_MAX_CONTEXT_CHARS", "12000"))
