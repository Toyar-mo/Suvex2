import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Download, Eye, FileText, Plus, Printer, RefreshCw, Trash2 } from 'lucide-react'
import { api, ApiClientError } from '@/lib/api'
import { useToast } from '@/lib/toast'
import { formatRelativeTime, SEVERITY_META } from '@/lib/format'
import type { ReportDocumentOut, ReportOut, ScanOut, Severity } from '@/types/api'
import {
  Badge,
  Button,
  Card,
  Drawer,
  EmptyState,
  Input,
  Modal,
  PageHeader,
  Select,
  Skeleton,
} from '@/components/ui/primitives'

export function ReportsPage() {
  const { push } = useToast()
  const [reports, setReports] = useState<ReportOut[]>([])
  const [scans, setScans] = useState<ScanOut[]>([])
  const [loading, setLoading] = useState(true)

  const [createOpen, setCreateOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [scopeKind, setScopeKind] = useState<'scan' | 'target'>('scan')
  const [scanId, setScanId] = useState('')
  const [target, setTarget] = useState('')
  const [format, setFormat] = useState<'markdown' | 'pdf'>('markdown')
  const [includePoc, setIncludePoc] = useState(true)
  const [includeReasoning, setIncludeReasoning] = useState(true)
  const [onlyConfirmed, setOnlyConfirmed] = useState(false)
  const [includeRemediation, setIncludeRemediation] = useState(true)
  const [creating, setCreating] = useState(false)

  const [previewDoc, setPreviewDoc] = useState<ReportDocumentOut | null>(null)
  const [previewReport, setPreviewReport] = useState<ReportOut | null>(null)
  const [previewError, setPreviewError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [list, sc] = await Promise.all([
        api.listReports(),
        api.listScans({ sort: 'recent', dir: 'desc' }).catch(() => []),
      ])
      setReports(list)
      setScans(sc)
      setScanId((prev) => prev || sc[0]?.id || '')
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '加载报告列表失败', 'error')
    } finally {
      setLoading(false)
    }
  }, [push])

  useEffect(() => {
    void load()
  }, [load])

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim()) return
    if (scopeKind === 'scan' && !scanId.trim()) {
      push('请先选择一个扫描任务，或切换为「按目标资产汇总」', 'error')
      return
    }
    if (scopeKind === 'target' && !target.trim()) {
      push('请填写目标地址', 'error')
      return
    }
    setCreating(true)
    try {
      await api.createReport({
        title: title.trim(),
        scope:
          scopeKind === 'scan'
            ? { kind: 'scan', scanId: scanId.trim() }
            : { kind: 'target', target: target.trim() },
        options: { includePoc, includeReasoning, onlyConfirmed, includeRemediation },
        format,
      })
      push('安全评估报告已生成', 'success')
      setCreateOpen(false)
      setTitle('')
      await load()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '生成报告失败', 'error')
    } finally {
      setCreating(false)
    }
  }

  const handlePreview = async (rep: ReportOut) => {
    setPreviewReport(rep)
    setPreviewDoc(null)
    setPreviewError(null)
    try {
      const doc = await api.getReportDocument(rep.id)
      setPreviewDoc(doc)
    } catch (err) {
      const msg = err instanceof ApiClientError ? err.message : '加载报告正文失败'
      setPreviewError(msg)
      push(msg, 'error')
    }
  }

  const handleDelete = async (rep: ReportOut) => {
    try {
      await api.deleteReport(rep.id)
      push('报告已删除', 'default')
      await load()
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '删除失败', 'error')
    }
  }

  return (
    <div>
      <PageHeader
        title="交付报告中心"
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={() => void load()}>
              <RefreshCw className="h-3.5 w-3.5" />
              刷新
            </Button>
            <Button variant="primary" size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="h-3.5 w-3.5" />
              生成新报告
            </Button>
          </>
        }
      />

      <Card className="overflow-hidden">
        {loading ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : reports.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={<FileText className="h-5 w-5" />}
              title="尚未生成任何交付报告"
              action={
                <Button variant="primary" size="sm" onClick={() => setCreateOpen(true)}>
                  <Plus className="h-3.5 w-3.5" />
                  生成第一份报告
                </Button>
              }
            />
          </div>
        ) : (
          <div className="divide-y divide-line">
            {reports.map((rep) => (
              <div
                key={rep.id}
                className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-ink-muted">{rep.code}</span>
                    <span className="truncate text-sm font-semibold text-ink">{rep.title}</span>
                    <Badge className="font-mono uppercase">{rep.format}</Badge>
                  </div>
                  <p className="mt-1 font-mono text-xs text-ink-muted">
                    收录 {rep.findingCount} 条漏洞（排除 {rep.excludedCount} 条）·{' '}
                    {formatRelativeTime(rep.createdAt)}
                  </p>
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  {(['critical', 'high', 'medium'] as Severity[]).map((sev) =>
                    rep.severityCounts?.[sev] ? (
                      <Badge key={sev} className={SEVERITY_META[sev].badge}>
                        {SEVERITY_META[sev].label} {rep.severityCounts[sev]}
                      </Badge>
                    ) : null,
                  )}
                  <Button size="sm" variant="secondary" onClick={() => void handlePreview(rep)}>
                    <Eye className="h-3.5 w-3.5" />
                    预览
                  </Button>
                  {rep.format === 'pdf' ? (
                    <Button size="sm" variant="secondary" onClick={() => void handlePreview(rep)}>
                      <Printer className="h-3.5 w-3.5" />
                      打印 PDF
                    </Button>
                  ) : (
                    <a href={api.getReportDownloadUrl(rep.id)} target="_blank" rel="noreferrer">
                      <Button size="sm" variant="secondary">
                        <Download className="h-3.5 w-3.5" />
                        下载
                      </Button>
                    </a>
                  )}
                  <Button size="sm" variant="ghost" onClick={() => void handleDelete(rep)}>
                    <Trash2 className="h-3.5 w-3.5 text-ink-muted hover:text-red-600" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Generate Report Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="生成安全交付报告"
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-ink-secondary">报告标题</label>
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="例如：生产 API 渗透评估报告（2026-11）"
              required
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">范围口径</label>
              <Select
                value={scopeKind}
                onChange={(v) => setScopeKind(v as 'scan' | 'target')}
                className="w-full"
                options={[
                  { value: 'scan', label: '按单次扫描' },
                  { value: 'target', label: '按目标资产汇总' },
                ]}
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">导出格式</label>
              <Select
                value={format}
                onChange={(v) => setFormat(v as 'markdown' | 'pdf')}
                className="w-full"
                options={[
                  { value: 'markdown', label: 'Markdown (.md)' },
                  { value: 'pdf', label: 'PDF (.pdf)' },
                ]}
              />
            </div>
          </div>

          {scopeKind === 'scan' ? (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">选择扫描</label>
              <Select
                value={scanId}
                onChange={setScanId}
                className="w-full"
                placeholder="请选择扫描任务"
                options={scans.map((s) => ({
                  value: s.id,
                  label: s.name || s.target || s.id,
                }))}
              />
            </div>
          ) : (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">目标地址</label>
              <Input
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                placeholder="https://target.example.com"
                required
              />
            </div>
          )}

          <div className="grid grid-cols-2 gap-2 rounded-lg border border-line bg-subtle p-3 text-xs">
            {[
              { label: '附带 PoC 验证脚本', val: includePoc, set: setIncludePoc },
              { label: '附带智能体推理过程', val: includeReasoning, set: setIncludeReasoning },
              { label: '仅包含已确认漏洞', val: onlyConfirmed, set: setOnlyConfirmed },
              { label: '附带修复建议', val: includeRemediation, set: setIncludeRemediation },
            ].map((opt) => (
              <label key={opt.label} className="flex cursor-pointer items-center gap-2 text-ink">
                <input
                  type="checkbox"
                  checked={opt.val}
                  onChange={(e) => opt.set(e.target.checked)}
                />
                <span>{opt.label}</span>
              </label>
            ))}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>
              取消
            </Button>
            <Button type="submit" variant="primary" loading={creating}>
              立即生成
            </Button>
          </div>
        </form>
      </Modal>

      {/* Report Preview Drawer */}
      <Drawer
        open={Boolean(previewReport)}
        onClose={() => {
          setPreviewReport(null)
          setPreviewError(null)
        }}
        title={previewReport?.title || '报告预览'}
        subtitle={previewReport?.code}
        widthClass="max-w-3xl"
      >
        {previewError ? (
          <EmptyState
            icon={<FileText className="h-5 w-5" />}
            title="加载报告失败"
            description={previewError}
            action={
              previewReport ? (
                <Button size="sm" variant="secondary" onClick={() => void handlePreview(previewReport)}>
                  重试
                </Button>
              ) : undefined
            }
          />
        ) : previewDoc ? (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-end gap-2 print:hidden">
              <Button size="sm" variant="secondary" onClick={() => window.print()}>
                <Printer className="h-3.5 w-3.5" />
                打印 / 另存为 PDF
              </Button>
              {previewReport && previewReport.format !== 'pdf' && (
                <a href={api.getReportDownloadUrl(previewReport.id)} target="_blank" rel="noreferrer">
                  <Button size="sm" variant="secondary">
                    <Download className="h-3.5 w-3.5" />
                    下载 Markdown
                  </Button>
                </a>
              )}
            </div>

            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wider text-ink-muted">总体结论</p>
              <p className="mt-1 text-sm font-medium text-ink">{previewDoc.verdict}</p>
            </Card>

            <div className="space-y-3">
              <h3 className="text-xs font-semibold text-ink">
                收录漏洞明细（{previewDoc.entries.length}）
              </h3>
              {previewDoc.entries.length === 0 ? (
                <p className="text-xs text-ink-muted">本报告范围内无符合条件的漏洞条目。</p>
              ) : (
                previewDoc.entries.map((entry, idx) => (
                  <Card key={idx} className="space-y-2 p-4 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink">
                        {String(entry.title || `条目 #${idx + 1}`)}
                      </span>
                      <Badge>{String(entry.severity || 'info')}</Badge>
                    </div>
                    {Boolean(entry.target) && (
                      <p className="font-mono text-[11px] text-ink-muted">
                        {String(entry.target)}
                      </p>
                    )}
                    {Boolean(entry.description) && (
                      <p className="leading-relaxed text-ink-secondary">
                        {String(entry.description)}
                      </p>
                    )}
                    {Array.isArray(entry.affected) && entry.affected.length > 0 && (
                      <div className="rounded bg-subtle px-2.5 py-1.5 font-mono text-[11px] text-ink-secondary">
                        受影响位置：{(entry.affected as unknown[]).map(String).join(', ')}
                      </div>
                    )}
                    {Boolean(entry.evidence) && (
                      <pre className="max-h-48 overflow-auto rounded border border-line bg-subtle/80 p-2.5 font-mono text-[11px] text-ink-secondary">
                        {String(entry.evidence)}
                      </pre>
                    )}
                    {Boolean(entry.poc) && (
                      <pre className="max-h-48 overflow-auto rounded border border-line bg-canvas p-2.5 font-mono text-[11px] text-ink">
                        {typeof entry.poc === 'object' && entry.poc !== null && 'code' in entry.poc
                          ? String((entry.poc as { code?: unknown }).code || '')
                          : String(entry.poc)}
                      </pre>
                    )}
                    {Boolean(entry.remediation) && (
                      <p className="rounded bg-emerald-50/70 px-2.5 py-1.5 text-[11px] text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
                        修复建议：{String(entry.remediation)}
                      </p>
                    )}
                  </Card>
                ))
              )}
            </div>
          </div>
        ) : (
          <Skeleton className="h-40 w-full" />
        )}
      </Drawer>
    </div>
  )
}
