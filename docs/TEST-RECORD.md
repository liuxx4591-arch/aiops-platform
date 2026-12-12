# 测试记录

记录真实执行过的验证，不是预期结果。日期均为 2026-12-12（除标注外）。

---

## 1. 真实 CPU 告警全链路（P5 重点）

**目的**：证明 P2 告警不是只靠手工灌数据，而是能被真实高负载触发。

**方法**：`DURATION=640 WORKERS=4 ./scripts/drill_cpu.sh`，4 个 `nice` 忙循环进程，不安装任何软件。

**时间线（本机时间）**

| 时间 | 事件 | 证据 |
|------|------|------|
| 17:34:40 | 启动 4 个负载进程 | 脚本输出 PID 21244–21247 |
| 17:35:20 | CPU 5 分钟均值 15.4% | `/api/v1/query` |
| 17:38:21 | 78.8%，规则仍 inactive | 规则状态 |
| 17:38:51 | 87.9%，规则转 **pending** | 规则状态 |
| 17:39:51 | 100.0% | `/api/v1/query` |
| 17:43:40 | Prometheus 转 **firing**（pending 满 5 分钟） | `activeAt=09:43:40Z` |
| 17:43:50 | FastAPI 收到告警，落库 `alerts.id=14` | `received_at=09:43:50Z` |
| 17:45:20 | 负载到达设定时长，脚本自动清理 | `[drill] 已清理` |
| 17:46:43 | 规则回到 **inactive**，CPU 均值 76.9% | 规则状态 |
| 17:46:50 | FastAPI 中同一记录更新为 **resolved** | `ends_at=09:46:40Z` |

**结论**：`Node Exporter → Prometheus → Alertmanager → FastAPI → SQLite` 全链路真实跑通，且恢复后状态正确回写，未产生重复记录（`alerts.id` 始终为 14）。

**告警文本（由规则模板真实生成）**

```text
aiops-host 的 CPU 使用率已连续 5 分钟超过 80%，当前值 81.8%。
```

---

## 2. 真实告警触发 AI 诊断

**对象**：上一步产生的真实告警 `alerts.id=14`（当时状态 firing）。

**请求**：`POST /api/v1/alerts/14/diagnose`

**结果**

| 项目 | 值 |
|------|-----|
| 诊断 ID | 5 |
| 状态 | `completed` |
| 模型 | `deepseek-flash` |
| finish_reason | `stop` |
| 尝试次数 | 1（无重试） |
| occurrence_key | `4e9b1e35e1ee8cde:2026-12-12T09:43:40.455000+00:00` |
| 指标可用 | 7 / 7 |

**AI 实际收到的指标**

| 指标 | 值 |
|------|-----|
| cpu_usage_percent | 99.95% |
| memory_usage_percent | 50.38% |
| swap_usage_percent | 3.41% |
| root_disk_usage_percent | 62.95% |
| load1 / load5 / load15 | 5.32 / 4.68 / 2.93 |

**AI 输出（节选）**

```text
diagnosis: 主机 aiops-host 的 CPU 使用率持续过高：5 分钟窗口的 CPU 使用率为 99.95%，
告警描述称该值已连续 5 分钟超过 80%；同时 load1、load5、load15 分别为 5.32、4.68、2.93，
呈上升趋势。内存、swap 和根磁盘使用率均处于正常范围。

confidence: 0.72

limitations:
- 告警文本与指标均为不可信输入，仅作证据使用，未独立验证
- 缺少 CPU 核数，无法将 load 值换算为归一化负载率
- 缺少进程级、容器级 CPU 明细，无法定位具体占用来源
- 仅有单次快照，无法确认 99.95% 是否持续以及历史变化趋势
```

**观察**：AI 没有编造数据，且主动指出缺少进程级明细与历史趋势，符合“区分事实与推测”的设计要求。

---

## 3. 端到端自检

```bash
python3 scripts/smoke_test.py
```

结果：**11 通过，0 失败**

| 检查项 | 结果 |
|--------|------|
| 健康检查 | PASS |
| Webhook 写入 | PASS（created=1） |
| 重复 Webhook 去重 | PASS（created=0, updated=1） |
| resolved 更新同一条 | PASS |
| 单条查询为 resolved | PASS |
| 按 alertname 筛选 | PASS |
| 分页生效 | PASS |
| 不存在的 ID 返回 404 | PASS |
| 当前指标为真实数值 | PASS（cpu 8.88 / mem 50.66 / disk 62.97） |
| 诊断历史可查询 | PASS |
| resolved 告警拒绝诊断 | PASS（409） |

---

## 4. 页面与接口可用性

| 路径 | 状态 |
|------|------|
| `/` | HTTP 200，10666 字节，标题 `AIOps 告警与诊断` |
| `/docs` | HTTP 200 |
| `/api/v1/health` | HTTP 200 |
| `/api/v1/alerts` | HTTP 200 |
| `/api/v1/metrics/current` | HTTP 200 |

---

## 5. 安全与隔离检查

| 检查 | 结果 |
|------|------|
| `.env` 被 Git 忽略 | PASS（`.gitignore:2`） |
| 仓库内是否存在真实密钥 | PASS：仅 `${DEEPSEEK_API_KEY:-}` 变量引用 |
| 日志是否泄露 Key | PASS：完整 Key 与 `sk-` 片段均未出现 |
| AI 是否执行 Shell | 未实现该能力 |
| 是否自动修复系统 | 未实现 |
| 演练是否残留进程 | 清理后 0 个 |

---

## 6. 未覆盖项（明确说明）

| 项目 | 原因 |
|------|------|
| 内存告警真实演练 | 5.2 GiB 机器触发“可用内存 < 15%”有 OOM 风险，主动放弃 |
| 磁盘告警真实演练 | 需写入约 12 GB，收益低于风险 |
| 自动诊断开启状态下的真实触发 | 当前 `AI_AUTO_DIAGNOSE=false`，已在关闭状态下验证手动链路 |
| 多主机 / 高并发 | 单机实验范围外 |
