# Changelog

所有 Suvex 2 重要功能演进、安全加固与缺陷修复记录均归档于此。

---

## [2.4.1] - 2026-12-01

### Fixed（全栈深度体检与契约缺陷修复）
- **后端关键缺陷与运行时接线修复**：
  - 修复 `GET /chat/sessions/{id}/mitm/flows` 与 `POST /chat/sessions/{id}/mitm/ingest` 引用不存在模块 `app.chat.workspace.persist_dir` 导致的 `ImportError`，并补齐导入图谱接口的 `scan` 权限门禁。
  - 修复 `pty_manager` 中 `tool_pty_send`/`tool_pty_read`/`tool_pty_close` 忽略 `name` 别名导致生成随机 `pty_id` 而始终报 `PTY_NOT_FOUND` 的缺陷，同时补齐 `pty_read`/`pty_close` 的 `scan` 声明与 `lines` 整数校验。
  - 打通 `chat/engine.py`（`run_turn` 与 `resume_approved`）中的 **Plan-Drift IPI 熔断**实时传参，不再丢弃历史工具输出的 IPI 信号。
  - 修复 `proof_validator.py`：`browser_dom_assert` 改用沙箱实际预装的 `agent-browser` + `netguard.check_url` 与动态镜像名 `runner.IMAGE_BASE`；`sandbox_script` 启用 `network=pentest` 时的 Scope 检查；为 `http_replay`/`cross_identity_diff` 捕获网络与 SSRF 异常避免 500。
  - 修复 `LlmGateway.chat()` 缺失 `started_at` 导致 `latency_ms` 恒为 0，并为 `LlmGateway.chat_stream()` 补齐 `llm_traces` 遥测写入；修复 `dispatch_high_value_node_event` 向 `activity_bus.publish` 错传 `dict` 改为字符串主题。
  - 修复 `app/projects/router.py` 未传 `projectId` 时非管理员跨项目泄露资产，以及项目 ID 不存在时未返 404 导致 FK 500；修复 `POST /chat/sessions` 静默丢弃 `project` 字段；修复 Webhook 未配置密钥返回 503 与非法 JSON 返回 400、MCP Server 捕获 `ApiError` 返回规范 JSON-RPC 2.0 响应。
  - 在 `app/main.py` 生命周期接入可选 `EgressProxyServer`、启动自愈 `recover_expired_runs` 及停机 `await mcp_session_pool.close_all()`；`reconcile_sandbox_ledger()` 同步覆盖 `warm` 温池容器；旧 Playbook 缺省向量时即时补算参与召回。
- **前端缺陷、测试与 UI 一致性修复**：
  - 修复 `src/App.test.tsx` 导航数量断言（20 → 21）恢复 Vitest 4/4 全绿；清理 `SettingsPage`、`routePreload.ts` 中 `/intranet` 残留并为 `⌘K` 补齐路径匹配；更新 `OverviewPage` 徽标至 `Suvex 2.4`。
  - 修复 `ArenaPage` 与 URL（`/arena?tab=ir`、`/ctf`、`/ir`）双向同步及 IR 页签误用蓝色 CTF 图标的问题（`PageHeader` 新增 `moduleId` 显式主题指定，修正 `isNavActive` 对 `/ctf` 兼容）。
  - 完善 `AppShell` 全局审批抽屉：折叠侧栏与移动端顶栏均补齐审批铃铛、增加加载/错误/卸载保护、拆分单按钮加载态与乐观移除、长名称截断防溢出。
  - 修复 `EngagementWorkspacePage`：执行单次命令不再被历史 PTY 输出遮蔽、自动解析 PTY JSON 屏显、切换会话重置终端与 MITM 状态、消除 `loadWorkspace` 级联重复请求、为 MITM/合规包/路由/CI 门禁补齐加载态与深色模式徽章样式，移除冗余及错误标签。

---

## [2.4.0] - 2026-11-30

### Added（全套架构创新补齐 & 6 项演进拍板全部按选项 A 落地）
- **Wave 1 · 确定性内核、5/5 ProofBundle、Plan-Drift 熔断与模型路由**：
  - **Plan-Drift IPI 熔断器**：在 `app/core/ipi_guard.py` 与 `app/chat/engine.py` 新增敏感工具防漂移规则——当上一轮外部回显命中 IPI 特征时，即使处于 `autonomous` 模式，下跳高危工具也会被确定性拦截并升级为强制人工审批。
  - **全 5 类 0-Token ProofBundle 实证器**：`app/findings/proof_validator.py` 补齐 `browser_dom_assert` 与 `sandbox_script` 原语（连同 `http_replay`、`cross_identity_diff`、`oob_callback` 达成 5/5 覆盖），全程 0 LLM Token 签发 HMAC `v1:...` 签章。
  - **选项 A 退役裸线程 LLM 自证**：`app/findings/auto_verify.py` 彻底移除旧版无追踪裸线程自证，优先走确定性 `ProofBundle` 0-Token 验证，无验证包时转入持久化 `AgentTask` 队列。
  - **自动 `llm_traces` 遥测 + 零重 SDK OTel OTLP/HTTP 导出**：新增 `app/playbooks/telemetry.py` 并接入 `LlmGateway`，按请求自动记录缓存命中与花费，并可选非阻塞推送 OTLP/HTTP JSON Span。
  - **通用级联 / 锦标赛模型路由器**：新增 `app/playbooks/model_router.py` 与 `POST /playbooks/route-model`（侦察/摘要走经济档、利用走高 ROI/推理档、卡死触发双模型并行 First-Verified-Wins 锦标赛）。
- **Wave 2 · 沙箱执行面补强（Egress Proxy / MITM / 温池 / MCP 连接池 / Browser 录登录）**：
  - 新增纯 Python `asyncio` **Egress Proxy**（`app/chat/egress_proxy.py`），实时校验 HTTP/CONNECT SNI/Host 授权边界并阻断 IPv4/IPv6 DNS 重绑定与私网/元数据段。
  - 新增容器内轻量 **`mitmdump` 流量拦截与 80% 确定性自动建图**（`app/chat/mitm_proxy.py`、`GET /chat/sessions/{id}/mitm/flows`、`POST /chat/sessions/{id}/mitm/ingest`）与交互式 **PTY 路由**（`POST /chat/sessions/{id}/pty`）。
  - 新增 `SandboxWarmPool`（`app/chat/warm_pool.py`，PG `SKIP LOCKED` 原子认领温池容器）、`McpSessionPool`（按会话复用 MCP 连接句柄）及 `auth_pool.record_auth_session`（Browser 录登录自动加密入凭据库）。
- **Wave 3 · 多租户项目空间、独立物理资产表、Durable 执行层与向量经验召回（Alembic `w3e4f5a6b7c8`，68 表）**：
  - 新增 `projects`、`project_memberships`（4 级 RBAC：`viewer < analyst < operator < admin`）、独立物理 **`assets`** 表（打破 500 条动态聚合上限）与 Durable **`execution_runs`**（PG `SKIP LOCKED` 认领与崩溃租约自愈），挂载 `app/projects/` 模块。
  - 新增 `app/playbooks/embeddings.py` 与 `attack_playbooks.embedding_json`（支持远端 Embedding API 或 128 维确定性 n-gram 离线回退），融合语义相似度提升经验召回准确度；高价值图谱节点新增 PG `LISTEN/NOTIFY` 事件派发与自动派生 `AgentIntent`。
- **Wave 4 · PR Webhook 闭环、合规证据包与 12 靶场回归 CI 门禁**：
  - 新增 GitHub HMAC-SHA256 / GitLab Token 鉴权 **PR Diff Webhook**（`app/schedules/pr_webhook.py`、`POST /schedules/webhooks/pr-diff`），直接产出 Markdown PR 评论与 SARIF 2.1.0 报告。
  - 新增 **SOC 2 Type II / 等保 2.0 合规证据包**（`app/reports/compliance.py`、`GET /reports/compliance-pack`），附带确定性 `bundleSha256` 校验摘要。
  - 新增 **12 靶场基准与 IPI/Plan-Drift CI 门禁**（`app/benchmark/harness.py`、`GET /benchmark/targets`、`POST /benchmark/targets/ci-gate`）。
- **Wave 5 · 前端选项 A 收敛与统一驾驶舱升级**：
  - **专项竞技场融合（`/arena`）**：新增 `ArenaPage`，用平滑滑动 `<OptionSwitcher>` 合并 CTF 夺旗与应急取证（保留 `/ctf`、`/ir` 别名）；下线并重定向 `/intranet` → `/engagements`。
  - **全局持久审批铃铛与侧滑抽屉**：`AppShell` 顶栏新增待审批徽章与侧滑审批抽屉，支持跨页即时审批/驳回高危与 Plan-Drift 动作；版本号升至 `2.4`。
  - **`EngagementWorkspacePage` 升级**：「沙箱与 OOB」页签新增交互 PTY 与 MITM 截获流量/自动入图；「经验 · PR · ROI」页签新增 SOC 2 / 等保 2.0 一键导出、锦标赛路由模拟与 12 靶场 CI 门禁自检。

---

## [2.3.0] - 2026-11-30

### Added（P2 主动攻击图谱、自进化经验飞轮、虚拟补丁、PR Diff 灰盒与双向 MCP Server）
- **PostgreSQL 原生主动攻击图谱与递归 CTE 咽喉点推理（零 Neo4j）**：
  - 新增 `attack_nodes` / `attack_edges` 表与 `app/attack_graph/` 模块（`POST /attack-graph/sync`、`GET /attack-graph`、`POST /attack-graph/nodes|edges`、`GET /attack-graph/neighborhood`）。
  - 确定性自动建图引擎直接聚合 `ScanFact`、`Credential`（仅元数据、零明文）与 `Finding`，通过 PostgreSQL `WITH RECURSIVE` 枚举入口到皇冠节点的无环攻击链，计算单点修复路径削减率最高的 Top-K 咽喉修复点（Choke Points）与 2 跳邻域子图上下文。
- **全场景脱敏攻防经验库（`AttackPlaybook` Flywheel）与模型 ROI（`llm_traces`）**：
  - 新增 `attack_playbooks` / `llm_traces` 表（Alembic 迁移 `v2d3e4f5a6b7`）与 `app/playbooks/` 模块。
  - 严格确定性脱敏器在入库前剥离客户域名、私网 IP、JWT、Bearer Token、Cookie、口令与真实 Flag；支持从任意漏洞一键蒸馏可复用 Playbook（`POST /playbooks/distill/{finding_id}`）、离线混合语义/CWE/技术栈召回（`GET /playbooks/recall`）及按模型统计缓存命中率与 `$/Verified-Finding`（`GET /playbooks/model-roi`）。
- **紫队临时虚拟补丁（WAF / ModSecurity / Sigma）**：
  - 新增 `GET /purple/virtual-patch/{finding_id}`，按漏洞目标路径与类别自动生成带 `DRAFT` 声明的 Nginx 阻断规则、ModSecurity v3 SecRule 与 Sigma 告警草案。
- **PR Diff 增量灰盒微渗透分析**：
  - 新增 `app/schedules/pr_diff.py` 与 `POST /schedules/pr-diff-analyze`，解析标准 Unified Diff 提取路由变更、鉴权移除与危险 Sink（SQLi / RCE / SSRF / XSS / 反序列化 / 路径穿越），支持 `autoCreateTask=true` 一键落盘带 `depends_on` 边的并行 DAG 作战任务。
- **Suvex 2 双向 Streamable-HTTP MCP Server (`POST /api/v1/mcp`)**：
  - 面向 Cursor / Claude Code / VS Code 等外部 IDE 暴露 JSON-RPC 2.0 MCP 协议（严格复用 `Bearer svx_...` / 会话鉴权与 `scan` 权限门禁），提供 `suvex_list_findings`、`suvex_verify_finding`、`suvex_attack_chokepoints`、`suvex_recall_playbooks`、`suvex_analyze_pr_diff` 5 个受控工具。
- **前端工作区深度集成**：
  - `AssetsPage` 资产抽屉新增「攻击链与咽喉点 (CTE)」页签与一键同步图谱；`FindingsPage` 漏洞详情新增「虚拟补丁 (WAF/Sigma)」多格式预览复制与「沉淀 Playbook」按钮；`EngagementWorkspacePage` 新增「经验召回 · PR 灰盒 · 模型 ROI」工作区页签。

---

## [2.2.0] - 2026-11-30

### Architecture & Security（P0 安全与成本基线加固）
- **抗间接提示词注入守卫（IPI Guard）**：新增 `app/core/ipi_guard.py`，为所有工具输出与目标回显注入按会话稳定派生的 `<untrusted_data nonce="..." source="...">` 随机边界隔离标签（不破坏 Prompt Prefix KV Cache），剥离零宽/BiDi/Unicode Tag 隐写字符，并在外层检测中英文指令覆盖与伪造 `ACTION:` 载荷。
- **Scope 出站守卫全链路闭环与网桥 ICC 隔离**：将 `chat_scope.reject_reason` 接入 `verify_http`（含 `replay` / `differential`）与 `browser` 全子命令；`ensure_pentest_network()` 自动检查并迁移 Docker 隔离网桥至 `enable_icc=false`。
- **Prompt Prefix Cache 零破坏与 Anthropic 显式缓存**：静态 `system` 跨回合字节稳定，动态待办与步数状态移至末尾 `<live_state>` 块；`LlmGateway` 支持 Anthropic `cache_control: ephemeral` 断点（由 `SUPEX_LLM_PROMPT_CACHING` 控制）。
- **确定性 L2 证据门槛与跨扫描漏洞去重**：未携带服务端确定性复现签章的模型自宣 `L2` 自动封顶 `L1`；`findings` 新增 `canonical_fingerprint`、`seen_count`、`last_seen_at`、`last_seen_scan_id`（迁移 `t0b1c2d3e4f5`），支持跨扫描同资产归并、轮询幂等与已修复漏洞复发自动重开。
- **沙箱容器生命周期账本与遥测缓存**：新增 `sandbox_instances` 表持久化追踪容器全生命周期并启动对账；`system/telemetry` 增加 3 秒 TTL 缓存与账本运行计数。

### Added（P1 并行运行时、确定性验证包与 7 区作战驾驶舱）
- **并行 DAG 编排、DB 租约与 PostgreSQL `LISTEN/NOTIFY` 事件总线**：
  - `AgentIntent` 新增 `depends_on` 依赖拓扑字段与 `ready_intents()` 调度，`AgentTask` 新增 `lease_owner` / `heartbeat_at` 租约互斥与启动断线恢复 `recover_stale_tasks()`。
  - `runner_service` 升级为 `asyncio.gather` + `Semaphore(3)` 独立数据库会话并行执行 Worker；`events/bus.py` 新增零 Redis 依赖的 PostgreSQL `LISTEN/NOTIFY`（`suvex_activity_events`）跨进程实时扇出。
- **三档自治滑块与运行中即时纠偏（Live Steering）**：
  - `ChatSession` 新增 `autonomy_level`（`copilot` / `supervised` / `autonomous`），与审批策略双向同步；新增 `POST /chat/sessions/{id}/steer` 纠偏接口。
- **零 Token 一键确定性复现（`ProofBundle`）与内置 OOB 回调接收器**：
  - 新增 `stage_oob_hits` 表与 `POST /stage/oob`、免登录令牌校验 `GET/POST/PUT/HEAD /stage/oob/{token}` 及命中查询（自动脱敏 `Authorization` / `Cookie` 头）。
  - 新增 `app/findings/proof_validator.py` 与 `PUT /findings/{id}/proof-bundle`、`POST /findings/{id}/verify-proof`（支持 `http_replay` / `cross_identity_diff` / `oob_callback` 确定性重放并签发 HMAC `v1:...` 签章，`llmTokensUsed: 0`）。
  - Alembic 迁移 `u1c2d3e4f5a6` 同步落地所有 P1 表与列并验证可逆升级/降级。
- **执行面专项工具与 MCP 发现缓存**：
  - 新增 `output_summarizer` 自动提炼 `nmap` / `ffuf` / `gobuster` 等高噪工具信号；新增 `cross_auth_matrix` 跨凭据越权（BOLA/IDOR）矩阵探测工具（密文读取凭据库且不回显明文）与 `pty_open` / `pty_send` / `pty_read` / `pty_close` 容器内 `tmux` 交互式终端工具；MCP 工具发现新增 60 秒 TTL 缓存。
- **前端统一作战驾驶舱与 7 区信息架构收敛**：
  - 侧边栏收敛为 7 大核心一级区（`总览`、`作战工作台 /engagements`、`资产与拓扑`、`漏洞中心`、`CTF 夺旗`、`定时与回归`、`设置`），原有 15 个专业子模块折叠至可自动展开的二级抽屉，完整保留全部 22 条路由与 `⌘K` 全局跳转。
  - 新增 `EngagementWorkspacePage` 集成自治滑块、实时纠偏、并行 DAG 依赖图、一键复现、快捷沙箱终端与 OOB 探针；`FindingsPage` 新增跨扫描检出次数徽章、`已签章 L2` 标识与零 Token 一键复现按钮；`ChatPage` 页头内联三档自治滑块。

---

## [2.1.2] - 2026-11-30

### Security（安全加固）
- **多智能体作战图防越权（IDOR 修复）**：`POST /agent-tasks/{task_id}/intents/{intent_id}/finish`、`goals/{goal_id}/prove` 与 `intents/{intent_id}/cancel` 强制校验目标/意图归属 `row.task_id == task_id`，阻断跨任务与跨用户越权修改。
- **对话快捷终端出站守卫闭环**：`POST /chat/sessions/{session_id}/sandbox/exec` 补齐 `SUPEX_CHAT_SHELL_SCOPE_GUARD` 文本目标检查与 `DOCKER-USER` iptables 出站规则，消除相对 `run_shell` 的守卫绕过。
- **管理员修改口令按会话身份隔离**：`POST /settings/password` 改为按当前登录会话 `identity.user_id` 精确定位本人账号，多管理员场景下拒绝通用 Bearer API 令牌改密（兼容单管理员令牌自动化调用），防止误改 `LIMIT 1` 账号。
- **扫描重跑授权显式确认**：`ScansPage` 单条与批量重跑改为弹出 `SCAN_AUTH_STATEMENT` 勾选确认弹窗，不再静默构造 `authorization.confirmed = true`。
- **凭据库明文生命周期保护**：`CredentialsPage` 揭示的明文凭据增加 60 秒自动隐藏、页面切后台自动清除，以及刷新/删除时立即清理内存状态。

### Fixed（全页面缺陷与前后端契约修复）
- **对话工作台 (`ChatPage` & 聊天子组件)**：
  - 修复空会话首条消息在 `activeId` 从 `null` 切换至新建 ID 时触发自中断 SSE 流的问题。
  - 修复工作区删除文件与附件上传建会话的未捕获异常；移除 `loadSessions` 对 `searchParams` 的多余依赖；为 20 秒 `pollChatLive` 长轮询透传 `AbortSignal`。
  - 修复 `ChallengeCockpit` 同题状态更新误清空草稿与关闭题解弹窗、修复 `SessionRail` 归档项目最后一个会话导致项目过滤栏卡空、修复 `SessionSettingsModal` MCP 探测切会话竞态。
- **作战编排图 (`MissionsPage` & `agents/graph_router`)**：
  - 对齐后端目标状态（`open` / `met` / `abandoned`）与意图结项枚举（`done` / `exhausted` / `blocked` / `stopped`，仅 `running` 可手动结项）。
  - 作战报告弹窗改用 `<MarkdownView>` 渲染 Markdown 正文（修复原先 `JSON.stringify` 转义显示）。
  - 修复新建仅含 `objective` 的任务点「启动自主编排」静默不触发后台规划的问题，并补充切任务清理关联目标与加载序号保护。
- **扫描任务 (`ScansPage`)**：
  - 限制线索注入仅对 `running` 扫描开放；`artifact` 纯附件扫描自动清空并禁用目标地址输入；修复 `?id=` 详情抽屉关闭后 12 秒自动弹回与状态冻结；CTF2 壳扫描「终止」正确路由至 `cancelChallenge`；批量重跑如实汇报失败计数。
- **智能体活动 (`ActivityPage` & `events/router`)**：
  - 修复「任务详情」跳 `/scans/:id` 404 回首页（改为 `/scans?id=`）；修复选择「全局事件流」回弹无法选中；修复「全部展开/收起」遇到无 `detail` 事件卡死；后端修复 SSE 断线重连 `Last-Event-ID` 优先级倒置。
- **漏洞发现 (`FindingsPage` & `findings/router`)**：
  - 补齐 `retesting`（复测中）状态并按后端 `FINDING_STATUS_TRANSITIONS` 禁用非法流转；批量操作栏补充备注框并在标为「误报」时校验必填理由；修正导出按钮为 `CSV` 且 CSV/SARIF 均携带 `q` 检索词；修复分组视图目标错配与检索竞态；后端补传 `limit` 参数。
- **总览 / 资产 / 报告 / 凭据 / 文件**：
  - `OverviewPage`：20 秒轮询改为合并而非覆盖实时 SSE 事件流，补齐异常捕获，运行中扫描数改用 `queue.running`。
  - `AssetsPage`：拓扑节点按 `factKey` 去重防坐标重叠；无拓扑数据时不再误落回覆盖度视图。
  - `ReportsPage`：为 PDF 报告补充「打印 / 另存为 PDF」入口与证据/PoC/修复建议渲染；修复选扫描触发整页重载、空范围提交及预览报错卡骨架屏。
  - `CredentialsPage`：凭据类型下拉对齐后端合法枚举（`password` / `hash` / `ticket` / `key`），剪贴板复制兼容非 HTTPS 环境。
  - `FilesPage`：检索请求增加单调序号防乱序覆盖。
- **CTF / 应急响应 / 定时复查 / 工具 / 技能 / 角色 / 设置**：
  - `CtfPage` & `ctf_race/manager`：过滤已解绑账号、清理 2.5s 延时刷新并加序号保护、切赛事清空勾选；后端修复启动多模型赛跑瞬间返回 `running: false`。
  - `IrPage`：修复运行中状态判断（覆盖 `environment_ready`/`submitting`）、恢复报错提示、补齐 `ir-*` 分类识别。
  - `SchedulesPage` & `schedules/router`：修复 `POST /schedules` 不识别默认 `providerId: "auto"` 导致 400。
  - `ToolsPage`：新增 `mcpLoaded` 保护闸，避免 `getMcpServers()` 失败置空后保存覆盖清空全部既有 MCP 与凭据。
  - `SkillsPage` & `AgentsPage`：内置只读技能与内置角色隐藏必然 400 的编辑/启停按钮；修复 `SkillsPage` 切换技能重复全量重载；后端修复 `PATCH /agents/{id}` 丢弃 `mcpServers`。
  - `SettingsPage` & `auth/service` & `chat/router`：沙箱内存下限修正为 `512 MB`；令牌复制兼容非 HTTPS；修复后端 4 处 `ApiError.validation(dict)` 误序列化问题与 API 令牌查询审批归属问题。
- **共享组件**：修复 `MarkdownView` 向 DOM `<code>` 泄漏 `node="[object Object]"`；`CommandPalette` 补齐中文输入法 `e.isComposing` 守卫。

---

## [2.1.1] - 2026-11-26

### Added（能力补齐与交互体验升级）
- **全新操作审计日志页 (`/audit`)**：接入 `GET /audit` 与 `GET /audit/export`，支持按动作类型、操作者、时间窗口筛选、游标分页、展开结构化 JSON 详情及导出 CSV / JSONL。
- **系统设置页补齐**：新增「按扫描目标模型路由（`model-routes`）」与「LLM 重试与熔断策略（`llm-retry`）」配置面板，并修复后端 `PUT /settings/llm-retry` 字段映射 500 缺陷。
- **CTF 夺旗页策略与靶机控制**：新增「解题策略」弹窗（`safe`/`auto` 提交模式、并发/回合/墙钟/换模/场景包开关）与题目卡片「释放靶机」操作。
- **对话工作区直接上传 & 作战意图结项**：工作区抽屉支持多文件直接上传至 `/work/persist/uploads/`；总览 Token 趋势图扩展至 `7 / 30 / 90` 天窗口；作战编排图支持手动结束行动意图。

### Fixed（核心引擎与会话可靠性）
- **对话抢占式即时停止**：实现跨线程事件唤醒、TTFT/思考流中断、沙箱进程组 `SIGTERM → SIGKILL` 清理与 MCP/HTTP 工具取消。
- **对话防中途静默断流**：增强等待/进度类短旁白识别与结构化兜底续推机制，工具真实执行后重置连续催促计数。
- **彻底消除跨会话串台**：为会话详情加载、流式缓冲、RAF 队列、工作区与题板驾驶舱引入会话绑定与单调序号校验。
- **左侧会话栏实时运行态**：新增「运行中」筛选胶囊、脉冲指示灯与 5 秒可见性感知自动刷新。
- **系统设置深度自检与 CTF2 僵尸扫描修复**：修复深度健康自检状态判断与 Docker 实时探针；修复 `ALREADY_SOLVED` / `build_spec` 提前退出导致壳扫描长期滞留运行中的问题。
