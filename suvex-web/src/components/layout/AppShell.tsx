import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Bell,
  Check,
  ChevronRight,
  LogOut,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Sun,
  X,
} from 'lucide-react'
import { NAV_GROUPS, NAV_ITEMS, isNavActive } from '@/navigation'
import { api, ApiClientError } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useTheme } from '@/lib/theme'
import { useToast } from '@/lib/toast'
import { prefetchRoute } from '@/lib/routePreload'
import { cn } from '@/lib/cn'
import type { ChatApprovalOut } from '@/types/api'
import { CommandPalette } from '@/components/layout/CommandPalette'
import { ModuleTactileIcon, SuvexAppIcon } from '@/components/ui/AppIcons'
import { ScrollProgressRail } from '@/components/ui/MotionPrimitives'
import { Badge, Button, Drawer } from '@/components/ui/primitives'

export function BrandMark({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <SuvexAppIcon size={30} animated />
      {!compact && (
        <div className="flex items-baseline gap-1.5">
          <span className="text-sm font-semibold tracking-[-0.02em] text-ink">Suvex</span>
          <span className="rounded-md border border-accent/25 bg-accent-soft px-1.5 py-0.5 font-mono text-[10px] font-semibold text-accent-ink">
            2.4
          </span>
        </div>
      )}
    </div>
  )
}

export function AppShell({ children }: { children?: ReactNode }) {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const { push } = useToast()

  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [cmdOpen, setCmdOpen] = useState(false)
  const [approvalsOpen, setApprovalsOpen] = useState(false)
  const [pendingApprovals, setPendingApprovals] = useState<ChatApprovalOut[]>([])
  const [approvalsLoading, setApprovalsLoading] = useState(false)
  const [approvalsError, setApprovalsError] = useState<string | null>(null)
  const [decidingAction, setDecidingAction] = useState<{ id: string; approve: boolean } | null>(null)
  const mountedRef = useRef(true)
  const navRef = useRef<HTMLElement | null>(null)
  const [indicator, setIndicator] = useState<{ top: number; height: number; visible: boolean }>({
    top: 0,
    height: 0,
    visible: false,
  })

  const currentNav = NAV_ITEMS.find((item) => isNavActive(item, pathname))
  const fillsViewport = Boolean(currentNav?.fillsViewport)
  const isSecondaryActive = Boolean(currentNav && currentNav.tier !== 'primary')
  const [moreOpen, setMoreOpen] = useState(isSecondaryActive)

  useEffect(() => {
    if (isSecondaryActive) setMoreOpen(true)
  }, [isSecondaryActive])

  useEffect(() => {
    setMobileOpen(false)
    if (!fillsViewport && typeof window !== 'undefined') {
      window.scrollTo({ top: 0, behavior: 'auto' })
    }
  }, [pathname, fillsViewport])

  useEffect(() => {
    if (!mobileOpen) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => {
      document.body.style.overflow = prev
      window.removeEventListener('keydown', onKey)
    }
  }, [mobileOpen])

  // Smoothly glide the desktop sidebar active indicator bar to the newly active item
  useLayoutEffect(() => {
    const navEl = navRef.current
    if (!navEl || collapsed) {
      setIndicator((prev) => (prev.visible ? { ...prev, visible: false } : prev))
      return
    }
    const activeEl = navEl.querySelector<HTMLElement>('[data-nav-active="true"]')
    if (!activeEl) {
      setIndicator((prev) => (prev.visible ? { ...prev, visible: false } : prev))
      return
    }
    setIndicator({
      top: activeEl.offsetTop + 6,
      height: Math.max(16, activeEl.offsetHeight - 12),
      visible: true,
    })
  }, [pathname, collapsed, moreOpen])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setCmdOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const loadPendingApprovals = async (showSpinner = false) => {
    if (!user) return
    if (showSpinner) {
      setApprovalsLoading(true)
      setApprovalsError(null)
    }
    try {
      const rows = await api.listApprovals('pending', 30)
      if (!mountedRef.current) return
      setPendingApprovals(Array.isArray(rows) ? rows : [])
      setApprovalsError(null)
    } catch (err) {
      if (!mountedRef.current) return
      if (showSpinner) {
        setApprovalsError(err instanceof ApiClientError ? err.message : '加载待审批队列失败')
      }
    } finally {
      if (mountedRef.current && showSpinner) setApprovalsLoading(false)
    }
  }

  useEffect(() => {
    if (!user) return
    void loadPendingApprovals(false)
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void loadPendingApprovals(false)
    }, 30000)
    return () => window.clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.username])

  const openApprovalsDrawer = () => {
    setApprovalsOpen(true)
    void loadPendingApprovals(true)
  }

  const handleQuickApprove = async (item: ChatApprovalOut, approve: boolean) => {
    setDecidingAction({ id: item.id, approve })
    try {
      await api.approveChatTool(item.sessionId, item.id, approve)
      if (!mountedRef.current) return
      setPendingApprovals((prev) => prev.filter((row) => row.id !== item.id))
      push(approve ? `已批准 ${item.toolName}` : `已拒绝 ${item.toolName}`, 'success')
      void loadPendingApprovals(false)
    } catch (err) {
      push(err instanceof ApiClientError ? err.message : '审批操作失败', 'error')
    } finally {
      if (mountedRef.current) setDecidingAction(null)
    }
  }

  const handleLogout = async () => {
    await logout()
    navigate('/login', { replace: true })
  }

  const sidebarContent = (isMobile = false) => {
    const isCompact = !isMobile && collapsed
    return (
      <div className="flex h-full flex-col bg-subtle">
        <div
          className={cn(
            'flex h-14 items-center border-b border-line px-3.5',
            isCompact ? 'justify-center' : 'justify-between',
          )}
        >
          <Link to="/overview" className="focus:outline-none">
            <BrandMark compact={isCompact} />
          </Link>
          {isMobile ? (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg p-1.5 text-ink-muted hover:bg-wash hover:text-ink"
              aria-label="关闭导航"
            >
              <X className="h-4 w-4" />
            </button>
          ) : (
            !isCompact && (
              <button
                type="button"
                onClick={() => setCollapsed(true)}
                className="rounded-md p-1 text-ink-muted hover:bg-wash hover:text-ink"
                title="收起侧栏"
              >
                <PanelLeftClose className="h-4 w-4" />
              </button>
            )
          )}
        </div>

        {/* Command Bar Trigger */}
        <div className="px-3 pt-3">
          <button
            type="button"
            onClick={() => setCmdOpen(true)}
            className={cn(
              'flex w-full items-center rounded-lg border border-line bg-surface text-xs text-ink-muted shadow-editorial transition-colors hover:border-line-strong hover:text-ink',
              isCompact ? 'justify-center p-2' : 'justify-between px-2.5 py-1.5',
            )}
            title="搜索或快速跳转 (⌘K)"
          >
            <span className="flex items-center gap-2">
              <Search className="h-3.5 w-3.5" />
              {!isCompact && <span>快速跳转...</span>}
            </span>
            {!isCompact && (
              <kbd className="rounded border border-line bg-subtle px-1 py-0.5 font-mono text-[10px]">
                ⌘K
              </kbd>
            )}
          </button>
        </div>

        {/* Nav Groups */}
        <nav
          ref={!isMobile ? navRef : undefined}
          className="relative flex-1 space-y-5 overflow-y-auto px-3 py-4"
        >
          {/* Gliding Spring Active Indicator (Desktop Expanded) */}
          {!isMobile && !isCompact && (
            <span
              aria-hidden="true"
              style={{
                transform: `translate3d(0, ${indicator.top}px, 0)`,
                height: `${indicator.height}px`,
                opacity: indicator.visible ? 1 : 0,
              }}
              className="pointer-events-none absolute left-3 top-0 z-10 w-[3px] rounded-full bg-accent shadow-[0_0_8px_rgba(79,70,229,0.5)] transition-[transform,height,opacity] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)]"
            />
          )}
          {/* P1-4：7 核心区主导航（精简信息架构，老路由全部收纳进下方可折叠专业模块且保持直达兼容） */}
          <div>
            {!isCompact && (
              <p className="mb-1.5 px-2 text-[10px] font-medium uppercase tracking-[0.12em] text-ink-muted">
                核心工作台
              </p>
            )}
            <div className="space-y-0.5">
              {NAV_ITEMS.filter((i) => i.tier === 'primary').map((item) => {
                const active = isNavActive(item, pathname)
                const Icon = item.icon
                return (
                  <Link
                    key={item.id}
                    to={item.path}
                    data-nav-active={active ? 'true' : undefined}
                    onMouseEnter={() => prefetchRoute(item.path)}
                    onFocus={() => prefetchRoute(item.path)}
                    title={isCompact ? item.label : undefined}
                    className={cn(
                      'group relative flex items-center gap-2.5 rounded-lg text-[13.5px] font-medium transition-all duration-150 active:scale-[0.985]',
                      isCompact ? 'justify-center p-2' : 'px-2.5 py-2',
                      active
                        ? 'bg-surface text-ink shadow-editorial ring-1 ring-accent/25 dark:ring-line'
                        : 'text-ink-secondary hover:translate-x-[2px] hover:bg-wash/75 hover:text-ink',
                    )}
                  >
                    {active && isMobile && (
                      <span className="absolute bottom-1.5 left-0 top-1.5 w-[2.5px] rounded-full bg-accent" />
                    )}
                    {active ? (
                      <ModuleTactileIcon moduleId={item.id} icon={Icon} size="xs" />
                    ) : (
                      <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-[7px] text-ink-muted transition-colors group-hover:bg-surface group-hover:text-ink">
                        <Icon className="h-3.5 w-3.5" strokeWidth={1.8} />
                      </span>
                    )}
                    {!isCompact && <span className="truncate">{item.label}</span>}
                  </Link>
                )
              })}
            </div>
          </div>

          {/* 折叠专业模块抽屉（保留全部 15 个原有子工作面与直达链接） */}
          <div className="border-t border-line/70 pt-3">
            {!isCompact && (
              <button
                type="button"
                onClick={() => setMoreOpen((v) => !v)}
                className="mb-1.5 flex w-full items-center justify-between rounded-md px-2 py-1 text-[11px] font-medium tracking-[0.06em] text-ink-muted transition-colors hover:bg-wash/60 hover:text-ink"
              >
                <span>
                  专业子模块 ({NAV_ITEMS.filter((i) => i.tier !== 'primary').length})
                </span>
                <ChevronRight
                  className={cn(
                    'h-3.5 w-3.5 transition-transform duration-200 ease-[cubic-bezier(0.22,1,0.36,1)]',
                    moreOpen && 'rotate-90',
                  )}
                />
              </button>
            )}
            <div className="suvex-accordion" data-open={moreOpen || isCompact ? 'true' : 'false'}>
              <div>
                {NAV_GROUPS.map((group) => {
                  const items = NAV_ITEMS.filter((i) => i.group === group.id && i.tier !== 'primary')
                  if (items.length === 0) return null
                  return (
                    <div key={group.id} className="mt-2.5 first:mt-0">
                      {!isCompact && (
                        <p className="mb-1 px-2 text-[10.5px] font-medium tracking-[0.05em] text-ink-muted/80">
                          {group.label}
                        </p>
                      )}
                      <div className="space-y-0.5">
                        {items.map((item) => {
                          const active = isNavActive(item, pathname)
                          const Icon = item.icon
                          return (
                            <Link
                              key={item.id}
                              to={item.path}
                              data-nav-active={active ? 'true' : undefined}
                              onMouseEnter={() => prefetchRoute(item.path)}
                              onFocus={() => prefetchRoute(item.path)}
                              title={isCompact ? item.label : undefined}
                              className={cn(
                                'group relative flex items-center gap-2.5 rounded-lg text-[13px] font-medium transition-all duration-150 active:scale-[0.985]',
                                isCompact ? 'justify-center p-2' : 'px-2.5 py-1.5',
                                active
                                  ? 'bg-surface text-ink shadow-editorial ring-1 ring-accent/25 dark:ring-line'
                                  : 'text-ink-secondary hover:translate-x-[2px] hover:bg-wash/75 hover:text-ink',
                              )}
                            >
                              {active && isMobile && (
                                <span className="absolute bottom-1.5 left-0 top-1.5 w-[2.5px] rounded-full bg-accent" />
                              )}
                              {active ? (
                                <ModuleTactileIcon moduleId={item.id} icon={Icon} size="xs" />
                              ) : (
                                <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-[7px] text-ink-muted transition-colors group-hover:bg-surface group-hover:text-ink">
                                  <Icon className="h-3.5 w-3.5" strokeWidth={1.8} />
                                </span>
                              )}
                              {!isCompact && <span className="truncate">{item.label}</span>}
                            </Link>
                          )
                        })}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </div>
        </nav>

        {/* Footer Controls */}
        <div className="border-t border-line p-3">
          {isCompact ? (
            <div className="flex flex-col items-center gap-1.5">
              <button
                type="button"
                onClick={openApprovalsDrawer}
                className="relative rounded-lg p-2 text-ink-muted transition-colors hover:bg-wash hover:text-ink active:scale-95"
                title="待审批队列"
              >
                <Bell className="h-4 w-4" />
                {pendingApprovals.length > 0 && (
                  <span className="absolute right-0.5 top-0.5 flex h-3.5 min-w-[14px] items-center justify-center rounded-full bg-accent px-1 font-mono text-[9px] font-semibold text-white">
                    {pendingApprovals.length}
                  </span>
                )}
              </button>
              <button
                type="button"
                onClick={() => setCollapsed(false)}
                className="rounded-lg p-2 text-ink-muted transition-colors hover:bg-wash hover:text-ink active:scale-95"
                title="展开侧栏"
              >
                <PanelLeftOpen className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={(e) => toggleTheme(e)}
                className="rounded-lg p-2 text-ink-muted transition-colors hover:bg-wash hover:text-ink active:scale-95"
                title="切换明暗主题"
              >
                {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
              </button>
            </div>
          ) : (
            <div className="space-y-2">
              <div className="flex items-center justify-between rounded-lg border border-line bg-surface px-2.5 py-2">
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-ink">
                    {user?.username || 'admin'}
                  </p>
                  <p className="truncate text-[10px] text-ink-muted">
                    {user?.role === 'admin' ? '管理员会话' : '操作员'}
                  </p>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={openApprovalsDrawer}
                    className="relative rounded-md p-1.5 text-ink-muted transition-all hover:bg-wash hover:text-ink active:scale-90"
                    title="待审批队列"
                  >
                    <Bell className="h-3.5 w-3.5" />
                    {pendingApprovals.length > 0 && (
                      <span className="absolute -right-0.5 -top-0.5 flex h-3.5 min-w-[14px] items-center justify-center rounded-full bg-accent px-1 font-mono text-[9px] font-semibold text-white">
                        {pendingApprovals.length}
                      </span>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={(e) => toggleTheme(e)}
                    className="rounded-md p-1.5 text-ink-muted transition-all hover:bg-wash hover:text-ink active:scale-90"
                    title={theme === 'light' ? '切换深色模式' : '切换浅色模式'}
                  >
                    {theme === 'light' ? (
                      <Moon className="h-3.5 w-3.5" />
                    ) : (
                      <Sun className="h-3.5 w-3.5" />
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="rounded-md p-1.5 text-ink-muted transition-all hover:bg-wash hover:text-red-600 active:scale-90"
                    title="退出登录"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    )
  }

  const mobileDockIds = ['overview', 'engagements', 'chat', 'findings', 'ctf'] as const
  const mobileDockItems = mobileDockIds
    .map((id) => NAV_ITEMS.find((item) => item.id === id))
    .filter((item): item is (typeof NAV_ITEMS)[number] => Boolean(item))

  return (
    <div
      className={cn(
        'flex bg-canvas text-ink',
        fillsViewport ? 'h-[100dvh] overflow-hidden' : 'min-h-[100dvh]',
      )}
    >
      {!fillsViewport && <ScrollProgressRail />}
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          'sticky top-0 hidden h-[100dvh] shrink-0 border-r border-line transition-[width] duration-200 md:block',
          collapsed ? 'w-16' : 'w-[236px]',
        )}
      >
        {sidebarContent(false)}
      </aside>

      {/* Mobile Drawer Sidebar */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="suvex-backdrop-in fixed inset-0 bg-black/38 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="suvex-drawer-left-in safe-pt safe-pb relative z-10 h-[100dvh] w-[min(17.5rem,82vw)] border-r border-line shadow-dialog">
            {sidebarContent(true)}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div
        className={cn(
          'flex min-w-0 flex-1 flex-col',
          fillsViewport && 'h-full min-h-0 overflow-hidden',
        )}
      >
        {/* Mobile Topbar */}
        <header className="safe-pt sticky top-0 z-30 flex min-h-[3.25rem] shrink-0 items-center justify-between gap-2 border-b border-line bg-surface/92 px-3 py-1.5 backdrop-blur-md md:hidden">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-ink-secondary transition-colors hover:bg-wash active:scale-95"
              aria-label="打开菜单"
            >
              <Menu className="h-4.5 w-4.5" />
            </button>
            <BrandMark compact />
            <span className="truncate text-sm font-semibold tracking-[-0.015em] text-ink">
              {currentNav?.label || 'Suvex 2'}
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-0.5">
            <button
              type="button"
              onClick={openApprovalsDrawer}
              className="relative flex h-9 w-9 items-center justify-center rounded-lg text-ink-secondary transition-colors hover:bg-wash active:scale-95"
              aria-label="待审批队列"
            >
              <Bell className="h-4 w-4" />
              {pendingApprovals.length > 0 && (
                <span className="absolute right-1 top-1 flex h-3.5 min-w-[14px] items-center justify-center rounded-full bg-accent px-1 font-mono text-[9px] font-semibold text-white">
                  {pendingApprovals.length}
                </span>
              )}
            </button>
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              className="flex h-9 w-9 items-center justify-center rounded-lg text-ink-secondary transition-colors hover:bg-wash active:scale-95"
              aria-label="快速跳转"
            >
              <Search className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={(e) => toggleTheme(e)}
              className="flex h-9 w-9 items-center justify-center rounded-lg text-ink-secondary transition-colors hover:bg-wash active:scale-95"
              aria-label="切换主题"
            >
              {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>
          </div>
        </header>

        <main
          className={cn(
            'min-w-0 flex-1',
            fillsViewport
              ? 'flex min-h-0 flex-col overflow-hidden'
              : 'mx-auto w-full max-w-[1260px] px-3.5 py-4 pb-[calc(5rem+env(safe-area-inset-bottom,0px))] sm:px-6 sm:py-7 md:px-8 md:py-9 md:pb-9',
          )}
        >
          {fillsViewport ? (
            <div key={pathname} className="page-fade flex h-full min-h-0 flex-1 flex-col">
              {children ?? <Outlet />}
            </div>
          ) : (
            <div key={pathname} className="page-enter">
              {children ?? <Outlet />}
            </div>
          )}
        </main>

        {/* Mobile Bottom Tab Bar (5 core destinations, hidden on full-viewport chat/activity streams) */}
        {!fillsViewport && (
          <nav
            aria-label="移动端底部导航"
            className="safe-pb fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/92 backdrop-blur-md md:hidden"
          >
            <div className="grid grid-cols-5 px-1 py-1">
              {mobileDockItems.map((item) => {
                const active = isNavActive(item, pathname)
                const Icon = item.icon
                return (
                  <Link
                    key={item.id}
                    to={item.path}
                    onTouchStart={() => prefetchRoute(item.path)}
                    className={cn(
                      'relative flex flex-col items-center justify-center gap-0.5 rounded-xl py-1.5 text-[11px] font-medium transition-colors active:scale-95',
                      active ? 'text-accent' : 'text-ink-muted hover:text-ink',
                    )}
                  >
                    {active && (
                      <span className="absolute top-0.5 h-[2.5px] w-6 rounded-full bg-accent" />
                    )}
                    <Icon className="h-[18px] w-[18px]" strokeWidth={active ? 2.1 : 1.75} />
                    <span className="leading-none">{item.shortLabel || item.label}</span>
                  </Link>
                )
              })}
            </div>
          </nav>
        )}
      </div>

      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} />

      <Drawer
        open={approvalsOpen}
        onClose={() => setApprovalsOpen(false)}
        title={`待审批队列 (${pendingApprovals.length})`}
      >
        <div className="space-y-3">
          {approvalsLoading ? (
            <p className="py-10 text-center text-xs text-ink-muted">正在加载待审批队列…</p>
          ) : approvalsError ? (
            <div className="space-y-2 py-8 text-center text-xs text-danger">
              <p>{approvalsError}</p>
              <Button size="sm" variant="secondary" onClick={() => void loadPendingApprovals(true)}>
                重试
              </Button>
            </div>
          ) : pendingApprovals.length === 0 ? (
            <p className="py-10 text-center text-xs text-ink-muted">当前无待审批的高危或 Plan-Drift 动作</p>
          ) : (
            pendingApprovals.map((item) => {
              const hasArgs = item.toolArgs && Object.keys(item.toolArgs).length > 0
              const busyRow = decidingAction?.id === item.id
              return (
                <div key={item.id} className="space-y-2 rounded-lg border border-line bg-subtle/40 p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="min-w-0 truncate font-mono font-semibold text-ink">{item.toolName}</span>
                    <Badge className="max-w-[140px] shrink-0 truncate whitespace-nowrap">
                      {item.sessionTitle || item.sessionId.slice(0, 8)}
                    </Badge>
                  </div>
                  {hasArgs && (
                    <pre className="max-h-28 overflow-auto rounded border border-line bg-surface p-2 font-mono text-[10.5px] text-ink-secondary">
                      {JSON.stringify(item.toolArgs, null, 2)}
                    </pre>
                  )}
                  <div className="flex justify-end gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={busyRow}
                      loading={busyRow && decidingAction?.approve === false}
                      onClick={() => void handleQuickApprove(item, false)}
                    >
                      <X className="h-3.5 w-3.5" />
                      拒绝
                    </Button>
                    <Button
                      size="sm"
                      variant="primary"
                      disabled={busyRow}
                      loading={busyRow && decidingAction?.approve === true}
                      onClick={() => void handleQuickApprove(item, true)}
                    >
                      <Check className="h-3.5 w-3.5" />
                      批准执行
                    </Button>
                  </div>
                </div>
              )
            })
          )}
        </div>
      </Drawer>
    </div>
  )
}
