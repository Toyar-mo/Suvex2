import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  Bot,
  Check,
  Copy,
  Download,
  Layers,
  List,
  Paperclip,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Trash2,
} from 'lucide-react'
import { api, ApiClientError } from '@/lib/api'
import { useToast } from '@/lib/toast'
import {
  FINDING_STATUS_META,
  formatBytes,
  formatRelativeTime,
  SEVERITY_META,
  VERIFICATION_META,
} from '@/lib/format'
import type {
  FindingAttachmentOut,
  FindingGroupOut,
  FindingOut,
  FindingStatsOut,
  FindingStatus,
  FindingSummaryOut,
  RemediationOut,
  Severity,
  VerificationContextOut,
  VirtualPatchBundleOut,
} from '@/types/api'
import {
  Badge,
  Button,
  Card,
  Drawer,
  EmptyState,
  Input,
  PageHeader,
  Skeleton,
} from '@/components/ui/primitives'
import { cn } from '@/lib/cn'

const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low', 'info']
const STATUSES: FindingStatus[] = ['new', 'confirmed', 'fixed', 'retesting', 'closed', 'false_positive']
const FINDING_TRANSITIONS: Record<FindingStatus, FindingStatus[]> = {
  new: ['confirmed', 'false_positive'],
  confirmed: ['fixed', 'false_positive', 'new'],
  fixed: ['retesting', 'closed', 'confirmed'],
  retesting: ['closed', 'confirmed'],
  closed: ['confirmed'],
  false_positive: ['new', 'confirmed'],
}

export function FindingsPage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const { push } = useToast()

  const [viewMode, setViewMode] = useState<'list' | 'groups'>('list')
  const [items, setItems] = useState<FindingSummaryOut[]>([])
  const [groups, setGroups] = useState<FindingGroupOut[]>([])
  const [stats, setStats] = useState<FindingStatsOut | null>(null)
  const [loading, setLoading] = useState(true)

  const [severity, setSeverity] = useState<string>('')
  const [status, setStatus] = useState<string>('')
  const [query, setQuery] = useState(searchParams.get('q') || '')
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const scanId = searchParams.get('scanId') || undefined

  const [detail, setDetail] = useState<FindingOut | null>(null)
  const [remediation, setRemediation] = useState<RemediationOut | null>(null)
  const [attachments, setAttachments] = useState<FindingAttachmentOut[]>([])
  const [verCtx, setVerCtx] = useState<VerificationContextOut | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [statusNote, setStatusNote] = useState('')
  const [batchNote, setBatchNote] = useState('')
  const [updatingStatus, setUpdatingStatus] = useState(false)
  const [launchingAgent, setLaunchingAgent] = useState(false)
  const [verifyingProof, setVerifyingProof] = useState(false)
  const [proofEditorOpen, setProofEditorOpen] = useState(false)
  const [proofUrlInput, setProofUrlInput] = useState('')
  const [proofMarkerInput, setProofMarkerInput] = useState('')
  const [virtualPatch, setVirtualPatch] = useState<VirtualPatchBundleOut | null>(null)
  const [virtualPatchTab, setVirtualPatchTab] = useState<'nginx' | 'modsecurity' | 'sigma'>('nginx')
  const [loadingPatch, setLoadingPatch] = useState(false)
  const [distillingPlaybook, setDistillingPlaybook] = useState(false)
  const [copiedPoc, setCopiedPoc] = useState(false)
  const loadSeqRef = useRef(0)

  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current
    setLoading(true)
    try {
      const params = {
        severity: severity || undefined,
        status: status || undefined,
        q: query.trim() || undefined,
        scanId,
      }
      const [list, grps, st] = await Promise.all([
        api.listFindings(params),
        api.listFindingGroups(params).catch(() => []),
        api.getFindingStats({ scanId }).catch(() => null),
      ])
      if (seq !== loadSeqRef.current) return
      setItems(list)
      setGroups(grps)
      setStats(st)
    } catch (err) {
      if (seq !== loadSeqRef.current) return
      push(err instanceof ApiClientError ? err.message : '加载漏洞列表失败', 'error')
    } finally {
      if (seq === loadSeqRef.current) setLoading(false)
    }
  }, [push, query, scanId, severity, status])

  useEffect(() => {
    void load()
  }, [load])

  const openDetail = async (id: string) => {
    setLoadingDetail(true)
    setRemediation(null)
    setAttachments([])
    setVerCtx(null)
    setVirtualPatch(null)
    setStatusNote('')
    try {
      const [f, rem, atts, vc] = await Promise.all([
        api.getFinding(id),
        api.getFindingRemediation(id).catch(() => null),
        api.listFindingAttachments(id).catch(() => []),
        api.getFindingVerificationContext(id).catch(() => null),
      ])
      setDetail(f)
      setRemediation(rem)
      setAttachments(atts)
      setVerCtx(vc)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '加载漏洞详情失败', 'error')
    } finally {
      setLoadingDetail(false)
    }
  }

  const handleTransition = async (nextStatus: FindingStatus) => {
    if (!detail) return
    if (nextStatus === 'false_positive' && !statusNote.trim()) {
      push('标记为「误报」时必须先填写研判理由', 'error')
      return
    }
    setUpdatingStatus(true)
    try {
      await api.updateFindingsStatus([detail.id], nextStatus, statusNote.trim() || undefined)
      push(`状态已更新为「${FINDING_STATUS_META[nextStatus].label}」`, 'success')
      setStatusNote('')
      await Promise.all([load(), openDetail(detail.id)])
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '更新状态失败', 'error')
    } finally {
      setUpdatingStatus(false)
    }
  }

  const handleBatchStatus = async (nextStatus: FindingStatus) => {
    if (selectedIds.length === 0) return
    if (nextStatus === 'false_positive' && !batchNote.trim()) {
      push('批量标为「误报」前，请先在批量操作栏填写误报理由', 'error')
      return
    }
    try {
      const res = await api.updateFindingsStatus(
        selectedIds,
        nextStatus,
        batchNote.trim() || undefined,
      )
      push(
        `已批量更新 ${res.changed} 条漏洞为「${FINDING_STATUS_META[nextStatus].label}」${res.skipped > 0 ? `（跳过 ${res.skipped} 条）` : ''}`,
        'success',
      )
      setSelectedIds([])
      setBatchNote('')
      await load()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '批量更新失败', 'error')
    }
  }

  const handleLaunchVerificationAgent = async (mode: 'retest' | 'verify') => {
    if (!detail) return
    setLaunchingAgent(true)
    try {
      const res = await api.runFindingAgent(detail.id, mode)
      push(
        mode === 'retest'
          ? '已派发 Retester 智能体执行独立复测，正在进入作战图'
          : '已派发 Verifier 智能体核验漏洞修复状态，正在进入作战图',
        'success',
      )
      navigate(`/missions?id=${encodeURIComponent(res.taskId)}`)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '派发验证智能体失败', 'error')
    } finally {
      setLaunchingAgent(false)
    }
  }

  const handleLoadVirtualPatch = async () => {
    if (!detail) return
    setLoadingPatch(true)
    try {
      const vp = await api.getVirtualPatch(detail.id)
      setVirtualPatch(vp)
      setVirtualPatchTab('nginx')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '生成虚拟补丁草案失败', 'error')
    } finally {
      setLoadingPatch(false)
    }
  }

  const handleDistillPlaybook = async () => {
    if (!detail) return
    setDistillingPlaybook(true)
    try {
      const pb = await api.distillPlaybookFromFinding(detail.id)
      push(`已脱敏沉淀为可复用攻防经验卡：${pb.title}`, 'success')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '沉淀经验卡失败', 'error')
    } finally {
      setDistillingPlaybook(false)
    }
  }

  const handleOneClickVerifyProof = async () => {
    if (!detail) return
    if (!detail.proofBundle && !proofUrlInput.trim()) {
      setProofUrlInput(detail.target.startsWith('http') ? detail.target : '')
      setProofEditorOpen(true)
      return
    }
    setVerifyingProof(true)
    try {
      const overrideBundle = proofUrlInput.trim()
        ? {
            kind: 'http_replay',
            url: proofUrlInput.trim(),
            method: 'GET',
            attempts: 2,
            markers: proofMarkerInput
              .split(',')
              .map((s) => s.trim())
              .filter(Boolean),
          }
        : undefined
      const res = await api.verifyFindingProof(detail.id, overrideBundle)
      push(
        res.passed
          ? `确定性复测通过（0 Token · ${res.durationMs}ms）`
          : `确定性复测未复现（0 Token）：${res.summary}`,
        res.passed ? 'success' : 'default',
      )
      setProofEditorOpen(false)
      const refreshed = await api.getFinding(detail.id)
      setDetail(refreshed)
      await load()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '确定性复测失败', 'error')
    } finally {
      setVerifyingProof(false)
    }
  }

  const handleUploadAttachments = async (files: FileList | null) => {
    if (!detail || !files || files.length === 0) return
    try {
      const uploaded = await api.uploadFindingAttachments(detail.id, Array.from(files))
      setAttachments((prev) => [...prev, ...uploaded])
      push(`已上传 ${uploaded.length} 份存证附件`, 'success')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '附件上传失败', 'error')
    }
  }

  const handleDeleteAttachment = async (attId: string) => {
    if (!detail) return
    try {
      await api.deleteFindingAttachment(detail.id, attId)
      setAttachments((prev) => prev.filter((a) => a.id !== attId))
      push('附件已移除', 'default')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '删除附件失败', 'error')
    }
  }

  const copyPoc = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code)
      setCopiedPoc(true)
      window.setTimeout(() => setCopiedPoc(false), 1800)
    } catch {
      push('复制失败，请手动选中复制', 'error')
    }
  }

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    )
  }

  return (
    <div>
      <PageHeader
        eyebrow="Vulnerability Triage & Auto-Verification"
        title="漏洞发现与处置"
        description="支持按类型聚合视图、批量状态流转、附件存证，以及一键派发 Retester / Verifier 智能体自动复测闭环。"
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={() => void load()}>
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </Button>
            <a
              href={api.getFindingsExportUrl('sarif', {
                scanId,
                severity: severity || undefined,
                status: status || undefined,
                q: query.trim() || undefined,
              })}
              target="_blank"
              rel="noreferrer"
            >
              <Button variant="secondary" size="sm">
                <Download className="h-3.5 w-3.5" />
                SARIF
              </Button>
            </a>
            <a
              href={api.getFindingsExportUrl('csv', {
                scanId,
                severity: severity || undefined,
                status: status || undefined,
                q: query.trim() || undefined,
              })}
              target="_blank"
              rel="noreferrer"
            >
              <Button variant="secondary" size="sm">
                <Download className="h-3.5 w-3.5" />
                CSV
              </Button>
            </a>
          </>
        }
      />

      {/* Severity Summary Strip */}
      <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
        {SEVERITIES.map((sev) => {
          const meta = SEVERITY_META[sev]
          const count = stats?.bySeverity?.[sev] ?? 0
          const active = severity === sev
          return (
            <button
              key={sev}
              type="button"
              onClick={() => setSeverity(active ? '' : sev)}
              className={cn(
                'flex items-center justify-between rounded-editorial border bg-surface px-4 py-3 text-left shadow-editorial transition-colors',
                active ? 'border-accent ring-1 ring-accent' : 'border-line hover:border-line-strong',
              )}
            >
              <span className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
                <span className={cn('h-2 w-2 rounded-full', meta.dot)} />
                {meta.label}
              </span>
              <span className="font-mono text-lg font-semibold tabular-nums text-ink">{count}</span>
            </button>
          )
        })}
      </div>

      {/* Bulk Action Bar */}
      {selectedIds.length > 0 && (
        <div className="mb-4 flex flex-col gap-2 rounded-editorial border border-accent/30 bg-accent-soft/50 px-4 py-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium text-ink">已选择 {selectedIds.length} 条漏洞</span>
            <Input
              value={batchNote}
              onChange={(e) => setBatchNote(e.target.value)}
              placeholder="批量流转备注（标为误报时必填）…"
              className="h-7 w-64 text-xs"
            />
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {STATUSES.map((st) => (
              <Button
                key={st}
                size="sm"
                variant="secondary"
                onClick={() => void handleBatchStatus(st)}
              >
                标为{FINDING_STATUS_META[st].label}
              </Button>
            ))}
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setSelectedIds([])
                setBatchNote('')
              }}
            >
              取消
            </Button>
          </div>
        </div>
      )}

      {/* Filter Bar + View Toggle */}
      <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setStatus('')}
            className={cn(
              'rounded-lg px-3 py-1.5 text-xs font-medium',
              status === ''
                ? 'bg-ink text-canvas'
                : 'border border-line bg-surface text-ink-secondary hover:bg-subtle',
            )}
          >
            全部状态
          </button>
          {STATUSES.map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatus(status === st ? '' : st)}
              className={cn(
                'rounded-lg px-3 py-1.5 text-xs font-medium',
                status === st
                  ? 'bg-ink text-canvas'
                  : 'border border-line bg-surface text-ink-secondary hover:bg-subtle',
              )}
            >
              {FINDING_STATUS_META[st].label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <div className="flex rounded-lg border border-line bg-subtle p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setViewMode('list')}
              className={cn(
                'inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium',
                viewMode === 'list' ? 'bg-surface text-ink shadow-editorial' : 'text-ink-muted',
              )}
            >
              <List className="h-3.5 w-3.5" />
              列表
            </button>
            <button
              type="button"
              onClick={() => setViewMode('groups')}
              className={cn(
                'inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium',
                viewMode === 'groups' ? 'bg-surface text-ink shadow-editorial' : 'text-ink-muted',
              )}
            >
              <Layers className="h-3.5 w-3.5" />
              分组 ({groups.length})
            </button>
          </div>

          <div className="relative w-full sm:w-56">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ink-muted" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="搜索标题或目标..."
              className="h-8 pl-8 text-xs"
            />
          </div>
        </div>
      </div>

      {/* Findings Ledger or Grouped View */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : viewMode === 'groups' ? (
          groups.length === 0 ? (
            <div className="p-8">
              <EmptyState icon={<Layers className="h-5 w-5" />} title="暂无聚合漏洞分组" />
            </div>
          ) : (
            <div className="divide-y divide-line">
              {groups.map((g, idx) => {
                const sev = SEVERITY_META[g.severity] || SEVERITY_META.info
                return (
                  <div key={`${g.title}-${idx}`} className="px-5 py-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge className={sev.badge}>{sev.label}</Badge>
                        <span className="text-sm font-semibold text-ink">{g.title}</span>
                        <Badge className="font-mono text-[10px]">{g.category}</Badge>
                      </div>
                      <span className="font-mono text-xs text-ink-secondary">
                        {g.instanceCount} 条实例 · 波及 {g.targetCount} 个目标
                      </span>
                    </div>
                    {g.targets.length > 0 && (
                      <p className="mt-1.5 truncate font-mono text-[11px] text-ink-muted">
                        涉及目标：{g.targets.slice(0, 4).join('、')}
                        {g.targets.length > 4 ? ` 等 ${g.targets.length} 个` : ''}
                      </p>
                    )}
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      {g.findingIds.slice(0, 6).map((fid, i) => (
                        <button
                          key={fid}
                          type="button"
                          onClick={() => void openDetail(fid)}
                          className="rounded border border-line bg-subtle px-2 py-0.5 font-mono text-[11px] text-ink-secondary hover:border-accent hover:text-ink"
                        >
                          实例 #{i + 1} · {fid.slice(-6)}
                        </button>
                      ))}
                    </div>
                  </div>
                )
              })}
            </div>
          )
        ) : items.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={<ShieldAlert className="h-5 w-5" />}
              title="暂无匹配的漏洞记录"
              description="当智能体在扫描任务中确认漏洞或发现启发式线索后，会按严重度与验证等级汇总于此。"
            />
          </div>
        ) : (
          <div className="divide-y divide-line">
            {items.map((item) => {
              const sev = SEVERITY_META[item.severity] || SEVERITY_META.info
              const st = FINDING_STATUS_META[item.status] || FINDING_STATUS_META.new
              const ver = VERIFICATION_META[item.verification] || VERIFICATION_META.none
              const checked = selectedIds.includes(item.id)
              return (
                <div
                  key={item.id}
                  onClick={() => void openDetail(item.id)}
                  className="flex cursor-pointer flex-col gap-2.5 px-5 py-4 transition-colors hover:bg-subtle/60 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex min-w-0 flex-1 items-start gap-3">
                    <input
                      type="checkbox"
                      checked={checked}
                      onClick={(e) => e.stopPropagation()}
                      onChange={() => toggleSelect(item.id)}
                      className="mt-1 rounded border-line-strong"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge className={sev.badge}>{sev.label}</Badge>
                        <span className="truncate text-sm font-semibold text-ink">{item.title}</span>
                        <Badge className={st.badge}>{st.label}</Badge>
                      </div>
                      <p className="mt-1 truncate font-mono text-xs text-ink-muted">
                        {item.target} · {item.category} · {formatRelativeTime(item.discoveredAt)}
                      </p>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-3 text-xs">
                    <span className={cn('inline-flex items-center gap-1 font-medium', ver.tone)}>
                      <ShieldCheck className="h-3.5 w-3.5" />
                      {ver.label}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </Card>

      {/* Finding Detail Drawer */}
      <Drawer
        open={Boolean(detail) || loadingDetail}
        onClose={() => setDetail(null)}
        title={detail?.title || '加载漏洞详情…'}
        subtitle={detail ? `${detail.id} · ${detail.target}` : undefined}
        widthClass="max-w-2xl"
      >
        {loadingDetail && !detail ? (
          <div className="space-y-4">
            <Skeleton className="h-8 w-1/2" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        ) : (
          detail && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge className={SEVERITY_META[detail.severity]?.badge}>
                    {SEVERITY_META[detail.severity]?.label}
                  </Badge>
                  <Badge className={FINDING_STATUS_META[detail.status]?.badge}>
                    {FINDING_STATUS_META[detail.status]?.label}
                  </Badge>
                  <Badge className="font-mono">{detail.category}</Badge>
                  <span className={cn('text-xs font-medium', VERIFICATION_META[detail.verification]?.tone)}>
                    {VERIFICATION_META[detail.verification]?.label}
                  </span>
                  {detail.seenCount && detail.seenCount > 1 && (
                    <Badge className="font-mono">跨扫描 ×{detail.seenCount}</Badge>
                  )}
                  {detail.attestationSig && (
                    <Badge className="border-emerald-300 bg-emerald-50 font-mono text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                      已签章 L2
                    </Badge>
                  )}
                </div>

                {/* One-Click Auto-Verification Closed Loop */}
                <div className="flex flex-wrap items-center gap-1.5">
                  <Button
                    size="sm"
                    variant="primary"
                    loading={verifyingProof}
                    onClick={() => void handleOneClickVerifyProof()}
                    title="按 ProofBundle 执行代码级确定性复测，0 LLM Token"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    1-Click Verify (0 Token)
                  </Button>
                  <Button
                    size="sm"
                    variant="accent"
                    loading={launchingAgent}
                    onClick={() => void handleLaunchVerificationAgent('retest')}
                  >
                    <Bot className="h-3.5 w-3.5" />
                    智能体复测
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={launchingAgent}
                    onClick={() => void handleLaunchVerificationAgent('verify')}
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    验证修复
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={loadingPatch}
                    onClick={() => void handleLoadVirtualPatch()}
                  >
                    虚拟补丁 (WAF/Sigma)
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={distillingPlaybook}
                    onClick={() => void handleDistillPlaybook()}
                  >
                    沉淀 Playbook
                  </Button>
                </div>
              </div>

              {virtualPatch && (
                <Card className="space-y-2.5 border-line-strong bg-subtle/40 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs font-semibold text-ink">
                      临时虚拟补丁草案 · {virtualPatch.patternClass} ({virtualPatch.targetPath})
                    </div>
                    <div className="flex items-center gap-1">
                      {(['nginx', 'modsecurity', 'sigma'] as const).map((t) => (
                        <button
                          key={t}
                          type="button"
                          onClick={() => setVirtualPatchTab(t)}
                          className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                            virtualPatchTab === t
                              ? 'bg-ink text-canvas'
                              : 'border border-line bg-surface text-ink-secondary'
                          }`}
                        >
                          {t === 'nginx' ? 'Nginx' : t === 'modsecurity' ? 'ModSecurity' : 'Sigma'}
                        </button>
                      ))}
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => void copyPoc(virtualPatch[virtualPatchTab])}
                      >
                        <Copy className="h-3 w-3" />
                        复制
                      </Button>
                    </div>
                  </div>
                  <p className="text-[11px] text-ink-muted">{virtualPatch.disclaimer}</p>
                  <pre className="max-h-56 overflow-auto rounded border border-line bg-surface p-2.5 font-mono text-[11px] text-ink">
                    {virtualPatch[virtualPatchTab]}
                  </pre>
                </Card>
              )}

              {proofEditorOpen && (
                <Card className="space-y-2.5 border-accent/30 bg-accent-soft/30 p-3.5">
                  <p className="text-xs font-semibold text-ink">
                    配置并立即运行确定性 HTTP 重放验证包（ProofBundle · 0 Token）
                  </p>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <Input
                      value={proofUrlInput}
                      onChange={(e) => setProofUrlInput(e.target.value)}
                      placeholder="目标验证 URL（如 https://target.test/api/debug）"
                      className="h-8 text-xs"
                    />
                    <Input
                      value={proofMarkerInput}
                      onChange={(e) => setProofMarkerInput(e.target.value)}
                      placeholder="可选命中关键字（逗号分隔）"
                      className="h-8 text-xs"
                    />
                  </div>
                  <div className="flex justify-end gap-2">
                    <Button size="sm" variant="secondary" onClick={() => setProofEditorOpen(false)}>
                      取消
                    </Button>
                    <Button
                      size="sm"
                      variant="primary"
                      loading={verifyingProof}
                      onClick={() => void handleOneClickVerifyProof()}
                    >
                      保存并执行 1-Click Verify
                    </Button>
                  </div>
                </Card>
              )}

              {/* Disposition Controls */}
              <Card className="p-4">
                <p className="mb-2 text-xs font-semibold text-ink">处置状态流转</p>
                <Input
                  value={statusNote}
                  onChange={(e) => setStatusNote(e.target.value)}
                  placeholder="填写研判备注或修复单号（标为「误报」时必填）…"
                  className="mb-2.5 h-8 text-xs"
                />
                <div className="flex flex-wrap gap-1.5">
                  {STATUSES.map((st) => {
                    const isCurrent = detail.status === st
                    const allowed = (FINDING_TRANSITIONS[detail.status] || []).includes(st)
                    return (
                      <Button
                        key={st}
                        size="sm"
                        variant={isCurrent ? 'primary' : 'secondary'}
                        loading={updatingStatus}
                        disabled={isCurrent || !allowed}
                        title={
                          isCurrent
                            ? '当前状态'
                            : !allowed
                              ? `不允许从「${FINDING_STATUS_META[detail.status]?.label || detail.status}」直接流转到「${FINDING_STATUS_META[st].label}」`
                              : undefined
                        }
                        onClick={() => void handleTransition(st)}
                      >
                        {FINDING_STATUS_META[st].label}
                      </Button>
                    )
                  })}
                </div>
              </Card>

              <div>
                <h3 className="mb-1.5 text-xs font-semibold text-ink">漏洞描述</h3>
                <p className="text-sm leading-relaxed text-ink-secondary">
                  {detail.detail.description || '—'}
                </p>
              </div>

              {detail.detail.affected.length > 0 && (
                <div>
                  <h3 className="mb-1.5 text-xs font-semibold text-ink">受影响路径 / 组件</h3>
                  <ul className="space-y-1 font-mono text-xs text-ink-secondary">
                    {detail.detail.affected.map((a, idx) => (
                      <li key={idx} className="rounded border border-line bg-surface px-2.5 py-1.5">
                        {a}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {detail.detail.poc && (
                <div>
                  <div className="mb-1.5 flex items-center justify-between">
                    <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
                      <Terminal className="h-3.5 w-3.5 text-accent" />
                      验证脚本（PoC · {detail.detail.poc.language}）
                    </h3>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => void copyPoc(detail.detail.poc!.code)}
                    >
                      {copiedPoc ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                      {copiedPoc ? '已复制' : '复制'}
                    </Button>
                  </div>
                  <pre className="max-h-72 overflow-auto rounded-lg border border-line bg-surface p-3.5 font-mono text-xs text-ink">
                    {detail.detail.poc.code}
                  </pre>
                </div>
              )}

              {detail.detail.evidence && (
                <div>
                  <h3 className="mb-1.5 text-xs font-semibold text-ink">原始证据留痕</h3>
                  <pre className="max-h-60 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-surface p-3.5 font-mono text-[11px] text-ink-secondary">
                    {detail.detail.evidence}
                  </pre>
                </div>
              )}

              {/* Evidence Attachments */}
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-xs font-semibold text-ink">存证附件 ({attachments.length})</h3>
                  <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs text-ink-secondary hover:border-line-strong hover:text-ink">
                    <Paperclip className="h-3.5 w-3.5" />
                    上传截图 / 证据
                    <input
                      type="file"
                      multiple
                      className="hidden"
                      onChange={(e) => void handleUploadAttachments(e.target.files)}
                    />
                  </label>
                </div>
                {attachments.length > 0 && (
                  <div className="space-y-1.5">
                    {attachments.map((att) => (
                      <div
                        key={att.id}
                        className="flex items-center justify-between rounded-lg border border-line bg-surface px-3 py-2 text-xs"
                      >
                        <a
                          href={api.getFindingAttachmentUrl(detail.id, att.id)}
                          target="_blank"
                          rel="noreferrer"
                          className="truncate font-mono text-accent hover:underline"
                        >
                          {att.filename} ({formatBytes(att.sizeBytes)})
                        </a>
                        <button
                          type="button"
                          onClick={() => void handleDeleteAttachment(att.id)}
                          className="text-ink-muted hover:text-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Verification Context */}
              {verCtx && (verCtx.facts.length > 0 || verCtx.relatedFindings.length > 0) && (
                <Card className="p-4 text-xs">
                  <h3 className="font-semibold text-ink">
                    关联攻击面与验证上下文（{verCtx.facts.length} 事实 · {verCtx.relatedFindings.length} 关联漏洞）
                  </h3>
                  {verCtx.note && <p className="mt-1 text-ink-muted">{verCtx.note}</p>}
                  {verCtx.facts.length > 0 && (
                    <div className="mt-2 space-y-1">
                      {verCtx.facts.slice(0, 5).map((f, i) => (
                        <div key={i} className="rounded bg-subtle px-2.5 py-1.5 font-mono text-[11px] text-ink-secondary">
                          {String(f.summary || f.factKey || JSON.stringify(f))}
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              )}

              {(remediation || detail.detail.remediation) && (
                <Card className="p-4">
                  <h3 className="text-xs font-semibold text-ink">
                    修复建议 {remediation?.cwe ? `(${remediation.cwe})` : ''}
                  </h3>
                  {remediation?.steps.length ? (
                    <ol className="mt-2 list-decimal space-y-1.5 pl-4 text-xs leading-relaxed text-ink-secondary">
                      {remediation.steps.map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ol>
                  ) : (
                    <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                      {detail.detail.remediation}
                    </p>
                  )}
                </Card>
              )}

              {detail.timeline.length > 0 && (
                <div>
                  <h3 className="mb-2 text-xs font-semibold text-ink">处置时间线</h3>
                  <div className="space-y-2 border-l border-line pl-4">
                    {detail.timeline.map((t) => (
                      <div key={t.id} className="text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-ink">{t.summary}</span>
                          <span className="font-mono text-[10px] text-ink-muted">
                            {formatRelativeTime(t.at)}
                          </span>
                        </div>
                        <span className="text-[11px] text-ink-muted">操作者：{t.actor}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )
        )}
      </Drawer>
    </div>
  )
}
