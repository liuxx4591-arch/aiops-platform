# AI 智能运维监控平台 — 开发环境审计报告

> 审计时间：2026-12-08
> 审计方式：全部为只读命令，未修改任何系统配置、未删除任何文件/容器/数据卷、未安装软件。

---

## 一、逐项检查结果（附初学者解释）

### ✅ 1. 系统资源：Ubuntu 版本、CPU、内存、磁盘

**检查目的**：确认操作系统和硬件资源足够支撑 Prometheus + Grafana + FastAPI + AI 服务同时运行。

| 项目 | 结果 | 状态 |
|------|------|------|
| 操作系统 | Ubuntu 26.04 LTS | ✅ 正常 |
| 内核版本 | 7.0.0-44-generic | ✅ 正常 |
| 架构 | x86_64（64 位） | ✅ 正常 |
| CPU | 4 逻辑核 | ⚠️ 偏紧 |
| 内存 | 总计 5.2 GiB，当前可用 2.4 GiB | ⚠️ 偏紧 |
| 交换分区 | 3.3 GiB（已用 1.2 GiB） | ℹ️ 有 swap 兜底 |
| 磁盘 | 根分区 59 GB，可用 29 GB（已用 50%） | ✅ 够用 |

**给初学者的解释**：
- "逻辑核 4" = CPU 能同时处理 4 个任务流。监控系统本身不重，但加上 AI 模型推理会比较吃 CPU。
- "可用内存 2.4 GiB" = 还剩 2.4 GB 空闲。Prometheus + Grafana + Node Exporter 约 500MB~1GB，FastAPI 几百 MB，所以刚好够用但不宽裕。建议关闭不用的容器释放内存。
- "交换分区 swap" = 内存不够时，Linux 会借用硬盘当临时内存，速度慢很多。已用 1.2 GB 说明当前内存已经有点吃紧。

---

### ✅ 2. Docker 和 Docker Compose

**检查目的**：确认容器化运行环境可用，这是整个平台的基础。

| 项目 | 结果 | 状态 |
|------|------|------|
| Docker 引擎版本 | 29.10.1 | ✅ 正常 |
| Docker Compose 版本 | v5.8.0 | ✅ 正常 |
| Docker 服务状态 | active（运行中） | ✅ 正常 |
| 当前容器数 | 10 个（7 运行中，3 已停止） | ℹ️ 见第 7 项 |
| 存储驱动 | overlayfs（containerd snapshotter） | ✅ 正常 |
| Cgroup 版本 | v2 | ✅ 正常 |

**给初学者的解释**：
- Docker 是"集装箱"，把应用和它依赖的环境打包在一起。
- Docker Compose 是"编排工具"，用一个 docker-compose.yml 同时启动多个互相配合的容器。

---

### ⚠️ 3. Python、pip、Git

**检查目的**：FastAPI 后端是 Python 写的，需要确认 Python 环境和包管理工具可用。

| 项目 | 结果 | 状态 |
|------|------|------|
| Python | 3.14.4（/usr/bin/python3） | ⚠️ 版本过新，可能有兼容性风险 |
| pip | 25.1.1（/usr/bin/pip3） | ✅ 正常 |
| Git | 2.53.0 | ✅ 正常 |
| python 命令 | 不存在（只有 python3） | ℹ️ Ubuntu 26.04 默认行为 |
| 常用工具 | curl / wget / jq / ss / netstat 全部已装 | ✅ 正常 |

**给初学者的解释**：
- "Python 3.14.4 版本过新"：这是 2025 年底发布的最新版。很多第三方库可能还没适配 3.14，pip install 时可能报错。建议在 Docker 容器里固定 Python 3.12。
- "没有 python 命令只有 python3"：Ubuntu 默认行为，不影响使用，写脚本用 python3。

---

### ✅ 4. 当前用户的 Docker 权限

**检查目的**：确认你（用户 dd）能直接运行 docker 命令，不需要每次加 sudo。

| 项目 | 结果 | 状态 |
|------|------|------|
| 当前用户 | dd（uid=1000） | — |
| 是否在 docker 组 | ✅ groups 输出包含 docker | ✅ 已加入 |
| docker.sock 权限 | root:docker 0660 | ✅ docker 组有读写权限 |
| docker ps 能否执行 | ✅ 能正常列出容器 | ✅ 权限生效 |

**给初学者的解释**：
- Docker 的控制入口是 /var/run/docker.sock。只有 root 或 docker 组成员能访问。
- 你已在 docker 组里，可以直接 docker ps、docker compose up，不需要 sudo。
- 注意：新开终端若报 permission denied，是组信息需重新登录才生效，注销再登录即可。

---

### ⚠️ 5. 网络、DNS、外网 HTTPS

**检查目的**：确认能下载 Docker 镜像、能调用 DeepSeek API、能拉取代码。

| 项目 | 结果 | 状态 |
|------|------|------|
| 主机 IP | 192.168.80.130（网卡 ens33） | — |
| DNS 解析 | github.com → 20.205.243.166 | ✅ 正常 |
| github.com HTTPS | HTTP 200，耗时 ~1 秒 | ✅ 可拉代码 |
| DeepSeek API | HTTP 401（未授权，属正常响应），耗时 ~0.16 秒 | ✅ 可访问 |
| Docker Hub 直连 | ❌ 超时（被墙） | ⚠️ 直连不可用 |
| DaoCloud 镜像加速器 | HTTP 401（正常） | ✅ 加速器可用 |
| 已配置加速器 | DaoCloud / dockerproxy / 南大 / 上交 | ✅ 已配置 |

**给初学者的解释**：
- "Docker Hub 直连超时"：Docker Hub 在国内访问经常被墙，但你已配置国内镜像加速器，拉镜像走加速器，不影响使用。
- "DeepSeek 返回 401"：401 = 未授权，说明域名能通，只是没带 API Key，等配置好 Key 就能正常调用。

---

### ✅ 6. 关键端口占用检查

**检查目的**：确认要用到的端口没被其他程序抢走。

| 端口 | 用途（计划） | 当前状态 |
|------|-------------|----------|
| 3000 | Grafana Web 界面 | ✅ 空闲 |
| 8000 | FastAPI 后端 API | ✅ 空闲 |
| 9090 | Prometheus Web 界面 | ✅ 空闲 |
| 9093 | Alertmanager Web 界面 | ✅ 空闲 |
| 9100 | Node Exporter 指标采集 | ✅ 空闲 |

**给初学者的解释**：
- 端口像房子的门牌号，每个网络服务占一个号。两个服务抢同一个号，后启动的会报 "address already in use"。
- 这 5 个端口全部空闲，可以放心使用。
- 当前已占用的端口（不冲突）：:80（k3s snipe-it）、:3307（snipe-it MariaDB）、:8083（site-web）、:6443/:10250（k3s）、:22（SSH）。

---

### ℹ️ 7. 旧容器和旧项目冲突检查

**检查目的**：确认没有残留的旧容器/数据卷/项目会干扰新项目。

**当前运行中的容器（7 个）**：
| 容器名 | 镜像 | 状态 | 说明 |
|--------|------|------|------|
| snipe-it-db-1 | mariadb:13.0.2 | Up 31h (healthy) | 之前的 snipe-it 数据库，端口 3307 |
| snipe-it-app-1 | snipe/snipe-it:latest | Up 2d | 之前的 snipe-it 应用 |
| redis-lab | redis:7-alpine | Up 2d | 测试用 Redis |
| site-web | nginx | Up 2d | 另一个项目，端口 8083 |
| site-db | mysql:8 | Up 2d | site 项目数据库 |
| k3s 内 pod | — | — | k3s 里的 snipeit + traefik 等 |

**已停止的容器（3 个，可后续清理）**：
- snipeit-k3s-mariadb（mariadb:10.11）— k3s 迁移失败的残留
- snipe-it-nginx-1（nginx:alpine）— 已被 k3s 应用替代
- mysite / mynginx / pensive_lovelace（hello-world）— 很早的测试容器

**Docker 数据卷（含旧项目数据，未删除）**：
- snipe-it_db_data、snipe-it_storage、snipeit-k3s-db、compose-demo_db_data 等

**项目目录**：
- /home/dd/snipeit-devops — 之前的 snipe-it 项目（已上传 GitHub）
- /home/dd/aiops-platform — ⚠️ 已存在！只有空的 .git，是个空仓库

**给初学者的解释**：
- 旧容器不冲突，因为它们用的端口（80/3307/8083）和监控平台（3000/8000/9090/9093/9100）不重叠。
- /home/dd/aiops-platform 已存在但只有 .git（空仓库），说明你已为这个项目建好目录，项目结构就放这里。
- 已停止的容器和旧数据卷占了一些磁盘和资源，审计阶段不动它们，等你确认后再决定是否清理。

---

## 二、当前问题清单

| # | 严重度 | 问题 | 影响 | 建议 |
|---|--------|------|------|------|
| 1 | 🟡 中 | 内存偏紧：可用仅 2.4 GiB，且 swap 已用 1.2 GiB | 跑全套监控栈 + AI 推理可能卡顿/OOM | 关闭不用的容器释放内存；或限制各容器内存上限 |
| 2 | 🟡 中 | Python 3.14 过新：第三方库可能未适配 | pip install 某些库可能失败 | 在 Docker 中固定 Python 3.12 镜像（推荐），或用 pyenv |
| 3 | 🟡 中 | Docker Hub 直连被墙：仅依赖加速器 | 加速器偶发对某些镜像 403 | 保持加速器配置，拉取失败时换端点或手动 docker pull |
| 4 | 🟢 低 | 无 python 命令（只有 python3） | 部分旧脚本写 #!/usr/bin/env python 会报错 | 用 python3，或在虚拟环境里创建 python 软链接 |
| 5 | 🟢 低 | 有 3 个已停止的旧容器 + 多个旧数据卷 | 占用少量磁盘（~几百 MB） | 确认无用后可清理（需手动确认） |

---

## 三、推荐项目目录结构

> 基于已存在的空仓库 /home/dd/aiops-platform，建议结构如下：

```
/home/dd/aiops-platform/
├── docker-compose.yml              # 一键启动所有服务的编排文件
├── .env.example                    # 环境变量模板（复制为 .env 后填写）
├── .gitignore
├── README.md
│
├── prometheus/
│   ├── prometheus.yml              # Prometheus 采集配置（scrape 目标）
│   └── rules/                      # 告警规则文件
│       ├── alert.rules.yml
│       └── host.rules.yml
│
├── alertmanager/
│   └── alertmanager.yml            # 告警路由配置（发到哪：邮件/钉钉/Webhook）
│
├── grafana/
│   ├── provisioning/               # 自动 provisioning（数据源+仪表盘）
│   │   ├── datasources/
│   │   └── dashboards/
│   └── dashboards/                 # 自定义仪表盘 JSON
│
└── backend/                        # FastAPI AI 后端
    ├── Dockerfile
    ├── requirements.txt
    ├── app/
    │   ├── main.py                 # FastAPI 入口
    │   ├── api/                    # API 路由
    │   ├── services/               # 业务逻辑（指标分析、AI 诊断）
    │   └── core/                   # 配置、DeepSeek 客户端
    └── tests/
```

---

## 四、下一阶段部署计划（待确认后开始）

### 阶段 1：基础设施搭建（监控层）
1. 创建目录结构和配置文件
2. 编写 docker-compose.yml（Prometheus、Node Exporter、Grafana、Alertmanager）
3. 编写 Prometheus 配置
4. 编写 Grafana provisioning
5. 验证：访问 :3000 看到 Grafana，:9090 看到 Prometheus，:9100 看到 Node Exporter 指标

### 阶段 2：告警链路
1. 编写告警规则（CPU/内存/磁盘 阈值）
2. 配置 Alertmanager
3. 验证：人为制造高负载，确认告警触发

### 阶段 3：FastAPI AI 后端
1. 搭建 FastAPI 项目骨架（Dockerfile 内固定 Python 3.12）
2. 实现基础 API：查询 Prometheus 指标数据
3. 集成 DeepSeek API：智能诊断接口
4. 验证：curl :8000/health 返回 200

### 阶段 4：集成联调
1. Grafana 配置 FastAPI 作为数据源或添加 AI 分析面板
2. 端到端测试：采集 → 存储 → 告警 → AI 诊断 → 展示

---

## 五、需要手动确认的操作

| # | 操作 | 目的 | 需要确认的原因 |
|---|------|------|-----------------|
| 1 | 是否清理已停止的旧容器？ | 释放约 200MB 磁盘和资源 | 涉及删除容器（虽已停止，仍需确认） |
| 2 | 是否清理无用的旧数据卷？ | 释放磁盘 | 数据卷删除不可逆，可能含旧项目数据 |
| 3 | 是否关闭不用的运行中容器？（redis-lab、site-db、site-web） | 释放内存（当前可用仅 2.4G） | 停止容器可能影响其他正在使用的项目 |
| 4 | Python 版本策略：Docker 内固定 3.12，还是直接用宿主机 3.14？ | 避免依赖兼容问题 | 影响后端开发方式 |
| 5 | 确认项目根目录就是 /home/dd/aiops-platform？ | 该目录已存在空 git 仓库 | 需确认是否在这基础上开发 |
| 6 | 是否配置 DeepSeek API Key？（放到 .env，不入库） | 阶段 3 需要 | 涉及密钥配置 |

---

## ✅ 审计结论

整体结论：环境基本就绪，可以开始部署，但有 2 个中等风险需留意（内存偏紧、Python 3.14 过新）。

- ✅ Docker / Compose 正常，权限到位
- ✅ 5 个目标端口全部空闲
- ✅ 网络 / DNS / DeepSeek API 可达，Docker 加速器已配置
- ✅ Git / pip / curl / jq 等工具齐全
- ⚠️ 内存建议先释放（关闭不用的容器）
- ⚠️ Python 3.14 建议在 Docker 中锁定 3.12
