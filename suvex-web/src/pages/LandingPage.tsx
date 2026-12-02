import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  Flag,
  Layers,
  Moon,
  ShieldCheck,
  Sun,
  Terminal,
} from 'lucide-react'
import { api } from '@/lib/api'
import { useTheme } from '@/lib/theme'
import { prefetchRoute } from '@/lib/routePreload'
import { BrandMark } from '@/components/layout/AppShell'
import { Badge, Button, OptionSwitcher } from '@/components/ui/primitives'
import {
  DotWarpCanvas,
  MeshAuroraShader,
  SpotlightCard,
  type ShaderPalette,
} from '@/components/ui/ShaderCanvas'
import { SuvexAppIcon, TactileAppIcon, type TactileIconVariant } from '@/components/ui/AppIcons'
import { KineticNumber, ScrollProgressRail, ScrollReveal } from '@/components/ui/MotionPrimitives'
import { cn } from '@/lib/cn'

/* --------------------------------------------------------------------------
   Scrollytelling Workflow Chapters
   -------------------------------------------------------------------------- */

interface StoryStage {
  step: string
  title: string
  tags: string[]
  icon: TactileIconVariant
  palette: ShaderPalette
  terminalLines: Array<{ tone: 'cmd' | 'ok' | 'info' | 'flag'; text: string }>
  metrics: Array<{ label: string; value: string }>
}

const STORY_STAGES: StoryStage[] = [
  {
    step: '01',
    title: '自主规划与攻击面测绘',
    tags: ['URL / 仓库 / TCP / CTF', '105 技能路由', '远程 MCP'],
    icon: 'overview',
    palette: 'indigo',
    terminalLines: [
      { tone: 'cmd', text: '$ httpx -u https://target.local -sc -title -td -json' },
      { tone: 'info', text: '→ PHP 7.3 + Nginx + ImageMagick 6.9 / disable_functions' },
      { tone: 'ok', text: '✓ 已同步 6 个题场 258 道赛题与 29 份附件至 /work/attachments' },
    ],
    metrics: [
      { label: '目标形态', value: '5 种全覆盖' },
      { label: '实时推送', value: '< 50ms' },
    ],
  },
  {
    step: '02',
    title: '隔离沙箱执行与实时协同',
    tags: ['独立容器网桥', '运行中纠偏', '高危审批'],
    icon: 'ctf',
    palette: 'ctf',
    terminalLines: [
      { tone: 'cmd', text: '$ mcp__ctf2-suvex__ctf2_start_environment --challenge Wallbreaker_Easy' },
      { tone: 'info', text: '→ 靶机就绪：http://552d604458e11a.http-ctf2.dasctf.com:80' },
      { tone: 'cmd', text: '$ python3 /work/persist/exploit_imagick.py --delegate-rce' },
      { tone: 'ok', text: '✓ RCE 原语验证成功 · 已落盘 /work/persist/exploit_imagick.py' },
    ],
    metrics: [
      { label: '网络隔离', value: '独立容器网桥' },
      { label: '断线续接', value: 'Durable Turn' },
    ],
  },
  {
    step: '03',
    title: '双轴证据分级',
    tags: ['PoC 确证', '处置状态解耦', 'Safe 交旗'],
    icon: 'security',
    palette: 'studio',
    terminalLines: [
      { tone: 'cmd', text: '$ /readflag && verify_poc --strict' },
      { tone: 'flag', text: 'FLAG CAPTURED: CTF2{86c8eb62-8c65-4169-b7b6-46afb018ac87}' },
      { tone: 'ok', text: '✓ 请求 / 响应 / 复现脚本证据链完整 · 验真通过' },
    ],
    metrics: [
      { label: '证据模型', value: '双轴解耦' },
      { label: '提交守护', value: 'Safe / Auto' },
    ],
  },
  {
    step: '04',
    title: '报告、Writeup 与审计账本',
    tags: ['Markdown', 'SARIF', 'JSONL 签名'],
    icon: 'activity',
    palette: 'indigo',
    terminalLines: [
      { tone: 'cmd', text: '$ suvex export --format writeup,sarif,jsonl' },
      { tone: 'ok', text: '✓ reports/wallbreaker-writeup.md' },
      { tone: 'ok', text: '✓ session-audit.jsonl（146 条事件全量留痕）' },
    ],
    metrics: [
      { label: '交付格式', value: 'MD / SARIF / JSONL' },
      { label: '可追溯性', value: '100% 原始现场' },
    ],
  },
]

/* --------------------------------------------------------------------------
   Tactile App Icon Dock Data
   -------------------------------------------------------------------------- */

interface ModuleShowcase {
  id: TactileIconVariant
  name: string
  path: string
  highlights: string[]
}

const MODULE_DOCK: ModuleShowcase[] = [
  {
    id: 'overview',
    name: '全局态势总览',
    path: '/overview',
    highlights: ['实时推送时间轴', '风险态势分布', '7/30 天 Token 趋势'],
  },
  {
    id: 'chat',
    name: '对话工作台',
    path: '/chat',
    highlights: ['CTF 题目驾驶舱', '工作区产物直下', '分支 Fork 与断线续接'],
  },
  {
    id: 'ctf',
    name: 'CTF 夺旗工作台',
    path: '/ctf',
    highlights: ['远程 HTTP MCP 拉题', '多模型协同托管', '自动 Writeup 交付'],
  },
  {
    id: 'activity',
    name: '智能体活动流',
    path: '/activity',
    highlights: ['结构化命令卡片', '5 阶段泳道视图', '运行中注入线索'],
  },
  {
    id: 'security',
    name: '漏洞与应急响应',
    path: '/findings',
    highlights: ['PoC 确证闭环', '本地证据包复盘', '定时复查调度'],
  },
  {
    id: 'mcp',
    name: '工具与 MCP 编排',
    path: '/tools',
    highlights: ['24+ CTF2 MCP 工具', '沙箱二进制探针', '角色工具白名单'],
  },
]

const ARCHITECTURE_PILLARS = [
  {
    icon: Activity,
    title: '执行全程留痕',
    specs: ['PostgreSQL 16', 'JSONL 账本'],
  },
  {
    icon: Terminal,
    title: '对话即工作台',
    specs: ['SSE 流式', '运行中纠偏', '人工审批'],
  },
  {
    icon: ShieldCheck,
    title: '确定性安全边界',
    specs: ['Scope Guard', 'IPI 隔离'],
  },
  {
    icon: Layers,
    title: '独立容器沙箱',
    specs: ['Docker 网桥', '零重中间件'],
  },
]

export function LandingPage() {
  const { theme, toggleTheme } = useTheme()
  const [entryPath, setEntryPath] = useState('/login')
  const [entryLabel, setEntryLabel] = useState('进入工作台')
  const [apiVersion, setApiVersion] = useState<string | null>(null)
  const [heroPalette, setHeroPalette] = useState<ShaderPalette>('indigo')
  const [activeStage, setActiveStage] = useState(0)
  const [activeModule, setActiveModule] = useState<TactileIconVariant>('overview')

  const ledgerRef = useRef<HTMLDivElement | null>(null)
  const heroCopyRef = useRef<HTMLDivElement | null>(null)
  const stageRefs = useRef<Array<HTMLDivElement | null>>([])

  useEffect(() => {
    api
      .getAuthState()
      .then((s) => {
        if (!s.initialized) {
          setEntryPath('/setup')
          setEntryLabel('初始化管理员')
        } else if (s.authenticated) {
          setEntryPath('/overview')
          setEntryLabel('返回工作台')
        } else {
          setEntryPath('/login')
          setEntryLabel('登录工作台')
        }
      })
      .catch(() => {
        setEntryPath('/login')
      })

    api
      .getHealth()
      .then((h) => setApiVersion(h.version))
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (
      typeof window === 'undefined' ||
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    ) {
      return
    }
    let raf = 0
    const update = () => {
      raf = 0
      const y = window.scrollY
      if (heroCopyRef.current) {
        const shift = Math.min(48, y * 0.12)
        const fade = Math.max(0.25, 1 - y / 700)
        heroCopyRef.current.style.transform = `translate3d(0, ${shift.toFixed(1)}px, 0)`
        heroCopyRef.current.style.opacity = String(fade)
      }
      if (ledgerRef.current) {
        const rect = ledgerRef.current.getBoundingClientRect()
        const vh = window.innerHeight || 800
        const progress = Math.min(1, Math.max(0, 1 - (rect.top - vh * 0.22) / (vh * 0.65)))
        const tiltX = (1 - progress) * 7.5
        const scale = 0.965 + progress * 0.035
        ledgerRef.current.style.transform = `perspective(1200px) rotateX(${tiltX.toFixed(2)}deg) scale(${scale.toFixed(4)})`
      }
    }
    const onScroll = () => {
      if (!raf) raf = window.requestAnimationFrame(update)
    }
    update()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll, { passive: true })
    return () => {
      if (raf) window.cancelAnimationFrame(raf)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
    }
  }, [])

  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return
    const obs = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            const idx = Number(entry.target.getAttribute('data-stage-index'))
            if (!Number.isNaN(idx)) setActiveStage(idx)
          }
        }
      },
      { rootMargin: '-32% 0px -42% 0px', threshold: 0.1 },
    )
    for (const el of stageRefs.current) {
      if (el) obs.observe(el)
    }
    return () => obs.disconnect()
  }, [])

  const currentStage = STORY_STAGES[activeStage] || STORY_STAGES[0]
  const currentModule = MODULE_DOCK.find((m) => m.id === activeModule) || MODULE_DOCK[0]

  return (
    <div className="min-h-[100dvh] bg-canvas text-ink selection:bg-accent-soft selection:text-accent-ink">
      <ScrollProgressRail />

      {/* Top Floating Glass Header */}
      <header className="sticky top-0 z-40 border-b border-line/80 bg-canvas/75 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-7">
            <BrandMark />
            <nav className="hidden items-center gap-5 text-xs font-medium text-ink-secondary md:flex">
              <a href="#workflow" className="transition-colors hover:text-ink">
                工作流
              </a>
              <a href="#modules" className="transition-colors hover:text-ink">
                核心工作面
              </a>
              <a href="#architecture" className="transition-colors hover:text-ink">
                工程架构
              </a>
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            {apiVersion && (
              <span className="hidden items-center gap-1.5 rounded-full border border-line bg-surface/80 px-2.5 py-1 font-mono text-[11px] text-ink-secondary backdrop-blur sm:inline-flex">
                <span className="relative flex h-1.5 w-1.5">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-500 opacity-75" />
                  <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-500" />
                </span>
                v{apiVersion}
              </span>
            )}
            <button
              type="button"
              onClick={(e) => toggleTheme(e)}
              className="flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-surface/80 text-ink-secondary backdrop-blur transition-all hover:border-line-strong hover:text-ink active:scale-90"
              aria-label="切换明暗主题"
            >
              {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>
            <Link to={entryPath} onMouseEnter={() => prefetchRoute(entryPath)}>
              <Button variant="primary" size="md">
                {entryLabel}
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      {/* ====================================================================
          HERO
         ==================================================================== */}
      <section className="relative overflow-hidden border-b border-line">
        <div className="pointer-events-none absolute inset-0 z-0">
          <MeshAuroraShader palette={heroPalette} speed={0.85} className="opacity-100" />
          <div className="absolute inset-0 opacity-80 dark:opacity-70">
            <DotWarpCanvas gap={28} />
          </div>
          <div className="fluted-glass absolute inset-0 opacity-45 dark:opacity-35" />
          <div className="absolute inset-0 bg-gradient-to-b from-canvas/10 via-transparent to-canvas dark:from-canvas/35 dark:via-canvas/20 dark:to-canvas" />
        </div>

        <div className="relative z-10 mx-auto max-w-6xl px-4 pb-16 pt-12 sm:px-6 sm:pb-24 sm:pt-20">
          <div ref={heroCopyRef} className="will-change-transform">
            <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
              <SuvexAppIcon size={58} animated />

              <OptionSwitcher
                size="sm"
                ariaLabel="切换背景配色"
                value={heroPalette}
                onChange={(v) => setHeroPalette(v as ShaderPalette)}
                options={[
                  { value: 'indigo', label: '极光靛' },
                  { value: 'ctf', label: '青蓝脉冲' },
                  { value: 'studio', label: theme === 'light' ? '晨曦暖玉' : '暖曜石' },
                ]}
              />
            </div>

            <h1 className="max-w-4xl text-4xl font-semibold leading-[1.1] tracking-[-0.038em] text-ink sm:text-6xl">
              自治安全测试，
              <br />
              <span className="kinetic-gradient-text">让每一条结论都有过程可追。</span>
            </h1>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link to={entryPath}>
                <Button variant="primary" size="lg" className="h-11 px-6 shadow-elevated">
                  {entryLabel}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <a href="#workflow">
                <Button
                  variant="secondary"
                  size="lg"
                  className="h-11 bg-surface/80 px-5 backdrop-blur"
                >
                  工作流演示
                  <ArrowDown className="h-3.5 w-3.5" />
                </Button>
              </a>
            </div>
          </div>

          {/* 3D Perspective Telemetry Preview Sheet */}
          <div
            ref={ledgerRef}
            className="mt-12 origin-top will-change-transform transition-transform duration-75 sm:mt-14"
          >
            <SpotlightCard
              intensity="vivid"
              className="overflow-hidden border-line-strong/85 bg-surface/94 shadow-dialog ring-1 ring-inset ring-white/80 backdrop-blur-xl dark:bg-surface/90 dark:ring-white/5"
            >
              <div className="flex items-center justify-between gap-2 border-b border-line bg-subtle/85 px-5 py-3">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-red-400/85" />
                  <span className="h-2.5 w-2.5 rounded-full bg-amber-400/85" />
                  <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/85" />
                </div>
                <Badge
                  pulse
                  className="border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-300"
                >
                  EventBus
                </Badge>
              </div>

              <div className="grid divide-y divide-line md:grid-cols-3 md:divide-x md:divide-y-0">
                <div className="p-5 sm:p-6">
                  <h3 className="text-base font-semibold text-ink">SSE 实时推理与工具流</h3>
                  <div className="mt-4 space-y-1.5 rounded-xl border border-slate-800/90 bg-[#0f121d] p-3.5 font-mono text-[11px] text-slate-300 shadow-inner dark:border-line dark:bg-canvas/90">
                    <div className="flex items-center justify-between">
                      <span className="text-indigo-400">phase:recon</span>
                      <span className="text-slate-500">0.4s</span>
                    </div>
                    <div className="truncate text-slate-100">$ httpx -sc -title -td</div>
                    <div className="flex items-center gap-1.5 text-emerald-400">
                      <CheckCircle2 className="h-3 w-3 shrink-0" />
                      <span>PoC 复现通过 · 已入库</span>
                    </div>
                  </div>
                </div>

                <div className="p-5 sm:p-6">
                  <h3 className="text-base font-semibold text-ink">双轴证据分级</h3>
                  <div className="mt-4 space-y-2.5">
                    <div className="flex items-center justify-between gap-2 rounded-xl border border-line bg-canvas/85 px-3 py-2.5 text-xs">
                      <span className="truncate font-medium text-ink">SQL 注入 · /api/orders</span>
                      <span className="shrink-0 whitespace-nowrap rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[10px] font-medium text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
                        严重 · PoC 确证
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-2 rounded-xl border border-line bg-canvas/85 px-3 py-2.5 text-xs">
                      <span className="truncate font-medium text-ink">越权导出 · /export</span>
                      <span className="shrink-0 whitespace-nowrap rounded-full border border-orange-200 bg-orange-50 px-2 py-0.5 text-[10px] font-medium text-orange-700 dark:border-orange-900 dark:bg-orange-950/60 dark:text-orange-300">
                        高危 · 已确认
                      </span>
                    </div>
                  </div>
                </div>

                <div className="p-5 sm:p-6">
                  <h3 className="text-base font-semibold text-ink">渗透评估 & CTF 夺旗</h3>
                  <div className="mt-4 grid grid-cols-2 gap-2.5 text-xs">
                    <div className="rounded-xl border border-line bg-canvas/85 p-3">
                      <ShieldCheck className="h-4 w-4 text-accent" />
                      <div className="mt-2 font-medium text-ink">渗透评估</div>
                      <div className="mt-0.5 font-mono text-[11px] text-ink-muted">PoC · SARIF</div>
                    </div>
                    <div className="rounded-xl border border-line bg-canvas/85 p-3">
                      <Flag className="h-4 w-4 text-emerald-500" />
                      <div className="mt-2 font-medium text-ink">CTF 夺旗</div>
                      <div className="mt-0.5 font-mono text-[11px] text-ink-muted">MCP · Flag</div>
                    </div>
                  </div>
                </div>
              </div>
            </SpotlightCard>
          </div>

          {/* Kinetic Telemetry Metrics Strip */}
          <ScrollReveal delayMs={80}>
            <div className="mt-8 grid grid-cols-2 gap-3 sm:mt-10 sm:grid-cols-4">
              {[
                { value: 20, suffix: '+', label: '核心模块' },
                { value: 105, suffix: '', label: '安全技能' },
                { value: 24, suffix: '+', label: 'MCP 工具' },
                { value: 50, prefix: '< ', suffix: 'ms', label: '实时推送' },
              ].map((stat) => (
                <SpotlightCard
                  key={stat.label}
                  intensity="subtle"
                  className="bg-surface/80 px-4 py-3.5 text-center backdrop-blur"
                >
                  <div className="font-mono text-2xl font-semibold text-ink">
                    {stat.prefix || ''}
                    <KineticNumber value={stat.value} />
                    {stat.suffix}
                  </div>
                  <div className="mt-1 text-xs text-ink-muted">{stat.label}</div>
                </SpotlightCard>
              ))}
            </div>
          </ScrollReveal>
        </div>
      </section>

      {/* ====================================================================
          SECTION 2: Scrollytelling Workflow
         ==================================================================== */}
      <section id="workflow" className="border-b border-line bg-subtle/70 py-16 dark:bg-subtle/40 sm:py-24">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <ScrollReveal>
            <div className="mb-10 max-w-2xl">
              <h2 className="text-2xl font-semibold tracking-[-0.025em] text-ink sm:text-4xl">
                四阶段自治闭环
              </h2>
            </div>
          </ScrollReveal>

          <div className="grid items-start gap-8 lg:grid-cols-12 lg:gap-10">
            {/* Sticky Live Stage Viewport */}
            <div className="lg:sticky lg:top-24 lg:col-span-6">
              <SpotlightCard
                intensity="vivid"
                className="relative overflow-hidden border-line-strong/85 bg-surface shadow-dialog ring-1 ring-inset ring-white/80 dark:ring-white/5"
              >
                <div className="pointer-events-none absolute inset-0 z-0 opacity-85 dark:opacity-65">
                  <MeshAuroraShader palette={currentStage.palette} speed={0.8} />
                  <div className="fluted-glass absolute inset-0 opacity-25" />
                  <div className="absolute inset-0 bg-gradient-to-b from-surface/40 via-surface/82 to-surface dark:from-surface/65 dark:via-surface/88 dark:to-surface" />
                </div>

                <div className="relative z-10 p-5 sm:p-6">
                  <div className="flex items-center justify-between gap-2 border-b border-line/90 pb-4">
                    <div className="flex items-center gap-3">
                      <TactileAppIcon variant={currentStage.icon} size={42} />
                      <h3 className="text-base font-semibold text-ink">{currentStage.title}</h3>
                    </div>
                    <Badge className="shrink-0 border-accent/25 bg-surface/90 font-mono text-[11px] text-accent-ink shadow-sm dark:border-line dark:bg-subtle dark:text-ink-secondary">
                      {currentStage.step} / 04
                    </Badge>
                  </div>

                  {/* Step Indicator Dots */}
                  <div className="mt-4 flex gap-1.5">
                    {STORY_STAGES.map((st, idx) => (
                      <button
                        key={st.step}
                        type="button"
                        onClick={() => setActiveStage(idx)}
                        className={cn(
                          'h-1.5 flex-1 rounded-full transition-all duration-300',
                          idx === activeStage
                            ? 'bg-accent'
                            : idx < activeStage
                              ? 'bg-accent/40'
                              : 'bg-line-strong/70 dark:bg-line',
                        )}
                        aria-label={`切换到步骤 ${st.step}`}
                      />
                    ))}
                  </div>

                  {/* Live Telemetry Console */}
                  <div className="mt-5 overflow-hidden rounded-xl border border-slate-800/90 bg-[#0f121d] text-slate-200 shadow-elevated dark:border-line dark:bg-canvas/95">
                    <div className="flex items-center gap-2 border-b border-white/10 bg-white/[0.04] px-3.5 py-2 font-mono text-[11px] text-slate-400">
                      <span className="flex items-center gap-1">
                        <span className="h-2 w-2 rounded-full bg-red-400/80" />
                        <span className="h-2 w-2 rounded-full bg-amber-400/80" />
                        <span className="h-2 w-2 rounded-full bg-emerald-400/80" />
                      </span>
                      <Terminal className="ml-1 h-3 w-3 text-indigo-400" />
                      <span>sandbox://suvex/{currentStage.step}</span>
                    </div>
                    <div className="space-y-2 p-4 font-mono text-[11.5px] leading-relaxed">
                      {currentStage.terminalLines.map((line, i) => (
                        <div
                          key={`${currentStage.step}-${i}`}
                          className={cn(
                            'break-all rounded-md px-2.5 py-1.5 transition-all',
                            line.tone === 'cmd' && 'bg-white/[0.06] text-slate-100',
                            line.tone === 'info' && 'text-slate-300',
                            line.tone === 'ok' && 'text-emerald-400',
                            line.tone === 'flag' &&
                              'border border-emerald-400/45 bg-emerald-500/15 font-semibold text-emerald-300',
                          )}
                        >
                          {line.text}
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Stage Mini Metrics */}
                  <div className="mt-4 grid grid-cols-2 gap-2.5">
                    {currentStage.metrics.map((m) => (
                      <div
                        key={m.label}
                        className="rounded-xl border border-line bg-subtle/75 px-3.5 py-2.5 dark:border-line-subtle dark:bg-subtle/60"
                      >
                        <div className="text-[11px] text-ink-muted">{m.label}</div>
                        <div className="mt-0.5 font-mono text-xs font-semibold text-ink">
                          {m.value}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </SpotlightCard>
            </div>

            {/* Right Column: Interactive Stage Cards */}
            <div className="space-y-4 lg:col-span-6">
              {STORY_STAGES.map((stage, idx) => {
                const isActive = idx === activeStage
                return (
                  <div
                    key={stage.step}
                    ref={(el) => {
                      stageRefs.current[idx] = el
                    }}
                    data-stage-index={idx}
                    onClick={() => setActiveStage(idx)}
                    className={cn(
                      'cursor-pointer rounded-2xl border p-5 transition-all duration-300 sm:p-6',
                      isActive
                        ? 'border-accent/65 bg-surface shadow-elevated ring-2 ring-accent/15 dark:border-accent/70 dark:ring-1 dark:ring-accent/25'
                        : 'border-line bg-surface/90 shadow-editorial hover:border-accent/40 hover:bg-surface dark:bg-surface/55 dark:opacity-75 dark:hover:border-line-strong dark:hover:opacity-100',
                    )}
                  >
                    <div className="flex items-center gap-3.5">
                      <span
                        className={cn(
                          'flex h-8 w-8 shrink-0 items-center justify-center rounded-lg font-mono text-xs font-semibold transition-colors',
                          isActive
                            ? 'bg-accent text-white shadow-sm'
                            : 'bg-subtle text-ink-muted',
                        )}
                      >
                        {stage.step}
                      </span>
                      <h3 className="text-base font-semibold tracking-[-0.02em] text-ink sm:text-lg">
                        {stage.title}
                      </h3>
                    </div>
                    <div className="mt-3.5 flex flex-wrap gap-1.5 pl-[46px]">
                      {stage.tags.map((tag) => (
                        <Badge
                          key={tag}
                          className="border-line bg-subtle text-[11px] text-ink-secondary"
                        >
                          {tag}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      </section>

      {/* ====================================================================
          SECTION 3: Tactile App Icon Dock
         ==================================================================== */}
      <section id="modules" className="border-b border-line py-16 sm:py-24">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <ScrollReveal>
            <div className="mx-auto max-w-2xl text-center">
              <h2 className="text-2xl font-semibold tracking-[-0.025em] text-ink sm:text-4xl">
                六大核心工作面
              </h2>
            </div>
          </ScrollReveal>

          {/* Interactive Icon Dock */}
          <ScrollReveal delayMs={80}>
            <div className="mx-auto mt-10 flex max-w-3xl flex-wrap items-center justify-center gap-2.5 rounded-2xl border border-line bg-surface/95 p-3.5 shadow-elevated ring-1 ring-inset ring-white/80 backdrop-blur dark:bg-surface/85 dark:ring-white/5 sm:gap-3 sm:p-4">
              {MODULE_DOCK.map((mod) => {
                const selected = mod.id === activeModule
                return (
                  <button
                    key={mod.id}
                    type="button"
                    onMouseEnter={() => setActiveModule(mod.id)}
                    onClick={() => setActiveModule(mod.id)}
                    className={cn(
                      'group flex flex-col items-center gap-2 rounded-xl px-3.5 py-3 transition-all duration-200',
                      selected
                        ? '-translate-y-1 bg-accent-soft/75 shadow-editorial ring-1 ring-accent/40 dark:bg-subtle'
                        : 'hover:-translate-y-1 hover:bg-subtle/75',
                    )}
                  >
                    <TactileAppIcon
                      variant={mod.id}
                      size={48}
                      className={cn(selected && 'scale-105')}
                    />
                    <span
                      className={cn(
                        'text-[11px] font-medium transition-colors',
                        selected ? 'text-ink' : 'text-ink-muted group-hover:text-ink',
                      )}
                    >
                      {mod.name}
                    </span>
                  </button>
                )
              })}
            </div>
          </ScrollReveal>

          {/* Selected Module Spotlight Showcase */}
          <ScrollReveal delayMs={140}>
            <SpotlightCard
              intensity="vivid"
              className="mx-auto mt-6 max-w-3xl border-line-strong/70 bg-surface p-5 shadow-elevated sm:p-6"
            >
              <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-4">
                  <TactileAppIcon variant={currentModule.id} size={52} />
                  <div>
                    <h3 className="text-base font-semibold text-ink">{currentModule.name}</h3>
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {currentModule.highlights.map((h) => (
                        <Badge key={h} className="border-line bg-subtle text-[11px] text-ink">
                          <CheckCircle2 className="h-3 w-3 text-accent" />
                          {h}
                        </Badge>
                      ))}
                    </div>
                  </div>
                </div>

                <Link
                  to={entryPath === '/overview' ? currentModule.path : entryPath}
                  className="shrink-0"
                >
                  <Button variant="primary" size="sm" className="whitespace-nowrap">
                    前往体验
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </div>
            </SpotlightCard>
          </ScrollReveal>
        </div>
      </section>

      {/* ====================================================================
          SECTION 4: Architecture Bento Grid
         ==================================================================== */}
      <section id="architecture" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 sm:py-24">
        <ScrollReveal>
          <div className="mb-10 max-w-2xl">
            <h2 className="text-2xl font-semibold tracking-[-0.025em] text-ink sm:text-3xl">
              工程架构
            </h2>
          </div>
        </ScrollReveal>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {ARCHITECTURE_PILLARS.map((item, idx) => {
            const Icon = item.icon
            return (
              <ScrollReveal key={item.title} delayMs={idx * 65}>
                <SpotlightCard className="h-full p-5 transition-transform duration-200 hover:-translate-y-0.5">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-subtle text-accent shadow-editorial">
                    <Icon className="h-4 w-4" />
                  </div>
                  <h3 className="mt-4 text-sm font-semibold text-ink">{item.title}</h3>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {item.specs.map((spec) => (
                      <Badge
                        key={spec}
                        className="border-line bg-subtle font-mono text-[11px] text-ink-secondary"
                      >
                        {spec}
                      </Badge>
                    ))}
                  </div>
                </SpotlightCard>
              </ScrollReveal>
            )
          })}
        </div>

        {/* Closing Shader CTA Banner */}
        <ScrollReveal delayMs={100}>
          <div className="relative mt-14 overflow-hidden rounded-2xl border border-line-strong/85 bg-surface p-7 shadow-dialog ring-1 ring-inset ring-white/80 dark:ring-white/5 sm:mt-16 sm:p-10">
            <div className="pointer-events-none absolute inset-0 z-0 opacity-95 dark:opacity-85">
              <MeshAuroraShader palette="ctf" speed={0.7} />
              <div className="fluted-glass absolute inset-0 opacity-30" />
              <div className="absolute inset-0 bg-gradient-to-r from-surface/72 via-surface/46 to-surface/14 dark:from-surface/90 dark:via-surface/75 dark:to-surface/60" />
            </div>
            <div className="relative z-10 flex flex-col items-start justify-between gap-6 sm:flex-row sm:items-center">
              <div className="flex items-center gap-4">
                <SuvexAppIcon size={54} animated />
                <h3 className="text-xl font-semibold tracking-[-0.02em] text-ink sm:text-2xl">
                  启动下一次安全评估或 CTF 夺旗
                </h3>
              </div>
              <Link to={entryPath} className="shrink-0">
                <Button variant="primary" size="lg" className="h-11 px-6 shadow-elevated">
                  {entryLabel}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
            </div>
          </div>
        </ScrollReveal>
      </section>

      <footer className="border-t border-line py-7">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 font-mono text-xs text-ink-muted sm:px-6">
          <span>Suvex 2.4</span>
          <span>Apache-2.0</span>
        </div>
      </footer>
    </div>
  )
}
