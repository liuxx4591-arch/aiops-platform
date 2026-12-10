"""运行时配置：只使用环境变量，不包含密钥或宿主机地址。"""

import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:////data/alerts.db")
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://prometheus:9090").rstrip("/")
PROMETHEUS_TIMEOUT_SECONDS = float(os.getenv("PROMETHEUS_TIMEOUT_SECONDS", "5"))
