<div align="center">

<img src="./suvex-web/public/favicon.svg" width="84" height="84" alt="Suvex 2" />

# Suvex 2

**自治安全测试与 CTF 智能体工作台**  
*Autonomous Security Testing & CTF Agent Workbench*

[![Version](https://img.shields.io/badge/version-2.4.0-4F46E5?style=flat-square)](./CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](./suvex-api/pyproject.toml)
[![React](https://img.shields.io/badge/React-19-0EA5E9?style=flat-square&logo=react&logoColor=white)](./suvex-web/package.json)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)](./suvex-api)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16+-336791?style=flat-square&logo=postgresql&logoColor=white)](./suvex-api/alembic)
[![License](https://img.shields.io/badge/License-Apache--2.0-10B981?style=flat-square)](./suvex-api/pyproject.toml)

[界面预览](#界面预览) · [核心能力](#核心能力) · [系统架构](#系统架构) · [双向 MCP 接入](#双向-mcp-接入) · [工作台矩阵](#工作台矩阵) · [安全边界设计](#安全边界设计) · [快速开始](#快速开始) · [更新日志](./CHANGELOG.md)

</div>

---

**Suvex 2** 是面向安全研究员、渗透测试工程师与 CTF 战队的第二代自治安全智能体工作台（演进自 [Suvex](https://github.com/Toyar-mo/Suvex)）。项目坚持**纯 PostgreSQL 16 + Docker 零重中间件架构**（无需 Neo4j / Temporal / Kafka / Redis），将**抗 IPI 沙箱执行平面**、**并行 DAG 协同编排**、**0-Token 确定性实证引擎（ProofBundle）**、**PostgreSQL 递归 CTE 主动攻击图谱**、**全场景脱敏经验库**与 **7 区统一战役工作台**融为一体。

<p align="center">
  <img src="./docs/screenshots/landing.png" alt="Suvex 2 Editorial Studio 首页" width="100%" />
</p>

> [!WARNING]
> **仅限授权安全测试使用**：Suvex 2 具备在隔离沙箱内执行渗透测试与漏洞验证的能力。严禁在未获得目标系统明确书面授权的前提下发起扫描或利用行为；所有风险与法律责任由使用者自行承担。

---

## 界面预览

<table>
  <tr>
    <td width="50%">
      <img src="./docs/screenshots/engagements.png" alt="统一战役工作台" />
      <p align="center"><strong>统一战役工作台</strong> — 7 区导航、三档自治滑块、实时纠偏与并行 DAG / PR 灰盒</p>
    </td>
    <td width="50%">
      <img src="./docs/screenshots/overview.png" alt="全局态势总览" />
      <p align="center"><strong>全局态势总览</strong> — EventBus 实时推送、风险态势与 Token 趋势</p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="./docs/screenshots/chat.png" alt="对话工作台" />
      <p align="center"><strong>对话工作台</strong> — 执行计划、多步工具轨迹与隔离沙箱工作区</p>
    </td>
    <td width="50%">
      <img src="./docs/screenshots/ctf.png" alt="CTF 夺旗工作台" />
      <p align="center"><strong>CTF 夺旗工作台</strong> — 远程 HTTP MCP 拉题、多模型赛跑与安全交 Flag 策略</p>
    </td>
  </tr>
</table>

<details>
<summary><strong>查看更多界面：实时智能体活动流 & 操作审计日志</strong></summary>
<br />
<p align="center">
  <img src="./docs/screenshots/activity.png" alt="实时智能体活动流" width="100%" />
</p>
<p align="center">
  <img src="./docs/screenshots/audit.png" alt="操作审计日志" width="100%" />
</p>
</details>

---

## 核心能力

- **统一战役工作台、三档自治滑块与并行 DAG 运行时**
  - 侧边栏收敛为 **7 大核心一级区** + 可折叠二级「专业子模块（15）」抽屉（完整保留 22 条路由与 `⌘K` 全局跳转），核心交互聚合至 `/engagements` 战役工作台。
  - 支持 **`Copilot` / `Supervised` / `Autonomous`** 实时可调三档自治滑块与运行中即时纠偏（`POST /chat/sessions/{id}/steer`）。
  - `AgentIntent` 支持真实 `depends_on` 依赖拓扑调度、独立会话多 Worker 并发执行、DB 互斥租约自愈以及零 Redis 依赖的 **PostgreSQL `LISTEN/NOTIFY`** 跨进程实时事件扇出。
- **攻验分离的确定性实证引擎（5/5 0-Token ProofBundle）与内置 OOB 中心**
  - 废除模型自封 L2 与旧版裸线程 LLM 自证：未携带服务端 HMAC 签章的发现最高封顶 `L1`；支持 `http_replay`、`cross_identity_diff`、`oob_callback`、`browser_dom_assert`、`sandbox_script` **全 5 类结构化 `ProofBundle`**，一键复测消耗 **0 LLM Token**。
  - 内置带硬 TTL 的 OOB 回调接收器（`/stage/oob/{token}`，自动脱敏 `Authorization`/`Cookie` 头）与跨扫描规范指纹去重（自动归并历史检出并重开复发漏洞）。
- **执行平面增强与降本增效**
  - 新增纯 Python **Egress Proxy**（SNI/Host Scope + IPv4/IPv6 防私网/重绑定）、容器内 **`mitmdump` 流量拦截与 80% 确定性自动建图**、**沙箱温池（`SandboxWarmPool`）**、**MCP 会话连接池**、`cross_auth_matrix` 越权矩阵、`tmux` 交互式 PTY 终端及 Browser 录登录密文入库。
  - 新增 **Plan-Drift IPI 熔断器**、**级联/锦标赛模型路由器**（`POST /playbooks/route-model`）、自动 `llm_traces` 遥测与零重 SDK 的 **OTel OTLP/HTTP** 导出。
- **多租户项目空间、独立物理资产表、主动攻击图谱与防御/合规闭环**
  - 新增 `projects` / `project_memberships`（4 级 RBAC）、独立物理 `assets` 表与 Durable `execution_runs`（PG `SKIP LOCKED` 认领与崩溃恢复）。
  - **主动攻击图谱 & 向量经验库**：PostgreSQL `WITH RECURSIVE` 咽喉修复点推理 + 高价值节点 `LISTEN/NOTIFY` 自动派发；`AttackPlaybook` 支持脱敏蒸馏与混合向量召回。
  - **防御与企业级交付**：紫队虚拟补丁（Nginx / ModSecurity / Sigma）、GitHub/GitLab **PR Diff Webhook**（Markdown 评论 + SARIF 2.1.0）、**SOC 2 Type II / 等保 2.0 合规证据包**及 **12 靶场 + IPI/Plan-Drift CI 门禁**。
- **专项竞技场融合（`/arena`）与全局持久审批抽屉**
  - 使用统一平滑 `<OptionSwitcher>` 合并 CTF 夺旗与应急取证至 `/arena`（保留 `/ctf`、`/ir` 路由兼容），侧边栏内置全局待审批铃铛与侧滑审批抽屉。

---

## 系统架构

```mermaid
flowchart LR
    User["浏览器 SPA<br/>suvex-web (7 核心区 + 15 子模块)"] -->|"HTTP / SSE (Cookie + CSRF)"| Proxy["Nginx 反向代理"]
    IDE["Cursor / Claude Code / VS Code"] -->|"Streamable-HTTP MCP (Bearer svx_...)"| API
    Proxy --> API["FastAPI 应用层<br/>suvex-api"]

    subgraph Core["自治执行与确定性验证内核"]
        API --> Chat["对话引擎 & 自治滑块<br/>(Live Steering / Prompt Cache / IPI Guard)"]
        API --> Graph["并行 DAG 编排<br/>(depends_on / DB Lease / Worker Pool)"]
        API --> Proof["确定性 ProofBundle 验证<br/>(0-Token 1-Click Verify / OOB 接收器)"]
        API --> Intel["主动攻击图谱 & 经验飞轮<br/>(PG 递归 CTE / 脱敏 Playbook / PR Diff / 虚拟补丁)"]
        API --> Bus["ActivityEventBus<br/>(PostgreSQL LISTEN/NOTIFY + SSE)"]
    end

    Chat --> Sandbox["Docker 隔离沙箱 (enable_icc=false)<br/>(PTY tmux / cross_auth_matrix / iptables 守卫)"]
    Proof --> Sandbox
    Chat --> MCP["外部 MCP 服务<br/>(stdio / HTTP · 60s 发现缓存)"]
    Core --> LLM["云端 & 本地大模型<br/>(Anthropic Cache / 熔断 / Model ROI Trace)"]
    Core --> DB[("PostgreSQL 16 单库底座<br/>68 张表：项目与资产 / 执行图与 Durable Runs / 攻击图谱 / 向量经验库 / 审计")]
```

---

## 双向 MCP 接入

Suvex 2 不仅可作为 MCP Client 挂载外部安全工具，还通过 `POST /api/v1/mcp` 提供 **Streamable-HTTP MCP Server**（JSON-RPC 2.0 `2024-11-05`），允许 Cursor / Claude Code / VS Code 等 IDE 直接驱动漏洞查询、0-Token 复测、咽喉点分析、经验召回与 PR Diff 灰盒审计：

```json
{
  "mcpServers": {
    "suvex2": {
      "type": "http",
      "url": "http://127.0.0.1:8090/api/v1/mcp",
      "headers": {
        "Authorization": "Bearer svx_your_api_token"
      }
    }
  }
}
```

可用受控工具：`suvex_list_findings`、`suvex_verify_finding`（需 `scan` 权限）、`suvex_attack_chokepoints`、`suvex_recall_playbooks`、`suvex_analyze_pr_diff`。

---

## 工作台矩阵

Suvex 2 前端将核心工作台收敛为 **7 大核心一级区 + 14 个可折叠专业子模块**（CTF 与应急响应合并至 `/arena` 专项竞技场，原 `/intranet` 自动重定向至 `/engagements`），支持明/暗双主题、本地离线字体、`⌘K` 全局命令面板与全局审批抽屉：

| 分组 | 模块 | 路由 | 核心能力 |
| :--- | :--- | :--- | :--- |
| **运行与交互** | 总览 | `/overview` | EventBus 实时活动流、风险指数、Token 趋势图（7/30/90 天）、质量评分卡与系统遥测 |
| | 战役工作台 | `/engagements` | 统一作战画布：三档自治滑块、运行中纠偏、并行 DAG、0-Token 复测、OOB 探针、经验召回、PR Diff 与模型 ROI |
| | 对话工作台 | `/chat` | 流式推理/工具轨迹、内联自治滑块、角色画像绑定、会话分支树、工作区文件上传与沙箱终端 |
| | 扫描任务 | `/scans` | 授权评估/CTF/复测全生命周期、双扫描差异对比、运行中线索注入与批量重跑 |
| | 作战编排图 | `/missions` | 多智能体目标-意图-Worker 协同图谱、人工举证验收与 Markdown 战报 |
| | 智能体活动 | `/activity` | 毫秒级 SSE 事件流、5 阶段泳道视图、实时检索与线索注入 |
| **资产与产出** | 漏洞发现 | `/findings` | 列表/聚合双视图、严格状态机流转、附件存证、5/5 0-Token ProofBundle 复测及 CSV / SARIF 导出 |
| | 资产总览 | `/assets` | 独立物理资产表、攻击链与咽喉修复点 (CTE)、交互式攻击面拓扑图与蜜罐特征评分 |
| | 交付报告 | `/reports` | 按扫描/目标组装报告、SOC 2 Type II / 等保 2.0 合规证据包导出及 PDF 打印 |
| | 凭据库 | `/credentials` | 服务端密文存储、Browser 录登录自动入库、按需揭示（自动限时清屏）与横向复用评分 |
| | 文件管理 | `/files` | 跨会话检索、下载与清理智能体产出的脚本、取证包与报告 |
| **自动化与专项** | 专项竞技场 | `/arena` | CTF 夺旗（`/ctf`）与应急取证（`/ir`）平滑融合工作台：多模型赛跑、安全交 Flag 与证据包入侵时间线复盘 |
| | 定时复查 | `/schedules` | 周期性自动复查计划、GitHub/GitLab PR Diff Webhook 与 12 靶场 CI 门禁 |
| **能力与治理** | 工具与 MCP | `/tools` | 内置工具开关、外部 MCP 服务管理与实测试连、沙箱命令配方探测 |
| | 技能库 | `/skills` | 内置只读与自定义技能卡编写，统计真实加载热度 |
| | Agent 角色 | `/agents` | 管理专家角色画像，配置工具、技能与 MCP 能力边界 |
| | 审批记录 | `/approvals` | 跨会话高危工具调用审批留痕与集中快捷处置 |
| | 审计日志 | `/audit` | 只追加不可篡改操作留痕，支持多维检索与 CSV / JSONL 合规导出 |
| | 模型接入 | `/models` | 云端与本地（如 Ollama）大模型通道管理、连通性探测与默认通道 |
| | 系统设置 | `/settings` | 实例深度自检、沙箱参数热更新、按目标模型路由、LLM 重试熔断、告警渠道与 API 令牌 |

---

## 安全边界设计

Suvex 2 将「防注入、防越界、防幻觉、防泄密」作为默认确定性底线，不依赖 LLM 自律：

1. **抗间接提示词注入（IPI Guard）**：所有工具输出与目标回显强制包裹会话级稳定派生的 `<untrusted_data nonce="..." source="...">` 隔离标签（零破坏 Prefix KV Cache），前置剥离零宽/BiDi/Unicode Tag 隐写字符并检测中英文越权载荷。
2. **显式授权、全链路 Scope 闭环与容器网桥隔离**：发起扫描与重跑均需逐字确认授权声明；`run_shell`、快捷终端、`verify_http`、`browser` 全动作统一校验授权范围；Docker 隔离网桥强制 `enable_icc=false` 阻断跨容器横向互访。
3. **凭据只进不出与经验脱敏**：大模型 API Key、CTF 平台 Token、MCP `env`/`headers` 与凭据库密钥均经 `SUPEX_SECRET_KEY` 加密落库；`cross_auth_matrix` 密文执行越权矩阵不回显明文；`AttackPlaybook` 入库前自动脱敏域名、IP、JWT、Token 与 Flag。
4. **严格身份隔离与不可篡改审计**：登录态采用服务端可即时吊销的 HttpOnly 会话 Cookie（含 CSRF 校验），API 令牌与双向 MCP Server 均按 `read / scan / admin` 最小权限鉴权；所有状态变更均经脱敏追加写入审计表。

---

## 快速开始

### 环境要求

- **Python** `3.12+`
- **Node.js** `20+` 与 `npm`
- **PostgreSQL** `16+`
- **Docker**（用于运行隔离沙箱容器）

### 1. 启动后端（`suvex-api`）

```bash
cd suvex-api
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
```

生成凭据加密密钥并写入 `.env` 中的 `SUPEX_SECRET_KEY`，同时配置 `SUPEX_DATABASE_URL`：

```bash
python -m app.core.crypto
```

执行数据库迁移并启动开发服务器：

```bash
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload
```

> [!TIP]
> 首次访问系统会自动引导进入 `/setup` 初始化管理员账号；如需在开发态查看 Swagger 文档，可在 `.env` 中设置 `SUPEX_EXPOSE_DOCS=true`。

### 2. 启动前端（`suvex-web`）

```bash
cd suvex-web
npm install
npm run dev
```

默认开发服务器会将 `/api` 代理至本地后端接口。常用校验与构建命令：

```bash
npm run typecheck   # TypeScript 严格类型检查
npm run test        # Vitest 单元测试
npm run build       # 生产环境构建（输出至 suvex-web/dist）
```

### 3. 生产部署参考

仓库在 [`deploy/suvex2/`](./deploy/suvex2/) 中提供了开箱即用的生产配置模板，支持与旧版实例完全独立部署（独立数据库、独立 systemd 服务、独立会话 Cookie 与 Nginx 站点）：

- [`deploy/suvex2/suvex2-api.service`](./deploy/suvex2/suvex2-api.service) — FastAPI 后端 systemd 托管单元
- [`deploy/suvex2/nginx-suvex2.conf`](./deploy/suvex2/nginx-suvex2.conf) — 前端静态资源与 `/api`（含 SSE 零缓冲）反代配置

> [!IMPORTANT]
> 生产环境启用 `SUPEX_ENV=prod` 时，请务必妥善备份 `SUPEX_SECRET_KEY` 与 PostgreSQL 数据库，并在反向代理层配置 HTTPS 与访问控制。

---

## 项目结构

```text
Suvex2/
├── suvex-web/              # React 19 + TypeScript + Tailwind CSS 前端工作台
│   ├── public/             # 静态资源与矢量图标 (favicon.svg)
│   └── src/
│       ├── components/     # 布局壳、命令面板、聊天驾驶舱与 UI 原语
│       ├── lib/            # API 客户端、鉴权上下文、主题与格式化工具
│       ├── pages/          # 21 个核心工作台页面 + 落地页 / 认证页
│       └── types/          # 与后端契约对齐的 TypeScript 类型定义
├── suvex-api/              # FastAPI + SQLAlchemy + Alembic 后端与执行内核
│   ├── alembic/            # 数据库迁移脚本
│   ├── app/                # 领域模块（chat / scans / findings / kernel / agents / audit / ...）
│   └── tests/              # 自动化测试套件
├── deploy/suvex2/          # systemd 与 Nginx 生产部署模板
├── docs/                   # 接口契约文档 (api-contract.md)
├── prompts/                # 智能体提示词与技能资产
├── scripts/                # 运维与沙箱工具校验脚本
└── CHANGELOG.md            # 版本更新日志
```

---

## 技术栈

| 层级 | 技术选型 |
| :--- | :--- |
| **前端工作台** | React 19 · TypeScript 5.8 · Vite 6 · Tailwind CSS 3 · React Router 7 · Lucide · react-markdown |
| **后端服务** | Python 3.12 · FastAPI · SQLAlchemy 2 · Alembic · Pydantic v2 · psycopg 3 · httpx |
| **数据与执行** | PostgreSQL 16+ · Docker 隔离沙箱 · 异步 SSE EventBus · MCP (`stdio` / `HTTP`) |
| **工程质量** | Vitest · pytest · Ruff · TypeScript strict build |
