import type { ReactNode } from 'react'
import { cn } from '../../utils/cn'

export type BadgeTone = 'neutral' | 'low' | 'moderate' | 'high' | 'severe' | 'no-travel'

const toneClass: Record<BadgeTone, string> = {
  neutral: 'bg-slate-100 text-slate-700 ring-slate-200',
  low: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  moderate: 'bg-amber-50 text-amber-900 ring-amber-200',
  high: 'bg-orange-50 text-orange-900 ring-orange-200',
  severe: 'bg-red-50 text-red-800 ring-red-200',
  'no-travel': 'bg-ink text-paper ring-ink',
}

type BadgeProps = {
  tone?: BadgeTone
  children: ReactNode
  className?: string
}

export function Badge({ tone = 'neutral', children, className }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset',
        toneClass[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}
