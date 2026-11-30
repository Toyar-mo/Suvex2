import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Activity,
  ArrowUpRight,
  CheckCircle2,
  Crosshair,
  GitBranch,
  Play,
  Plus,
  Radio,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Zap,
} from 'lucide-react'
import { api, ApiClientError } from '@/lib/api'
import { useToast } from '@/lib/toast'
import { cn } from '@/lib/cn'
import { FINDING_STATUS_META, SEVERITY_META } from '@/lib/format'
import type {
  AutonomyLevel,
  ChatSessionOut,
  FindingSummaryOut,
  MissionGraphOut,
  MissionTaskOut,
  ModelRoiSummaryOut,
  PlaybookRecallOut,
  PrDiffAnalyzeOut,
  ProofVerifyOut,
  ScanOut,
} from '@/types/api'
import { Badge, Button, Card, Input, PageHeader, Textarea } from '@/components/ui/primitives'

const AUTONOMY_OPTIONS: Array<{
  id: AutonomyLevel
  label: string
  hint: string
}> = [
  { id: 'copilot', label: 'Copilot · 逐步确认', hint: '每步执行类工具（Shell/浏览器/越权矩阵/PTY）均需人工放行' },
  { id: 'supervised', label: 'Supervised · 高危审批', hint: '低危侦察自动执行，高危/变更动作挂起审批（推荐 HOTL）' },
  { id: 'autonomous', label: 'Autonomous · 护栏全自主', hint: '在 Scope / IPI 确定性护栏内端到端自主推进' },
]

export function EngagementWorkspacePage() {
  const { id: routeMissionId } = useParams<{ id?: string }>()
  const navigate = useNavigate()
  const { push } = useToast()

  const [tab, setTab] = useState<'steer' | 'dag' | 'findings' | 'sandbox' | 'intel'>('steer')
  const [loading, setLoading] = useState(true)
  const [sessions, setSessions] = useState<ChatSessionOut[]>([])
  const [missions, setMissions] = useState<MissionTaskOut[]>([])
  const [scans, setScans] = useState<ScanOut[]>([])
  const [findings, setFindings] = useState<FindingSummaryOut[]>([])

  const [activeSessionId, setActiveSessionId] = useState<string>('')
  const [activeMissionId, setActiveMissionId] = useState<string>(routeMissionId || '')
  const [missionGraph, setMissionGraph] = useState<MissionGraphOut | null>(null)

  const [steerInput, setSteerInput] = useState('')
  const [steering, setSteering] = useState(false)
  const [updatingAutonomy, setUpdatingAutonomy] = useState(false)

  // DAG add-intent state
  const [newIntentSummary, setNewIntentSummary] = useState('')
  const [newIntentDeps, setNewIntentDeps] = useState<string[]>([])
  const [runningDag, setRunningDag] = useState(false)

  // 1-Click Verify & OOB state
  const [verifyingId, setVerifyingId] = useState<string | null>(null)
  const [lastProofResult, setLastProofResult] = useState<ProofVerifyOut | null>(null)
  const [oobProbe, setOobProbe] = useState<{ token: string; callbackPath: string; expiresAt: string } | null>(null)
  const [oobHits, setOobHits] = useState<Array<{ id: string; method: string; sourceIp: string; path: string; receivedAt: string }>>([])

  // Sandbox quick exec
  const [quickCmd, setQuickCmd] = useState('id && ls -la /work/persist')
  const [quickOut, setQuickOut] = useState<string>('')
  const [runningCmd, setRunningCmd] = useState(false)

  // P2: Playbook recall, PR Diff gray-box & Model ROI
  const [playbookQuery, setPlaybookQuery] = useState('')
  const [playbookRecall, setPlaybookRecall] = useState<PlaybookRecallOut | null>(null)
  const [recallingPb, setRecallingPb] = useState(false)
  const [prTitle, setPrTitle] = useState('')
  const [prBaseUrl, setPrBaseUrl] = useState('')
  const [prDiffText, setPrDiffText] = useState('')
  const [prResult, setPrResult] = useState<PrDiffAnalyzeOut | null>(null)
  const [analyzingPr, setAnalyzingPr] = useState(false)
  const [modelRoi, setModelRoi] = useState<ModelRoiSummaryOut | null>(null)

  const loadWorkspace = useCallback(async () => {
    setLoading(true)
    try {
      const [sessList, missionList, scanList, findingList, roiSummary] = await Promise.all([
        api.listChatSessions().catch(() => [] as ChatSessionOut[]),
        api.listMissions().catch(() => [] as MissionTaskOut[]),
        api.listScans({}).catch(() => [] as ScanOut[]),
        api.listFindings({}).catch(() => [] as FindingSummaryOut[]),
        api.getModelRoi(30).catch(() => null),
      ])
      setSessions(sessList)
      setMissions(missionList)
      setScans(scanList)
      setFindings(findingList)
      setModelRoi(roiSummary)
      if (!activeSessionId && sessList.length > 0) {
        const running = sessList.find((s) => s.running) || sessList[0]
        setActiveSessionId(running.id)
      }
      const targetMid = routeMissionId || activeMissionId || missionList[0]?.id || ''
      if (targetMid) {
        setActiveMissionId(targetMid)
        const g = await api.getMissionGraph(targetMid).catch(() => null)
        setMissionGraph(g)
      }
    } finally {
      setLoading(false)
    }
  }, [activeMissionId, activeSessionId, routeMissionId])

  useEffect(() => {
    void loadWorkspace()
  }, [loadWorkspace])

  const activeSession = sessions.find((s) => s.id === activeSessionId) || null
  const currentAutonomy: AutonomyLevel =
    activeSession?.autonomyLevel || (activeSession?.requireApproval ? 'supervised' : 'autonomous')

  const handleRecallPlaybooks = async () => {
    if (!playbookQuery.trim()) return
    setRecallingPb(true)
    try {
      const res = await api.recallPlaybooks(playbookQuery.trim(), undefined, 6)
      setPlaybookRecall(res)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '召回攻防经验失败', 'error')
    } finally {
      setRecallingPb(false)
    }
  }

  const handleAnalyzePrDiff = async (autoCreateTask: boolean) => {
    if (!prDiffText.trim()) {
      push('请先粘贴 Unified Diff 变更内容', 'error')
      return
    }
    setAnalyzingPr(true)
    try {
      const res = await api.analyzePrDiff({
        prTitle: prTitle.trim() || undefined,
        baseUrl: prBaseUrl.trim() || undefined,
        diffText: prDiffText,
        autoCreateTask,
      })
      setPrResult(res)
      if (res.createdTaskId) {
        push(`已自动生成并行 DAG 微渗透任务：${res.createdTaskId}`, 'success')
        setActiveMissionId(res.createdTaskId)
        await loadWorkspace()
      }
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : 'PR Diff 分析失败', 'error')
    } finally {
      setAnalyzingPr(false)
    }
  }

  const handleAutonomyChange = async (level: AutonomyLevel) => {
    if (!activeSession) {
      push('请先选择或创建一个对话会话以绑定自治级别', 'error')
      return
    }
    setUpdatingAutonomy(true)
    try {
      const updated = await api.updateChatSettings(activeSession.id, { autonomyLevel: level })
      setSessions((prev) => prev.map((s) => (s.id === updated.id ? { ...s, ...updated } : s)))
      push(`自治档位已切换为「${AUTONOMY_OPTIONS.find((o) => o.id === level)?.label}」`, 'success')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '更新自治档位失败', 'error')
    } finally {
      setUpdatingAutonomy(false)
    }
  }

  const handleSteer = async () => {
    const text = steerInput.trim()
    if (!text || !activeSession) return
    setSteering(true)
    try {
      await api.steerChat(activeSession.id, text)
      setSteerInput('')
      push('已向运行中的智能体注入实时纠偏指令，下一轮即生效', 'success')
    } catch (err) {
      if (err instanceof ApiClientError && err.code === 'NO_RUNNING_TURN') {
        push('当前会话未在运行中，正在跳转至完整对话工作台发送…', 'default')
        navigate(`/chat?session=${encodeURIComponent(activeSession.id)}`)
      } else {
        push(err instanceof ApiClientError ? err.message : '注入纠偏失败', 'error')
      }
    } finally {
      setSteering(false)
    }
  }

  const handleSelectMission = async (mid: string) => {
    setActiveMissionId(mid)
    const g = await api.getMissionGraph(mid).catch(() => null)
    setMissionGraph(g)
  }

  const handleAddDagIntent = async () => {
    if (!activeMissionId || !newIntentSummary.trim()) return
    try {
      await api.addMissionIntent(activeMissionId, {
        summary: newIntentSummary.trim(),
        dependsOn: newIntentDeps,
      })
      setNewIntentSummary('')
      setNewIntentDeps([])
      const g = await api.getMissionGraph(activeMissionId)
      setMissionGraph(g)
      push('已向并行 DAG 新增行动意图', 'success')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '添加意图失败', 'error')
    }
  }

  const handleRunDag = async () => {
    if (!activeMissionId) return
    setRunningDag(true)
    try {
      await api.runMission(activeMissionId)
      push('已启动并行 DAG 执行器（支持多节点并发与租约恢复）', 'success')
      const g = await api.getMissionGraph(activeMissionId)
      setMissionGraph(g)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '启动执行器失败', 'error')
    } finally {
      setRunningDag(false)
    }
  }

  const handleVerifyProof = async (findingId: string) => {
    setVerifyingId(findingId)
    try {
      const res = await api.verifyFindingProof(findingId)
      setLastProofResult(res)
      push(
        res.passed
          ? `1-Click Verify 通过（0 Token · ${res.durationMs}ms）`
          : `1-Click Verify 未复现（${res.summary}）`,
        res.passed ? 'success' : 'default',
      )
      await loadWorkspace()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '该漏洞暂未配置 ProofBundle，请在漏洞详情页补充', 'error')
    } finally {
      setVerifyingId(null)
    }
  }

  const handleMintOob = async () => {
    try {
      const res = await api.createOobProbe('engagement-oob', 30)
      setOobProbe(res)
      setOobHits([])
      push('已签发 30 分钟有效 OOB 带外回调令牌', 'success')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '签发 OOB 令牌失败', 'error')
    }
  }

  const handleRefreshOob = async () => {
    if (!oobProbe) return
    const hits = await api.getOobHits(oobProbe.token).catch(() => [])
    setOobHits(hits)
  }

  const handleQuickExec = async () => {
    if (!activeSession || !quickCmd.trim()) return
    setRunningCmd(true)
    try {
      const res = await api.execChatSandbox(activeSession.id, quickCmd.trim())
      setQuickOut(`[exit=${res.exitCode} · ${res.durationMs}ms · ${res.containerName}]\n${res.output}`)
    } catch (err) {
      setQuickOut(err instanceof ApiClientError ? err.message : '沙箱执行失败')
    } finally {
      setRunningCmd(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="UNIFIED ENGAGEMENT COCKPIT"
        title="战役工作台"
        description="将对话协同、并行 DAG 编排、零 Token 确定性复测与沙箱终端收束至单一作战画布。"
        actions={
          <div className="flex items-center gap-2">
            <Button size="sm" variant="secondary" onClick={() => void loadWorkspace()} loading={loading}>
              <RefreshCw className="h-3.5 w-3.5" />
              刷新态势
            </Button>
            <Button size="sm" variant="primary" onClick={() => navigate('/chat?new=1')}>
              <Plus className="h-3.5 w-3.5" />
              新会话作战
            </Button>
          </div>
        }
      />

      {/* Top Command Bar: Context Bindings + 3-Tier Autonomy Slider */}
      <Card className="p-4">
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="space-y-2 lg:col-span-5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
              当前作战上下文
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              <select
                value={activeSessionId}
                onChange={(e) => setActiveSessionId(e.target.value)}
                className="h-9 rounded-lg border border-line bg-surface px-2.5 text-xs text-ink"
              >
                <option value="">选择对话会话…</option>
                {sessions.slice(0, 30).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.running ? '● ' : ''}
                    {s.title}
                  </option>
                ))}
              </select>
              <select
                value={activeMissionId}
                onChange={(e) => void handleSelectMission(e.target.value)}
                className="h-9 rounded-lg border border-line bg-surface px-2.5 text-xs text-ink"
              >
                <option value="">选择并行 DAG 任务…</option>
                {missions.map((m) => (
                  <option key={m.id} value={m.id}>
                    [{m.status}] {m.title}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="space-y-2 lg:col-span-7">
            <div className="flex items-center justify-between">
              <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
                自治滑块（Autonomy Slider · HOTL）
              </p>
              {activeSession && (
                <Link
                  to={`/chat?session=${encodeURIComponent(activeSession.id)}`}
                  className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
                >
                  打开全屏对话
                  <ArrowUpRight className="h-3 w-3" />
                </Link>
              )}
            </div>
            <div className="grid gap-2 sm:grid-cols-3">
              {AUTONOMY_OPTIONS.map((opt) => {
                const selected = currentAutonomy === opt.id
                return (
                  <button
                    key={opt.id}
                    type="button"
                    disabled={updatingAutonomy || !activeSession}
                    onClick={() => void handleAutonomyChange(opt.id)}
                    title={opt.hint}
                    className={cn(
                      'rounded-lg border px-2.5 py-2 text-left transition-all',
                      selected
                        ? 'border-accent bg-accent-soft text-accent-ink shadow-editorial'
                        : 'border-line bg-subtle/60 text-ink-secondary hover:border-line-strong hover:text-ink',
                    )}
                  >
                    <div className="text-xs font-semibold">{opt.label}</div>
                    <div className="mt-0.5 line-clamp-1 text-[10.5px] opacity-80">{opt.hint}</div>
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      </Card>

      {/* 4 Unified Engagement Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-line pb-2">
        {(
          [
            { value: 'steer', label: '实时纠偏与态势' },
            { value: 'dag', label: `并行 DAG 编排 (${missionGraph?.intents.length ?? 0})` },
            { value: 'findings', label: `实证漏洞与 1-Click Verify (${findings.length})` },
            { value: 'sandbox', label: '沙箱快诊与 OOB 探针' },
            { value: 'intel', label: '经验召回 · PR 灰盒 · 模型 ROI' },
          ] as const
        ).map((item) => (
          <button
            key={item.value}
            type="button"
            onClick={() => setTab(item.value)}
            className={cn(
              'rounded-lg px-3 py-1.5 text-xs font-medium transition-colors',
              tab === item.value
                ? 'bg-accent text-white shadow-editorial'
                : 'bg-subtle text-ink-secondary hover:bg-wash hover:text-ink',
            )}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'steer' && (
        <div className="grid gap-4 lg:grid-cols-12">
          <Card className="space-y-4 p-5 lg:col-span-7">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-ink">运行中实时纠偏（Live Mid-Run Steering）</h2>
                <p className="mt-0.5 text-xs text-ink-muted">
                  无需中止沙箱或丢失上下文，直接向运行中的智能体注入方向修正指令。
                </p>
              </div>
              {activeSession?.running ? (
                <Badge className="border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                  <Activity className="h-3 w-3 animate-pulse" />
                  运行中
                </Badge>
              ) : (
                <Badge>空闲</Badge>
              )}
            </div>
            <div className="flex gap-2">
              <Input
                value={steerInput}
                onChange={(e) => setSteerInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    void handleSteer()
                  }
                }}
                placeholder="例如：停止目录爆破，改用 cross_auth_matrix 对比 /api/v1/orders 的 BOLA 越权…"
              />
              <Button variant="primary" loading={steering} onClick={() => void handleSteer()}>
                <Send className="h-3.5 w-3.5" />
                实时注入
              </Button>
            </div>
            <div className="rounded-lg border border-line bg-subtle/70 p-3 text-xs text-ink-secondary">
              <p className="font-medium text-ink">P1 新执行平面原子工具已就绪（对话中可直接唤起）：</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                <li>
                  <code className="font-mono text-accent-ink">cross_auth_matrix</code>：自动联动加密凭据库执行多角色 BOLA/IDOR 权限矩阵对比（绝不回显明文凭据）。
                </li>
                <li>
                  <code className="font-mono text-accent-ink">pty_open / pty_send / pty_read / pty_close</code>：容器内持久化交互终端（原生支持 gdb / msfconsole / ssh / nc）。
                </li>
                <li>
                  <code className="font-mono text-accent-ink">IPI Guard + Output Summarizer</code>：所有外部工具输出强制 nonce 边界隔离并自动提取 nmap/ffuf 高价值信号。
                </li>
              </ul>
            </div>
          </Card>

          <Card className="space-y-3 p-5 lg:col-span-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-ink">最近扫描与作战脉搏</h2>
              <Link to="/scans" className="text-xs text-accent hover:underline">
                全部扫描 →
              </Link>
            </div>
            <div className="space-y-2">
              {scans.slice(0, 6).map((sc) => (
                <div
                  key={sc.id}
                  className="flex items-center justify-between rounded-lg border border-line bg-subtle/50 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink">{sc.target || sc.id}</p>
                    <p className="font-mono text-[10.5px] text-ink-muted">
                      {sc.goal || 'pentest'} · {sc.status}
                    </p>
                  </div>
                  <Link
                    to={`/scans?id=${encodeURIComponent(sc.id)}`}
                    className="shrink-0 text-accent hover:underline"
                  >
                    查看
                  </Link>
                </div>
              ))}
              {scans.length === 0 && (
                <p className="py-6 text-center text-xs text-ink-muted">暂无扫描记录</p>
              )}
            </div>
          </Card>
        </div>
      )}

      {tab === 'dag' && (
        <Card className="space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <GitBranch className="h-4 w-4 text-accent" />
                {missionGraph ? missionGraph.task.title : '未选择作战图任务'}
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">
                支持真实上游依赖（dependsOn）与同层多 Worker 并发调度，具备 DB 租约防冲突与崩溃自愈。
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Link to="/missions">
                <Button size="sm" variant="secondary">
                  完整作战图页
                </Button>
              </Link>
              <Button size="sm" variant="primary" loading={runningDag} disabled={!activeMissionId} onClick={() => void handleRunDag()}>
                <Play className="h-3.5 w-3.5" />
                并发执行就绪节点
              </Button>
            </div>
          </div>

          {missionGraph ? (
            <div className="space-y-4">
              <div className="grid gap-2 md:grid-cols-2">
                {missionGraph.intents.map((itn) => (
                  <div key={itn.id} className="rounded-lg border border-line bg-subtle/50 p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-ink-muted">
                        #{itn.seq} · {itn.id}
                      </span>
                      <Badge>{itn.status}</Badge>
                    </div>
                    <p className="mt-1.5 font-medium text-ink">{itn.summary}</p>
                    {itn.dependsOn && itn.dependsOn.length > 0 && (
                      <p className="mt-1 font-mono text-[10.5px] text-accent-ink">
                        前置依赖: {itn.dependsOn.join(', ')}
                      </p>
                    )}
                  </div>
                ))}
              </div>

              <div className="rounded-lg border border-line bg-surface p-3 space-y-2">
                <p className="text-xs font-semibold text-ink">新增带依赖边的行动意图</p>
                <div className="flex flex-wrap gap-2">
                  <Input
                    value={newIntentSummary}
                    onChange={(e) => setNewIntentSummary(e.target.value)}
                    placeholder="描述下一步并行验证意图…"
                    className="min-w-[240px] flex-1"
                  />
                  <Button size="sm" variant="accent" onClick={() => void handleAddDagIntent()}>
                    <Plus className="h-3.5 w-3.5" />
                    加入 DAG
                  </Button>
                </div>
                {missionGraph.intents.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] text-ink-muted">
                    <span>选择前置依赖：</span>
                    {missionGraph.intents.map((itn) => {
                      const checked = newIntentDeps.includes(itn.id)
                      return (
                        <button
                          key={itn.id}
                          type="button"
                          onClick={() =>
                            setNewIntentDeps((prev) =>
                              checked ? prev.filter((x) => x !== itn.id) : [...prev, itn.id],
                            )
                          }
                          className={cn(
                            'rounded-md border px-2 py-0.5 font-mono text-[10.5px]',
                            checked
                              ? 'border-accent bg-accent-soft text-accent-ink'
                              : 'border-line bg-subtle text-ink-secondary',
                          )}
                        >
                          #{itn.seq} {itn.summary.slice(0, 18)}
                        </button>
                      )
                    })}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <p className="py-8 text-center text-xs text-ink-muted">
              尚无作战图任务，可前往 <Link to="/missions" className="text-accent underline">作战编排图</Link> 新建。
            </p>
          )}
        </Card>
      )}

      {tab === 'findings' && (
        <Card className="space-y-4 p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <ShieldAlert className="h-4 w-4 text-accent" />
                实证漏洞与零 Token 一键复测（1-Click Verify）
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">
                对附带 ProofBundle 的漏洞直接执行代码级 HTTP/双身份/OOB 复测，0 LLM Token 消耗，通过即签发服务端 HMAC 签章。
              </p>
            </div>
            <Link to="/findings" className="text-xs font-medium text-accent hover:underline">
              进入完整漏洞库 →
            </Link>
          </div>

          {lastProofResult && (
            <div className="rounded-lg border border-accent/30 bg-accent-soft/40 p-3 text-xs">
              <div className="flex items-center justify-between font-medium text-ink">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-accent" />
                  最近复测：{lastProofResult.findingId} · {lastProofResult.passed ? '复现通过 (Verified)' : '未复现'}
                </span>
                <span className="font-mono text-[11px] text-ink-muted">
                  0 Token · {lastProofResult.durationMs}ms
                </span>
              </div>
              <p className="mt-1 text-ink-secondary">{lastProofResult.summary}</p>
              {lastProofResult.attestationSig && (
                <p className="mt-1 font-mono text-[10.5px] text-emerald-700 dark:text-emerald-300">
                  签章: {lastProofResult.attestationSig.slice(0, 36)}…
                </p>
              )}
            </div>
          )}

          <div className="space-y-2">
            {findings.slice(0, 12).map((f) => (
              <div
                key={f.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-subtle/50 px-3 py-2.5 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge className={SEVERITY_META[f.severity]?.badge}>
                      {SEVERITY_META[f.severity]?.label}
                    </Badge>
                    <Badge className={FINDING_STATUS_META[f.status]?.badge}>
                      {FINDING_STATUS_META[f.status]?.label}
                    </Badge>
                    <span className="truncate font-medium text-ink">{f.title}</span>
                  </div>
                  <p className="mt-0.5 truncate font-mono text-[10.5px] text-ink-muted">{f.target}</p>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    size="sm"
                    variant="accent"
                    loading={verifyingId === f.id}
                    onClick={() => void handleVerifyProof(f.id)}
                  >
                    <Zap className="h-3 w-3" />
                    1-Click Verify
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => navigate(`/findings?id=${encodeURIComponent(f.id)}`)}>
                    详情
                  </Button>
                </div>
              </div>
            ))}
            {findings.length === 0 && (
              <p className="py-8 text-center text-xs text-ink-muted">暂无漏洞记录</p>
            )}
          </div>
        </Card>
      )}

      {tab === 'sandbox' && (
        <div className="grid gap-4 lg:grid-cols-12">
          <Card className="space-y-3 p-5 lg:col-span-7">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Terminal className="h-4 w-4 text-accent" />
              沙箱受限快捷终端（受 Scope Guard 与出站防火墙保护）
            </h2>
            <div className="flex gap-2">
              <Input
                value={quickCmd}
                onChange={(e) => setQuickCmd(e.target.value)}
                placeholder="输入容器内诊断命令…"
                className="font-mono text-xs"
              />
              <Button size="sm" variant="primary" loading={runningCmd} disabled={!activeSession} onClick={() => void handleQuickExec()}>
                执行
              </Button>
            </div>
            <pre className="max-h-72 overflow-auto rounded-lg border border-line bg-subtle p-3 font-mono text-[11px] text-ink">
              {quickOut || '选择上方对话会话并输入命令，即可在对应隔离容器内执行诊断。'}
            </pre>
          </Card>

          <Card className="space-y-3 p-5 lg:col-span-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
                <Radio className="h-4 w-4 text-accent" />
                OOB 带外回调探针（SSRF / Blind RCE 实证）
              </h2>
              <Button size="sm" variant="secondary" onClick={() => void handleMintOob()}>
                <Crosshair className="h-3.5 w-3.5" />
                签发探针
              </Button>
            </div>
            {oobProbe ? (
              <div className="space-y-2 text-xs">
                <div className="rounded-lg border border-line bg-subtle p-2.5 font-mono text-[11px]">
                  <div className="text-ink-muted">回调路径：</div>
                  <div className="mt-0.5 break-all text-accent-ink">{oobProbe.callbackPath}</div>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-ink-muted">已收到回连：{oobHits.length} 次</span>
                  <Button size="sm" variant="secondary" onClick={() => void handleRefreshOob()}>
                    <RefreshCw className="h-3 w-3" />
                    刷新命中
                  </Button>
                </div>
                {oobHits.map((h) => (
                  <div key={h.id} className="rounded border border-emerald-300/60 bg-emerald-50/50 p-2 font-mono text-[10.5px] dark:border-emerald-800 dark:bg-emerald-950/40">
                    [{h.method}] {h.sourceIp} → {h.path}
                  </div>
                ))}
              </div>
            ) : (
              <p className="py-6 text-xs text-ink-muted">
                点击「签发探针」生成带硬 TTL 的唯一带外回调地址，可供 SSRF/XXE/Blind RCE 确定性验证与 ProofBundle 使用。
              </p>
            )}
            <div className="border-t border-line pt-2 text-[11px] text-ink-muted">
              <span className="inline-flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                所有回调令牌自动过期销毁，回调头自动脱敏。
              </span>
            </div>
          </Card>
        </div>
      )}

      {tab === 'intel' && (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-12">
            {/* AttackPlaybook Recall */}
            <Card className="space-y-3 p-5 lg:col-span-6">
              <div>
                <h2 className="text-sm font-semibold text-ink">
                  脱敏攻防经验库检索（AttackPlaybook Flywheel）
                </h2>
                <p className="mt-0.5 text-xs text-ink-muted">
                  按技术栈、CWE 与症状混合召回历史实证方法卡（所有客户域名/Token/Flag 均已确定性脱敏）。
                </p>
              </div>
              <div className="flex gap-2">
                <Input
                  value={playbookQuery}
                  onChange={(e) => setPlaybookQuery(e.target.value)}
                  placeholder="输入关键词，如 GraphQL IDOR / FastAPI SQLi / CWE-918…"
                  className="text-xs"
                />
                <Button size="sm" variant="primary" loading={recallingPb} onClick={() => void handleRecallPlaybooks()}>
                  召回
                </Button>
              </div>
              {playbookRecall ? (
                playbookRecall.hits.length > 0 ? (
                  <div className="space-y-2">
                    {playbookRecall.hits.map((h) => (
                      <div key={h.playbook.id} className="rounded-lg border border-line bg-subtle/40 p-3 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-ink">{h.playbook.title}</span>
                          <Badge className="border-accent/30 bg-accent-soft text-accent-ink">
                            score {h.score.toFixed(2)} · {h.playbook.domain}
                          </Badge>
                        </div>
                        <p className="mt-1 line-clamp-3 whitespace-pre-wrap text-[11px] text-ink-secondary">
                          {h.playbook.stepsMd}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="py-4 text-center text-xs text-ink-muted">
                    暂无匹配经验卡，可在「漏洞中心」详情抽屉点击「沉淀 Playbook」积累经验。
                  </p>
                )
              ) : (
                <p className="py-4 text-xs text-ink-muted">
                  外部 IDE（Cursor / Claude Code / VS Code）也可通过 <code className="font-mono">POST /api/v1/mcp</code> 双向调用本经验库。
                </p>
              )}
            </Card>

            {/* Model ROI */}
            <Card className="space-y-3 p-5 lg:col-span-6">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-ink">
                    模型成本效能（$/Verified-Finding · 近 30 天）
                  </h2>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    基于 PostgreSQL <code className="font-mono">llm_traces</code> 统计调用量、缓存命中率与单位实证漏洞成本。
                  </p>
                </div>
                <Badge>
                  总计 ${modelRoi?.totalCostUsd.toFixed(4) ?? '0.0000'}
                </Badge>
              </div>
              {modelRoi && modelRoi.models.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-line text-[11px] text-ink-muted">
                        <th className="py-1.5 pr-2">模型</th>
                        <th className="py-1.5 pr-2">调用</th>
                        <th className="py-1.5 pr-2">缓存命中</th>
                        <th className="py-1.5 pr-2">成本 (USD)</th>
                        <th className="py-1.5">$/实证漏洞</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line font-mono text-[11px]">
                      {modelRoi.models.map((m) => (
                        <tr key={`${m.providerName}-${m.modelName}`}>
                          <td className="py-1.5 pr-2 font-sans font-medium text-ink">{m.modelName}</td>
                          <td className="py-1.5 pr-2">{m.totalCalls}</td>
                          <td className="py-1.5 pr-2">{Math.round(m.cacheHitRatio * 100)}%</td>
                          <td className="py-1.5 pr-2">${m.totalCostUsd.toFixed(4)}</td>
                          <td className="py-1.5">
                            {m.usdPerVerifiedFinding != null ? `$${m.usdPerVerifiedFinding.toFixed(3)}` : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="py-6 text-center text-xs text-ink-muted">
                  近 30 天暂无模型轨迹记录，发起扫描或对话后将自动累计 ROI 指标。
                </p>
              )}
            </Card>
          </div>

          {/* PR Diff Incremental Gray-Box Micro-Pentest */}
          <Card className="space-y-3 p-5">
            <div>
              <h2 className="text-sm font-semibold text-ink">
                PR Diff 增量灰盒微渗透分析（GitHub / GitLab Unified Diff）
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">
                粘贴代码变更 Diff，自动识别新增/变更路由、鉴权逻辑移除与高危 Sink（SQLi / RCE / SSRF / XSS），一键转化为并行 DAG 作战任务。
              </p>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <Input
                value={prTitle}
                onChange={(e) => setPrTitle(e.target.value)}
                placeholder="PR 标题（例如 PR #402 订单导出优化）"
                className="text-xs"
              />
              <Input
                value={prBaseUrl}
                onChange={(e) => setPrBaseUrl(e.target.value)}
                placeholder="目标预发环境 URL（可选，如 https://staging.example.com）"
                className="text-xs"
              />
            </div>
            <Textarea
              rows={5}
              value={prDiffText}
              onChange={(e) => setPrDiffText(e.target.value)}
              placeholder="粘贴 git diff 输出（+++ b/app/router.py ...）"
              className="font-mono text-xs"
            />
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" loading={analyzingPr} onClick={() => void handleAnalyzePrDiff(false)}>
                仅分析攻击面
              </Button>
              <Button size="sm" variant="accent" loading={analyzingPr} onClick={() => void handleAnalyzePrDiff(true)}>
                <Plus className="h-3.5 w-3.5" />
                分析并一键生成并行 DAG 任务
              </Button>
            </div>
            {prResult && (
              <div className="space-y-2 rounded-lg border border-line bg-subtle/40 p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink">{prResult.summary}</span>
                  <Badge className={prResult.riskLevel === 'critical' || prResult.riskLevel === 'high' ? 'border-accent/30 bg-accent-soft text-accent-ink' : undefined}>
                    {prResult.riskLevel.toUpperCase()} · {prResult.riskScore}/10
                  </Badge>
                </div>
                <div className="grid gap-2 md:grid-cols-3">
                  {prResult.planSteps.map((s) => (
                    <div key={s.id} className="rounded border border-line bg-surface p-2.5">
                      <p className="font-medium text-ink">{s.title}</p>
                      <p className="mt-1 text-[11px] text-ink-secondary">{s.rationale}</p>
                      <p className="mt-1 font-mono text-[10.5px] text-accent-ink">
                        工具: {s.tools.join(', ')}
                      </p>
                    </div>
                  ))}
                </div>
                {prResult.createdTaskId && (
                  <p className="font-mono text-[11px] text-emerald-700 dark:text-emerald-300">
                    已落盘作战任务：{prResult.createdTaskId}（可切至「并行 DAG 编排」页签立即并发执行）
                  </p>
                )}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  )
}
