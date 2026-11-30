import { Suspense, lazy, useEffect, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { Flag, Loader2, Siren } from 'lucide-react'
import { OptionSwitcher } from '@/components/ui/primitives'

const CtfPage = lazy(() => import('@/pages/CtfPage').then((m) => ({ default: m.CtfPage })))
const IrPage = lazy(() => import('@/pages/IrPage').then((m) => ({ default: m.IrPage })))

export function ArenaPage({ initialTab = 'ctf' }: { initialTab?: 'ctf' | 'ir' }) {
  const location = useLocation()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()

  const resolveMode = (): 'ctf' | 'ir' => {
    const tab = searchParams.get('tab')
    if (tab === 'ir') return 'ir'
    if (tab === 'ctf') return 'ctf'
    if (location.pathname === '/ir') return 'ir'
    return initialTab
  }

  const [mode, setMode] = useState<'ctf' | 'ir'>(resolveMode)

  useEffect(() => {
    setMode(resolveMode())
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.pathname, searchParams, initialTab])

  const handleSwitch = (next: 'ctf' | 'ir') => {
    setMode(next)
    if (next === 'ir') {
      navigate('/arena?tab=ir', { replace: true })
    } else {
      navigate('/arena', { replace: true })
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <OptionSwitcher
          mode="tabs"
          ariaLabel="专项竞技场模式"
          tone="accent"
          value={mode}
          onChange={handleSwitch}
          options={[
            { value: 'ctf', label: 'CTF 夺旗', icon: <Flag className="h-3.5 w-3.5" /> },
            { value: 'ir', label: '应急取证', icon: <Siren className="h-3.5 w-3.5" /> },
          ]}
        />
      </div>

      <Suspense
        fallback={
          <div className="flex min-h-[30vh] items-center justify-center text-xs text-ink-muted">
            <Loader2 className="mr-2 h-4 w-4 animate-spin text-accent" />
            加载中…
          </div>
        }
      >
        {mode === 'ctf' ? <CtfPage /> : <IrPage />}
      </Suspense>
    </div>
  )
}
