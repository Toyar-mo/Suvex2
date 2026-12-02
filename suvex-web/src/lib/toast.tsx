import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from 'react'
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react'
import { cn } from '@/lib/cn'

type ToastTone = 'default' | 'success' | 'error'

interface ToastItem {
  id: string
  message: string
  tone: ToastTone
  closing?: boolean
}

interface ToastContextValue {
  push: (message: string, tone?: ToastTone) => void
}

const ToastContext = createContext<ToastContextValue | null>(null)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const timersRef = useRef<Map<string, number>>(new Map())

  const dismiss = useCallback((id: string) => {
    const existing = timersRef.current.get(id)
    if (existing) {
      window.clearTimeout(existing)
      timersRef.current.delete(id)
    }
    setItems((prev) => prev.map((item) => (item.id === id ? { ...item, closing: true } : item)))
    window.setTimeout(() => {
      setItems((prev) => prev.filter((item) => item.id !== id))
    }, 200)
  }, [])

  const scheduleDismiss = useCallback(
    (id: string, delay = 4200) => {
      const existing = timersRef.current.get(id)
      if (existing) window.clearTimeout(existing)
      const timer = window.setTimeout(() => dismiss(id), delay)
      timersRef.current.set(id, timer)
    },
    [dismiss],
  )

  const pauseDismiss = useCallback((id: string) => {
    const existing = timersRef.current.get(id)
    if (existing) {
      window.clearTimeout(existing)
      timersRef.current.delete(id)
    }
  }, [])

  const push = useCallback(
    (message: string, tone: ToastTone = 'default') => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
      setItems((prev) => [...prev.slice(-3), { id, message, tone }])
      scheduleDismiss(id, 4200)
    },
    [scheduleDismiss],
  )

  return (
    <ToastContext.Provider value={{ push }}>
      {children}
      <div className="pointer-events-none fixed inset-x-3 bottom-[calc(4.5rem+env(safe-area-inset-bottom,0px))] z-[100] flex flex-col gap-2 sm:inset-x-auto sm:bottom-5 sm:right-5 sm:max-w-sm">
        {items.map((item) => (
          <div
            key={item.id}
            role="status"
            onMouseEnter={() => pauseDismiss(item.id)}
            onMouseLeave={() => scheduleDismiss(item.id, 1800)}
            className={cn(
              'suvex-toast pointer-events-auto relative flex items-start gap-2.5 overflow-hidden rounded-xl border bg-surface/95 px-3.5 py-2.5 text-[13.5px] shadow-elevated backdrop-blur',
              item.closing ? 'suvex-toast-out' : 'suvex-toast-in',
              item.tone === 'error'
                ? 'border-red-300 text-red-800 dark:border-red-900 dark:text-red-300'
                : item.tone === 'success'
                  ? 'border-emerald-300 text-emerald-900 dark:border-emerald-900 dark:text-emerald-300'
                  : 'border-line text-ink',
            )}
          >
            {item.tone === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
            ) : item.tone === 'error' ? (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600 dark:text-red-400" />
            ) : (
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
            )}
            <span className="flex-1 leading-snug">{item.message}</span>
            <button
              type="button"
              onClick={() => dismiss(item.id)}
              className="rounded p-0.5 text-ink-muted transition-colors hover:bg-wash hover:text-ink active:scale-90"
              aria-label="关闭通知"
            >
              <X className="h-3.5 w-3.5" />
            </button>
            <span
              aria-hidden="true"
              className={cn(
                'suvex-toast-bar absolute bottom-0 left-0 right-0 h-[2px] opacity-65',
                item.tone === 'error'
                  ? 'bg-red-500'
                  : item.tone === 'success'
                    ? 'bg-emerald-500'
                    : 'bg-accent',
              )}
            />
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside ToastProvider')
  return ctx
}
