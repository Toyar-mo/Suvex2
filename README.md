<div align="center">

<img src="./suvex-web/public/favicon.svg" width="84" height="84" alt="Suvex 2" />

# Suvex 2

**自治安全测试与 CTF 智能体工作台**  
*Autonomous Security Testing & CTF Agent Workbench*

[![Version](https://img.shields.io/badge/version-2.1.2-4F46E5?style=flat-square)](./CHANGELOG.md)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](./suvex-api/pyproject.toml)
[![React](https://img.shields.io/badge/React-19-0EA5E9?style=flat-square&logo=react&logoColor=white)](./suvex-web/package.json)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)](./suvex-api)
[![License](https://img.shields.io/badge/License-Apache--2.0-10B981?style=flat-square)](./suvex-api/pyproject.toml)

[界面预览](#界面预览) · [核心能力](#核心能力) · [系统架构](#系统架构) · [工作台矩阵](#工作台矩阵) · [安全边界设计](#安全边界设计) · [快速开始](#快速开始) · [更新日志](./CHANGELOG.md) · [API 契约](./docs/api-contract.md)

</div>

---

**Suvex 2** 是面向安全研究员、渗透测试工程师与 CTF 战队的第二代自治智能体工作台（演进自 [Suvex](https://github.com/Toyar-mo/Suvex)）。项目将**容器化沙箱执行内核**、**多智能体协同作战编排**、**MCP 外部能力接入**与全新重构的 **Editorial Studio 21 模块前端工作台**融为一体，覆盖从资产侦察、漏洞复现、CTF 夺旗、应急溯源到交付报告与合规审计的完整闭环。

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
      <img src="./docs/screenshots/overview.png" alt="全局态势总览" />
      <p align="center"><strong>全局态势总览</strong> — EventBus 实时推送、风险态势与 Token 趋势</p>
    </td>
    <td width="50%">
      <img src="./docs/screenshots/chat.png" alt="对话工作台" />
      <p align="center"><strong>对话工作台</strong> — 执行计划、多步工具轨迹与隔离沙箱工作区</p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="./docs/screenshots/ctf.png" alt="CTF 夺旗工作台" />
      <p align="center"><strong>CTF 夺旗工作台</strong> — 远程 HTTP MCP 拉题、多模型赛跑与安全交 Flag 策略</p>
    </td>
    <td width="50%">
      <img src="./docs/screenshots/activity.png" alt="实时智能体活动流" />
      <p align="center"><strong>实时智能体活动流</strong> — 毫秒级 SSE 事件轨迹、推理与工具遥测</p>
    </td>
  </tr>
</table>

<details>
<summary><strong>查看更多界面：操作审计日志（只追加留痕与取证导出）</strong></summary>
<br />
<p align="center">
  <img src="./docs/screenshots/audit.png" alt="操作审计日志" width="100%" />
</p>
</details>

---

## 核心能力

- **自治对话工作台与抢占式执行内核**
  - 每个会话独享持久化工作区（`/work/persist`）与按需启停的 Docker 沙箱容器，支持直接上传分析文件、在线快捷诊断终端、攻击链自动归档与会话分支（Fork / 分支树）。
  - 支持原生工具调用与外部 **MCP Server**（`stdio` 与远程 `HTTP` 双传输协议）一键挂载试连。
  - 内置跨线程事件唤醒与容器进程组清理，实现**亚秒级抢占式停止**、断线 SSE 自动续接，以及防中途静默断流的结构化续推机制。
- **多智能体协同作战图（Mission Graph）**
  - 按「战略目标（Goals）→ 行动意图（Intents）→ 子智能体并行执行（Worker Runs）」三级 DAG 拆解复杂任务，支持人工介入验收、手动结项与聚合战报渲染。
  - 与漏洞发现页联动，一键派发专职 **Retester / Verifier** 智能体执行独立复测与修复核验。
- **异步实时事件总线与可观测性**
  - 后端通过 SQLAlchemy `after_commit` 驱动异步 `ActivityEventBus`，将智能体推理、工具执行与发现事件毫秒级推送至前端 SSE，支持 `Last-Event-ID` 断点补发、5 阶段泳道视图及系统级遥测。
- **原生 CTF 夺旗与多模型赛跑**
  - 原生对接 CTF2 远程 HTTP MCP 拉题与靶机生命周期调度，支持独立解题队列、多模型并行赛跑托管、按分值自动排优、`safe / auto` 提交策略切换、手动释放靶机与 Writeup 自动交付。
- **可治理的团队能力与资产沉淀**
  - 内置 **Agent 角色画像执行器绑定**（在引擎层真实约束工具白名单、技能卡与 MCP 范围）、按扫描目标分流模型路由、分层 LLM 重试与熔断策略、漏洞 SLA 倒计时与只追加操作审计日志。

---

## 系统架构

```mermaid
flowchart LR
    User["浏览器 SPA<br/>suvex-web (React 19 + Vite)"] -->|"HTTP / SSE (Cookie + CSRF)"| Proxy["Nginx 反向代理"]
    Proxy --> API["FastAPI 应用层<br/>suvex-api"]

    subgraph Core["自治执行与调度内核"]
        API --> Chat["对话引擎 & 角色绑定<br/>(抢占式中断 / MCP 发现)"]
        API --> Graph["多智能体作战图<br/>(Planner + Worker DAG)"]
        API --> Scheduler["扫描 / 定时复查 / CTF 调度器<br/>(多模型赛跑 / 按目标选模)"]
        API --> Bus["异步 ActivityEventBus<br/>(after_commit SSE 推送)"]
    end

    Chat --> Sandbox["Docker 隔离沙箱<br/>(/work/persist + iptables 守卫)"]
    Scheduler --> Sandbox
    Chat --> MCP["外部 MCP 服务<br/>(stdio / HTTP)"]
    Core --> LLM["云端 & 本地大模型<br/>(分层重试 / 熔断 / 兜底换模)"]
    Core --> DB[("PostgreSQL 16+<br/>业务状态 / 密文凭据 / 审计日志")]
```

---

## 工作台矩阵

Suvex 2 前端提供 **21 个全链路接入的工作台页面**，支持明/暗双主题、本地离线字体与 `⌘K` 全局命令面板：

| 分组 | 模块 | 路由 | 核心能力 |
| :--- | :--- | :--- | :--- |
| **运行与交互** | 总览 | `/overview` | EventBus 实时活动流、风险指数、Token 趋势图（7/30/90 天）、质量评分卡与系统遥测 |
| | 对话工作台 | `/chat` | 流式推理/工具轨迹、角色画像绑定、会话分支树、工作区文件上传与沙箱终端 |
| | 扫描任务 | `/scans` | 授权评估/CTF/复测全生命周期、双扫描差异对比、运行中线索注入与批量重跑 |
| | 作战编排图 | `/missions` | 多智能体目标-意图-Worker 协同图谱、人工举证验收与 Markdown 战报 |
| | 智能体活动 | `/activity` | 毫秒级 SSE 事件流、5 阶段泳道视图、实时检索与线索注入 |
| | 内网会话 | `/intranet` | Webshell / 反弹 / SSH 立足点加密台账（仅登记，不自动外连） |
| **资产与产出** | 漏洞发现 | `/findings` | 列表/聚合双视图、严格状态机流转、附件存证、一键智能体复测及 CSV / SARIF 导出 |
| | 资产总览 | `/assets` | 目标台账、测试覆盖度缺口清单、交互式攻击面拓扑图与蜜罐特征评分 |
| | 交付报告 | `/reports` | 按扫描/目标组装报告，支持 Markdown 下载与可视化打印 / 另存为 PDF |
| | 凭据库 | `/credentials` | 服务端密文存储、按需揭示（自动限时清屏）与横向复用风险评分 |
| | 文件管理 | `/files` | 跨会话检索、下载与清理智能体产出的脚本、取证包与报告 |
| **自动化与专项** | CTF 夺旗 | `/ctf` | 题库同步、独立解题队列、多模型赛跑、`safe/auto` 交 Flag 策略与靶机释放 |
| | 应急响应 | `/ir` | 上传日志/PCAP 证据包，只读复盘入侵时间线并生成处置工单 |
| | 定时复查 | `/schedules` | 周期性自动复查计划、按目标自动模型路由与连续失败追踪 |
| **能力与治理** | 工具与 MCP | `/tools` | 内置工具开关、外部 MCP 服务管理与实测试连、沙箱命令配方探测 |
| | 技能库 | `/skills` | 内置只读与自定义技能卡编写，统计真实加载热度 |
| | Agent 角色 | `/agents` | 管理专家角色画像，配置工具、技能与 MCP 能力边界 |
| | 审批记录 | `/approvals` | 跨会话高危工具调用审批留痕与集中快捷处置 |
| | 审计日志 | `/audit` | 只追加不可篡改操作留痕，支持多维检索与 CSV / JSONL 合规导出 |
| | 模型接入 | `/models` | 云端与本地（如 Ollama）大模型通道管理、连通性探测与默认通道 |
| | 系统设置 | `/settings` | 实例深度自检、沙箱参数热更新、按目标模型路由、LLM 重试熔断、告警渠道与 API 令牌 |

---

## 安全边界设计

Suvex 2 将「防误操作、防越权、可追责」作为默认底线，而非可选插件：

1. **显式授权与双层出站守卫**：发起扫描与重跑均需逐字确认授权声明；当启用 `SUPEX_CHAT_SHELL_SCOPE_GUARD` 时，对话 `run_shell` 与工作区快捷终端共同受文本目标校验与 `DOCKER-USER` iptables 出站白名单约束。
2. **严格身份与多租户边界**：登录态采用服务端可即时吊销的不透明会话 Cookie（含 CSRF 校验），API 令牌按 `read / scan / admin` 分级且仅落库 SHA-256 摘要；多智能体目标/意图与会话操作均执行归属校验，杜绝跨任务 IDOR。
3. **凭据只进不出**：大模型 API Key、CTF 平台 Token、MCP `env`/`headers` 与凭据库密钥均经 `SUPEX_SECRET_KEY` 加密落库，读接口仅返回掩码；编辑配置时通过 `preserveEnv` / `preserveHeaders` 避免凭据被静默覆盖。
4. **不可篡改审计与导出防护**：所有改变系统状态或外发动作（发起扫描、提交 Flag、策略切换、工具/技能变更、报告下载等）均经脱敏后追加写入审计表；CSV 导出内置公式注入转义。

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
