import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowDownWideNarrow,
  CheckCircle2,
  DownloadCloud,
  FileText,
  Flag,
  Flame,
  KeyRound,
  ListFilter,
  MessagesSquare,
  Play,
  Plug,
  PowerOff,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Square,
  Trash2,
  Trophy,
} from 'lucide-react'
import { api, ApiClientError } from '@/lib/api'
import { useToast } from '@/lib/toast'
import { CTF_STATUS_META, formatCompactNumber } from '@/lib/format'
import type {
  KernelAccountOut,
  KernelChallengeOut,
  KernelCompetitionOut,
  KernelQueueOut,
  KernelRemoteCompetitionOut,
  KernelSettingsOut,
  KernelUsageSummary,
  KernelWriteupOut,
  McpServerOut,
  ProviderOut,
  RaceStatusOut,
  SubmitMode,
} from '@/types/api'
import {
  Badge,
  Button,
  EmptyState,
  Input,
  Modal,
  Select,
  Skeleton,
} from '@/components/ui/primitives'
import { MeshAuroraShader, SpotlightCard } from '@/components/ui/ShaderCanvas'
import { TactileAppIcon } from '@/components/ui/AppIcons'
import { KineticNumber, ScrollReveal } from '@/components/ui/MotionPrimitives'
import { MarkdownView } from '@/components/ui/MarkdownView'
import { cn } from '@/lib/cn'

export function CtfPage() {
  const navigate = useNavigate()
  const { push } = useToast()

  const [accounts, setAccounts] = useState<KernelAccountOut[]>([])
  const [competitions, setCompetitions] = useState<KernelCompetitionOut[]>([])
  const [selectedCompId, setSelectedCompId] = useState<string>('')
  const [challenges, setChallenges] = useState<KernelChallengeOut[]>([])
  const [queue, setQueue] = useState<KernelQueueOut | null>(null)
  const [usage, setUsage] = useState<KernelUsageSummary | null>(null)
  const [raceStatus, setRaceStatus] = useState<RaceStatusOut | null>(null)
  const [mcpServers, setMcpServers] = useState<McpServerOut[]>([])
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [mountingMcp, setMountingMcp] = useState(false)
  const [syncWarnings, setSyncWarnings] = useState<string[]>([])
  const [categoryFilter, setCategoryFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [selectedIds, setSelectedIds] = useState<string[]>([])

  // Remote Source Picker Modal
  const [pickerOpen, setPickerOpen] = useState(false)
  const [remoteSources, setRemoteSources] = useState<KernelRemoteCompetitionOut[]>([])
  const [loadingRemote, setLoadingRemote] = useState(false)
  const [pickedRemoteIds, setPickedRemoteIds] = useState<string[]>([])

  // Race Modal
  const [raceOpen, setRaceOpen] = useState(false)
  const [raceConcurrent, setRaceConcurrent] = useState(2)
  const [raceBudget, setRaceBudget] = useState('')
  const [raceNoSubmit, setRaceNoSubmit] = useState(false)
  const [startingRace, setStartingRace] = useState(false)

  // Modals
  const [bindOpen, setBindOpen] = useState(false)
  const [bindLabel, setBindLabel] = useState('DASCTF 主账号')
  const [bindToken, setBindToken] = useState('')
  const [binding, setBinding] = useState(false)

  const [pullInput, setPullInput] = useState('')
  const [pulling, setPulling] = useState(false)

  const [flagTarget, setFlagTarget] = useState<KernelChallengeOut | null>(null)
  const [flagInput, setFlagInput] = useState('')
  const [submittingFlag, setSubmittingFlag] = useState(false)

  const [writeup, setWriteup] = useState<KernelWriteupOut | null>(null)

  // Kernel Settings Modal & Environment Release
  const [kernelSettings, setKernelSettings] = useState<KernelSettingsOut | null>(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [settingsDraft, setSettingsDraft] = useState<KernelSettingsOut | null>(null)
  const [savingSettings, setSavingSettings] = useState(false)
  const [providers, setProviders] = useState<ProviderOut[]>([])
  const [releasingEnvId, setReleasingEnvId] = useState<string | null>(null)

  const loadReqSeqRef = useRef(0)
  const postSolveTimerRef = useRef<number | null>(null)

  const clearPostSolveTimer = useCallback(() => {
    if (postSolveTimerRef.current !== null) {
      window.clearTimeout(postSolveTimerRef.current)
      postSolveTimerRef.current = null
    }
  }, [])

  const loadAll = useCallback(async () => {
    const reqSeq = ++loadReqSeqRef.current
    try {
      const [accs, comps, q, usg, race, mcp, kCfg, provs, chals] = await Promise.all([
        api.getKernelAccounts().catch(() => []),
        api.getKernelCompetitions().catch(() => []),
        api.getKernelQueue().catch(() => null),
        api.getKernelUsage(selectedCompId || undefined).catch(() => null),
        api.getRaceStatus().catch(() => null),
        api.getMcpServers().catch(() => ({ servers: [] })),
        api.getKernelSettings().catch(() => null),
        api.listProviders().catch(() => []),
        api.getKernelChallenges({
          competitionId: selectedCompId || undefined,
        }),
      ])
      if (reqSeq !== loadReqSeqRef.current) return
      const sortedComps = [...comps].sort((a, b) => b.challengeCount - a.challengeCount)
      setAccounts(accs)
      setCompetitions(sortedComps)
      setQueue(q)
      setUsage(usg)
      setRaceStatus(race)
      setMcpServers(mcp.servers)
      if (kCfg) setKernelSettings(kCfg)
      setProviders(provs)
      setChallenges(chals)
    } catch (err) {
      if (reqSeq !== loadReqSeqRef.current) return
      push(err instanceof ApiClientError ? err.message : '加载 CTF 题板失败', 'error')
    } finally {
      if (reqSeq === loadReqSeqRef.current) {
        setLoading(false)
      }
    }
  }, [push, selectedCompId])

  const schedulePostSolveRefresh = useCallback(() => {
    clearPostSolveTimer()
    postSolveTimerRef.current = window.setTimeout(() => {
      postSolveTimerRef.current = null
      void loadAll()
    }, 2500)
  }, [clearPostSolveTimer, loadAll])

  useEffect(() => {
    void loadAll()
    const timer = window.setInterval(() => void loadAll(), 15000)
    return () => window.clearInterval(timer)
  }, [loadAll])

  useEffect(() => {
    setSelectedIds([])
    clearPostSolveTimer()
    return () => clearPostSolveTimer()
  }, [selectedCompId, clearPostSolveTimer])

  const activeAccounts = useMemo(
    () => accounts.filter((a) => a.status === 'active' && a.hasToken),
    [accounts],
  )

  const hasBoundAccount = activeAccounts.length > 0

  const ctf2McpMounted = useMemo(
    () =>
      mcpServers.find(
        (s) => s.name === 'ctf2-suvex' || s.url.includes('ctf2.dasctf.com/api/ai/v1/mcp'),
      ) || null,
    [mcpServers],
  )

  const CANONICAL_LABELS: Record<string, string> = {
    web: 'Web',
    pwn: 'Pwn',
    reverse: 'Reverse',
    crypto: 'Crypto',
    misc: 'Misc',
    ir: '应急响应',
    other: '其他',
  }

  const categories = useMemo(() => {
    const counts = new Map<string, number>()
    for (const c of challenges) {
      const key = (c.canonicalCategory || 'other').toLowerCase()
      counts.set(key, (counts.get(key) || 0) + 1)
    }
    const order = ['web', 'pwn', 'reverse', 'crypto', 'misc', 'ir', 'other']
    return order
      .filter((k) => (counts.get(k) || 0) > 0)
      .map((k) => ({ id: k, label: CANONICAL_LABELS[k] || k, count: counts.get(k) || 0 }))
  }, [challenges])

  const runningChallengeIds = useMemo(
    () => new Set(queue?.challenges ?? []),
    [queue?.challenges],
  )

  const isActiveSolving = useCallback(
    (c: KernelChallengeOut) =>
      c.status === 'solving' ||
      c.status === 'environment_ready' ||
      c.status === 'submitting' ||
      c.status === 'queued' ||
      runningChallengeIds.has(c.id),
    [runningChallengeIds],
  )

  const statusCounts = useMemo(() => {
    const counts = {
      all: challenges.length,
      unsolved: 0,
      solving: 0,
      candidate_ready: 0,
      solved: 0,
      failed: 0,
    }
    for (const c of challenges) {
      if (isActiveSolving(c)) {
        counts.solving += 1
      } else if (c.status === 'candidate_ready' || c.status === 'candidate') {
        counts.candidate_ready += 1
      } else if (c.status === 'solved') {
        counts.solved += 1
      } else if (c.status === 'failed') {
        counts.failed += 1
      } else {
        counts.unsolved += 1
      }
    }
    return counts
  }, [challenges, isActiveSolving])

  const filtered = useMemo(() => {
    return challenges.filter((c) => {
      if (categoryFilter && (c.canonicalCategory || 'other').toLowerCase() !== categoryFilter) {
        return false
      }
      if (statusFilter === 'solving') {
        return isActiveSolving(c)
      }
      if (statusFilter === 'candidate_ready') {
        return c.status === 'candidate_ready' || c.status === 'candidate'
      }
      if (statusFilter === 'unsolved') {
        return c.status === 'unsolved' && !runningChallengeIds.has(c.id)
      }
      if (statusFilter && c.status !== statusFilter) return false
      return true
    })
  }, [challenges, categoryFilter, statusFilter, isActiveSolving, runningChallengeIds])

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    )
  }

  const handleBatchAction = async (action: 'solve' | 'cancel') => {
    if (selectedIds.length === 0) return
    try {
      const res = await api.batchCtfChallenges(action, selectedIds)
      push(
        `批量${action === 'solve' ? '开解' : '停止'}完成：成功 ${res.succeeded}，失败 ${res.failed}`,
        'success',
      )
      setSelectedIds([])
      await loadAll()
      if (action === 'solve') {
        schedulePostSolveRefresh()
      }
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '批量操作失败', 'error')
    }
  }

  const handlePrioritizeByScore = async () => {
    try {
      const res = await api.prioritizeCtfByScore(selectedCompId || undefined, 10)
      push(`已按高分优先重排 ${res.changed} 道题目的队列优先级`, 'success')
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '按分值排队失败', 'error')
    }
  }

  const handleStartRace = async (e: FormEvent) => {
    e.preventDefault()
    setStartingRace(true)
    try {
      const res = await api.startRace({
        maxConcurrent: raceConcurrent,
        maxBudgetUsd: raceBudget ? Number(raceBudget) : null,
        noSubmit: raceNoSubmit,
      })
      setRaceStatus(res)
      setRaceOpen(false)
      push('多模型赛跑自动托管已启动', 'success')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '启动多模型赛跑失败', 'error')
    } finally {
      setStartingRace(false)
    }
  }

  const handleStopRace = async () => {
    try {
      const res = await api.stopRace()
      setRaceStatus(res)
      push('已请求停止多模型赛跑', 'default')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '停止赛跑失败', 'error')
    }
  }

  const handleBindAccount = async (e: FormEvent) => {
    e.preventDefault()
    if (!bindToken.trim()) return
    setBinding(true)
    try {
      await api.bindKernelAccount(bindToken.trim(), bindLabel.trim() || 'CTF 账号')
      push('赛题平台账号已绑定，可点击「同步题板」或「挂载 CTF2 MCP」', 'success')
      setBindOpen(false)
      setBindToken('')
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '绑定账号失败', 'error')
    } finally {
      setBinding(false)
    }
  }

  const handleDeleteAccount = async (id: string) => {
    try {
      await api.deleteKernelAccount(id)
      push('账号绑定已移除', 'default')
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '解除绑定失败', 'error')
    }
  }

  const handleMountCtf2Mcp = async () => {
    setMountingMcp(true)
    try {
      const res = await api.mountCtf2Mcp()
      push(res.message, res.test.ok ? 'success' : 'error')
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '挂载 ctf2-suvex MCP 失败', 'error')
    } finally {
      setMountingMcp(false)
    }
  }

  const handleSync = async (competitionIds: string[] = []) => {
    setSyncing(true)
    setSyncWarnings([])
    try {
      const res = await api.syncKernel(competitionIds)
      if (res.errors && res.errors.length > 0) {
        setSyncWarnings(res.errors)
      }
      push(res.message || `同步完成：新增 ${res.challengesCreated} 题`, 'success')
      setPickerOpen(false)
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '同步赛事失败', 'error')
    } finally {
      setSyncing(false)
    }
  }

  const handleOpenSourcePicker = async () => {
    setPickerOpen(true)
    setLoadingRemote(true)
    try {
      const list = await api.getRemoteCompetitions()
      setRemoteSources(list)
      setPickedRemoteIds([])
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '拉取远端题库列表失败', 'error')
    } finally {
      setLoadingRemote(false)
    }
  }

  const togglePickedRemote = (rid: string) => {
    setPickedRemoteIds((prev) =>
      prev.includes(rid) ? prev.filter((x) => x !== rid) : [...prev, rid],
    )
  }

  const handlePullSingle = async (e: FormEvent) => {
    e.preventDefault()
    if (!pullInput.trim()) return
    setPulling(true)
    try {
      const res = await api.pullChallenge(pullInput.trim())
      push(`已拉取题目：${res.challenge.title}`, 'success')
      setPullInput('')
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '拉取单题失败', 'error')
    } finally {
      setPulling(false)
    }
  }

  const handleSolve = async (chal: KernelChallengeOut) => {
    try {
      const res = await api.solveChallenge(chal.id)
      push(res.message || `已将「${chal.title}」投入自动解题队列`, 'success')
      await loadAll()
      // 预检（如平台侧已解出 ALREADY_SOLVED）会在 1-2 秒内异步回写状态，补充一次快速刷新
      schedulePostSolveRefresh()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '启动解题失败', 'error')
    }
  }

  const handleCancel = async (chal: KernelChallengeOut) => {
    try {
      await api.cancelChallenge(chal.id)
      push(`已停止「${chal.title}」的解题任务`, 'default')
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '取消失败', 'error')
    }
  }

  const handleOpenChat = async (chal: KernelChallengeOut) => {
    try {
      const session = await api.createChatForChallenge(chal.id)
      navigate(`/chat?session=${encodeURIComponent(session.id)}`)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '打开解题对话失败', 'error')
    }
  }

  const handleSubmitFlag = async (e: FormEvent) => {
    e.preventDefault()
    if (!flagTarget || !flagInput.trim()) return
    setSubmittingFlag(true)
    try {
      const res = await api.submitFlag(flagTarget.id, flagInput.trim())
      push(res.message || `提交状态：${res.status}`, res.status === 'correct' ? 'success' : 'default')
      setFlagTarget(null)
      setFlagInput('')
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '提交 Flag 失败', 'error')
    } finally {
      setSubmittingFlag(false)
    }
  }

  const handleOpenWriteup = async (chal: KernelChallengeOut) => {
    try {
      const w = await api.getChallengeWriteup(chal.id)
      setWriteup(w)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '暂无可用题解', 'error')
    }
  }

  const handleOpenSettings = async () => {
    try {
      const cfg = kernelSettings ?? (await api.getKernelSettings())
      setKernelSettings(cfg)
      setSettingsDraft({ ...cfg })
      setSettingsOpen(true)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '加载 CTF 解题策略失败', 'error')
    }
  }

  const handleSaveKernelSettings = async (e: FormEvent) => {
    e.preventDefault()
    if (!settingsDraft) return
    setSavingSettings(true)
    try {
      const { updatedAt: _omit, ...payload } = settingsDraft
      const saved = await api.updateKernelSettings({
        ...payload,
        maxWrongSubmissions: Math.max(0, Math.min(10, Number(payload.maxWrongSubmissions) || 0)),
        maxConcurrentSolves: Math.max(1, Math.min(16, Number(payload.maxConcurrentSolves) || 1)),
        solvePollSeconds: Math.max(0.5, Math.min(30, Number(payload.solvePollSeconds) || 2)),
        autoSyncSeconds: Math.max(0, Math.min(3600, Number(payload.autoSyncSeconds) || 0)),
        maxTurns: Math.max(5, Math.min(500, Number(payload.maxTurns) || 40)),
        wallClockSeconds: payload.wallClockSeconds ? Number(payload.wallClockSeconds) : null,
        fallbackProviderId: payload.fallbackProviderId || null,
      })
      setKernelSettings(saved)
      setSettingsOpen(false)
      push(
        `CTF 解题策略已生效（提交模式：${saved.submitMode === 'auto' ? '自动提交' : '安全人工确认'}）`,
        'success',
      )
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '保存 CTF 策略失败', 'error')
    } finally {
      setSavingSettings(false)
    }
  }

  const handleReleaseEnv = async (chal: KernelChallengeOut) => {
    setReleasingEnvId(chal.id)
    try {
      await api.releaseChallengeEnvironment(chal.id)
      push(`已释放「${chal.title}」的靶机实例`, 'default')
      await loadAll()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '释放靶机失败', 'error')
    } finally {
      setReleasingEnvId(null)
    }
  }

  return (
    <div>
      {/* CTF Shader Hero Banner */}
      <ScrollReveal>
        <div className="relative mb-4 overflow-hidden rounded-2xl border border-line bg-surface px-4 py-3.5 shadow-elevated ring-1 ring-inset ring-white/80 dark:ring-white/5 sm:mb-6 sm:px-6 sm:py-4">
          <div className="pointer-events-none absolute inset-0 z-0 opacity-90 dark:opacity-75">
            <MeshAuroraShader palette="ctf" speed={0.75} />
            <div className="fluted-glass absolute inset-0 opacity-30 dark:opacity-20" />
            <div className="absolute inset-0 bg-gradient-to-r from-surface/78 via-surface/48 to-surface/14 dark:from-surface/92 dark:via-surface/75 dark:to-surface/55" />
          </div>
          <div className="relative z-10 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex items-center gap-3.5">
              <TactileAppIcon variant="ctf" size={44} />
              <h1 className="text-xl font-semibold tracking-[-0.025em] text-ink sm:text-2xl">
                <span className="kinetic-gradient-text">CTF 夺旗工作台</span>
              </h1>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void handleOpenSettings()}
                className="bg-surface/80 backdrop-blur"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                解题策略
                {kernelSettings && (
                  <span
                    className={cn(
                      'ml-1 rounded px-1.5 py-0.5 font-mono text-[10px]',
                      kernelSettings.submitMode === 'auto'
                        ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
                        : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
                    )}
                  >
                    {kernelSettings.submitMode === 'auto' ? '自动交Flag' : '安全确认'}
                  </span>
                )}
              </Button>
              <Button variant="secondary" size="sm" onClick={() => void handlePrioritizeByScore()} className="bg-surface/80 backdrop-blur">
                <ArrowDownWideNarrow className="h-3.5 w-3.5" />
                按高分排优
              </Button>
              {raceStatus?.running ? (
                <Button variant="danger" size="sm" onClick={() => void handleStopRace()}>
                  <Square className="h-3 w-3" />
                  停止赛跑
                </Button>
              ) : (
                <Button variant="accent" size="sm" onClick={() => setRaceOpen(true)}>
                  <Flame className="h-3.5 w-3.5" />
                  多模型赛跑
                </Button>
              )}
              <Button variant="secondary" size="sm" onClick={() => setBindOpen(true)} className="bg-surface/80 backdrop-blur">
                <KeyRound className="h-3.5 w-3.5" />
                绑定账号
              </Button>
              {hasBoundAccount && (
                <Button variant="secondary" size="sm" onClick={() => void handleOpenSourcePicker()} className="bg-surface/80 backdrop-blur">
                  <ListFilter className="h-3.5 w-3.5" />
                  选择题库
                </Button>
              )}
              <Button variant="primary" size="sm" loading={syncing} onClick={() => void handleSync()}>
                <RefreshCw className="h-3.5 w-3.5" />
                同步题板
              </Button>
            </div>
          </div>
        </div>
      </ScrollReveal>

      {/* Sync Warnings */}
      {syncWarnings.length > 0 && (
        <div className="mb-5 flex items-start justify-between gap-3 rounded-editorial border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-medium">本次同步有部分提示：</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {syncWarnings.slice(0, 5).map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          </div>
          <Button size="sm" variant="ghost" onClick={() => setSyncWarnings([])}>
            关闭
          </Button>
        </div>
      )}

      {/* Active Race Banner */}
      {raceStatus?.running && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-editorial border border-indigo-200 bg-indigo-50/70 px-4 py-3 text-xs dark:border-indigo-900 dark:bg-indigo-950/50">
          <div className="flex flex-wrap items-center gap-2">
            <Badge pulse className="border-indigo-300 bg-surface text-indigo-700 dark:border-indigo-800 dark:text-indigo-300">
              多模型赛跑托管中
            </Badge>
            <span className="font-mono text-ink">
              参赛模型：{raceStatus.models.join(' vs ') || '默认组合'}
            </span>
            {raceStatus.noSubmit && <Badge>演练模式（不真提交）</Badge>}
          </div>
          <Button size="sm" variant="danger" onClick={() => void handleStopRace()}>
            停止赛跑
          </Button>
        </div>
      )}

      {/* Batch Control Bar */}
      {selectedIds.length > 0 && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-editorial border border-accent/30 bg-accent-soft/50 px-4 py-2.5 text-xs">
          <span className="font-medium text-ink">已选择 {selectedIds.length} 道题目</span>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="primary" onClick={() => void handleBatchAction('solve')}>
              <Play className="h-3 w-3" />
              批量自动解题
            </Button>
            <Button size="sm" variant="danger" onClick={() => void handleBatchAction('cancel')}>
              <Square className="h-3 w-3" />
              批量停止
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setSelectedIds([])}>
              取消选择
            </Button>
          </div>
        </div>
      )}

      {/* Top Status Strip */}
      <div className="mb-6 grid gap-4 md:grid-cols-3">
        <SpotlightCard className="p-4">
          <div className="flex items-center justify-between text-xs text-ink-secondary">
            <span>已绑定赛题平台 & MCP</span>
            <KeyRound className="h-3.5 w-3.5 text-ink-muted" />
          </div>
          {activeAccounts.length === 0 ? (
            <p className="mt-2 text-xs text-ink-muted">尚未绑定平台 Agent Token / Access Key</p>
          ) : (
            <div className="mt-2 space-y-2">
              {activeAccounts.map((acc) => (
                <div key={acc.id} className="flex items-center justify-between text-xs">
                  <div className="min-w-0">
                    <span className="font-medium text-ink">{acc.label}</span>
                    <span className="ml-1.5 font-mono text-[10px] text-ink-muted">
                      {acc.tokenMask}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleDeleteAccount(acc.id)}
                    className="rounded p-1 text-ink-muted hover:bg-wash hover:text-red-600"
                    title="解绑账号"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
              {hasBoundAccount && (
                <div className="flex items-center justify-between gap-2 border-t border-line pt-2">
                  {ctf2McpMounted ? (
                    <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700 dark:text-emerald-400">
                      <Plug className="h-3 w-3" />
                      {ctf2McpMounted.name} MCP 已挂载
                    </span>
                  ) : (
                    <span className="text-[11px] text-ink-muted">远程 HTTP MCP 未挂载</span>
                  )}
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={mountingMcp}
                    onClick={() => void handleMountCtf2Mcp()}
                  >
                    <Sparkles className="h-3 w-3" />
                    {ctf2McpMounted ? '重连校验' : '一键挂载 MCP'}
                  </Button>
                </div>
              )}
            </div>
          )}
        </SpotlightCard>

        <button
          type="button"
          onClick={() => setStatusFilter((prev) => (prev === 'solving' ? '' : 'solving'))}
          className="text-left"
          title="点击快速筛选「解题中」的题目"
        >
          <SpotlightCard
            className={cn(
              'h-full p-4 transition-colors hover:border-accent/60',
              statusFilter === 'solving' && 'border-accent ring-1 ring-accent/40',
            )}
          >
            <div className="flex items-center justify-between text-xs text-ink-secondary">
              <span>自动解题队列</span>
              <Trophy className="h-3.5 w-3.5 text-ink-muted" />
            </div>
            <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-ink">
              {queue ? (
                <>
                  <KineticNumber value={queue.running} /> / {queue.limit}
                </>
              ) : (
                '0 / 0'
              )}
            </div>
            <p className="mt-0.5 text-[11px] text-ink-muted">
              排队等待 {queue?.queued ?? 0} 题 · 已解出{' '}
              {challenges.filter((c) => c.status === 'solved').length} / {challenges.length}
            </p>
          </SpotlightCard>
        </button>

        <SpotlightCard className="p-4">
          <div className="flex items-center justify-between text-xs text-ink-secondary">
            <span>模型推理用量</span>
            <Flag className="h-3.5 w-3.5 text-ink-muted" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-ink">
            {usage ? (
              <KineticNumber value={usage.totalTokens} format={(n) => formatCompactNumber(Math.round(n))} />
            ) : (
              '0'
            )}
          </div>
          <p className="mt-0.5 text-[11px] text-ink-muted">
            累计 {usage?.calls ?? 0} 次调用 · 含推理与工具回合
          </p>
        </SpotlightCard>
      </div>

      {/* Competition Switcher + Single Pull */}
      <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          {competitions.length > 0 && (
            <Select
              value={selectedCompId}
              onChange={setSelectedCompId}
              className="w-full sm:w-auto sm:min-w-[180px]"
              options={[
                {
                  value: '',
                  label: '全部题场/赛事',
                  badge: `${competitions.reduce((acc, c) => acc + c.challengeCount, 0)} 题`,
                },
                ...competitions.map((comp) => ({
                  value: comp.id,
                  label: comp.name,
                  badge: `${comp.challengeCount} 题`,
                })),
              ]}
            />
          )}

          <div className="flex flex-wrap items-center gap-1">
            <button
              type="button"
              onClick={() => setCategoryFilter('')}
              className={cn(
                'rounded-lg px-2.5 py-1.5 text-xs font-medium',
                !categoryFilter
                  ? 'bg-ink text-canvas'
                  : 'border border-line bg-surface text-ink-secondary hover:bg-subtle',
              )}
            >
              全部方向
            </button>
            {categories.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setCategoryFilter(categoryFilter === cat.id ? '' : cat.id)}
                className={cn(
                  'rounded-lg px-2.5 py-1.5 text-xs font-medium',
                  categoryFilter === cat.id
                    ? 'bg-ink text-canvas'
                    : 'border border-line bg-surface text-ink-secondary hover:bg-subtle',
                )}
              >
                {cat.label}
                <span className="ml-1 font-mono text-[10px] opacity-70">{cat.count}</span>
              </button>
            ))}
          </div>

          <Select
            size="sm"
            value={statusFilter}
            onChange={setStatusFilter}
            className="min-w-[132px]"
            options={[
              { value: '', label: '全部状态', badge: `${statusCounts.all}` },
              { value: 'solving', label: '解题中', badge: `${statusCounts.solving}` },
              { value: 'candidate_ready', label: '待交 Flag', badge: `${statusCounts.candidate_ready}` },
              { value: 'unsolved', label: '未解出', badge: `${statusCounts.unsolved}` },
              { value: 'solved', label: '已解出', badge: `${statusCounts.solved}` },
              { value: 'failed', label: '未成功', badge: `${statusCounts.failed}` },
            ]}
          />
        </div>

        <form onSubmit={handlePullSingle} className="flex w-full items-center gap-2 lg:w-auto">
          <Input
            value={pullInput}
            onChange={(e) => setPullInput(e.target.value)}
            placeholder="输入题目链接或 ID 拉取单题…"
            className="h-8 min-w-0 flex-1 text-xs sm:w-56 sm:flex-none"
          />
          <Button type="submit" size="sm" variant="secondary" loading={pulling}>
            <DownloadCloud className="h-3.5 w-3.5" />
            拉题
          </Button>
        </form>
      </div>

      {/* Challenge Board */}
      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
        </div>
      ) : filtered.length === 0 ? (
        challenges.length > 0 ? (
          <EmptyState
            icon={<ListFilter className="h-5 w-5" />}
            title="当前筛选条件下暂无题目"
            action={
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setCategoryFilter('')
                  setStatusFilter('')
                }}
              >
                重置筛选条件
              </Button>
            }
          />
        ) : (
          <EmptyState
            icon={<Flag className="h-5 w-5" />}
            title="题板为空"
            action={
              hasBoundAccount ? (
                <div className="flex flex-wrap items-center justify-center gap-2">
                  <Button variant="primary" size="sm" loading={syncing} onClick={() => void handleSync()}>
                    <RefreshCw className="h-3.5 w-3.5" />
                    立即通过 MCP 同步题板
                  </Button>
                  <Button variant="secondary" size="sm" onClick={() => void handleOpenSourcePicker()}>
                    <ListFilter className="h-3.5 w-3.5" />
                    选择指定题库
                  </Button>
                </div>
              ) : (
                <Button variant="primary" size="sm" onClick={() => setBindOpen(true)}>
                  绑定平台账号
                </Button>
              )
            }
          />
        )
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((chal) => {
            const st = CTF_STATUS_META[chal.status] || CTF_STATUS_META.unsolved
            const isSolving = isActiveSolving(chal)
            const checked = selectedIds.includes(chal.id)
            return (
              <SpotlightCard
                key={chal.id}
                intensity="subtle"
                className={cn(
                  'flex flex-col justify-between p-5 transition-all duration-200 hover:-translate-y-0.5',
                  checked && 'border-accent ring-1 ring-accent',
                )}
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleSelect(chal.id)}
                        className="rounded border-line-strong"
                        aria-label={`选择题目 ${chal.title}`}
                      />
                      <Badge className="font-mono text-[10px]">{chal.category}</Badge>
                      <Badge pulse={isSolving} className={st.badge}>
                        {st.label}
                      </Badge>
                    </div>
                    {chal.score != null && (
                      <span className="font-mono text-xs font-semibold tabular-nums text-ink">
                        {chal.score} pts
                      </span>
                    )}
                  </div>

                  <h3 className="mt-3 text-sm font-semibold text-ink">{chal.title}</h3>
                  {chal.description && (
                    <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-ink-secondary">
                      {chal.description}
                    </p>
                  )}

                  {chal.environment?.accessUrl && chal.environment.status !== 'stopped' && (
                    <div className="mt-2.5 flex items-center justify-between gap-2 rounded-lg border border-sky-200/80 bg-sky-50/70 px-2.5 py-1.5 text-[11px] text-sky-900 dark:border-sky-900/70 dark:bg-sky-950/40 dark:text-sky-200">
                      <span className="truncate font-mono" title={chal.environment.accessUrl}>
                        靶机：{chal.environment.accessUrl}
                      </span>
                      <Badge className="shrink-0 text-[10px]">{chal.environment.status}</Badge>
                    </div>
                  )}

                  {(chal.confirmedFlag || chal.candidateFlag) && (
                    <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50/70 px-2.5 py-1.5 font-mono text-[11px] text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
                      <span className="block truncate">
                        {chal.confirmedFlag || chal.candidateFlag}
                      </span>
                    </div>
                  )}

                  {!isSolving && chal.lastError && !chal.confirmedFlag && (
                    <div
                      title={chal.lastError}
                      className={cn(
                        'mt-3 rounded-lg border px-2.5 py-1.5 text-[11px] leading-snug',
                        chal.lastError.includes('已被本队伍解出') || chal.lastError.includes('ALREADY_SOLVED')
                          ? 'border-amber-200 bg-amber-50/80 text-amber-800 dark:border-amber-900/70 dark:bg-amber-950/45 dark:text-amber-300'
                          : 'border-red-200/80 bg-red-50/70 text-red-700 dark:border-red-900/70 dark:bg-red-950/40 dark:text-red-300',
                      )}
                    >
                      <span className="line-clamp-2">
                        {chal.lastError.includes('已被本队伍解出') || chal.lastError.includes('ALREADY_SOLVED')
                          ? '平台侧已解出（已自动跳过，不重复消耗额度）'
                          : chal.lastError}
                      </span>
                    </div>
                  )}
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-line pt-3.5">
                  {isSolving ? (
                    <Button size="sm" variant="danger" onClick={() => void handleCancel(chal)}>
                      <Square className="h-3 w-3" />
                      停止
                    </Button>
                  ) : (
                    <Button size="sm" variant="primary" onClick={() => void handleSolve(chal)}>
                      <Play className="h-3 w-3" />
                      自动解题
                    </Button>
                  )}

                  <Button size="sm" variant="secondary" onClick={() => void handleOpenChat(chal)}>
                    <MessagesSquare className="h-3.5 w-3.5" />
                    对话
                  </Button>

                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => {
                      setFlagTarget(chal)
                      setFlagInput(chal.candidateFlag || '')
                    }}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    交 Flag
                  </Button>

                  <Button size="sm" variant="ghost" onClick={() => void handleOpenWriteup(chal)}>
                    <FileText className="h-3.5 w-3.5" />
                    题解
                  </Button>

                  {chal.environment && chal.environment.status !== 'stopped' && (
                    <Button
                      size="sm"
                      variant="ghost"
                      loading={releasingEnvId === chal.id}
                      onClick={() => void handleReleaseEnv(chal)}
                      title="手动释放远端靶机实例，归还平台配额"
                    >
                      <PowerOff className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                      释放靶机
                    </Button>
                  )}
                </div>
              </SpotlightCard>
            )
          })}
        </div>
      )}

      {/* Remote Source Picker Modal */}
      <Modal
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        title="选择远端题库 / 赛事同步"
        maxWidth="max-w-xl"
      >
        {loadingRemote ? (
          <div className="space-y-2.5 py-4">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : remoteSources.length === 0 ? (
          <p className="py-6 text-center text-xs text-ink-muted">未查询到可用的远端练习场或赛事。</p>
        ) : (
          <div className="space-y-2">
            <div className="max-h-80 space-y-1.5 overflow-y-auto pr-1">
              {remoteSources.map((src) => {
                const selected = pickedRemoteIds.includes(src.remoteId)
                return (
                  <label
                    key={src.remoteId}
                    className={cn(
                      'flex cursor-pointer items-center justify-between gap-3 rounded-lg border px-3 py-2.5 text-xs transition-colors',
                      selected
                        ? 'border-accent bg-accent-soft/40'
                        : 'border-line bg-surface hover:bg-subtle',
                    )}
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <input
                        type="checkbox"
                        checked={selected}
                        onChange={() => togglePickedRemote(src.remoteId)}
                      />
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="truncate font-medium text-ink">{src.name}</span>
                          <Badge className="text-[10px]">
                            {src.kind === 'practice' ? '练习场' : '赛事'}
                          </Badge>
                        </div>
                        <p className="mt-0.5 truncate font-mono text-[10px] text-ink-muted">
                          {src.remoteId}
                        </p>
                      </div>
                    </div>
                    {src.challengeCount != null && (
                      <span className="shrink-0 font-mono text-xs font-medium tabular-nums text-ink-secondary">
                        {src.challengeCount} 题
                      </span>
                    )}
                  </label>
                )
              })}
            </div>
            <div className="flex items-center justify-between border-t border-line pt-3">
              <span className="text-[11px] text-ink-muted">
                {pickedRemoteIds.length > 0
                  ? `已勾选 ${pickedRemoteIds.length} 项（单场最多同步 150 题）`
                  : '不勾选直接点同步 = 全量快扫全部练习场'}
              </span>
              <div className="flex items-center gap-2">
                <Button type="button" variant="secondary" onClick={() => setPickerOpen(false)}>
                  取消
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  loading={syncing}
                  onClick={() => void handleSync(pickedRemoteIds)}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  开始同步
                </Button>
              </div>
            </div>
          </div>
        )}
      </Modal>

      {/* Multi-Model Race Modal */}
      <Modal
        open={raceOpen}
        onClose={() => setRaceOpen(false)}
        title="启动多模型赛跑自动托管"
      >
        <form onSubmit={handleStartRace} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                最大并发题数 (1-8)
              </label>
              <Input
                type="number"
                min={1}
                max={8}
                value={raceConcurrent}
                onChange={(e) => setRaceConcurrent(Number(e.target.value))}
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                预算上限 USD（可选）
              </label>
              <Input
                type="number"
                step="0.5"
                min="0"
                value={raceBudget}
                onChange={(e) => setRaceBudget(e.target.value)}
                placeholder="不设上限"
              />
            </div>
          </div>

          <label className="flex cursor-pointer items-center gap-2 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={raceNoSubmit}
              onChange={(e) => setRaceNoSubmit(e.target.checked)}
            />
            演练模式（只解题记录候选 Flag，不自动向平台提交）
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setRaceOpen(false)}>
              取消
            </Button>
            <Button type="submit" variant="primary" loading={startingRace}>
              <Flame className="h-3.5 w-3.5" />
              立即开赛
            </Button>
          </div>
        </form>
      </Modal>

      {/* Bind Account Modal */}
      <Modal
        open={bindOpen}
        onClose={() => setBindOpen(false)}
        title="绑定 CTF 平台账号"
      >
        <form onSubmit={handleBindAccount} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-ink-secondary">账号备注</label>
            <Input
              value={bindLabel}
              onChange={(e) => setBindLabel(e.target.value)}
              placeholder="例如：DASCTF 战队主号"
              required
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
              平台 Agent Token / Access Key
            </label>
            <Input
              type="password"
              value={bindToken}
              onChange={(e) => setBindToken(e.target.value)}
              placeholder="粘贴 CTF2_AGENT_TOKEN 或平台 PAT"
              required
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setBindOpen(false)}>
              取消
            </Button>
            <Button type="submit" variant="primary" loading={binding}>
              确认绑定
            </Button>
          </div>
        </form>
      </Modal>

      {/* Submit Flag Modal */}
      <Modal
        open={Boolean(flagTarget)}
        onClose={() => setFlagTarget(null)}
        title={`提交 Flag · ${flagTarget?.title || ''}`}
        subtitle={
          flagTarget
            ? `剩余错误提交额度：${flagTarget.remainingWrongSubmissions} / ${flagTarget.maxWrongSubmissions}`
            : undefined
        }
      >
        <form onSubmit={handleSubmitFlag} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-ink-secondary">Flag 内容</label>
            <Input
              value={flagInput}
              onChange={(e) => setFlagInput(e.target.value)}
              placeholder="flag{...}"
              className="font-mono"
              required
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setFlagTarget(null)}>
              取消
            </Button>
            <Button type="submit" variant="primary" loading={submittingFlag}>
              校验并提交
            </Button>
          </div>
        </form>
      </Modal>

      {/* Writeup Viewer Modal */}
      <Modal
        open={Boolean(writeup)}
        onClose={() => setWriteup(null)}
        title={writeup ? `题解 · ${writeup.title}` : '题解'}
        subtitle={writeup ? `${writeup.category} · ${writeup.turns} 回合` : undefined}
        maxWidth="max-w-3xl"
      >
        {writeup && <MarkdownView content={writeup.markdown} />}
      </Modal>

      {/* Kernel Strategy Settings Modal */}
      <Modal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        title="CTF 解题与提交策略"
        maxWidth="max-w-xl"
      >
        {settingsDraft && (
          <form onSubmit={handleSaveKernelSettings} className="space-y-4 text-xs">
            <div className="rounded-lg border border-line bg-subtle/60 p-3">
              <label className="mb-1.5 block font-medium text-ink">Flag 提交模式</label>
              <Select
                value={settingsDraft.submitMode}
                onChange={(v) =>
                  setSettingsDraft({ ...settingsDraft, submitMode: v as SubmitMode })
                }
                options={[
                  { value: 'safe', label: 'safe — 安全人工确认（推荐，仅保存候选 Flag）' },
                  { value: 'auto', label: 'auto — 自动向平台提交（无人值守，会消耗错误额度）' },
                ]}
              />
              {settingsDraft.submitMode === 'auto' && (
                <p className="mt-1.5 text-[11px] text-amber-700 dark:text-amber-300">
                  注意：自动提交会在捕获候选 Flag 后直接向平台提交，可能消耗不可再生的错误提交次数。
                </p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-[11px] text-ink-muted">并发解题上限 (1-16)</label>
                <Input
                  type="number"
                  min={1}
                  max={16}
                  value={settingsDraft.maxConcurrentSolves}
                  onChange={(e) =>
                    setSettingsDraft({
                      ...settingsDraft,
                      maxConcurrentSolves: Number(e.target.value),
                    })
                  }
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-ink-muted">单题最大回合 (5-500)</label>
                <Input
                  type="number"
                  min={5}
                  max={500}
                  value={settingsDraft.maxTurns}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsDraft, maxTurns: Number(e.target.value) })
                  }
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-ink-muted">错误提交熔断 (0-10)</label>
                <Input
                  type="number"
                  min={0}
                  max={10}
                  value={settingsDraft.maxWrongSubmissions}
                  onChange={(e) =>
                    setSettingsDraft({
                      ...settingsDraft,
                      maxWrongSubmissions: Number(e.target.value),
                    })
                  }
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-ink-muted">单题墙钟上限 (秒，空=自动)</label>
                <Input
                  type="number"
                  min={120}
                  max={86400}
                  value={settingsDraft.wallClockSeconds ?? ''}
                  placeholder="自动 (回合×45s)"
                  onChange={(e) =>
                    setSettingsDraft({
                      ...settingsDraft,
                      wallClockSeconds: e.target.value ? Number(e.target.value) : null,
                    })
                  }
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-ink-muted">自动同步间隔 (秒，0=关闭)</label>
                <Input
                  type="number"
                  min={0}
                  max={3600}
                  value={settingsDraft.autoSyncSeconds}
                  onChange={(e) =>
                    setSettingsDraft({
                      ...settingsDraft,
                      autoSyncSeconds: Number(e.target.value),
                    })
                  }
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-ink-muted">调度轮询间隔 (0.5-30s)</label>
                <Input
                  type="number"
                  step="0.5"
                  min={0.5}
                  max={30}
                  value={settingsDraft.solvePollSeconds}
                  onChange={(e) =>
                    setSettingsDraft({
                      ...settingsDraft,
                      solvePollSeconds: Number(e.target.value),
                    })
                  }
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-[11px] text-ink-muted">默认沙箱档案</label>
                <Select
                  value={settingsDraft.defaultSandboxProfile}
                  onChange={(v) =>
                    setSettingsDraft({ ...settingsDraft, defaultSandboxProfile: v })
                  }
                  options={[
                    { value: 'suvex-sandbox', label: 'suvex-sandbox（Web/通用）' },
                    { value: 'suvex-sandbox-re', label: 'suvex-sandbox-re（逆向/Pwn）' },
                    { value: 'suvex-sandbox-ir', label: 'suvex-sandbox-ir（应急取证）' },
                  ]}
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-ink-muted">主模型异常时兜底换模</label>
                <Select
                  value={settingsDraft.fallbackProviderId || ''}
                  onChange={(v) =>
                    setSettingsDraft({ ...settingsDraft, fallbackProviderId: v || null })
                  }
                  options={[
                    { value: '', label: '不启用自动换模' },
                    ...providers.map((p) => ({
                      value: p.id,
                      label: `${p.label} (${p.model})`,
                    })),
                  ]}
                />
              </div>
            </div>

            <div className="space-y-2 rounded-lg border border-line bg-subtle/50 p-3">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={settingsDraft.enableMultiAgent}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsDraft, enableMultiAgent: e.target.checked })
                  }
                />
                <span>启用多智能体协同编排（root + 并行子智能体）</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={settingsDraft.autoPriorityNew}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsDraft, autoPriorityNew: e.target.checked })
                  }
                />
                <span>同步到新题时按分值自动提升队列优先级</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={settingsDraft.autoStartNew}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsDraft, autoStartNew: e.target.checked })
                  }
                />
                <span>同步到新题后自动投入解题队列（抢首杀）</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={settingsDraft.enableAgentsecScenarios}
                  onChange={(e) =>
                    setSettingsDraft({
                      ...settingsDraft,
                      enableAgentsecScenarios: e.target.checked,
                    })
                  }
                />
                <span>启用智能体安全评测场景包（agentsec-*）</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={settingsDraft.enableIrScenarios}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsDraft, enableIrScenarios: e.target.checked })
                  }
                />
                <span>启用应急响应只读复盘场景包（ir-*）</span>
              </label>
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <Button type="button" variant="secondary" onClick={() => setSettingsOpen(false)}>
                取消
              </Button>
              <Button type="submit" variant="primary" loading={savingSettings}>
                保存策略
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  )
}
