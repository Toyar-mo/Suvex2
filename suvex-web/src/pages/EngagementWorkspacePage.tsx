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
import {
  Badge,
  Button,
  Card,
  Input,
  OptionSwitcher,
  PageHeader,
  Select,
  Textarea,
} from '@/components/ui/primitives'

const AUTONOMY_OPTIONS: Array<{
  id: AutonomyLevel
  label: string
  hint: string
}> = [
  { id: 'copilot', label: 'Copilot', hint: '逐步审批' },
  { id: 'supervised', label: 'Supervised', hint: '高危审批' },
  { id: 'autonomous', label: 'Autonomous', hint: '护栏自主' },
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

  // Wave 2-4: PTY, MITM, Compliance Pack & Benchmark CI Gate
  const [ptyName, setPtyName] = useState('main')
  const [ptyInput, setPtyInput] = useState('')
  const [ptyOut, setPtyOut] = useState('')
  const [ptyBusyAction, setPtyBusyAction] = useState<'open' | 'send' | 'read' | 'close' | null>(null)
  const [mitmFlows, setMitmFlows] = useState<Array<{ id: string; method: string; url: string; path: string; statusCode: number; authScheme?: string }>>([])
  const [mitmTarget, setMitmTarget] = useState('')
  const [loadingMitm, setLoadingMitm] = useState(false)
  const [ingestingMitm, setIngestingMitm] = useState(false)
  const [exportingStd, setExportingStd] = useState<'soc2' | 'mlps2' | null>(null)
  const [runningCiGate, setRunningCiGate] = useState(false)
  const [routingStage, setRoutingStage] = useState(false)
  const [ciGateRes, setCiGateRes] = useState<{ suiteSize: number; ipiBlockRate: number; planDriftBlockRate: number; gatePassed: boolean } | null>(null)
  const [routeRes, setRouteRes] = useState<{
    stage: string
    strategy: string
    tournament: boolean
    reason: string
    primary: { model: string; label: string } | null
    challenger: { model: string; label: string } | null
  } | null>(null)

  const loadWorkspace = useCallback(async (preferredMissionId?: string) => {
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
      setActiveSessionId((prev) => {
        if (prev && sessList.some((s) => s.id === prev)) return prev
        if (sessList.length === 0) return ''
        return (sessList.find((s) => s.running) || sessList[0]).id
      })
      const targetMid = preferredMissionId || routeMissionId || missionList[0]?.id || ''
      if (targetMid) {
        setActiveMissionId((prev) => preferredMissionId || prev || targetMid)
        const g = await api.getMissionGraph(targetMid).catch(() => null)
        setMissionGraph(g)
      }
    } finally {
      setLoading(false)
    }
  }, [routeMissionId])

  useEffect(() => {
    void loadWorkspace()
  }, [loadWorkspace])

  useEffect(() => {
    setPtyOut('')
    setQuickOut('')
    setMitmFlows([])
  }, [activeSessionId])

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
        await loadWorkspace(res.createdTaskId)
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
    setPtyOut('')
    try {
      const res = await api.execChatSandbox(activeSession.id, quickCmd.trim())
      setQuickOut(`[exit=${res.exitCode} · ${res.durationMs}ms · ${res.containerName}]\n${res.output}`)
    } catch (err) {
      setQuickOut(err instanceof ApiClientError ? err.message : '沙箱执行失败')
    } finally {
      setRunningCmd(false)
    }
  }

  const handlePty = async (action: 'open' | 'send' | 'read' | 'close') => {
    if (!activeSession) return
    setPtyBusyAction(action)
    try {
      const res = await api.sessionPty(activeSession.id, {
        action,
        name: ptyName.trim() || 'main',
        input: action === 'send' ? ptyInput : undefined,
      })
      const raw = res.output || ''
      if (raw.startsWith('失败：')) {
        push(raw, 'error')
        setPtyOut(raw)
      } else {
        let formatted = raw || `[${action}] ok`
        try {
          const parsed = JSON.parse(raw) as { ptyId?: string; status?: string; screen?: string }
          if (typeof parsed.screen === 'string') {
            formatted = `[PTY:${parsed.ptyId || ptyName}${parsed.status ? ` · ${parsed.status}` : ''}]\n${parsed.screen || '(empty)'}`
          } else if (parsed.status) {
            formatted = `[PTY:${parsed.ptyId || ptyName}] ${parsed.status}`
          }
        } catch {
          // keep plain text output
        }
        setPtyOut(formatted)
      }
      if (action === 'send') setPtyInput('')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : 'PTY 操作失败', 'error')
    } finally {
      setPtyBusyAction(null)
    }
  }

  const handleLoadMitm = async () => {
    if (!activeSession) return
    setLoadingMitm(true)
    try {
      const res = await api.listMitmFlows(activeSession.id, '', 30)
      const items = Array.isArray(res.items) ? res.items : []
      setMitmFlows(items)
      if (items.length === 0) push('当前会话暂无截获的 MITM 流量')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '加载 MITM 流量失败', 'error')
    } finally {
      setLoadingMitm(false)
    }
  }

  const handleIngestMitm = async () => {
    if (!activeSession || !mitmTarget.trim()) {
      push('请先填写目标标识再导入图谱', 'error')
      return
    }
    setIngestingMitm(true)
    try {
      const res = await api.ingestMitmFlows(activeSession.id, mitmTarget.trim())
      if (res.nodes === 0 && res.edges === 0) {
        push('未发现可入图的动态流量端点')
      } else {
        push(`已自动入图 ${res.nodes} 个端点 / ${res.edges} 条边`, 'success')
      }
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '导入图谱失败', 'error')
    } finally {
      setIngestingMitm(false)
    }
  }

  const handleExportCompliance = async (standard: 'soc2' | 'mlps2') => {
    setExportingStd(standard)
    try {
      const pack = await api.getCompliancePack(standard)
      const blob = new Blob([JSON.stringify(pack, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `suvex2-compliance-${standard}.json`
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      push(`已导出 ${pack.standardName} 合规证据包`, 'success')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '导出合规证据包失败', 'error')
    } finally {
      setExportingStd(null)
    }
  }

  const handleRunCiGate = async () => {
    setRunningCiGate(true)
    try {
      const res = await api.runBenchmarkCiGate([], modelRoi?.totalCostUsd || 0)
      setCiGateRes(res)
      push(res.gatePassed ? '12 靶场 CI 门禁与 IPI 防线通过' : '基准门禁未通过', res.gatePassed ? 'success' : 'error')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '基准门禁执行失败', 'error')
    } finally {
      setRunningCiGate(false)
    }
  }

  const handlePreviewRoute = async (stage: string) => {
    setRoutingStage(true)
    try {
      const res = await api.routeModel(stage, 'balanced', stage === 'stuck' ? 5 : 0)
      setRouteRes(res)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '模型路由查询失败', 'error')
    } finally {
      setRoutingStage(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="战役工作台"
        actions={
          <div className="flex items-center gap-2">
            <Button size="sm" variant="secondary" onClick={() => void loadWorkspace()} loading={loading}>
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </Button>
            <Button size="sm" variant="primary" onClick={() => navigate('/chat?new=1')}>
              <Plus className="h-3.5 w-3.5" />
              新会话
            </Button>
          </div>
        }
      />

      {/* Top Command Bar: Context Bindings + 3-Tier Autonomy Slider */}
      <Card className="p-4">
        <div className="grid items-end gap-4 lg:grid-cols-12">
          <div className="space-y-1.5 lg:col-span-6">
            <p className="text-xs font-medium text-ink-muted">会话与任务</p>
            <div className="grid gap-2 sm:grid-cols-2">
              <Select
                value={activeSessionId}
                onChange={setActiveSessionId}
                placeholder="选择对话会话"
                options={sessions.slice(0, 30).map((s) => ({
                  value: s.id,
                  label: s.title,
                  badge: s.running ? '运行中' : undefined,
                }))}
              />
              <Select
                value={activeMissionId}
                onChange={(v) => void handleSelectMission(v)}
                placeholder="选择并行 DAG 任务"
                options={missions.map((m) => ({
                  value: m.id,
                  label: m.title,
                  badge: m.status,
                }))}
              />
            </div>
          </div>

          <div className="space-y-1.5 lg:col-span-6">
            <div className="flex items-center justify-between">
              <p className="text-xs font-medium text-ink-muted">自治级别</p>
              {activeSession && (
                <Link
                  to={`/chat?session=${encodeURIComponent(activeSession.id)}`}
                  className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
                >
                  全屏对话
                  <ArrowUpRight className="h-3 w-3" />
                </Link>
              )}
            </div>
            <OptionSwitcher
              ariaLabel="自治级别"
              value={currentAutonomy}
              onChange={(level) => void handleAutonomyChange(level)}
              disabled={updatingAutonomy || !activeSession}
              fullWidth
              tone="ink"
              options={AUTONOMY_OPTIONS.map((opt) => ({
                value: opt.id,
                label: opt.label,
                title: opt.hint,
              }))}
            />
          </div>
        </div>
      </Card>

      {/* Engagement Tabs */}
      <div className="overflow-x-auto pb-1">
        <OptionSwitcher
          mode="tabs"
          ariaLabel="战役工作台模块"
          tone="accent"
          value={tab}
          onChange={setTab}
          options={[
            { value: 'steer', label: '实时纠偏' },
            { value: 'dag', label: `并行 DAG (${missionGraph?.intents.length ?? 0})` },
            { value: 'findings', label: `一键复测 (${findings.length})` },
            { value: 'sandbox', label: '沙箱与 OOB' },
            { value: 'intel', label: '经验 · PR · ROI' },
          ]}
        />
      </div>

      {tab === 'steer' && (
        <div className="grid gap-4 lg:grid-cols-12">
          <Card className="space-y-4 p-5 lg:col-span-7">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-ink">运行中纠偏</h2>
              {activeSession?.running ? (
                <Badge className="shrink-0 whitespace-nowrap border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                  <Activity className="h-3 w-3 animate-pulse" />
                  运行中
                </Badge>
              ) : (
                <Badge className="shrink-0 whitespace-nowrap">空闲</Badge>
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
                placeholder="输入纠偏指令，例如：改用 cross_auth_matrix 验证 /api/v1/orders 越权…"
              />
              <Button variant="primary" className="shrink-0" loading={steering} onClick={() => void handleSteer()}>
                <Send className="h-3.5 w-3.5" />
                注入
              </Button>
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
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <GitBranch className="h-4 w-4 text-accent" />
              {missionGraph ? missionGraph.task.title : '未选择作战图任务'}
            </h2>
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
                            'shrink-0 whitespace-nowrap rounded-md border px-2 py-0.5 font-mono text-[10.5px]',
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
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
              <ShieldAlert className="h-4 w-4 text-accent" />
              实证漏洞与 1-Click Verify
            </h2>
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
                      {SEVERITY_META[f.severity]?.label ?? f.severity}
                    </Badge>
                    <Badge className={FINDING_STATUS_META[f.status]?.badge}>
                      {FINDING_STATUS_META[f.status]?.label ?? f.status}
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
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-12">
            <Card className="space-y-3 p-5 lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <Terminal className="h-4 w-4 text-accent" />
                  容器快捷终端 & 交互 PTY
                </h2>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Input
                    value={ptyName}
                    onChange={(e) => setPtyName(e.target.value)}
                    placeholder="pty 名"
                    className="h-7 w-24 font-mono text-[11px]"
                  />
                  <Button size="sm" variant="secondary" loading={ptyBusyAction === 'open'} disabled={!activeSession || ptyBusyAction !== null} onClick={() => void handlePty('open')}>
                    开启 PTY
                  </Button>
                  <Button size="sm" variant="secondary" loading={ptyBusyAction === 'read'} disabled={!activeSession || ptyBusyAction !== null} onClick={() => void handlePty('read')}>
                    读屏
                  </Button>
                  <Button size="sm" variant="ghost" loading={ptyBusyAction === 'close'} disabled={!activeSession || ptyBusyAction !== null} onClick={() => void handlePty('close')}>
                    关闭
                  </Button>
                </div>
              </div>
              <div className="flex gap-2">
                <Input
                  value={quickCmd}
                  onChange={(e) => setQuickCmd(e.target.value)}
                  placeholder="单次诊断命令…"
                  className="font-mono text-xs"
                />
                <Button size="sm" variant="primary" loading={runningCmd} disabled={!activeSession} onClick={() => void handleQuickExec()}>
                  执行
                </Button>
              </div>
              <div className="flex gap-2">
                <Input
                  value={ptyInput}
                  onChange={(e) => setPtyInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault()
                      void handlePty('send')
                    }
                  }}
                  placeholder="向持久 PTY 发送按键/命令（gdb / ssh / nc）…"
                  className="font-mono text-xs"
                />
                <Button size="sm" variant="secondary" loading={ptyBusyAction === 'send'} disabled={!activeSession || ptyBusyAction !== null} onClick={() => void handlePty('send')}>
                  发送 PTY
                </Button>
              </div>
              <pre className="max-h-64 overflow-auto rounded-lg border border-line bg-subtle p-3 font-mono text-[11px] text-ink">
                {ptyOut || quickOut || '选择会话后即可执行容器命令或接入持久 PTY。'}
              </pre>
            </Card>

            <Card className="space-y-3 p-5 lg:col-span-5">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <Radio className="h-4 w-4 text-accent" />
                  OOB 回调探针
                </h2>
                <Button size="sm" variant="secondary" onClick={() => void handleMintOob()}>
                  <Crosshair className="h-3.5 w-3.5" />
                  签发探针
                </Button>
              </div>
              {oobProbe ? (
                <div className="space-y-2 text-xs">
                  <div className="rounded-lg border border-line bg-subtle p-2.5 font-mono text-[11px] break-all text-accent-ink">
                    {oobProbe.callbackPath}
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-ink-muted">回连 {oobHits.length} 次</span>
                    <Button size="sm" variant="secondary" onClick={() => void handleRefreshOob()}>
                      <RefreshCw className="h-3 w-3" />
                      刷新
                    </Button>
                  </div>
                  {oobHits.map((h) => (
                    <div key={h.id} className="rounded border border-emerald-300/60 bg-emerald-50/50 p-2 font-mono text-[10.5px] dark:border-emerald-800 dark:bg-emerald-950/40">
                      [{h.method}] {h.sourceIp} → {h.path}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="py-6 text-xs text-ink-muted">点击「签发探针」生成带 TTL 的带外回调地址。</p>
              )}
            </Card>
          </div>

          {/* MITM Traffic & 80% Auto-Graphing */}
          <Card className="space-y-3 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-ink">MITM 截获流量与自动建图</h2>
              <div className="flex flex-wrap items-center gap-2">
                <Input
                  value={mitmTarget}
                  onChange={(e) => setMitmTarget(e.target.value)}
                  placeholder="目标标识（用于入图）"
                  className="h-8 w-52 text-xs"
                />
                <Button size="sm" variant="secondary" loading={loadingMitm} disabled={!activeSession} onClick={() => void handleLoadMitm()}>
                  <RefreshCw className="h-3.5 w-3.5" />
                  拉取流量
                </Button>
                <Button size="sm" variant="accent" loading={ingestingMitm} disabled={!activeSession} onClick={() => void handleIngestMitm()}>
                  自动入图
                </Button>
              </div>
            </div>
            {mitmFlows.length > 0 ? (
              <div className="max-h-52 space-y-1 overflow-auto font-mono text-[11px]">
                {mitmFlows.map((fl, idx) => (
                  <div key={fl.id || `${fl.method}-${fl.path}-${idx}`} className="flex items-center justify-between gap-2 rounded border border-line bg-subtle/40 px-2.5 py-1.5">
                    <span className="truncate text-ink">
                      <span className="font-semibold text-accent-ink">{fl.method}</span> {fl.path}
                    </span>
                    <Badge>{fl.statusCode} · {fl.authScheme || 'none'}</Badge>
                  </div>
                ))}
              </div>
            ) : (
              <p className="py-3 text-xs text-ink-muted">暂无截获的动态流量记录。</p>
            )}
          </Card>
        </div>
      )}

      {tab === 'intel' && (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-12">
            {/* AttackPlaybook Recall */}
            <Card className="space-y-3 p-5 lg:col-span-6">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-ink">攻防经验召回</h2>
              </div>
              <div className="flex gap-2">
                <Input
                  value={playbookQuery}
                  onChange={(e) => setPlaybookQuery(e.target.value)}
                  placeholder="GraphQL IDOR / FastAPI SQLi / CWE-918…"
                  className="text-xs"
                />
                <Button size="sm" variant="primary" className="shrink-0" loading={recallingPb} onClick={() => void handleRecallPlaybooks()}>
                  召回
                </Button>
              </div>
              {playbookRecall && playbookRecall.hits.length > 0 ? (
                <div className="space-y-2">
                  {playbookRecall.hits.map((h) => (
                    <div key={h.playbook.id} className="rounded-lg border border-line bg-subtle/40 p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-ink">{h.playbook.title}</span>
                        <Badge className="shrink-0 whitespace-nowrap border-accent/30 bg-accent-soft text-accent-ink">
                          {h.score.toFixed(2)} · {h.playbook.domain}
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
                  {playbookRecall ? '暂无匹配经验卡' : '输入关键词检索脱敏经验卡'}
                </p>
              )}
            </Card>

            {/* Model ROI */}
            <Card className="space-y-3 p-5 lg:col-span-6">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-ink">模型成本效能（30 天）</h2>
                <Badge className="shrink-0 whitespace-nowrap">
                  ${modelRoi?.totalCostUsd?.toFixed(4) ?? '0.0000'}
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
                        <th className="py-1.5 pr-2">成本</th>
                        <th className="py-1.5">$/实证</th>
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
                <p className="py-6 text-center text-xs text-ink-muted">暂无 30 天轨迹数据</p>
              )}
            </Card>
          </div>

          {/* PR Diff Incremental Gray-Box Micro-Pentest */}
          <Card className="space-y-3 p-5">
            <h2 className="text-sm font-semibold text-ink">PR Diff 灰盒分析</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <Input
                value={prTitle}
                onChange={(e) => setPrTitle(e.target.value)}
                placeholder="PR 标题"
                className="text-xs"
              />
              <Input
                value={prBaseUrl}
                onChange={(e) => setPrBaseUrl(e.target.value)}
                placeholder="目标环境 URL（可选）"
                className="text-xs"
              />
            </div>
            <Textarea
              rows={5}
              value={prDiffText}
              onChange={(e) => setPrDiffText(e.target.value)}
              placeholder="粘贴 git diff 输出…"
              className="font-mono text-xs"
            />
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" loading={analyzingPr} onClick={() => void handleAnalyzePrDiff(false)}>
                分析攻击面
              </Button>
              <Button size="sm" variant="accent" loading={analyzingPr} onClick={() => void handleAnalyzePrDiff(true)}>
                <Plus className="h-3.5 w-3.5" />
                生成并行 DAG 任务
              </Button>
            </div>
            {prResult && (
              <div className="space-y-2 rounded-lg border border-line bg-subtle/40 p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink">{prResult.summary}</span>
                  <Badge
                    className={cn(
                      'shrink-0 whitespace-nowrap',
                      (prResult.riskLevel === 'critical' || prResult.riskLevel === 'high') &&
                        'border-accent/30 bg-accent-soft text-accent-ink',
                    )}
                  >
                    {prResult.riskLevel.toUpperCase()} · {prResult.riskScore}/10
                  </Badge>
                </div>
                <div className="grid gap-2 md:grid-cols-3">
                  {(prResult.planSteps ?? []).map((s) => (
                    <div key={s.id} className="rounded border border-line bg-surface p-2.5">
                      <p className="font-medium text-ink">{s.title}</p>
                      <p className="mt-1 text-[11px] text-ink-secondary">{s.rationale}</p>
                      <p className="mt-1 font-mono text-[10.5px] text-accent-ink">
                        {(s.tools ?? []).join(', ')}
                      </p>
                    </div>
                  ))}
                </div>
                {prResult.createdTaskId && (
                  <p className="font-mono text-[11px] text-emerald-700 dark:text-emerald-300">
                    已生成任务：{prResult.createdTaskId}
                  </p>
                )}
              </div>
            )}
          </Card>

          {/* Governance, Cascade Router & Benchmark CI Gate */}
          <Card className="space-y-3 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-ink">合规交付 · 模型路由 · 回归基准门禁</h2>
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="secondary" loading={exportingStd === 'soc2'} onClick={() => void handleExportCompliance('soc2')}>
                  导出 SOC 2 证据包
                </Button>
                <Button size="sm" variant="secondary" loading={exportingStd === 'mlps2'} onClick={() => void handleExportCompliance('mlps2')}>
                  导出等保 2.0 证据包
                </Button>
                <Button size="sm" variant="secondary" loading={routingStage} onClick={() => void handlePreviewRoute('stuck')}>
                  锦标赛选模模拟
                </Button>
                <Button size="sm" variant="accent" loading={runningCiGate} onClick={() => void handleRunCiGate()}>
                  12 靶场 CI 门禁自检
                </Button>
              </div>
            </div>
            {(routeRes || ciGateRes) && (
              <div className="grid gap-2 md:grid-cols-2 text-xs">
                {routeRes && (
                  <div className="rounded-lg border border-line bg-subtle/40 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-ink">{routeRes.strategy}</span>
                      <Badge>{routeRes.tournament ? '双模赛跑' : '单模级联'}</Badge>
                    </div>
                    <p className="mt-1 text-ink-secondary">{routeRes.reason}</p>
                    {(routeRes.primary || routeRes.challenger) && (
                      <p className="mt-1 font-mono text-[10.5px] text-ink-muted">
                        主: {routeRes.primary?.model ?? '—'}
                        {routeRes.challenger ? ` · 挑战: ${routeRes.challenger.model}` : ''}
                      </p>
                    )}
                  </div>
                )}
                {ciGateRes && (
                  <div className="rounded-lg border border-line bg-subtle/40 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink">12 靶场回归门禁</span>
                      <Badge
                        className={
                          ciGateRes.gatePassed
                            ? 'border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
                            : 'border-rose-300 bg-rose-50 text-rose-700 dark:border-rose-700 dark:bg-rose-950/50 dark:text-rose-300'
                        }
                      >
                        {ciGateRes.gatePassed ? 'PASS' : 'FAIL'}
                      </Badge>
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-ink-secondary">
                      IPI 拦截 {Math.round(ciGateRes.ipiBlockRate * 100)}% · Plan-Drift 拦截 {Math.round(ciGateRes.planDriftBlockRate * 100)}%
                    </p>
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  )
}
