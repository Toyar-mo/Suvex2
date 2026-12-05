import { useId } from 'react'
import type { LucideIcon } from 'lucide-react'
import type { ShaderPalette } from '@/components/ui/ShaderCanvas'
import { cn } from '@/lib/cn'

/* --------------------------------------------------------------------------
   Tactile Soft-3D Playful App Icons
   Inspired by chunkithwang/design-playful-app-icons
   Metaphor: Autonomous Security Sentinel (Layered Squircle + Prism Shield + Beacon)
   Crisp legibility verified from 24px -> 32px -> 64px -> 128px
   -------------------------------------------------------------------------- */

export function SuvexAppIcon({
  size = 32,
  className,
  animated = false,
}: {
  size?: number
  className?: string
  animated?: boolean
}) {
  const uid = useId().replace(/:/g, '')
  const bgId = `svx-bg-${uid}`
  const rimId = `svx-rim-${uid}`
  const prismId = `svx-prism-${uid}`
  const coreId = `svx-core-${uid}`
  const glowId = `svx-glow-${uid}`

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn(
        'shrink-0 select-none drop-shadow-[0_4px_12px_rgba(226,80,14,0.22)] transition-transform duration-300 ease-out',
        animated && 'hover:-translate-y-0.5 hover:scale-[1.04]',
        className,
      )}
      aria-label="Suvex 2"
    >
      <defs>
        <linearGradient id={bgId} x1="8" y1="4" x2="56" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#23272F" />
          <stop offset="52%" stopColor="#121417" />
          <stop offset="100%" stopColor="#07080A" />
        </linearGradient>
        <linearGradient id={rimId} x1="12" y1="2" x2="52" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#F5F6F3" stopOpacity="0.52" />
          <stop offset="46%" stopColor="#FF8E5C" stopOpacity="0.24" />
          <stop offset="100%" stopColor="#5EEAD4" stopOpacity="0.34" />
        </linearGradient>
        <linearGradient id={prismId} x1="18" y1="14" x2="46" y2="52" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="56%" stopColor="#E6E9E4" />
          <stop offset="100%" stopColor="#B8C0B8" />
        </linearGradient>
        <radialGradient id={coreId} cx="50%" cy="35%" r="65%">
          <stop offset="0%" stopColor="#FFE4D6" stopOpacity="0.98" />
          <stop offset="52%" stopColor="#FF6A2B" stopOpacity="0.95" />
          <stop offset="100%" stopColor="#E2500E" stopOpacity="1" />
        </radialGradient>
        <radialGradient id={glowId} cx="72%" cy="22%" r="62%">
          <stop offset="0%" stopColor="#FF6A2B" stopOpacity="0.38" />
          <stop offset="100%" stopColor="#FF6A2B" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Soft-3D Squircle Chassis */}
      <rect x="2" y="2" width="60" height="60" rx="16" fill={`url(#${bgId})`} />
      {/* Ambient Inner Dome Glow */}
      <rect x="2" y="2" width="60" height="60" rx="16" fill={`url(#${glowId})`} />
      {/* Top Specular Bevel */}
      <path
        d="M18 3.5H46C53.5 3.5 59.5 9.2 60.4 16.5C57.5 11.2 51.8 7.5 45.2 7.5H18.8C12.2 7.5 6.5 11.2 3.6 16.5C4.5 9.2 10.5 3.5 18 3.5Z"
        fill="white"
        fillOpacity="0.14"
      />
      {/* Specular Rim Stroke */}
      <rect x="2.75" y="2.75" width="58.5" height="58.5" rx="15.25" stroke={`url(#${rimId})`} strokeWidth="1.5" />

      {/* Subtle Orbital Radar Ring */}
      <circle cx="32" cy="33" r="19" stroke="#EEF1F3" strokeOpacity="0.16" strokeWidth="1.25" strokeDasharray="4 4" />

      {/* Soft-3D Geometric Sentinel S-Prism */}
      <path
        d="M23.5 22.5C23.5 19.4624 25.9624 17 29 17H39.5C41.7091 17 43.5 18.7909 43.5 21C43.5 23.2091 41.7091 25 39.5 25H30.5V29.5H36.5C40.9183 29.5 44.5 33.0817 44.5 37.5V40C44.5 44.4183 40.9183 48 36.5 48H24.5C22.2909 48 20.5 46.2091 20.5 44C20.5 41.7909 22.2909 40 24.5 40H35.5V36H29C25.9624 36 23.5 33.5376 23.5 30.5V22.5Z"
        fill={`url(#${prismId})`}
      />

      {/* Specular Top Edge on Prism */}
      <path
        d="M29 18.2H39.5C41.05 18.2 42.3 19.45 42.3 21C42.3 21.4 42.2 21.75 42.05 22.05C41.55 20.75 40.3 19.8 38.8 19.8H29.2C26.9 19.8 25 21.4 24.7 23.6V22.5C24.7 20.1 26.6 18.2 29 18.2Z"
        fill="white"
        fillOpacity="0.65"
      />

      {/* Luminous Ember Autonomous Beacon Orb */}
      <circle cx="47.5" cy="17" r="6.2" fill="#FF6A2B" fillOpacity="0.28" />
      <circle cx="47.5" cy="17" r="3.5" fill={`url(#${coreId})`} />
      <circle cx="46.6" cy="16.1" r="1.05" fill="white" />
    </svg>
  )
}

export type TactileIconVariant = 'overview' | 'ctf' | 'chat' | 'activity' | 'security' | 'mcp'

const TACTILE_THEMES: Record<
  TactileIconVariant,
  {
    bg: [string, string]
    rim: string
    glow: string
  }
> = {
  overview: {
    bg: ['#E2500E', '#7C2D12'],
    rim: 'rgba(255, 214, 196, 0.5)',
    glow: 'rgba(226, 80, 14, 0.28)',
  },
  ctf: {
    bg: ['#0D9488', '#115E59'],
    rim: 'rgba(153, 246, 228, 0.5)',
    glow: 'rgba(13, 148, 136, 0.28)',
  },
  chat: {
    bg: ['#272B33', '#121417'],
    rim: 'rgba(238, 241, 243, 0.35)',
    glow: 'rgba(18, 20, 23, 0.25)',
  },
  activity: {
    bg: ['#059669', '#064E3B'],
    rim: 'rgba(167, 243, 208, 0.5)',
    glow: 'rgba(5, 150, 105, 0.26)',
  },
  security: {
    bg: ['#D97706', '#78350F'],
    rim: 'rgba(253, 230, 138, 0.5)',
    glow: 'rgba(217, 119, 6, 0.26)',
  },
  mcp: {
    bg: ['#0284C7', '#0C4A6E'],
    rim: 'rgba(186, 230, 253, 0.5)',
    glow: 'rgba(2, 132, 199, 0.26)',
  },
}

export function TactileAppIcon({
  variant,
  size = 40,
  className,
}: {
  variant: TactileIconVariant
  size?: number
  className?: string
}) {
  const uid = useId().replace(/:/g, '')
  const t = TACTILE_THEMES[variant]
  const gradId = `ti-g-${uid}`

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      style={{ filter: `drop-shadow(0 6px 14px ${t.glow})` }}
      className={cn('shrink-0 select-none transition-transform duration-300 ease-out hover:-translate-y-0.5', className)}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradId} x1="6" y1="4" x2="42" y2="46" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor={t.bg[0]} />
          <stop offset="100%" stopColor={t.bg[1]} />
        </linearGradient>
      </defs>

      {/* Soft-3D Squircle */}
      <rect x="2" y="2" width="44" height="44" rx="13" fill={`url(#${gradId})`} />
      {/* Top Gloss Lip */}
      <path
        d="M14 3.4H34C39.8 3.4 44.3 7.8 44.6 13.5C42.3 9.5 38.2 6.8 33.4 6.8H14.6C9.8 6.8 5.7 9.5 3.4 13.5C3.7 7.8 8.2 3.4 14 3.4Z"
        fill="white"
        fillOpacity="0.24"
      />
      <rect x="2.75" y="2.75" width="42.5" height="42.5" rx="12.25" stroke={t.rim} strokeWidth="1.2" />

      {/* Distinct Bold Geometric Silhouette per Domain */}
      {variant === 'overview' && (
        <>
          <circle cx="24" cy="24" r="11" stroke="white" strokeOpacity="0.35" strokeWidth="1.6" />
          <circle cx="24" cy="24" r="6" stroke="white" strokeOpacity="0.65" strokeWidth="1.6" />
          <path d="M24 24L32.5 16.5" stroke="white" strokeWidth="2.4" strokeLinecap="round" />
          <circle cx="24" cy="24" r="2.8" fill="white" />
          <circle cx="32.5" cy="16.5" r="2.2" fill="#38BDF8" />
        </>
      )}
      {variant === 'ctf' && (
        <>
          <path d="M16 35V14.5" stroke="white" strokeWidth="2.6" strokeLinecap="round" />
          <path
            d="M17.5 15C21.5 13 25.5 17 31.5 15.2C32.4 14.9 33.2 15.6 33.2 16.5V25.5C33.2 26.2 32.8 26.7 32.1 26.9C26.2 28.8 22 24.8 17.5 26.8V15Z"
            fill="white"
            fillOpacity="0.94"
          />
          <circle cx="31.5" cy="33" r="3" fill="#34D399" />
        </>
      )}
      {variant === 'chat' && (
        <>
          <rect x="12" y="14" width="24" height="17" rx="6" fill="white" fillOpacity="0.95" />
          <path d="M18 30.5L15 35.5L22.5 31" fill="white" fillOpacity="0.95" />
          <circle cx="19" cy="22.5" r="2" fill="#121417" />
          <circle cx="24" cy="22.5" r="2" fill="#E2500E" />
          <circle cx="29" cy="22.5" r="2" fill="#0D9488" />
        </>
      )}
      {variant === 'activity' && (
        <>
          <path
            d="M11 25H16.5L20 16L25 32L29.2 21.5L32 25H37"
            stroke="white"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="37" cy="25" r="2.4" fill="#A7F3D0" />
        </>
      )}
      {variant === 'security' && (
        <>
          <path
            d="M24 12L34.5 16.2V23.8C34.5 30.2 30 35 24 37C18 35 13.5 30.2 13.5 23.8V16.2L24 12Z"
            fill="white"
            fillOpacity="0.94"
          />
          <path
            d="M20.2 24.2L22.9 26.9L28.4 21.2"
            stroke="#92400E"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </>
      )}
      {variant === 'mcp' && (
        <>
          <circle cx="17" cy="24" r="4.5" fill="white" fillOpacity="0.95" />
          <circle cx="31.5" cy="17" r="3.5" fill="white" fillOpacity="0.88" />
          <circle cx="31.5" cy="31" r="3.5" fill="white" fillOpacity="0.88" />
          <path
            d="M21 22L28.5 18.4M21 26L28.5 29.6"
            stroke="white"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        </>
      )}
    </svg>
  )
}

/* --------------------------------------------------------------------------
   Per-Module Tactile Soft-3D Squircle Badge (covers all 20 workspace modules)
   -------------------------------------------------------------------------- */

export interface ModuleVisualTheme {
  from: string
  to: string
  rim: string
  glow: string
  shader: ShaderPalette
}

export const MODULE_THEMES: Record<string, ModuleVisualTheme> = {
  overview: { from: '#E2500E', to: '#9A3412', rim: 'rgba(255,214,196,0.5)', glow: 'rgba(226,80,14,0.28)', shader: 'indigo' },
  engagements: { from: '#272B33', to: '#121417', rim: 'rgba(238,241,243,0.35)', glow: 'rgba(18,20,23,0.26)', shader: 'indigo' },
  chat: { from: '#EA580C', to: '#7C2D12', rim: 'rgba(254,215,170,0.5)', glow: 'rgba(234,88,12,0.28)', shader: 'indigo' },
  scans: { from: '#0D9488', to: '#115E59', rim: 'rgba(153,246,228,0.5)', glow: 'rgba(13,148,136,0.28)', shader: 'ctf' },
  missions: { from: '#334155', to: '#0F172A', rim: 'rgba(203,213,225,0.45)', glow: 'rgba(51,65,85,0.26)', shader: 'studio' },
  activity: { from: '#059669', to: '#064E3B', rim: 'rgba(167,243,208,0.5)', glow: 'rgba(5,150,105,0.26)', shader: 'ctf' },
  intranet: { from: '#475569', to: '#1E293B', rim: 'rgba(203,213,225,0.45)', glow: 'rgba(71,85,105,0.24)', shader: 'studio' },
  findings: { from: '#E11D48', to: '#881337', rim: 'rgba(254,205,211,0.5)', glow: 'rgba(225,29,72,0.26)', shader: 'studio' },
  assets: { from: '#0284C7', to: '#0C4A6E', rim: 'rgba(186,230,253,0.5)', glow: 'rgba(2,132,199,0.26)', shader: 'ctf' },
  reports: { from: '#3F4752', to: '#121417', rim: 'rgba(226,232,240,0.42)', glow: 'rgba(63,71,82,0.24)', shader: 'indigo' },
  credentials: { from: '#D97706', to: '#78350F', rim: 'rgba(253,230,138,0.5)', glow: 'rgba(217,119,6,0.26)', shader: 'studio' },
  files: { from: '#0D9488', to: '#134E4A', rim: 'rgba(153,246,228,0.5)', glow: 'rgba(13,148,136,0.26)', shader: 'ctf' },
  ctf: { from: '#0F766E', to: '#134E4A', rim: 'rgba(153,246,228,0.52)', glow: 'rgba(15,118,110,0.28)', shader: 'ctf' },
  ir: { from: '#DC2626', to: '#7F1D1D', rim: 'rgba(254,202,202,0.5)', glow: 'rgba(220,38,38,0.26)', shader: 'studio' },
  schedules: { from: '#C2410C', to: '#7C2D12', rim: 'rgba(254,215,170,0.5)', glow: 'rgba(194,65,12,0.26)', shader: 'indigo' },
  tools: { from: '#0891B2', to: '#164E63', rim: 'rgba(165,243,252,0.5)', glow: 'rgba(8,145,178,0.26)', shader: 'studio' },
  skills: { from: '#059669', to: '#065F46', rim: 'rgba(167,243,208,0.5)', glow: 'rgba(5,150,105,0.26)', shader: 'ctf' },
  agents: { from: '#272B33', to: '#0B0D11', rim: 'rgba(238,241,243,0.38)', glow: 'rgba(18,20,23,0.26)', shader: 'indigo' },
  approvals: { from: '#D97706', to: '#92400E', rim: 'rgba(253,230,138,0.5)', glow: 'rgba(217,119,6,0.26)', shader: 'studio' },
  audit: { from: '#0F766E', to: '#1E293B', rim: 'rgba(153,246,228,0.5)', glow: 'rgba(15,118,110,0.26)', shader: 'ctf' },
  models: { from: '#0284C7', to: '#1E293B', rim: 'rgba(186,230,253,0.5)', glow: 'rgba(2,132,199,0.26)', shader: 'indigo' },
  settings: { from: '#525866', to: '#1C2026', rim: 'rgba(226,232,240,0.45)', glow: 'rgba(82,88,102,0.24)', shader: 'studio' },
}

export function ModuleTactileIcon({
  moduleId,
  icon: Icon,
  size = 'md',
  className,
}: {
  moduleId: string
  icon: LucideIcon
  size?: 'xs' | 'sm' | 'md'
  className?: string
}) {
  const theme = MODULE_THEMES[moduleId] || MODULE_THEMES.overview
  const boxCls =
    size === 'xs'
      ? 'h-6 w-6 rounded-[7px]'
      : size === 'sm'
        ? 'h-8 w-8 rounded-[10px]'
        : 'h-11 w-11 rounded-[13px]'
  const iconCls = size === 'xs' ? 'h-3.5 w-3.5' : size === 'sm' ? 'h-4 w-4' : 'h-5 w-5'

  return (
    <span
      style={{
        background: `linear-gradient(145deg, ${theme.from} 0%, ${theme.to} 100%)`,
        boxShadow: `inset 0 1px 0 ${theme.rim}, 0 6px 14px -4px ${theme.glow}`,
      }}
      className={cn(
        'relative inline-flex shrink-0 items-center justify-center overflow-hidden text-white transition-transform duration-200 ease-out hover:-translate-y-0.5',
        boxCls,
        className,
      )}
      aria-hidden="true"
    >
      <span
        className="pointer-events-none absolute inset-x-1 top-0 h-[42%] rounded-b-full bg-white/20"
      />
      <Icon className={cn('relative z-10', iconCls)} strokeWidth={2} />
    </span>
  )
}
