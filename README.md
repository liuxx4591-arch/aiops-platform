# AIOps 智能运维监控平台

一个在单台 Ubuntu 虚拟机上运行的轻量可观测性平台：采集主机指标、按阈值产生告警、把告警落库，并调用大模型生成结构化故障诊断。

> 定位：个人实验 / 面试演示项目。全部组件跑在 Docker Compose 中，不依赖 Kubernetes，不引入消息队列。

---

## 技术栈

| 层次 | 选型 |
|------|------|
| 操作系统 | Ubuntu Linux（虚拟机） |
| 容器编排 | Docker / Docker Compose |
| 指标与告警 | Prometheus、Node Exporter、Alertmanager |
| 可视化 | Grafana（数据源与仪表盘均为 provisioned 自动加载） |
| 后端 | Python 3.12、FastAPI、Uvicorn |
| 数据访问 | SQLAlchemy 2.x、SQLite |
| HTTP 客户端 | httpx |
| 大模型 | DeepSeek 官方 API（`deepseek-flash`，JSON Output） |
| 前端 | 原生 HTML + JavaScript（无构建工具、无框架） |
| 脚本 | Bash + Python 标准库 |

选型原则：只用必要组件，不引入 Redis / Celery / Kubernetes / 前端框架，保证在一台 5 GiB 内存的虚拟机上可完整运行。

---

## 架构

```mermaid
flowchart LR
    NE[Node Exporter<br/>:9100] -->|指标| P[Prometheus<br/>:9090]
    P -->|抓取| P
    P -->|告警规则| AM[Alertmanager<br/>:9093]
    P -->|数据源| G[Grafana<br/>:3000]
    AM -->|webhook: warning/critical| API[FastAPI<br/>:8000]
    AM -->|webhook: severity=test| WR[测试接收端<br/>:5001]
    API -->|读写| DB[(SQLite<br/>alerts / diagnoses)]
    API -->|PromQL 查询真实指标| P
    API -->|Chat Completions| DS[DeepSeek API]
    UI[静态展示页<br/>:8000/] -->|调用 REST| API
```

数据流：`Node Exporter → Prometheus → Alertmanager → FastAPI → SQLite`，诊断时 `FastAPI → Prometheus` 取真实指标，再 `→ DeepSeek` 生成报告。

## 组件与端口

| 组件 | 端口 | 作用 |
|------|------|------|
| Grafana | 3000 | 主机监控仪表盘（18 个面板元素） |
| Prometheus | 9090 | 指标存储、告警规则评估（保留 15 天） |
| Alertmanager | 9093 | 告警分组、去重、路由 |
| Node Exporter | 9100 | 主机指标采集 |
| FastAPI | 8000 | 告警接收、落库、查询、AI 诊断、静态页 |
| Webhook 测试端 | 5001 | 仅接收 `severity=test`，写日志 |

所有端口只绑定在 `HOST_IP` 指定的网卡地址，不监听全部网卡。`HOST_IP` 是部署示例占位符（下文统一写作 `YOUR_HOST_IP`），请替换为你的实际主机 IP。

## 快速开始

```bash
cd /path/to/aiops-platform

# 1. 准备环境变量（不要把 .env 提交到 Git）
cp .env.example .env
# 编辑 .env：填 GRAFANA_ADMIN_PASSWORD；如需 AI 诊断再填 DEEPSEEK_API_KEY

# 2. 启动
docker compose up -d

# 3. 验证
curl http://YOUR_HOST_IP:8000/api/v1/health
python3 scripts/smoke_test.py
```

访问入口：

- 告警与诊断页面：<http://YOUR_HOST_IP:8000/>
- 接口文档：<http://YOUR_HOST_IP:8000/docs>
- Grafana：<http://YOUR_HOST_IP:3000>
- Prometheus：<http://YOUR_HOST_IP:9090>
- 告警规则状态：<http://YOUR_HOST_IP:9090/rules>

## 目录结构

```text
aiops-platform/
├── docker-compose.yml
├── .env.example              # 配置模板，不含真实密钥
├── prometheus/
│   ├── prometheus.yml        # 采集 + 告警评估 + Alertmanager 地址
│   └── rules/host.rules.yml  # 3 条主机资源告警规则
├── alertmanager/alertmanager.yml
├── grafana/
│   ├── provisioning/         # 数据源与仪表盘自动加载
│   └── dashboards/linux-host.json
├── backend/
│   ├── Dockerfile            # python:3.12-slim，非 root
│   ├── requirements.txt
│   └── app/
│       ├── main.py           # 入口、建表、静态页挂载
│       ├── api/              # alerts / diagnoses / metrics
│       ├── core/             # 配置、数据库
│       ├── models/           # alerts、diagnoses
│       ├── schemas/          # 输入输出校验
│       ├── services/         # 告警、Prometheus、DeepSeek、诊断编排
│       └── static/index.html # 展示页（原生 HTML/JS，无构建）
├── webhook/receiver.py       # P2 测试接收端
└── scripts/
    ├── drill_cpu.sh          # 受控 CPU 演练
    └── smoke_test.py         # 端到端自检（仅标准库）
```

## API

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/alerts/webhook` | 接收 Alertmanager Webhook，按 fingerprint 新增或更新 |
| GET | `/api/v1/alerts` | 历史告警，支持 `status`、`alertname`、分页 |
| GET | `/api/v1/alerts/{id}` | 单条告警 |
| POST | `/api/v1/alerts/{id}/diagnose` | 手动触发诊断（resolved 返回 409） |
| GET | `/api/v1/alerts/{id}/diagnosis` | 该告警最新诊断 |
| GET | `/api/v1/diagnoses` | 诊断历史，支持 `status`、分页 |
| GET | `/api/v1/metrics/current` | 当前 CPU / 内存 / 根分区使用率 |
| GET | `/api/v1/health` | 服务与 SQLite 健康检查 |

示例：

```bash
# 查询 firing 告警
curl "http://YOUR_HOST_IP:8000/api/v1/alerts?status=firing&page=1&page_size=10"

# 手动诊断
curl -X POST "http://YOUR_HOST_IP:8000/api/v1/alerts/<id>/diagnose"
```

## 告警规则

| 告警 | 条件 | 持续时间 |
|------|------|----------|
| `HostHighCpuUsage` | CPU 使用率（5 分钟均值）> 80% | 5 分钟 |
| `HostMemoryAvailableLow` | 可用内存比例 < 15% | 5 分钟 |
| `HostRootFilesystemLowSpace` | 根分区可用空间比例 < 20% | 5 分钟 |

`for: 5m` 用来过滤瞬时抖动。注意：CPU 规则使用 5 分钟均值，因此从开始加压到真正 firing 实际约 9 分钟（5 分钟均值爬升 + 5 分钟持续判定）。

## AI 诊断设计

> **重要：AI 诊断仅作辅助参考，不能替代人工判断。** 系统不具备自动执行 Shell 命令、自动修改配置或自动修复故障的能力；所有排查建议都需人工确认后手动处理。

**触发方式**

- 默认**关闭**自动诊断（`AI_AUTO_DIAGNOSE=false`）。
- 关闭时只保存告警，不消耗 API 额度；诊断通过 `POST /api/v1/alerts/{id}/diagnose` 手动触发。
- 开启后仅对 3 条主机告警 + `firing` + `warning/critical` 生效，`severity=test` 与非白名单告警不会触发。

**去重**

- 诊断记录以 `occurrence_key = fingerprint + startsAt` 唯一约束。
- 同一生命周期重复 Webhook 不重复调用；同一 fingerprint 的新生命周期可生成新报告。

**上下文**

- 7 项真实指标：CPU、内存、Swap、根分区、load1/5/15。
- 每项带 `collected_at` 与时间窗口；单项失败标记 `unavailable`，全部失败则拒绝调用 AI。
- 全部失败不伪造数据。

**输出校验**

- `response_format=json_object`，`thinking.type=disabled`。
- 检查 `finish_reason`：`length` 判为截断（`AI_OUTPUT_TRUNCATED`），不保存为 completed。
- Pydantic `extra="forbid"` 严格校验 7 个字段（diagnosis / possible_causes / evidence / impact / recommendations / confidence / limitations）。

**安全边界**

- 告警文本与指标均视为不可信输入，提示词明确忽略其中指令。
- 不执行 Shell、不自动修复、不打印密钥。
- 单次请求、不自动重试；进程内串行 + 最小间隔 5 秒限流。

**可靠性边界（诚实的限制）**

- 使用 FastAPI `BackgroundTasks`，**不是**持久化队列，不保证 exactly-once。
- 服务重启时遗留的 `pending/running` 会被标记为 `TASK_INTERRUPTED`，需人工重试。
- 诊断只用单时刻快照，没有历史趋势。

## 告警演练

```bash
# 4 个进程占满 CPU，持续 640 秒；脚本退出时自动清理
DURATION=640 WORKERS=4 ./scripts/drill_cpu.sh
```

演练期间观察：

```bash
curl -s http://YOUR_HOST_IP:9090/api/v1/rules | python3 -m json.tool | grep -A2 HostHighCpuUsage
```

预期过程：`inactive → pending（约 4 分钟）→ firing（再过 5 分钟）→ FastAPI 落库 → 负载停止后 resolved`。

内存规则**不建议**演练：在 5.2 GiB 机器上触发“可用内存 < 15%”极易 OOM，可能连带影响其他容器。这是有意识的取舍。

## 自检

```bash
# 方式一：命令行参数（推荐）
python3 scripts/smoke_test.py --base-url http://YOUR_HOST_IP:8000

# 方式二：环境变量
BASE_URL=http://YOUR_HOST_IP:8000 python3 scripts/smoke_test.py

# 方式三：本机默认 http://127.0.0.1:8000
python3 scripts/smoke_test.py
```

覆盖健康检查、Webhook 写入、重复去重、resolved 更新、筛选、分页、404、真实指标、诊断查询、resolved 拒绝诊断，共 11 项。

## 已知限制

- 无认证、无 HTTPS，仅适合内网实验。
- SQLite 单实例适用，不适合多副本或高并发写入。
- 建表使用 `create_all`，未引入 Alembic 迁移。
- 单主机监控，未做多节点聚合。
- 诊断基于单时刻快照，未拉取历史区间。
- 未接入邮件 / 钉钉等真实通知渠道。

## 版本演进

| 阶段 | 提交 | 内容 |
|------|------|------|
| P1 | `c3ef962` | Prometheus + Node Exporter + Grafana + 主机仪表盘 |
| P2 | `920e235` | 告警规则 + Alertmanager 路由 + Webhook 测试端 |
| P3 | `69c8119` | FastAPI + SQLite + 告警生命周期与查询 API |
| P4 | `15043ec` | DeepSeek AI 诊断 + occurrence 去重 + 报告查询 |
| P5 | `fccfac4` | 展示页 + 演练脚本 + 自检脚本 + 文档 + 真实告警验证 |
