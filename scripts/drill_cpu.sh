#!/usr/bin/env bash
# 受控 CPU 演练：用忙循环把 CPU 压到告警阈值以上，验证 HostHighCpuUsage 真实触发。
# 不安装任何软件，不做持久化修改，退出时自动清理所有子进程。
#
# 用法：
#   ./scripts/drill_cpu.sh              # 默认 4 进程、460 秒
#   DURATION=600 WORKERS=4 ./scripts/drill_cpu.sh
#
# 注意：告警规则要求 CPU 使用率持续 5 分钟 > 80%，因此 DURATION 必须大于 360 秒。
set -euo pipefail

WORKERS="${WORKERS:-4}"
DURATION="${DURATION:-460}"

if [ "$DURATION" -lt 380 ]; then
  echo "错误：DURATION 至少 380 秒，否则无法满足 5 分钟持续条件。" >&2
  exit 1
fi

PIDS=()
cleanup() {
  echo "[drill] 清理 CPU 负载进程..."
  for pid in "${PIDS[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
  echo "[drill] 已清理。"
}
trap cleanup EXIT INT TERM

echo "[drill] 开始：workers=${WORKERS} duration=${DURATION}s"
for _ in $(seq 1 "$WORKERS"); do
  # nice 降低优先级，避免影响监控组件本身响应
  nice -n 10 python3 -c "while True: pass" &
  PIDS+=("$!")
done

echo "[drill] 已启动 ${#PIDS[@]} 个负载进程，PID: ${PIDS[*]}"
echo "[drill] 预期 5 分钟后 Prometheus 规则从 pending 变为 firing。"
sleep "$DURATION"
echo "[drill] 到达设定时长，准备结束。"
